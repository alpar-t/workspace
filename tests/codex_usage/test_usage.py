import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.codex_usage import estimate, status


def row(kind, payload, stamp="2026-11-09T10:00:00Z"):
    return {"type": kind, "timestamp": stamp, "payload": payload}


def usage(inp=1_000_000, cached=0, out=0):
    return {"input_tokens": inp, "cached_input_tokens": cached, "output_tokens": out,
            "reasoning_output_tokens": out // 2}


def metadata(account="work", session="a", date="2026-11-01T00:00:00Z", provider="openai"):
    return row("session_meta", {"id": session, "creator_account_id": account,
                               "timestamp": date, "model_provider": provider})


def context(model="gpt-6.1-sol", turn="turn-a", **extra):
    return row("turn_context", {"model": model, "turn_id": turn, **extra})


def record(response="response-a", tokens=None, cumulative=None, stamp="2026-11-09T10:00:00Z", turn="turn-a"):
    tokens = tokens or usage()
    return row("token_usage_record", {"response_id": response, "turn_id": turn,
                                     "usage": tokens, "thread_token_usage": cumulative or tokens}, stamp)


def legacy(tokens, cumulative=None, stamp="2026-11-09T10:00:00Z", includes_reasoning=True):
    return row("event_msg", {"type": "token_count", "info": {
        "last_token_usage": tokens, "total_token_usage": cumulative or tokens,
        "last_usage_includes_reasoning": includes_reasoning}}, stamp)


class UsageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.env = patch.dict(os.environ, {"CODEX_THREAD_ID": ""})
        self.env.start()
        self.addCleanup(self.env.stop)

    def log(self, name, rows, directory="sessions"):
        path = self.root / directory / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(json.dumps(r) + "\n" for r in rows))
        return path

    def report(self, **kwargs):
        return estimate(self.root, "2026-11", **kwargs)

    def test_discount_means_thirty_percent_off_and_cached_input_is_not_charged_twice(self):
        self.log("a.jsonl", [metadata(), context(), record(tokens=usage(1_000_000, 500_000, 100_000))])
        report = self.report()
        self.assertAlmostEqual(report["credits"], 51.25)  # 25 uncached + 1.25 cached + 25 output
        self.assertAlmostEqual(report["list_usd"], 2.05)
        self.assertAlmostEqual(report["estimated_usd"], 1.435)
        self.assertEqual(report["models"]["gpt-6.1-sol"]["output_tokens"], 100_000)

    def test_modern_and_legacy_events_and_copied_archived_history_are_counted_once(self):
        rows = [metadata(), context(), record(), legacy(usage()), legacy(usage())]
        self.log("a.jsonl", rows)
        self.log("copy.jsonl", rows, "archived_sessions")
        self.log("fork.jsonl", [metadata(session="fork"), *rows[1:]])
        report = self.report()
        self.assertEqual(report["credits"], 50)
        self.assertEqual(report["models"]["gpt-6.1-sol"]["responses"], 1)

    def test_legacy_cumulative_totals_are_differenced_across_month_boundary(self):
        self.log("old-session.jsonl", [metadata(), context(),
            legacy(usage(), stamp="2026-10-31T23:00:00Z"),
            legacy(usage(), usage(2_000_000)), legacy(usage(), usage(2_000_000))])
        self.assertEqual(self.report()["credits"], 50)

    def test_new_records_and_legacy_gaps_in_one_file(self):
        self.log("a.jsonl", [metadata(), context(), legacy(usage()),
            record("new", usage(), usage(2_000_000)), legacy(usage(), usage(2_000_000))])
        self.assertEqual(self.report()["credits"], 100)

    def test_compaction_can_make_legacy_and_modern_cumulative_views_diverge(self):
        self.log("a.jsonl", [metadata(), context(),
            record(cumulative=usage(20_000_000)),
            legacy(usage(), cumulative=usage(19_000_000), stamp="2026-11-09T11:00:00Z"),
            legacy(usage(), cumulative=usage(20_000_000), stamp="2026-11-09T11:00:01Z")])
        # One modern response plus one legacy-only response with identical counters.
        self.assertEqual(self.report()["credits"], 100)

    def test_first_legacy_counter_after_fork_counts_only_last_response(self):
        self.log("fork.jsonl", [metadata(), context(), legacy(usage(), usage(10_000_000))])
        self.assertEqual(self.report()["credits"], 50)

    def test_model_changes_and_speed_are_priced_per_response(self):
        self.log("a.jsonl", [metadata(), context(), record(),
            context("gpt-6-astra", turn="b", service_tier="fast"), record("b", turn="b")])
        report = self.report()
        self.assertEqual(report["credits"], 550)
        self.assertEqual(report["assumed_speed_responses"], 1)

    def test_gpt_62_credit_rates(self):
        cases = (("gpt-6.2-astra", 205), ("gpt-6.2-sol", 51.25))
        for model, credits in cases:
            with self.subTest(model=model):
                self.log("a.jsonl", [metadata(), context(model),
                    record(tokens=usage(1_000_000, 500_000, 100_000))])
                self.assertEqual(self.report()["credits"], credits)

    def test_gpt_62_ultrafast_promotion_ends_at_midnight_pacific(self):
        self.log("a.jsonl", [metadata(), context("gpt-6.2-sol", service_tier="ultrafast"),
            record("before", stamp="2027-03-01T07:59:59Z"),
            record("after", stamp="2027-03-01T08:00:00Z")])
        self.assertEqual(estimate(self.root, "2027-03")["credits"], 450)

    def test_signed_in_auto_review_is_free(self):
        self.log("a.jsonl", [metadata(), context("codex-auto-review"), record()])
        report = self.report()
        self.assertEqual(report["credits"], 0)
        self.assertFalse(report["partial"])

    def test_assumed_speed_applies_only_when_missing(self):
        self.log("a.jsonl", [metadata(), context(), record(),
            context(turn="b", service_tier="standard"), record("b", turn="b")])
        self.assertEqual(self.report(assumed_speed="ultrafast")["credits"], 350)

    def test_auto_account_follows_active_session_or_latest_metadata_and_all_is_explicit(self):
        self.log("work.jsonl", [metadata(), context(), record()])
        self.log("personal.jsonl", [metadata(account="personal", session="p", date="2026-11-09"),
                                    context(), record("p", usage(2_000_000))])
        self.assertEqual(self.report()["credits"], 100)
        with patch.dict(os.environ, {"CODEX_THREAD_ID": "a"}):
            self.assertEqual(self.report()["credits"], 50)
        self.assertEqual(self.report(account="all")["credits"], 150)

    def test_unknown_model_and_bad_record_are_visible_as_partial(self):
        path = self.log("a.jsonl", [metadata(), context(), record(), context("future-model"), record("b")])
        with path.open("a") as stream:
            stream.write("{invalid}\n{unfinished")
        report = self.report()
        self.assertEqual(report["credits"], 50)
        self.assertTrue(report["partial"])
        self.assertEqual(report["unknown_models"], {"future-model": 1})
        self.assertEqual(report["malformed_records"], 1)
        self.assertIn("+", status(report))

    def test_month_uses_utc_and_archived_sessions_are_included(self):
        self.log("a.jsonl", [metadata(), context(),
            record(stamp="2026-11-01T00:30:00+02:00"),
            record("b", stamp="2026-12-01T00:30:00+02:00")], "archived_sessions")
        self.assertEqual(self.report()["credits"], 50)

    def test_other_providers_are_excluded(self):
        self.log("a.jsonl", [metadata(provider="local"), context(), record()])
        self.assertEqual(self.report()["credits"], 0)

    def test_missing_logs_and_invalid_parameters_fail_clearly(self):
        with self.assertRaisesRegex(ValueError, "No readable"):
            self.report()
        for params in ({"discount": -1}, {"discount": float("nan")},
                       {"list_credit_usd": 0}, {"list_credit_usd": float("inf")}):
            with self.assertRaises(ValueError):
                self.report(**params)


if __name__ == "__main__":
    unittest.main()
