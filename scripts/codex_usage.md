# Codex Usage

A local CLI and native macOS menu bar app. Reads saved Codex rollout logs only;
does not read authentication files, make API requests, or upload anything.

```bash
python3 scripts/codex_usage.py
python3 scripts/codex_usage.py --json
python3 scripts/codex_usage.py --month 2026-11 --discount 30
python3 scripts/codex_usage.py --account all
```

`comtrya/files/bin/codex-usage` provides the same CLI. It can be symlinked into `~/bin`.

## Menu bar

Build with the repository check entrypoint:

```bash
python3 scripts/check-repository.py codex-usage-app
python3 scripts/check-repository.py codex-usage-app-smoke
open "artifacts/codex-usage/Codex Usage.app"
```

Copy the built app to `~/Applications` for a stable installation. The app uses
the Python interpreter found at build time and includes its own copy of the
estimator. Rebuild after changing the script or rate card. Swift and AppKit
are the only build dependencies; no SwiftBar, tmux, Python packages, or API keys.

`bash scripts/install-codex-usage.sh` installs the built app in `~/Applications`,
links the CLI into `~/bin`, and launches it. It refuses to replace existing files.

The title displays a GPT icon followed by `~$34 · 1,200 cr`.
The app rounds the estimate to the nearest dollar. The menu shows the month, model breakdown,
workspace scope, assumptions, last refresh, and pricing preferences. Refreshes
every minute, survives Codex restarts, and has an optional **Start at login** item.
An error changes the title to a visible warning instead of silently retaining
a stale estimate.

The monochrome template icon adapts to light/dark menu bars. Its vector source
is the OpenAI icon from [Simple Icons v11](https://cdn.jsdelivr.net/npm/simple-icons@11/icons/openai.svg)
(CC0); `tools/codex-usage/OpenAI.png` is the bundled rendering.

## Estimates and pricing

- Default discount: **30% off list** (multiply by **0.70**).
- Default list-dollar conversion: **$0.04/credit**, an editable guideline, **not a
  verified Enterprise contract price**. Effective default: **$0.028/credit**.
  Change it and the discount in **Pricing assumptions…**, or with CLI flags
  `--list-credit-usd` and `--discount`.
- Credits use the [published Codex credit token rates](https://learn.chatgpt.com/docs/pricing),
  checked on **2026-11-26**. Rate tuples in `scripts/codex_usage.py` are uncached
  input, cached input, output per million tokens. Cached input is subtracted
  from total input before applying the uncached rate. Reasoning tokens already
  included in output are not added again.
- The estimate uses the model recorded for each response. Fast costs twice the Standard rate.
  Ultrafast costs six times the Standard rate for most models.
  GPT-6.2 Astra and Sol cost three times the Standard rate in Ultrafast through February 28, 2027, Pacific time.
  If the log omits speed, the estimate uses Standard by default. You can change that assumption in the menu.
- Modern response IDs deduplicate saved/copied/forked history. Legacy cumulative
  counters are differenced, repeated snapshots are ignored, and events matching
  modern records aren't billed twice. A partial final line is retried next refresh.
- Includes `sessions/` and `archived_sessions/`, including sessions started
  before the selected month. Month boundaries are UTC calendar months. Historical
  months use the bundled rate card, not a historical pricing database.
- Defaults to the active CLI thread's workspace, or the most recently created
  local session's workspace. The menu app follows the latest local workspace.
  Accounts are matched using rollout metadata, without opening credentials.
  `--account ACCOUNT_ID` pins a workspace; `--account all` includes all accounts.
- Only saved local OpenAI sessions count. Other computers, cloud-only tasks,
  deleted logs, image/voice/tool charges, and unlogged activity are excluded.
  Auto-review safety requests on ChatGPT accounts are free. A plus sign marks estimates with unknown models or malformed records.
  This is usage monitoring, not an invoice or a remaining-credit balance.

The official Codex footer has no documented custom-command hook; the menu bar
app leaves the installed Codex binary and its configuration untouched.

## Validation

```bash
python3 scripts/check-repository.py codex-usage scripts/codex_usage.py scripts/build-codex-usage.sh scripts/codex_usage.md
python3 scripts/check-repository.py codex-usage-app
```

To remove: quit the app, disable **Start at login** if enabled, and delete its
copy from Applications. Preferences use `local.alpar.codex-usage` in macOS defaults.
