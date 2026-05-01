#!/bin/bash

PROFILE="Basic"
DOMAIN="com.apple.Terminal"
KEYBOARD_KEY="Keyboard Map"
FONT_NAME="FiraCode-Light"
FONT_SIZE="14.0"

# Set font
defaults write "$DOMAIN" "Window Settings" -dict-add "$PROFILE" 'Normal Font' "{FontName = \"$FONT_NAME\"; FontSize = $FONT_SIZE;}"

# Set key bindings
defaults write "$DOMAIN" "Window Settings" -dict-add "$PROFILE" "$KEYBOARD_KEY" -array \
    "{Action = SendString; Key = 115; ModifierFlags = 0; Text = \"\\033[1~\";}" \
    "{Action = SendString; Key = 119; ModifierFlags = 0; Text = \"\\033[4~\";}" \
    "{Action = SendString; Key = 116; ModifierFlags = 0; Text = \"\\033[7~\";}" \
    "{Action = SendString; Key = 121; ModifierFlags = 0; Text = \"\\033[8~\";}"

# Set profile as default (optional)
defaults write "$DOMAIN" "Default Window Settings" -string "$PROFILE"
defaults write "$DOMAIN" "Startup Window Settings" -string "$PROFILE"

# Flush cached preferences
killall cfprefsd

echo "✅ Terminal profile '$PROFILE' updated. Restart Terminal to see changes."

