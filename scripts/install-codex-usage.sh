#!/bin/bash
# Install the reviewed build and CLI, then launch the menu bar app.
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_DIR="$(dirname "$SCRIPT_DIR")"
SOURCE_APP="$REPO_DIR/artifacts/codex-usage/Codex Usage.app"
TARGET_APP="${HOME:?HOME must be set}/Applications/Codex Usage.app"
TARGET_CLI="$HOME/bin/codex-usage"
if [ ! -x "$SOURCE_APP/Contents/MacOS/CodexUsage" ]; then
    printf 'Build the app first: python3 scripts/check-repository.py codex-usage-app\n' >&2
    exit 1
fi
for target in "$TARGET_APP" "$TARGET_CLI"; do
    if [ -e "$target" ] || [ -L "$target" ]; then
        printf 'Refusing to replace existing installation: %s\n' "$target" >&2
        exit 1
    fi
done
mkdir -p "$HOME/Applications" "$HOME/bin"
ditto "$SOURCE_APP" "$TARGET_APP"
ln -s "$REPO_DIR/comtrya/files/bin/codex-usage" "$TARGET_CLI"
open "$TARGET_APP"
printf 'Installed and launched %s\nCLI: %s\n' "$TARGET_APP" "$TARGET_CLI"
