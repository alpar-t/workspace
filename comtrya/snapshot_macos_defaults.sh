#!/usr/bin/env bash
set -e

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PLISTS="$DIR/files/macos-defaults"
mkdir -p "$PLISTS"

defaults export com.apple.symbolichotkeys                       "$PLISTS/symbolichotkeys.plist"
defaults export com.apple.dock                                  "$PLISTS/dock.plist"
defaults export com.apple.AppleMultitouchTrackpad               "$PLISTS/trackpad.plist"
defaults export com.apple.driver.AppleBluetoothMultitouch.trackpad "$PLISTS/trackpad-bluetooth.plist"

echo "Snapshot written to $PLISTS"
echo "Review with 'git diff' and commit if you want to keep the changes."
