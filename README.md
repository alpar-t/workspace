Personal collection of scripts, hacks and configurations to make the command line more productive.
It should make it easy to quickly make the terminal feel familiar on any Linux system.

## Vivaldi Extensions

To quickly install your favorite Vivaldi browser extensions, open this file in your browser:

[additional](./additional.html)

## 🚀 Quick Start: Bootstrap a New Mac

To install everything from this repo on a brand new Mac, just run this command in your terminal:

```sh
bash <(curl -fsSL https://raw.githubusercontent.com/alpar-t/workspace/master/run_comtrya.sh)
```

This will:
- Clone the repository
- Install [Comtrya](https://comtrya.dev/) if needed
- Apply all configuration and packages automatically

If you are prompted to install Git, please accept the prompt to install Xcode Command Line Tools.

## Clipboard history (macOS)

The Mac setup installs [Maccy](https://maccy.app/). Open it once and enable **Launch at login** in its settings. Press **⌘⇧C** from any app to search clipboard history, including copied images. Press **Return** to put a selected item back on the clipboard, or **⌥Return** to paste it.


# To Install

Run: 

    git clone ...
    ./install.sh
    ./install.sh <<some_additional_profile>>

And edit ~/.bashrc to import the profile:

    . ~/.bashrc.base
 
# To extend 

Add to an existing profile or create a new one in "profiles", edit or create the "profile.info"
script. This will be picked up by the install script. Take a look at the base profile for an
example.


# To update

The installation creates symlinks so a git status will show what changed. Just commit the changes.
Make sure that no configuration is created that is not linked.

# Tweaks 

Google Chrome / Chromium. Add to `/usr/share/applications/google-chroem.desktop`
```
--high-dpi-support=1 --force-device-scale-factor=1.2
```

# Manual installs (not on Homebrew)

- **reMarkable desktop** — download from https://remarkable.com/download

## Open Google Meet links in the Vivaldi PWA (macOS)

1. Install [Velja](https://sindresorhus.com/velja.html), open it, and follow **Get Started** to make it the macOS default browser. Choose your usual browser as Velja's **Primary Browser**.
2. In Vivaldi, open [Google Meet](https://meet.google.com/) and install it as a PWA using the **Install** button in the address bar (or right-click the tab and choose **Progressive Web Apps → Install**).
3. In Velja **Settings → Advanced**, set up the `open.sh` helper. Velja needs it to open specific links in Chromium-based PWAs.
4. In Velja **Settings → Apps → Google Meet**, select the Google Meet PWA created by Vivaldi. Test a Meet link opened from another app, such as Calendar.

Velja handles links sent to the macOS default browser; links clicked inside Vivaldi do not pass through it. See the [Velja FAQ](https://sindresorhus.com/velja.html#faq) and [Vivaldi PWA instructions](https://help.vivaldi.com/desktop/miscellaneous/progressive-web-apps/) for details.

# Bitwarden SSH key sync

`comtrya/bw_push_ssh.sh` and `comtrya/bw_pull_ssh.sh` back up / restore
private keys from `~/.ssh/` to your self-hosted Bitwarden vault as
Secure Notes named `ssh:<filename>`.

Before running either script:

1. `bw config server <your-vault-url>` (one-time per machine)
2. `bw login` and `bw unlock`, then `export BW_SESSION=...`


## Personal tools

The tools below are maintained here and do not depend on a work checkout.
Comtrya links `comtrya/files/bin` into `~/bin`.

- **Codex usage:** `codex-usage` estimates monthly credits from local saved logs.
  See [`scripts/codex_usage.md`](scripts/codex_usage.md) for the CLI, menu-bar app,
  build, installation, and pricing assumptions.
- **Notion to EPUB:** `python3 scripts/notion_to_epub.py export.zip book.epub`
  converts Markdown exports locally. See
  [`scripts/notion_to_epub.md`](scripts/notion_to_epub.md) for images, rendered
  Mermaid diagrams, and the compact reMarkable layout.

Run local syntax, data, and unit-test checks through
`python3 scripts/check-repository.py`. Focused targets include `documents`,
`python`, `shell`, `tests`, `epub`, `codex-usage`, `codex-usage-app`, and
`codex-usage-app-smoke`.
