"""Shared unlocked-vault state passed to GUI views."""
from __future__ import annotations

from dataclasses import dataclass

from core.store import Blockchain

AUTO_LOCK_SECONDS = 300
CLIPBOARD_CLEAR_SECONDS = 30
REVEAL_SECONDS = 10


@dataclass
class VaultSession:
    """In-memory vault state. Exists only while unlocked; never persisted."""

    encryption_key: bytes | None = None
    blockchain: Blockchain | None = None
    master_password: str | None = None

    def clear(self) -> None:
        """Drop key material from memory (best effort for immutable bytes/str)."""
        self.encryption_key = None
        self.blockchain = None
        self.master_password = None

    @property
    def is_unlocked(self) -> bool:
        return self.encryption_key is not None and self.blockchain is not None
