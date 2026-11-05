"""Shared widgets: confirm dialog + help overlay."""
from textual.app import ComposeResult
from textual.containers import Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Label, Static
from textual.widgets import RichLog


class ConfirmDialog(ModalScreen):
    """Confirm / alert modal. Returns True if confirmed."""

    def __init__(self, title: str, message: str, confirm_label: str = "Confirm", danger: bool = False):
        super().__init__()
        self._title = title
        self._message = message
        self._confirm = confirm_label
        self._danger = danger

    def compose(self) -> ComposeResult:
        with Vertical(classes="Dialog"):
            yield Label(self._title, classes="Title")
            yield Label(self._message)
            with Vertical():
                btn_cls = "danger" if self._danger else "primary"
                yield Button(self._confirm, id="yes", variant="error" if self._danger else "primary", classes=btn_cls)
                yield Button("Cancel", id="no")

    def on_button_pressed(self, event: Button.Pressed):
        self.dismiss(event.button.id == "yes")

    def on_key(self, event):
        if event.key == "escape":
            self.dismiss(False)


class HelpScreen(ModalScreen):
    KEYS = [
        ("↑ / ↓", "Navigate"),
        ("Enter", "Open selected"),
        ("/", "Search"),
        ("1 / 2 / 3", "Switch tabs"),
        ("N", "New entry"),
        ("E", "Edit entry"),
        ("D", "Delete entry"),
        ("R", "Reveal password (detail, 10s)"),
        ("C", "Copy password"),
        ("V", "Verify chain (chain tab)"),
        ("?", "This help"),
        ("Q / Esc", "Back / quit"),
    ]

    def compose(self) -> ComposeResult:
        with Vertical(classes="DialogWide"):
            yield Label("Keyboard shortcuts", classes="Title")
            for key, desc in self.KEYS:
                yield Static(f"[accent]{key:>12}[/]  {desc}", classes="Muted")
            yield Button("Close  (Esc)", id="close", variant="primary", classes="primary")

    def on_button_pressed(self, event: Button.Pressed):
        self.dismiss(None)

    def on_key(self, event):
        if event.key in ("escape", "q"):
            self.dismiss(None)
