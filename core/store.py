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


# ── Sync passwords table from chain ──────────────────────────
def sync_passwords_table(encryption_key: bytes, blockchain: Blockchain):
    """Rebuild passwords table from chain (source of truth)."""
    with sqlite3.connect(STORAGE_FILE) as conn:
        cur = conn.cursor()
        cur.execute("DELETE FROM passwords")
        for block in blockchain.chain:
            try:
                entry = json.loads(block.data)
            except json.JSONDecodeError:
                continue
            service, username, plain = entry.get("service"), entry.get("username"), entry.get("password")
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
def add_password(encryption_key: bytes, blockchain: Blockchain, service: str, username: str, password: str, url: str) -> tuple[bool, str]:
    service, username, password = service.strip(), username.strip(), password
    if not service or not username or not password:
        return False, "Service, username and password are required."
    # Check duplicate first
    try:
        with sqlite3.connect(STORAGE_FILE) as conn:
            dup = conn.execute("SELECT id FROM passwords WHERE service = ?", (service,)).fetchone()
        if dup:
            return False, f"Service '{service}' already exists."
    except sqlite3.Error as e:
        return False, f"DB error: {e}"

    entry_json = json.dumps({"service": service, "username": username, "password": password, "url": url})
    blockchain.add_block(entry_json)
    block = blockchain.chain[-1]
    try:
        encrypted = encrypt_data(encryption_key, password)
        health = calculate_password_health(password, block.timestamp)
        with sqlite3.connect(STORAGE_FILE) as conn:
            conn.execute(
                """INSERT INTO passwords (service, username, encrypted_password, url, timestamp, hash, health_status)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (service, username, encrypted, url, block.timestamp, block.hash, health),
            )
            conn.commit()
        save_blockchain(encryption_key, blockchain)
        return True, f"Added '{service}'."
    except sqlite3.IntegrityError:
        blockchain.chain.pop()
        return False, f"Service '{service}' already exists."
    except Exception as e:
        blockchain.chain.pop()
        return False, f"Failed: {e}"


def update_password(encryption_key: bytes, blockchain: Blockchain, old_service: str, service: str, username: str, password: str, url: str) -> tuple[bool, str]:
    """Edit entry: rebuild chain with updated entry (keeps order)."""
    if not service.strip() or not username.strip() or not password:
        return False, "Service, username and password are required."
    # Rebuild chain replacing matching block
    new_chain = Blockchain()
    replaced = False
    for block in blockchain.chain:
        try:
            entry = json.loads(block.data)
        except json.JSONDecodeError:
            continue
        if entry.get("service") == old_service:
            entry = {"service": service.strip(), "username": username.strip(), "password": password, "url": url}
            replaced = True
        new_chain.add_block(json.dumps(entry))
    if not replaced:
        return False, f"Entry '{old_service}' not found in chain."
    # Check duplicate service (other than old)
    services = []
    for b in new_chain.chain:
        try:
            services.append(json.loads(b.data).get("service"))
        except Exception:
            pass
    if len(services) != len(set(services)):
        return False, f"Service '{service}' already exists."
    blockchain.chain = new_chain.chain
    save_blockchain(encryption_key, blockchain)
    sync_passwords_table(encryption_key, blockchain)
    return True, f"Updated '{old_service}'."


def delete_password(encryption_key: bytes, blockchain: Blockchain, service_to_delete: str) -> tuple[bool, str]:
    remaining = []
    found = False
    for block in blockchain.chain:
        try:
            entry = json.loads(block.data)
        except json.JSONDecodeError:
            continue
        if entry.get("service") == service_to_delete:
            found = True
            continue
        remaining.append(entry)
    if not found:
        return False, f"Entry '{service_to_delete}' not found."
    new_chain = Blockchain()
    for e in remaining:
        new_chain.add_block(json.dumps(e))
    blockchain.chain = new_chain.chain
    save_blockchain(encryption_key, blockchain)
    sync_passwords_table(encryption_key, blockchain)
    return True, f"Deleted '{service_to_delete}'."
