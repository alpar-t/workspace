#!/usr/bin/env python3
"""Estimate monthly Codex credits from local rollout logs; never reads auth or uses the network."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

# Credits per million (uncached input, cached input, output), checked 2026-11-26.
# https://learn.chatgpt.com/docs/pricing
RATES = {
    "gpt-6.2-astra": (200, 10, 1000),
    "gpt-6.2-sol": (50, 2.5, 250),
    "gpt-6-astra": (250, 25, 1250),
    "gpt-6.1-sol": (50, 2.5, 250),
    "gpt-6.1-terra": (25, 1.25, 125),
    "gpt-6-sol": (50, 5, 250),
    "gpt-6-luna": (2.5, 0.25, 12.5),
    "gpt-5.6-sol": (100, 10, 500),
    "gpt-5.6-terra": (50, 5, 300),
    "gpt-5.6-luna": (5, 0.5, 30),
}
TOKEN_KEYS = ("input_tokens", "cached_input_tokens", "output_tokens")
SPEEDS = {"standard": 1, "default": 1, "fast": 2, "ultrafast": 6}
ULTRAFAST_PROMOTION_MODELS = {"gpt-6.2-astra", "gpt-6.2-sol"}
# The promotion ends March 1, 2027 at midnight Pacific time (08:00 UTC).
ULTRAFAST_PROMOTION_END = datetime(2027, 3, 1, 8, tzinfo=timezone.utc)


def counts(usage: dict) -> tuple[int, int, int]:
    result = tuple(int(usage.get(k) or 0) for k in TOKEN_KEYS)
    if any(n < 0 for n in result) or result[1] > result[0]:
        raise ValueError("Invalid token counters")
    return result


def read_rollout(path: Path, assumed_speed: str) -> dict:
    """Keep only usage and attribution; discard prompts, instructions, and tool outputs."""
    meta = {}
    modern, legacy = [], []
    paired_records = defaultdict(list)
    previous = None
    model, turn_id, speed = "unknown", "", None
    malformed = 0
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            # A concurrent writer can leave an unfinished final line. Retry on next refresh.
            if not line.endswith("\n"):
                continue
            try:
                row = json.loads(line)
                payload = row.get("payload") or {}
                kind = row.get("type")
                if not isinstance(payload, dict):
                    continue
                if kind == "session_meta":
                    meta = {k: payload.get(k) for k in
                            ("id", "timestamp", "creator_account_id", "model_provider")}
                elif kind == "turn_context":
                    model = payload.get("model") or "unknown"
                    turn_id = payload.get("turn_id") or ""
                    speed = payload.get("service_tier") or payload.get("speed")
                elif kind == "token_usage_record":
                    usage = counts(payload.get("usage") or {})
                    cumulative = counts(payload.get("thread_token_usage") or {})
                    record_turn = payload.get("turn_id") or turn_id
                    paired_records[(record_turn, usage)].append((row.get("timestamp"), cumulative))
                    modern.append({"key": ("response", payload.get("response_id")) if
                                   payload.get("response_id") else
                                   ("record", record_turn, row.get("timestamp"), cumulative),
                                   "timestamp": row.get("timestamp"), "model": model,
                                   "tokens": usage, "speed": speed or assumed_speed,
                                   "speed_assumed": speed not in SPEEDS})
                elif kind == "event_msg" and payload.get("type") == "token_count":
                    info = payload.get("info") or {}
                    if not info.get("total_token_usage"):
                        continue
                    cumulative = counts(info["total_token_usage"])
                    if cumulative == previous:
                        continue  # Repeated rate-limit notifications aren't new inference.
                    if previous is None or any(a < b for a, b in zip(cumulative, previous)):
                        usage = counts(info.get("last_token_usage") or {})
                    else:
                        usage = tuple(a - b for a, b in zip(cumulative, previous))
                        # Cached totals may reset independently during compaction.
                        if usage[1] > usage[0]:
                            usage = counts(info.get("last_token_usage") or {})
                    previous = cumulative
                    if info.get("last_usage_includes_reasoning") is False:
                        reasoning = int((info.get("last_token_usage") or {}).get(
                            "reasoning_output_tokens") or 0)
                        usage = (usage[0], usage[1], usage[2] + reasoning)
                    legacy.append({"match": (turn_id, cumulative),
                                   "last": counts(info.get("last_token_usage") or {}),
                                   "key": ("legacy", turn_id, row.get("timestamp"), cumulative),
                                   "timestamp": row.get("timestamp"), "model": model,
                                   "tokens": usage, "speed": speed or assumed_speed,
                                   "speed_assumed": speed not in SPEEDS})
            except (ValueError, TypeError, AttributeError, OverflowError):
                malformed += 1
    records = list(modern)
    for record in legacy:
        turn, _ = record["match"]
        candidates = paired_records[(turn, record["last"])]
        paired = False
        # Codex's cumulative views can diverge after compaction and a tool call
        # can delay the token_count event. Match exact last-response counters
        # within the same turn, one-to-one, without imposing a timing cutoff.
        if candidates:
            candidates.pop()
            paired = True
        if not paired and any(record["tokens"]):
            records.append(record)
    return {"meta": meta, "records": records, "malformed": malformed}


def estimate(codex_home: Path, month: str, discount: float = 30,
             list_credit_usd: float = 0.04, account: str = "auto",
             assumed_speed: str = "standard") -> dict:
    if not re.fullmatch(r"\d{4}-\d{2}", month):
        raise ValueError("Month must be YYYY-MM")
    datetime.strptime(month, "%Y-%m")
    if not math.isfinite(discount) or not 0 <= discount <= 100:
        raise ValueError("Discount must be between 0 and 100")
    if not math.isfinite(list_credit_usd) or list_credit_usd <= 0:
        raise ValueError("List credit price must be positive")
    if assumed_speed not in SPEEDS:
        raise ValueError("Unknown speed")
    rollouts = []
    unreadable = 0
    for directory in (codex_home / "sessions", codex_home / "archived_sessions"):
        for path in sorted(directory.rglob("*.jsonl")):
            try:
                rollouts.append(read_rollout(path, assumed_speed))
            except (OSError, UnicodeError):
                unreadable += 1
    if not rollouts:
        raise ValueError(f"No readable Codex rollout logs found in {codex_home}")
    if account == "auto":
        active = os.environ.get("CODEX_THREAD_ID")
        candidates = [r for r in rollouts if active and r["meta"].get("id") == active]
        latest = max(candidates or rollouts, key=lambda r: r["meta"].get("timestamp") or "")
        selected = latest["meta"].get("creator_account_id")
    else:
        selected = None if account == "all" else account
    seen = set()
    models = defaultdict(lambda: {"credits": 0.0, "input_tokens": 0,
                                  "cached_input_tokens": 0, "output_tokens": 0, "responses": 0})
    unknown = Counter()
    malformed = unreadable
    assumed = 0
    first_date, last_date = None, None
    accounts = set()
    for rollout in rollouts:
        meta = rollout["meta"]
        if account != "all" and meta.get("creator_account_id") != selected:
            continue
        if meta.get("model_provider") not in (None, "openai"):
            continue
        malformed += rollout["malformed"]
        for record in rollout["records"]:
            key = record["key"]
            if key in seen:
                continue
            seen.add(key)
            try:
                stamp = datetime.fromisoformat(record["timestamp"].replace("Z", "+00:00"))
                stamp = stamp.astimezone(timezone.utc)
            except (ValueError, AttributeError, TypeError):
                malformed += 1
                continue
            if stamp.strftime("%Y-%m") != month:
                continue
            accounts.add(meta.get("creator_account_id"))
            date = stamp.strftime("%Y-%m-%d")
            first_date = min(first_date or date, date)
            last_date = max(last_date or date, date)
            name = record["model"]
            if name == "codex-auto-review" and meta.get("creator_account_id"):
                continue  # OpenAI does not charge for auto-review on ChatGPT accounts.
            rates = RATES.get(name)
            if rates is None:
                unknown[name] += 1
                continue
            input_count, cached, output = record["tokens"]
            speed = record["speed"] if record["speed"] in SPEEDS else assumed_speed
            factor = SPEEDS[speed]
            if speed == "ultrafast" and name in ULTRAFAST_PROMOTION_MODELS and stamp < ULTRAFAST_PROMOTION_END:
                factor = 3
            credits = ((input_count - cached) * rates[0] + cached * rates[1] +
                       output * rates[2]) * factor / 1_000_000
            row = models[name]
            row["credits"] += credits
            for name_key, amount in zip(TOKEN_KEYS, record["tokens"]):
                row[name_key] += amount
            row["responses"] += 1
            assumed += int(record["speed_assumed"])
    credits = sum(r["credits"] for r in models.values())
    list_usd = credits * list_credit_usd
    return {"month": month, "credits": credits, "list_usd": list_usd,
            "estimated_usd": list_usd * (1 - discount / 100), "discount_percent": discount,
            "list_credit_usd": list_credit_usd, "rate_card_date": "2026-11-26",
            "models": dict(sorted(models.items())), "unknown_models": dict(unknown),
            "malformed_records": malformed, "partial": bool(unknown or malformed),
            "assumed_speed_responses": assumed, "assumed_speed": assumed_speed,
            "first_date": first_date, "last_date": last_date, "account_count": len(accounts),
            "account_scope": "all" if account == "all" else
            hashlib.sha256(str(selected).encode()).hexdigest()[:8],
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "assumptions": ["Local saved logs only; other devices, cloud-only work and deleted logs are excluded.",
                            "Calendar month in UTC; current rate card applied to the whole month.",
                            "USD uses an adjustable $/credit guideline, not a verified contract price.",
                            "Missing speed defaults to the selected assumption; tool charges are excluded."]}


def status(report: dict) -> str:
    suffix = "+" if report["partial"] else ""
    return (f"Codex ~${report['estimated_usd']:,.0f}{suffix} · "
            f"{report['credits']:,.0f}{suffix} cr · {report['month']}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codex-home", type=Path,
                        default=Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")))
    parser.add_argument("--month", default=datetime.now(timezone.utc).strftime("%Y-%m"))
    parser.add_argument("--discount", type=float, default=30,
                        help="Percent OFF list price (default: 30)")
    parser.add_argument("--list-credit-usd", type=float, default=0.04,
                        help="Adjustable list-price guideline in USD/credit (default: 0.04)")
    parser.add_argument("--account", default="auto",
                        help="auto: active/latest local workspace; all: all workspaces; or account ID")
    parser.add_argument("--assumed-speed", choices=("standard", "fast", "ultrafast"), default="standard")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        report = estimate(args.codex_home.expanduser(), args.month, args.discount,
                          args.list_credit_usd, args.account, args.assumed_speed)
    except (OSError, ValueError) as error:
        print(f"Codex usage: {error}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(report, sort_keys=True))
    else:
        print(status(report))
        print(f"List guideline ${report['list_usd']:,.2f}, less {args.discount:g}%.")
        print("USD/credit is a guideline; speed is assumed where missing; local saved logs only.")
        if report["partial"]:
            print("Partial estimate: unknown models or unreadable records were excluded.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
