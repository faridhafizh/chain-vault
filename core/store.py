"""Storage + blockchain ledger (extracted from app.py).

Passwords table mirrors the chain: on load we sync DB from chain so
the chain stays the single source of truth.
"""
import base64
import json
import os
import sqlite3
import time

from .crypto import decrypt_data, encrypt_data, hash_block, sign_data

STORAGE_FILE = "secure_passwords.db"
COLLECTED_PASSWORDS_FILE = "collected_passwords.json"
MASTER_PASSWORD_FILE = ".master_hash.json"


# ── Blockchain ──────────────────────────────────────────────
class Block:
    def __init__(self, index: int, timestamp: float, data: str, previous_hash: str):
        self.index = index
        self.timestamp = timestamp
        self.data = data
        self.previous_hash = previous_hash
        self.hash = hash_block(data, previous_hash)

    def to_dict(self) -> dict:
        return {
            "index": self.index,
            "timestamp": self.timestamp,
            "data": self.data,
            "previous_hash": self.previous_hash,
            "hash": self.hash,
        }


class Blockchain:
    def __init__(self):
        self.chain: list[Block] = []

    def add_block(self, data: str):
        last = self.chain[-1] if self.chain else None
        index = 0 if not last else last.index + 1
        prev_hash = "0" if not last else last.hash
        self.chain.append(Block(index, time.time(), data, prev_hash))

    def is_valid(self) -> bool:
        for i, block in enumerate(self.chain):
            if i > 0 and block.previous_hash != self.chain[i - 1].hash:
                return False
            if block.hash != hash_block(block.data, block.previous_hash):
                return False
        return True


# ── Health ───────────────────────────────────────────────────
def calculate_password_health(password: str, timestamp: float) -> str:
    length = len(password)
    has_upper = any(c.isupper() for c in password)
    has_lower = any(c.islower() for c in password)
    has_digit = any(c.isdigit() for c in password)
    has_special = any(not c.isalnum() for c in password)
    age_days = (time.time() - timestamp) / 86400

    strength_score = 0
    if length >= 12:
        strength_score += 1
    if has_upper and has_lower:
        strength_score += 1
    if has_digit:
        strength_score += 1
    if has_special:
        strength_score += 1

    if strength_score >= 3 and age_days < 90:
        return "Strong"
    elif strength_score >= 2 and age_days < 180:
        return "Fair"
    return "Weak"


def password_health_reason(password: str, timestamp: float) -> str:
    length = len(password)
    has_upper = any(c.isupper() for c in password)
    has_lower = any(c.islower() for c in password)
    has_digit = any(c.isdigit() for c in password)
    has_special = any(not c.isalnum() for c in password)
    age_days = (time.time() - timestamp) / 86400
    reasons = []
    if length < 12:
        reasons.append("short (<12 chars)")
    if not (has_upper and has_lower):
        reasons.append("missing upper/lower mix")
    if not has_digit:
        reasons.append("no digits")
    if not has_special:
        reasons.append("no special chars")
    if age_days >= 180:
        reasons.append(f"old ({age_days:.0f} days)")
    elif age_days >= 90:
        reasons.append(f"aging ({age_days:.0f} days)")
    if not reasons:
        reasons.append("OK")
    return ", ".join(reasons)


# ── DB setup ─────────────────────────────────────────────────
def setup_database():
    with sqlite3.connect(STORAGE_FILE) as conn:
        cur = conn.cursor()
        cur.execute(
            """CREATE TABLE IF NOT EXISTS blockchain (
                id INTEGER PRIMARY KEY, encrypted_data TEXT, signature TEXT)"""
        )
        cur.execute(
            """CREATE TABLE IF NOT EXISTS passwords (
                id INTEGER PRIMARY KEY AUTOINCREMENT, service TEXT UNIQUE, username TEXT,
                encrypted_password TEXT, url TEXT, timestamp REAL,
                hash TEXT, health_status TEXT)"""
        )
        conn.commit()


# ── Master info ──────────────────────────────────────────────
def load_master_info() -> tuple[str | None, bytes | None]:
    if not os.path.exists(MASTER_PASSWORD_FILE):
        return None, None
    try:
        with open(MASTER_PASSWORD_FILE) as f:
            data = json.load(f)
        stored_hash = data.get("master_hash")
        stored_salt_b64 = data.get("encryption_salt")
        if stored_hash and stored_salt_b64:
            return stored_hash, base64.b64decode(stored_salt_b64.encode())
        return None, None
    except Exception:
        return None, None


