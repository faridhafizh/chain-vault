"""Screens: login/setup, vault+detail, add/edit, chain, health."""
import json
import time

from rich.text import Text
from textual import on
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.screen import Screen
from textual.widgets import Button, DataTable, Footer, Header, Input, Label, Static, TabbedContent, TabPane

from core.store import (
    Blockchain,
    calculate_password_health,
    delete_password,
    list_passwords,
    password_health_reason,
)
from tui.widgets import ConfirmDialog, HelpScreen

# ── helpers ─────────────────────────────────────────────────

def _short_hash(h: str, n: int = 6) -> str:
    if not h:
        return "-"
    return h[:n] + "…" + h[-n:]


def _fmt_time(ts: float) -> str:
    try:
        return time.strftime("%Y-%m-%d %H:%M", time.localtime(ts))
    except Exception:
        return str(ts)


def _health_color(health: str) -> str:
    return {"Strong": "success", "Fair": "warning", "Weak": "error"}.get(health, "")


# ── Login / Setup ───────────────────────────────────────────

class LoginScreen(Screen):
    def __init__(self, is_setup: bool, stored_hash, stored_salt):
        super().__init__()
        self.is_setup = is_setup
        self.stored_hash = stored_hash
        self.stored_salt = stored_salt
        self.attempts = 0

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with Vertical(classes="CenterWrap"):
            with Vertical(classes="LoginBox"):
                yield Label("⛓ ChainVault", classes="Title")
                yield Static("Local encrypted password manager — blockchain ledger", classes="Muted")
                if self.is_setup:
                    yield Label("First-time setup — create your master password", classes="SubTitle")
                    yield Input(placeholder="New master password (min 8 chars)", password=True, id="pw1")
                    yield Input(placeholder="Confirm master password", password=True, id="pw2")
                    with Horizontal():
                        yield Button("Create vault", id="go", variant="primary", classes="primary")
                        yield Button("Quit", id="quit")
                else:
                    yield Label("Unlock your vault", classes="SubTitle")
                    yield Input(placeholder="Master password", password=True, id="pw")
                    with Horizontal():
                        yield Button("Unlock", id="go", variant="primary", classes="primary")
                        yield Button("Quit", id="quit")
                yield Static("", id="err", classes="Error")
        yield Footer()

    def on_button_pressed(self, event: Button.Pressed):
        if event.button.id == "quit":
            self.app.exit()
        elif event.button.id == "go":
            self._submit()

    def on_input_submitted(self, event: Input.Submitted):
        self._submit()

    def _set_err(self, msg: str):
        self.query_one("#err", Static).update(msg)

    def _submit(self):
        from core.crypto import generate_key_from_password, hash_master_password

        if self.is_setup:
            pw1 = self.query_one("#pw1", Input).value
            pw2 = self.query_one("#pw2", Input).value
            if len(pw1) < 8:
                self._set_err("Password must be at least 8 characters.")
                return
            if pw1 != pw2:
                self._set_err("Passwords do not match. Try again.")
                return
            import os

            from core.store import save_master_info

            stored_hash = hash_master_password(pw1)
            salt = os.urandom(16)
            save_master_info(stored_hash, salt)
            key, _ = generate_key_from_password(pw1, salt)
            self.app.finish_auth(pw1, key)
        else:
            pw = self.query_one("#pw", Input).value
            if not pw:
                self._set_err("Enter your master password.")
                return
            if hash_master_password(pw) == self.stored_hash:
                key, _ = generate_key_from_password(pw, self.stored_salt)
                self.app.finish_auth(pw, key)
            else:
                self.attempts += 1
                left = 3 - self.attempts
                if left <= 0:
                    self._set_err("Authentication failed. Exiting…")
                    self.app.exit()
                else:
                    self._set_err(f"Incorrect password. {left} attempt(s) left.")


# ── Main (Vault / Chain / Health tabs) ──────────────────────

