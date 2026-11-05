"""ChainVaultApp bootstrap — auth first, then MainWindow."""
from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication, QMessageBox

from core.store import (
    Blockchain,
    load_blockchain,
    load_master_info,
    setup_database,
    sync_passwords_table,
)
from gui.login_dialog import LoginDialog
from gui.main_window import MainWindow
from gui.session import VaultSession

STYLE_PATH = Path(__file__).with_name("style.qss")


def run(argv: list[str] | None = None) -> int:
    app = QApplication(argv if argv is not None else sys.argv[:1])
    app.setApplicationName("ChainVault")
    app.setOrganizationName("ChainVault")

    if STYLE_PATH.exists():
        app.setStyleSheet(STYLE_PATH.read_text(encoding="utf-8"))

    setup_database()
    stored_hash, stored_salt = load_master_info()
    is_setup = not stored_hash or not stored_salt

    login = LoginDialog(is_setup=is_setup, stored_hash=stored_hash, stored_salt=stored_salt)
    if login.exec() != LoginDialog.DialogCode.Accepted:
        return 0
    if login.encryption_key is None or login.master_password is None:
        return 0

    session = VaultSession(
        encryption_key=login.encryption_key,
        blockchain=None,
        master_password=login.master_password,
    )
    try:
        session.blockchain = load_blockchain(login.encryption_key)
    except Exception as ex:
        session.blockchain = Blockchain()
        QMessageBox.warning(None, "ChainVault", f"Chain load warning: {ex}")
    try:
        sync_passwords_table(login.encryption_key, session.blockchain)
    except Exception as ex:
        QMessageBox.warning(None, "ChainVault", f"Sync warning: {ex}")

    window = MainWindow(session)
    window.show()
    return app.exec()