def save_master_info(master_hash_to_save: str, encryption_salt_to_save: bytes):
    with open(MASTER_PASSWORD_FILE, "w") as f:
        json.dump(
            {
                "master_hash": master_hash_to_save,
                "encryption_salt": base64.b64encode(encryption_salt_to_save).decode(),
            },
            f,
            indent=4,
        )


# ── Chain persistence ────────────────────────────────────────
def save_blockchain(encryption_key: bytes, blockchain_to_save: Blockchain):
    chain_json = json.dumps([b.to_dict() for b in blockchain_to_save.chain])
    encrypted = encrypt_data(encryption_key, chain_json)
    signature = sign_data(encryption_key, encrypted)
    with sqlite3.connect(STORAGE_FILE) as conn:
        conn.execute(
            "INSERT OR REPLACE INTO blockchain (id, encrypted_data, signature) VALUES (1, ?, ?)",
            (encrypted, signature),
        )
        conn.commit()


def load_blockchain(decryption_key: bytes) -> Blockchain:
    loaded = Blockchain()
    with sqlite3.connect(STORAGE_FILE) as conn:
        row = conn.execute("SELECT encrypted_data, signature FROM blockchain WHERE id = 1").fetchone()
    if not row:
        return loaded
    encrypted, stored_signature = row
    import hmac as _hmac

    if not _hmac.compare_digest(stored_signature, sign_data(decryption_key, encrypted)):
        raise ValueError("Invalid signature. Data may be tampered with.")
    data_list = json.loads(decrypt_data(decryption_key, encrypted))
    for item in data_list:
        block = Block(item["index"], item["timestamp"], item["data"], item["previous_hash"])
        if block.hash != item["hash"]:
            raise ValueError(f"Block hash mismatch at index {block.index}.")
        loaded.chain.append(block)
    if not loaded.is_valid():
        raise ValueError("Loaded chain failed integrity check.")
    return loaded


# ── Replay ───────────────────────────────────────────────────
def _replay_current(blockchain: Blockchain) -> dict[str, tuple[dict, Block]]:
    """Replay operation blocks in order, returning the live entries.

    Block ``data`` JSON may carry an ``op`` field:

    - ``{"op": "add", "service": ..., "username": ..., "password": ..., "url": ...}``
    - ``{"op": "update", "old_service": ..., "service": ..., ...}``
    - ``{"op": "delete", "service": ...}``

    Legacy blocks without ``op`` are treated as ``"add"`` so vaults created
    before the append-only change remain readable.

    Returns ``{service: (entry_dict, block)}`` where *block* is the latest
    operation block that produced the current entry.
    """
    current: dict[str, tuple[dict, Block]] = {}
    for block in blockchain.chain:
        try:
            entry = json.loads(block.data)
        except (json.JSONDecodeError, TypeError):
            continue
        if not isinstance(entry, dict):
            continue
        op = entry.get("op", "add")
        if op == "add":
            service = entry.get("service")
            if service:
                current[service] = (entry, block)
        elif op == "update":
            old_service = entry.get("old_service")
            service = entry.get("service")
            if old_service:
                current.pop(old_service, None)
            if service:
                current[service] = (entry, block)
        elif op == "delete":
            service = entry.get("service")
            if service:
                current.pop(service, None)
        else:
            # Unknown op: treat like a plain add if it looks like an entry.
            service = entry.get("service")
            if service:
                current[service] = (entry, block)
    return current


