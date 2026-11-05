<div align="center">

# 🔑 ChainVault

**A local-first password manager with a blockchain-inspired, tamper-evident ledger — now with both a terminal UI and a desktop GUI.**

[![Python](https://img.shields.io/badge/Python-3.9%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20Linux-lightgrey)](#requirements)
[![UI](https://img.shields.io/badge/UI-TUI%20%7C%20GUI-8A2BE2)](#features)

[Features](#features) · [Quick Start](#quick-start) · [Keyboard Shortcuts](#keyboard-shortcuts) · [Architecture](#architecture) · [Security](#security-model) · [Contributing](#contributing)

</div>

---

## Overview

**ChainVault** is a password manager for developers and power users who want full control over their credentials. Everything lives on your machine in an encrypted SQLite database: no cloud, no servers, no accounts.

What sets it apart is its **blockchain-inspired ledger**. Every addition, edit, or deletion is recorded as a block in a cryptographically linked chain. This creates a verifiable history of your vault, so any unauthorized modification can be detected with a single integrity check.

<!-- Add a screenshot or GIF of the TUI here:
![ChainVault TUI](docs/screenshot.png)
-->

## Features

| | Feature | Description |
|---|---|---|
| 🔐 | **Strong encryption** | Credentials are encrypted with **AES-256-GCM**. The key is derived from your master password using **PBKDF2-HMAC-SHA256**. |
| ⛓️ | **Tamper-evident ledger** | Each change is stored as a block in a hash-linked chain. Verify integrity at any time from the Chain tab. |
| 🖥️ | **Desktop GUI** | A native [PySide6](https://doc.qt.io/qtforpython-6/) windowed app (`python gui_main.py`) with the same dark theme — vault, chain, and health views, plus a built-in password generator. |
| 🖥️ | **Modern TUI** | A full-screen [Textual](https://textual.textualize.io/) interface with a clean dark theme and both mouse and keyboard support. |
| ❤️ | **Password health** | Entries are rated Strong, Fair, or Weak based on complexity and age, with clear reasons (for example "short" or "old 200d"). |
| 🔎 | **Live search** | Filter instantly by service, username, or URL. |
| 📦 | **Local first** | All data stays on your device. |
| 🔁 | **Legacy CLI** | The original `colorama` CLI is preserved, including import/export and a Wi-Fi collector. |
| 🌐 | **Cross-platform** | Runs on Windows and Linux. |

## Requirements

- Python **3.9** or newer
- `pip`

Python dependencies are listed in [`requirements.txt`](requirements.txt): `cryptography`, `textual`, `pyperclip`, and `PySide6` (GUI only). The legacy CLI (`app.py`) additionally uses `colorama`.

## Quick Start

### 1. Install

```bash
git clone https://github.com/faridhafizh/ChainVault.git
cd ChainVault
pip install -r requirements.txt
```

> 💡 Using a virtual environment is recommended:
> ```bash
> python -m venv .venv
> source .venv/bin/activate    # Windows: .venv\Scripts\activate
> ```

### 2. Launch the GUI (optional)

```bash
python gui_main.py
```

A native desktop window with three views — **Vault** (searchable list, add/edit/delete, reveal, copy), **Chain** (append-only ledger with integrity verification), and **Health** (security dashboard) — plus a built-in secure password generator in the add/edit dialog.

> On Linux, if Qt fails to start after `pip install`, install the system libraries it needs, e.g. `sudo apt install libxkbcommon-x11-0 libegl1 libopengl0` (Debian/Ubuntu) or `sudo pacman -S xcb-util-wm xcb-util-keysyms libxkbcommon` (Arch).

### 3. Launch the TUI

```bash
python main.py
```

On first launch you will be asked to create a **master password** (minimum 8 characters, entered twice to confirm).

> ⚠️ **Do not forget your master password.** It is the only way to decrypt your vault, and there is no recovery mechanism.

### 4. Legacy CLI (optional)

```bash
python app.py
```

The GUI, the TUI, and the legacy CLI share the same data files (`secure_passwords.db` and `.master_hash.json`), so no migration is needed when switching between them.

## Keyboard Shortcuts

| Key | Action |
|---|---|
| `↑` / `↓`, `Enter` | Navigate / open entry |
| `/` | Search (live filter by service, username, or URL) |
| `1` / `2` / `3` | Switch to **Vault** / **Chain** / **Health** tab |
| `N` | New entry |
| `E` | Edit selected entry |
| `D` | Delete entry (asks for confirmation) |
| `R` | Reveal password (auto-hides after 10 seconds) |
| `C` | Copy password to clipboard |
| `V` | Verify chain integrity |
| `?` | Show help overlay |
| `Q` / `Esc` | Quit / go back |

### Tabs

- **Vault**: browse, search, and manage your credentials.
- **Chain**: view the ledger of blocks (timestamp, service, short hash) and run integrity verification with the **Verify** button.
- **Health**: entries ranked from weakest to strongest, with age and the reason for each rating.

## How It Works

```
 ┌──────────┐     ┌──────────┐     ┌──────────┐
 │ Block #0 │────▶│ Block #1 │────▶│ Block #2 │────▶ ...
 │  hash    │     │ prev hash│     │ prev hash│
 └──────────┘     │  hash    │     │  hash    │
                  └──────────┘     └──────────┘
```

1. Every vault operation (add, edit, delete) creates a new block.
2. Each block references the hash of the block before it.
3. Changing any historical block breaks every hash that follows, which makes tampering visible when you run **Verify**.

## Architecture

```
ChainVault/
├── core/                # Shared logic for the GUI, TUI, and legacy CLI
│   ├── crypto.py        # AES-GCM, PBKDF2, hashing, signing
│   ├── generator.py     # Secure password generation (secrets-based)
│   └── store.py         # Block/Blockchain, database, health checks, CRUD
├── gui/                 # PySide6 desktop GUI
│   ├── app.py           # QApplication bootstrap, auth flow
│   ├── login_dialog.py  # Setup / unlock (3 attempts)
│   ├── main_window.py   # Sidebar nav, stacked views, auto-lock
│   ├── vault_view.py    # Searchable table + CRUD toolbar
│   ├── entry_dialog.py  # Add/edit + generator + strength meter
│   ├── detail_dialog.py # Reveal/copy with timers
│   ├── chain_view.py    # Ledger table + Verify
│   ├── health_view.py   # Summary counts + weakest-first table
│   ├── clipboard.py     # Copy + timed auto-clear
│   └── style.qss        # Dark theme matching the TUI palette
├── tui/                 # Textual user interface
│   ├── app.py           # ChainVaultApp (auth → MainScreen)
│   ├── screens.py       # Login, Main (tabs), Detail, Add/Edit
│   ├── widgets.py       # Confirm dialog, help overlay
│   └── theme.tcss       # Dark theme
├── gui_main.py          # Entry point for the GUI
├── main.py              # Entry point for the TUI
├── app.py               # Legacy colorama CLI
├── requirements.txt
└── LICENSE
```

## Security Model

- **Encryption at rest:** Credentials are encrypted with AES-256-GCM using a key derived from your master password via PBKDF2-HMAC-SHA256.
- **Tamper evidence, not tamper-proofing:** The ledger lets you *detect* unauthorized changes to your history. It is not a substitute for protecting the machine and the files themselves.
- **Local only:** ChainVault makes no network connections for storing or syncing your data.
- **Clipboard hygiene (GUI):** Copied passwords automatically clear from the clipboard after 30 seconds (and immediately on lock/quit), as long as nothing else has been copied in the meantime. In the TUI, copied passwords remain until you overwrite them, so clear it when you are done.
- **Reveal timeout:** Revealed passwords hide again automatically after 10 seconds.
- **Auto-lock (GUI):** The desktop app locks after 5 minutes of inactivity and clears the clipboard; unlock again with your master password.
- **Append-only ledger:** Edits and deletions append new operation blocks (`update`/`delete`) instead of rewriting history, so the full change history stays verifiable. Vaults created before this change (blocks without an operation field) still open normally.

### Recommendations

- Choose a long, unique master password.
- Keep regular backups of `secure_passwords.db` and `.master_hash.json` in a safe location.
- Do not commit vault files to version control. They are excluded by `.gitignore` by default; confirm this before pushing.

To report a security issue, please open a private security advisory on GitHub rather than a public issue.

## Contributing

Contributions are welcome.

1. Fork the repository
2. Create a feature branch: `git checkout -b feature/your-feature`
3. Commit your changes: `git commit -m "Add your feature"`
4. Push the branch: `git push origin feature/your-feature`
5. Open a Pull Request

For larger changes, please open an issue first to discuss what you would like to change.

## License

Distributed under the MIT License. See [`LICENSE`](LICENSE) for details.

## Acknowledgements

- [Textual](https://textual.textualize.io/) for the terminal UI framework
- [cryptography](https://cryptography.io/) for the cryptographic primitives

---

<div align="center">

Made by [faridhafizh](https://github.com/faridhafizh)

</div>
