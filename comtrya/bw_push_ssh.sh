#!/usr/bin/env bash
# Push private SSH keys from ~/.ssh/ into Bitwarden as Secure Notes named "ssh:<filename>".
# Assumes the Bitwarden CLI is configured (bw config server ...), logged in, and unlocked.
# Existing items with the same name are left untouched.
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

shopt -s nullglob
pushed=0
skipped=0

for key in "$HOME"/.ssh/*; do
    [[ -f "$key" ]] || continue
    base=$(basename "$key")
    case "$base" in
        *.pub|known_hosts*|config|authorized_keys|environment) continue ;;
    esac
    head -n1 "$key" | grep -q "PRIVATE KEY" || continue

    name="ssh:$base"
    existing=$(bw list items --search "$name" | jq --arg n "$name" '[.[] | select(.name == $n)] | length')
    if [[ "$existing" -gt 0 ]]; then
        echo "skip   $name (already in vault)"
        skipped=$((skipped + 1))
        continue
    fi

    payload=$(jq -n --arg name "$name" --rawfile notes "$key" \
        '{type: 2, name: $name, notes: $notes, secureNote: {type: 0}}')
    echo "$payload" | bw encode | bw create item >/dev/null
    echo "pushed $name"
    pushed=$((pushed + 1))
done

echo "Done. pushed=$pushed skipped=$skipped"