# ── Sync passwords table from chain ──────────────────────────
def sync_passwords_table(encryption_key: bytes, blockchain: Blockchain):
    """Rebuild passwords table from chain (source of truth).

    Replays add/update/delete operation blocks in order; only live
    (not deleted, latest-version) entries are written to the table.
    The row timestamp/hash come from the latest block for that service.
    """
    current = _replay_current(blockchain)
    with sqlite3.connect(STORAGE_FILE) as conn:
        cur = conn.cursor()
        cur.execute("DELETE FROM passwords")
        for service, (entry, block) in current.items():
            username, plain = entry.get("username"), entry.get("password")
            if not all([service, username, plain is not None]):
                continue
            url = entry.get("url", "")
            encrypted = encrypt_data(encryption_key, plain)
            health = calculate_password_health(plain, block.timestamp)
            cur.execute(
                """INSERT INTO passwords (service, username, encrypted_password, url, timestamp, hash, health_status)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (service, username, encrypted, url, block.timestamp, block.hash, health),
            )
        conn.commit()


def list_passwords(decryption_key: bytes) -> list[dict]:
    """Return password entries with decrypted password (for UI display)."""
    with sqlite3.connect(STORAGE_FILE) as conn:
        rows = conn.execute(
            """SELECT id, service, username, encrypted_password, url, timestamp, hash, health_status
               FROM passwords ORDER BY service"""
        ).fetchall()
    out = []
    for db_id, service, username, enc, url, ts, h, health in rows:
        try:
            plain = decrypt_data(decryption_key, enc)
        except Exception:
            plain = None
        out.append(
            {
                "id": db_id,
                "service": service,
                "username": username,
                "password": plain,
                "url": url or "",
                "timestamp": ts,
                "hash": h,
                "health": health,
            }
        )
    return out


# ── Mutations (chain-first, DB mirrored) ─────────────────────
# Append-only: every mutation appends one operation block and re-syncs the
# passwords table by replaying the chain. History is never rewritten, so
# the ledger stays tamper-evident across edits and deletes.
def add_password(encryption_key: bytes, blockchain: Blockchain, service: str, username: str, password: str, url: str) -> tuple[bool, str]:
    service, username, password = service.strip(), username.strip(), password
    if not service or not username or not password:
        return False, "Service, username and password are required."
    # Duplicate check against the live replayed state (chain is truth).
    if service in _replay_current(blockchain):
        return False, f"Service '{service}' already exists."
    # Fall back to the table check for safety (covers any stale-table case).
    try:
        with sqlite3.connect(STORAGE_FILE) as conn:
            dup = conn.execute("SELECT id FROM passwords WHERE service = ?", (service,)).fetchone()
        if dup and service in _replay_current(blockchain):
            return False, f"Service '{service}' already exists."
    except sqlite3.Error as e:
        return False, f"DB error: {e}"

    entry_json = json.dumps({"op": "add", "service": service, "username": username, "password": password, "url": url})
    blockchain.add_block(entry_json)
    try:
        save_blockchain(encryption_key, blockchain)
        sync_passwords_table(encryption_key, blockchain)
        return True, f"Added '{service}'."
    except sqlite3.IntegrityError:
        blockchain.chain.pop()
        return False, f"Service '{service}' already exists."
    except Exception as e:
        blockchain.chain.pop()
        return False, f"Failed: {e}"


def update_password(encryption_key: bytes, blockchain: Blockchain, old_service: str, service: str, username: str, password: str, url: str) -> tuple[bool, str]:
    """Edit entry: append an ``update`` operation block (history preserved)."""
    service = service.strip()
    username = username.strip()
    if not service or not username or not password:
        return False, "Service, username and password are required."
    current = _replay_current(blockchain)
    if old_service not in current:
        return False, f"Entry '{old_service}' not found in chain."
    # Reject renaming onto a different existing service.
    if service != old_service and service in current:
        return False, f"Service '{service}' already exists."

    entry_json = json.dumps(
        {
            "op": "update",
            "old_service": old_service,
            "service": service,
            "username": username,
            "password": password,
            "url": url,
        }
    )
    blockchain.add_block(entry_json)
    try:
        save_blockchain(encryption_key, blockchain)
        sync_passwords_table(encryption_key, blockchain)
        return True, f"Updated '{old_service}'."
    except sqlite3.IntegrityError:
        blockchain.chain.pop()
        return False, f"Service '{service}' already exists."
    except Exception as e:
        blockchain.chain.pop()
        return False, f"Failed: {e}"


def delete_password(encryption_key: bytes, blockchain: Blockchain, service_to_delete: str) -> tuple[bool, str]:
    """Delete entry: append a ``delete`` operation block (history preserved)."""
    if service_to_delete not in _replay_current(blockchain):
        return False, f"Entry '{service_to_delete}' not found."
    entry_json = json.dumps({"op": "delete", "service": service_to_delete})
    blockchain.add_block(entry_json)
    try:
        save_blockchain(encryption_key, blockchain)
        sync_passwords_table(encryption_key, blockchain)
        return True, f"Deleted '{service_to_delete}'."
    except Exception as e:
        blockchain.chain.pop()
        return False, f"Failed: {e}"