class MainScreen(Screen):
    BINDINGS = [
        ("1", "tab_vault", "Vault"),
        ("2", "tab_chain", "Chain"),
        ("3", "tab_health", "Health"),
        ("slash", "focus_search", "Search"),
        ("?", "help", "Help"),
        ("q", "quit_app", "Quit"),
    ]

    def __init__(self, app):
        super().__init__()
        self.vault_app = app  # ChainVaultApp
        self.entries: list[dict] = []
        self.filtered: list[dict] = []
        self.search_query = ""
        self._reveal_timer = None

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with TabbedContent(initial="vault-tab"):
            with TabPane("Vault", id="vault-tab"):
                yield Input(placeholder="/ to search service, username or URL…", id="search", classes="SearchInput")
                yield DataTable(id="vault-table")
                yield Static("", id="vault-count", classes="Muted")
            with TabPane("Chain", id="chain-tab"):
                yield DataTable(id="chain-table")
                with Horizontal(classes="RowBox"):
                    yield Button("Verify integrity  [V]", id="verify", variant="primary", classes="primary")
                    yield Static("", id="chain-status", classes="Muted")
            with TabPane("Health", id="health-tab"):
                yield Static("", id="health-summary", classes="Title")
                yield DataTable(id="health-table")
        yield Footer()

    # ── lifecycle ──
    def on_mount(self):
        self._init_tables()
        self.refresh_all()

    def _init_tables(self):
        vt = self.query_one("#vault-table", DataTable)
        vt.cursor_type = "row"
        vt.show_cursor = True
        for col in ["#", "Service", "Username", "Password", "URL", "Health"]:
            vt.add_column(col)

        ct = self.query_one("#chain-table", DataTable)
        ct.cursor_type = "row"
        ct.show_cursor = True
        for col in ["#", "Timestamp", "Service", "Hash"]:
            ct.add_column(col)

        ht = self.query_one("#health-table", DataTable)
        ht.cursor_type = "row"
        ht.show_cursor = True
        for col in ["#", "Service", "Username", "Health", "Why", "Age"]:
            ht.add_column(col)

    def refresh_all(self):
        self.entries = list_passwords(self.vault_app.encryption_key)
        self._apply_filter()
        self._refresh_chain()
        self._refresh_health()

    # ── tab switching ──
    def action_tab_vault(self):
        self.query_one(TabbedContent).active = "vault-tab"

    def action_tab_chain(self):
        self.query_one(TabbedContent).active = "chain-tab"

    def action_tab_health(self):
        self.query_one(TabbedContent).active = "health-tab"

    def action_help(self):
        self.app.push_screen(HelpScreen())

    def action_focus_search(self):
        self.query_one("#search", Input).focus()

    def action_quit_app(self):
        self.app.exit()

    def _active_tab(self) -> str:
        try:
            return self.query_one(TabbedContent).active
        except Exception:
            return "vault-tab"

    # ── Vault ──
    def _apply_filter(self):
        q = self.search_query.strip().lower()
        if not q:
            self.filtered = list(self.entries)
        else:
            self.filtered = [
                e
                for e in self.entries
                if q in (e["service"] + " " + e["username"] + " " + (e["url"] or "")).lower()
            ]
        self._refresh_vault_table()

    def _refresh_vault_table(self):
        vt = self.query_one("#vault-table", DataTable)
        vt.clear()
        for i, e in enumerate(self.filtered, 1):
            masked = "••••••••" if e["password"] is not None else "DECRYPT FAIL"
            health = calculate_password_health(e["password"], e["timestamp"]) if e["password"] else "Unknown"
            health_text = Text(health, style=_health_color(health))
            vt.add_row(str(i), e["service"], e["username"], masked, e["url"] or "N/A", health_text)
        self.query_one("#vault-count", Static).update(f"{len(self.filtered)} of {len(self.entries)} entries")

    def on_input_changed(self, event: Input.Changed):
        if event.input.id != "search":
            return
        self.search_query = event.value
        self._apply_filter()

    def on_input_submitted(self, event: Input.Submitted):
        if event.input.id != "search":
            return
        # Enter in search → jump to table
        self.query_one("#vault-table", DataTable).focus()

    def on_data_table_row_selected(self, event: DataTable.RowSelected):
        if event.data_table.id != "vault-table":
            return
        try:
            idx = event.cursor_row
        except Exception:
            return
        if idx is not None and 0 <= idx < len(self.filtered):
            self.app.push_screen(DetailScreen(self, self.filtered[idx]))

    def on_key(self, event):
        # N/E/D/V handled here (when not typing in an Input)
        try:
            focused = self.app.focused
            if isinstance(focused, Input):
                return
        except Exception:
            pass
        if self._active_tab() == "vault-tab":
            if event.key in ("n", "N"):
                self.app.push_screen(AddEditScreen(self, None))
            elif event.key in ("d", "D"):
                self._delete_selected()
            elif event.key in ("e", "E"):
                self._edit_selected()
        elif self._active_tab() == "chain-tab":
            if event.key in ("v", "V"):
                self.action_verify()

    def _selected_entry(self) -> dict | None:
        vt = self.query_one("#vault-table", DataTable)
        try:
            row = vt.cursor_row
        except Exception:
            return None
        if 0 <= row < len(self.filtered):
            return self.filtered[row]
        return None

    def _edit_selected(self):
        entry = self._selected_entry()
        if entry:
            self.app.push_screen(AddEditScreen(self, entry))

    def _delete_selected(self):
        entry = self._selected_entry()
        if entry:
            async def _after_confirm(decision: bool):
                if not decision:
                    return
                ok, msg = delete_password(self.vault_app.encryption_key, self.vault_app.blockchain, entry["service"])
                self.vault_app.notify(msg, severity="information" if ok else "error")
                if ok:
                    self.refresh_all()

            self.app.push_screen(ConfirmDialog("Delete entry", f"Delete '{entry['service']}'?\nThis rewrites the chain. Cannot be undone.", "Delete", danger=True), _after_confirm)

    def on_click(self, event):
        pass

    # Chain ──
    def _refresh_chain(self):
        ct = self.query_one("#chain-table", DataTable)
        ct.clear()
        bc: Blockchain = self.vault_app.blockchain
        for block in bc.chain:
            try:
                data = json.loads(block.data)
                service = data.get("service", "-")
            except Exception:
                service = "(non-entry block)"
            ct.add_row(str(block.index), _fmt_time(block.timestamp), service, _short_hash(block.hash))
        status = self.query_one("#chain-status", Static)
        if bc.chain:
            valid = bc.is_valid()
            status.update(f"⛓ {len(bc.chain)} blocks • {'✓ Valid' if valid else '✗ CORRUPT'}")
            status.classes = "Success" if valid else "Error"
        else:
            status.update("⛓ Empty chain")

    def action_verify(self):
        from core.store import Blockchain as _BC

        bc: Blockchain = self.vault_app.blockchain
        valid = bc.is_valid()
        msg = f"✓ Chain valid — {len(bc.chain)} blocks, no tampering detected." if valid else "✗ CORRUPT — chain integrity failed!"
        self.query_one("#chain-status", Static).update(msg)
        self.vault_app.notify(msg, severity="information" if valid else "error")

    def on_button_pressed(self, event: Button.Pressed):
        if event.button.id != "verify":
            return
        self.action_verify()

    # Health
    def _refresh_health(self):
        ht = self.query_one("#health-table", DataTable)
        ht.clear()
        # sort weakest first
        order = {"Weak": 0, "Fair": 1, "Strong": 2, "Unknown": 3}
        rows = []
        for e in self.entries:
            if e["password"] is None:
                h = "Unknown"
                why = "decrypt fail"
                age = "-"
            else:
                h = calculate_password_health(e["password"], e["timestamp"])
                why = password_health_reason(e["password"], e["timestamp"])
                age_days = (time.time() - e["timestamp"]) / 86400
                age = f"{age_days:.0f}d"
            rows.append((order.get(h, 3), e["service"], e, h, why, age))
        rows.sort(key=lambda x: (x[0], x[1].lower()))
        counts = {}
        for _, _, e, h, _, _ in rows:
            counts[h] = counts.get(h, 0) + 1
        summary_parts = [f"{k} {v}" for k, v in sorted(counts.items(), key=lambda x: order.get(x[0], 9))]
        self.query_one("#health-summary", Static).update("Health — " + "  •  ".join(summary_parts))
        for i, (_, _, e, h, why, age) in enumerate(rows, 1):
            ht.add_row(str(i), e["service"], e["username"], Text(h, style=_health_color(h)), why, age)

    # Delete callback
    def _on_confirm_dismiss(self, confirmed: bool):
        if confirmed:
            entry = self._selected_entry()
            if entry:
                ok, msg = delete_password(self.vault_app.encryption_key, self.vault_app.blockchain, entry["service"])
                self.vault_app.notify(msg, severity="information" if ok else "error")
                if ok:
                    self.refresh_all()


