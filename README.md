# ChainVault
🔑 A secure, local password manager that uses a blockchain-inspired ledger for tamper-evident credential storage — with a modern Textual TUI.

## ✨ About The Project

**ChainVault** is a terminal password manager for developers and power users. Passwords are stored locally in an encrypted SQLite database (`secure_passwords.db`).

What makes it unique is its **blockchain-inspired architecture**. Every addition, edit, or deletion is logged as a "block" in a cryptographic chain, creating a verifiable history that makes tampering easy to detect.

### Key Features

* 🔐 **Strong Encryption:** **AES-256-GCM** for data, key derived from your master password with **PBKDF2-HMAC-SHA256**.
* ⛓️ **Blockchain Ledger:** Every change becomes a block. Verify chain integrity anytime from the Chain tab.
* 🖥️ **Modern TUI:** Full-screen [Textual](https://textual.textualize.io/) interface — clean minimal dark theme, mouse + keyboard.
* ❤️ **Password Health:** Strong / Fair / Weak assessed from complexity + age, with reasons ("short", "old 200d"…).
* 📦 **Local First:** All data local. No cloud, no servers.
* 🔁 **Legacy CLI:** Original colorama CLI preserved in `app.py` (import/export, Wi-Fi collector).
* 🌐 **Cross-Platform:** Windows and Linux.

---

## 🚀 Getting Started

### Prerequisites

* Python 3.9+
* `pip`

### Installation

```sh
git clone https://github.com/faridhafizh/ChainVault.git
cd ChainVault
pip install -r requirements.txt
```

`requirements.txt`: `cryptography`, `textual`, `pyperclip` (legacy `app.py` also uses `colorama`).

### Usage (TUI)

```sh
python main.py
```

First run: create a master password (min 8 chars, then confirm). **Do not forget it** — it's the only way to decrypt your vault.

### Legacy CLI

```sh
python app.py
```

> Your database (`secure_passwords.db` + `.master_hash.json`) is shared — no migration needed. TUI and legacy use the same files.

---

## ⌨️ TUI Keys

| Key | Action |
|-----|--------|
| `↑ / ↓`, `Enter` | Navigate / open entry |
| `/` | Search (live filter: service, username, URL) |
| `1 / 2 / 3` | Vault / Chain / Health tabs |
| `N` | New entry |
| `E` | Edit selected entry |
| `D` | Delete (with confirm) |
| `R` | Reveal password (detail, auto-hides after 10s) |
| `C` | Copy password to clipboard |
| `V` | Verify chain integrity |
| `?` | Help overlay |
| `Q` / `Esc` | Quit / back |

Health tab ranks weakest first with age + reason. Chain tab lists blocks (time, service, short hash) and a **Verify** button.

## 📁 Layout

```
core/          # crypto + store, shared by TUI and legacy CLI
  crypto.py    # AES-GCM, PBKDF2, hashing, signing
  store.py     # Block/Blockchain, DB, health, add/update/delete
tui/
  app.py       # ChainVaultApp (auth → MainScreen)
  screens.py   # Login, Main (tabs), Detail, Add/Edit
  widgets.py   # Confirm dialog, help overlay
  theme.tcss   # clean minimal dark theme
main.py        # python main.py → TUI
app.py         # legacy colorama CLI (unchanged)
```

### License

MIT — see `LICENSE`.
