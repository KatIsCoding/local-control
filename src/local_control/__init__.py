"""local-control: a small BLE HID bridge for sharing a Linux keyboard/mouse with a Mac."""

from __future__ import annotations

__version__ = "0.1.0"


def main() -> None:
    """Console-script entry point."""
    from .cli import main as cli_main

    cli_main()
