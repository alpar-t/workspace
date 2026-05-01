#!/usr/bin/env bash
set -e

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PLISTS="$DIR/files/macos-defaults"

defaults import com.apple.symbolichotkeys                       "$PLISTS/symbolichotkeys.plist"
defaults import com.apple.dock                                  "$PLISTS/dock.plist"
defaults import com.apple.AppleMultitouchTrackpad               "$PLISTS/trackpad.plist"
defaults import com.apple.driver.AppleBluetoothMultitouch.trackpad "$PLISTS/trackpad-bluetooth.plist"

killall cfprefsd 2>/dev/null || true
killall Dock 2>/dev/null || true

echo "Imported. Symbolic hotkeys take effect after logout/login."
