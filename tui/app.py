"""ChainVaultApp — Textual entrypoint. Auth first, then MainScreen."""
from pathlib import Path

from textual.app import App

from core.crypto import generate_key_from_password
from core.store import (
    Blockchain,
    load_blockchain,
    load_master_info,
    setup_database,
    sync_passwords_table,
)
from tui.screens import LoginScreen, MainScreen

CSS_PATH = str(Path(__file__).with_name("theme.tcss"))


class ChainVaultApp(App):
    TITLE = "ChainVault"
    CSS_PATH = CSS_PATH
    BINDINGS = [
        ("q", "quit", "Quit"),
    ]

    def __init__(self):
        super().__init__()
        self.encryption_key: bytes | None = None
        self.blockchain: Blockchain | None = None
        self.session_password: str | None = None

    def on_mount(self):
        setup_database()
        stored_hash, stored_salt = load_master_info()
        is_setup = not stored_hash or not stored_salt
        self.push_screen(LoginScreen(is_setup, stored_hash, stored_salt))

    def finish_auth(self, password: str, key: bytes):
        self.session_password = password
        self.encryption_key = key
        try:
            self.blockchain = load_blockchain(key)
        except Exception as ex:
            self.blockchain = Blockchain()
            self.notify(f"Chain load warning: {ex}", severity="warning")
        # Mirror chain -> passwords table (existing behavior from app.py)
        try:
            sync_passwords_table(key, self.blockchain)
        except Exception as ex:
            self.notify(f"Sync warning: {ex}", severity="warning")
        self.pop_screen()  # pop login
        self.push_screen(MainScreen(self))


def run():
    app = ChainVaultApp()
    app.run()
