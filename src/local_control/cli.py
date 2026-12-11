"""Command line entry point for local-control."""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
from pathlib import Path

LOGGER = logging.getLogger(__name__)

DEFAULT_TOKEN = "local-control"


def _token(value: str | None) -> str:
    token = value or os.environ.get("LOCAL_CONTROL_TOKEN") or DEFAULT_TOKEN
    if token == DEFAULT_TOKEN:
        LOGGER.warning(
            "using the default token; set LOCAL_CONTROL_TOKEN or --token on a shared LAN"
        )
    return token


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="local-control",
        description="Share a Linux keyboard/mouse with a Mac over BLE HID.",
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    bridge = subparsers.add_parser(
        "bridge",
        help="run the BLE HID bridge (needs a Bluetooth adapter)",
    )
    bridge.add_argument("--name", default="Local Control", help="BLE device name")
    bridge.add_argument("--host", default="0.0.0.0", help="TCP listen address")
    bridge.add_argument("--port", type=int, default=8765, help="TCP listen port")
    bridge.add_argument("--token", default=None, help="shared token")
    bridge.add_argument(
        "--demo",
        action="store_true",
        help="after the Mac connects, type 'hello' as a test",
    )

    server = subparsers.add_parser(
        "server",
        help="run the Linux input server (reads keyboard/mouse with evdev)",
    )
    server.add_argument("--bridge-host", default="lab", help="bridge hostname or IP")
    server.add_argument("--bridge-port", type=int, default=8765)
    server.add_argument("--token", default=None, help="shared token")
    server.add_argument(
        "--keyboard",
        default=None,
        help="keyboard event device (default: first keyboard found)",
    )
    server.add_argument(
        "--mouse",
        default=None,
        help="mouse event device (default: first mouse found)",
    )
    server.add_argument(
        "--hotkey",
        default="KEY_F12",
        help="evdev key name to double-tap (default: KEY_F12)",
    )
    server.add_argument(
        "--hotkey-window",
        type=float,
        default=0.6,
        help="seconds between the two hotkey presses (default: 0.6)",
    )
    server.add_argument(
        "--invert-wheel",
        action="store_true",
        help="invert the mouse wheel direction sent to the Mac",
    )
    server.add_argument(
        "--status-file",
        default="/run/local-control/mode",
        help="file the current mode is written to (default: /run/local-control/mode)",
    )

    status = subparsers.add_parser(
        "status",
        help="print the current local-control mode",
    )
    status.add_argument(
        "--status-file",
        default="/run/local-control/mode",
        help="file to read (default: /run/local-control/mode)",
    )
    return parser


def main(argv: list[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    token = ""
    if args.command in ("bridge", "server"):
        token = _token(args.token)

    try:
        if args.command == "bridge":
            from .bridge import BleHidBridge

            bridge = BleHidBridge(
                name=args.name,
                host=args.host,
                port=args.port,
                token=token,
                demo=args.demo,
            )
            asyncio.run(bridge.run())
        elif args.command == "server":
            from .server import InputServer

            server = InputServer(
                bridge_host=args.bridge_host,
                bridge_port=args.bridge_port,
                token=token,
                keyboard_path=args.keyboard,
                mouse_path=args.mouse,
                hotkey=args.hotkey,
                hotkey_window=args.hotkey_window,
                invert_wheel=args.invert_wheel,
                status_file=args.status_file,
            )
            asyncio.run(server.run())
        elif args.command == "status":
            path = Path(args.status_file)
            try:
                print(path.read_text(encoding="utf-8").strip() or "unknown")
            except OSError:
                print("off")
        else:  # pragma: no cover - argparse enforces the choices
            parser.error(f"unknown command: {args.command}")
    except KeyboardInterrupt:
        LOGGER.info("interrupted")


def main_cli() -> None:  # pragma: no cover - convenience alias
    main()