# ── Detail ──────────────────────────────────────────────────

class DetailScreen(Screen):
    def __init__(self, main_screen: MainScreen, entry: dict):
        super().__init__()
        self.main = main_screen
        self.entry = entry
        self.revealed = False
        self._timer = None

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with Vertical(classes="Panel"):
            yield Label(self.entry["service"], classes="Title", id="d-service")
            yield Static(f"Username: {self.entry['username']}", id="d-user")
            yield Static(f"URL: {self.entry['url'] or 'N/A'}", id="d-url", classes="Muted")
            yield Static(f"Health: {self.entry['health']}", id="d-health")
            yield Static("", id="d-pass")
            yield Static("R reveal  •  C copy  •  E edit  •  D delete  •  Esc back", classes="Muted")
        yield Footer()

    def on_mount(self):
        self._render_pass()

    def _render_pass(self):
        pw = self.entry["password"]
        if pw is None:
            text = "DECRYPT FAIL — key mismatch or corruption."
        elif self.revealed:
            text = f"Password: {pw}    (hides in 10s)"
        else:
            text = "Password: ••••••••    (press R to reveal)"
        self.query_one("#d-pass", Static).update(text)

    def _cancel_timer(self):
        if self._timer is not None:
            try:
                self._timer.stop()
            except Exception:
                pass
            self._timer = None

    def _hide(self):
        self.revealed = False
        self._timer = None
        try:
            self._render_pass()
        except Exception:
            pass

    def on_key(self, event):
        key = event.key
        if key in ("r", "R"):
            if not self.revealed:
                self.revealed = True
                self._render_pass()
                self._cancel_timer()
                self._timer = self.app.set_timer(10.0, self._hide)
        elif key in ("c", "C"):
            self.action_copy()
        elif key in ("e", "E"):
            self.app.push_screen(AddEditScreen(self.main, self.entry))
        elif key in ("d", "D"):
            async def _on_delete(decision: bool):
                if not decision:
                    return
                ok, msg = delete_password(self.main.vault_app.encryption_key, self.main.vault_app.blockchain, self.entry["service"])
                self.main.vault_app.notify(msg, severity="information" if ok else "error")
                if ok:
                    self._cancel_timer()
                    self.app.pop_screen()
                    self.main.refresh_all()

            self.app.push_screen(ConfirmDialog("Delete entry", f"Delete '{self.entry['service']}'?", "Delete", danger=True), _on_delete)
        elif key == "escape":
            self._cancel_timer()
            self.app.pop_screen()

    def action_copy(self):
        pw = self.entry["password"]
        if not pw:
            self.app.notify("Nothing to copy.", severity="warning")
            return
        try:
            import pyperclip

            pyperclip.copy(pw)
            self.app.notify("Copied to clipboard!", severity="information")
        except Exception as ex:
            self.app.notify(f"Clipboard failed: {ex}", severity="error")


