#!/bin/bash
set -euo pipefail

PROFILE="Basic"
DOMAIN="com.apple.Terminal"
PLIST="$HOME/Library/Preferences/${DOMAIN}.plist"
PROFILE_FILE="$(cd "$(dirname "$0")/.." && pwd)/Basic.terminal"

if [[ ! -f "$PROFILE_FILE" ]]; then
    echo "Profile file not found: $PROFILE_FILE" >&2
    exit 1
fi

# Flush in-memory prefs to disk, then take cfprefsd offline so it doesn't
# overwrite our PlistBuddy edits. cfprefsd respawns on next access.
defaults read "$DOMAIN" >/dev/null 2>&1 || true
killall -u "$USER" cfprefsd 2>/dev/null || true

# Merge the profile under :Window Settings:Basic, replacing any prior copy.
# PlistBuddy Merge requires the destination dict to exist, so we delete then re-create.
/usr/libexec/PlistBuddy -c "Delete :'Window Settings':${PROFILE}" "$PLIST" 2>/dev/null || true
/usr/libexec/PlistBuddy -c "Add :'Window Settings':${PROFILE} dict" "$PLIST"
/usr/libexec/PlistBuddy -c "Merge '$PROFILE_FILE' :'Window Settings':${PROFILE}" "$PLIST"

# Make Basic the default for new windows and on startup.
defaults write "$DOMAIN" "Default Window Settings" -string "$PROFILE"
defaults write "$DOMAIN" "Startup Window Settings" -string "$PROFILE"

killall -u "$USER" cfprefsd 2>/dev/null || true

echo "Imported '${PROFILE}' profile from ${PROFILE_FILE}."
echo "New Terminal windows will use it; existing windows keep their current settings until reopened."
