#!/bin/bash
# Build a standalone menu bar app using the system Swift compiler and local Python.
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_DIR="$(dirname "$SCRIPT_DIR")"
BUILD_DIR="${1:-$REPO_DIR/artifacts/codex-usage}"
APP_DIR="$BUILD_DIR/Codex Usage.app"
PYTHON_PATH="$(command -v python3)"
mkdir -p "$APP_DIR/Contents/MacOS" "$APP_DIR/Contents/Resources" "$BUILD_DIR/module-cache"
swiftc -swift-version 5 -O -module-cache-path "$BUILD_DIR/module-cache" \
    -framework AppKit -framework ServiceManagement \
    "$REPO_DIR/tools/codex-usage/MenuBar.swift" \
    -o "$APP_DIR/Contents/MacOS/CodexUsage"
cp "$SCRIPT_DIR/codex_usage.py" "$APP_DIR/Contents/Resources/codex_usage.py"
cp "$REPO_DIR/tools/codex-usage/OpenAI.png" "$APP_DIR/Contents/Resources/OpenAI.png"
"$PYTHON_PATH" - "$APP_DIR" "$PYTHON_PATH" <<'PY'
import plistlib
import sys
from pathlib import Path
app = Path(sys.argv[1])
info = {
    'CFBundleIdentifier': 'local.alpar.codex-usage',
    'CFBundleName': 'Codex Usage',
    'CFBundleDisplayName': 'Codex Usage',
    'CFBundleExecutable': 'CodexUsage',
    'CFBundlePackageType': 'APPL',
    'CFBundleShortVersionString': '1.0.1',
    'CFBundleVersion': '2',
    'LSMinimumSystemVersion': '13.0',
    'LSUIElement': True,
    'UsagePython': sys.argv[2],
}
(app / 'Contents' / 'Info.plist').write_bytes(plistlib.dumps(info))
PY
codesign --force --sign - "$APP_DIR"
codesign --verify --strict "$APP_DIR"
printf 'Built %s\n' "$APP_DIR"
