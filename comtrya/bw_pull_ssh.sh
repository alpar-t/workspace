#!/usr/bin/env bash
# Pull SSH keys from Bitwarden Secure Notes named "ssh:<filename>" into ~/.ssh/.
# Assumes the Bitwarden CLI is configured (bw config server ...), logged in, and unlocked.
# Existing files in ~/.ssh/ are NOT overwritten.
set -euo pipefail

if ! command -v bw >/dev/null; then
    echo "bw CLI not found. brew install bitwarden-cli" >&2
    exit 1
fi

status=$(bw status | jq -r '.status')
if [[ "$status" != "unlocked" ]]; then
    echo "Bitwarden status is '$status'. Run 'bw login' and 'bw unlock', then export BW_SESSION." >&2
    exit 1
fi

mkdir -p "$HOME/.ssh"
chmod 700 "$HOME/.ssh"

written=0
skipped=0

while IFS=$'\t' read -r name notes_b64; do
    [[ -n "$name" ]] || continue
    base="${name#ssh:}"
    dest="$HOME/.ssh/$base"
    if [[ -e "$dest" ]]; then
        echo "skip    $base (already exists at $dest)"
        skipped=$((skipped + 1))
        continue
    fi
    printf '%s' "$notes_b64" | base64 --decode > "$dest"
    chmod 600 "$dest"
    echo "wrote   $base"
    written=$((written + 1))
done < <(bw list items --search "ssh:" \
    | jq -r '.[] | select(.name | startswith("ssh:")) | [.name, (.notes // "" | @base64)] | @tsv')

echo "Done. written=$written skipped=$skipped"
