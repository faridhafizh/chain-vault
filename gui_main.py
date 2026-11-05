#!/usr/bin/env python3
"""ChainVault GUI entrypoint — launches the PySide6 desktop app.

Usage:
    python gui_main.py

Requires PySide6 (see requirements.txt). The terminal UI remains
available via ``python main.py``.
"""
import sys

try:
    from gui.app import run
except ImportError as ex:  # PySide6 (or a Qt runtime lib) missing
    print(
        "ChainVault GUI could not start: a required dependency is missing.\n"
        f"Details: {ex}\n\n"
        "Install dependencies with:\n"
        "    pip install -r requirements.txt\n\n"
        "On Linux you may also need Qt system libraries, e.g.:\n"
        "    sudo apt install libxkbcommon-x11-0 libegl1 libopengl0\n"
        "    # or on Arch: sudo pacman -S xcb-util-wm xcb-util-keysyms libxkbcommon",
        file=sys.stderr,
    )
    sys.exit(1)

if __name__ == "__main__":
    sys.exit(run())
