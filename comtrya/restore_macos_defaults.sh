#!/usr/bin/env bash
set -e

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PLISTS="$DIR/files/macos-defaults"

defaults import com.apple.symbolichotkeys                       "$PLISTS/symbolichotkeys.plist"
defaults import com.apple.dock                                  "$PLISTS/dock.plist"
defaults import com.apple.AppleMultitouchTrackpad               "$PLISTS/trackpad.plist"
defaults import com.apple.driver.AppleBluetoothMultitouch.trackpad "$PLISTS/trackpad-bluetooth.plist"

# Reverse (traditional) scrolling — natural scrolling is the macOS default (true)
defaults write NSGlobalDomain com.apple.swipescrolldirection -bool false

killall cfprefsd 2>/dev/null || true
killall Dock 2>/dev/null || true

echo "Imported. Symbolic hotkeys take effect after logout/login."
echo ""
echo "REMINDER: Manually create 6 virtual desktops in Mission Control (open it and click '+' 5 times)."
echo "          Then Cmd+1 through Cmd+6 shortcuts will work."