# ── Add / Edit ──────────────────────────────────────────────

class AddEditScreen(Screen):
    def __init__(self, main_screen: MainScreen, entry: dict | None):
        super().__init__()
        self.main = main_screen
        self.entry = entry  # None = add
        self.old_service = entry["service"] if entry else None

    def compose(self) -> ComposeResult:
        title = "Edit entry" if self.entry else "Add new entry"
        yield Header(show_clock=True)
        with Vertical(classes="Panel"):
            yield Label(title, classes="Title")
            yield Input(placeholder="Service (e.g. GitHub)", id="f-service", value=self.entry["service"] if self.entry else "")
            yield Input(placeholder="Username", id="f-user", value=self.entry["username"] if self.entry else "")
            yield Input(placeholder="Password", id="f-pass", password=True, value=self.entry["password"] or "" if self.entry and self.entry["password"] else "")
            yield Static("", id="strength", classes="Muted")
            yield Input(placeholder="URL (optional)", id="f-url", value=self.entry["url"] if self.entry else "")
            with Horizontal():
                yield Button("Save  (Enter)", id="save", variant="primary", classes="primary")
                yield Button("Cancel  (Esc)", id="cancel")
            yield Static("", id="err", classes="Error")
        yield Footer()

    def on_mount(self):
        self._update_strength()

    def on_input_changed(self, event: Input.Changed):
        if event.input.id != "f-pass":
            return
        self._update_strength()

    def _update_strength(self):
        pw = self.query_one("#f-pass", Input).value
        if not pw:
            self.query_one("#strength", Static).update("")
            return
        import time as _t

        h = calculate_password_health(pw, _t.time())
        why = password_health_reason(pw, _t.time())
        self.query_one("#strength", Static).update(f"Strength: {h} — {why}")

    def on_button_pressed(self, event: Button.Pressed):
        if event.button.id == "cancel":
            self.app.pop_screen()
        elif event.button.id == "save":
            self._save()

    def on_input_submitted(self, event: Input.Submitted):
        self._save()

    def on_key(self, event):
        if event.key == "escape":
            self.app.pop_screen()

    def _err(self, msg: str):
        self.query_one("#err", Static).update(msg)

    def _save(self):
        from core.store import add_password, update_password

        service = self.query_one("#f-service", Input).value.strip()
        username = self.query_one("#f-user", Input).value.strip()
        password = self.query_one("#f-pass", Input).value
        url = self.query_one("#f-url", Input).value.strip()
        if not service or not username or not password:
            self._err("Service, username and password are required.")
            return
        key = self.main.vault_app.encryption_key
        bc = self.main.vault_app.blockchain
        if self.entry:
            ok, msg = update_password(key, bc, self.old_service, service, username, password, url)
        else:
            ok, msg = add_password(key, bc, service, username, password, url)
        if ok:
            self.main.refresh_all()
            self.app.notify(msg, severity="information")
            self.app.pop_screen()
        else:
            self._err(msg)
