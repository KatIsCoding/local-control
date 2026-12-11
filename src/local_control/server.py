"""Linux input server.

Reads the physical keyboard/mouse with evdev, grabs them while the Mac has
control, and streams composite HID reports to the BLE bridge.

Default hotkey: double-tap F12.  The first F12 press may reach the Linux
desktop because the server does not grab the keyboard until the Mac is
selected; pick a different key if that bothers you.
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from pathlib import Path

import evdev
from evdev import InputDevice

from .hid import (
    KEY_TO_HID,
    MODIFIER_BITS,
    MOUSE_BUTTON_BITS,
    combined_report,
)
from .protocol import (
    hello as encode_hello,
    report as encode_report,
    decode,
)

LOGGER = logging.getLogger(__name__)


@dataclass
class DoubleTap:
    """Detect two presses of the same key within a short window."""

    code: int
    window: float = 0.6
    last: float = 0.0

    def feed(self, code: int, value: int) -> bool:
        if code != self.code or value != 1:
            return False
        now = time.monotonic()
        if self.last and now - self.last <= self.window:
            self.last = 0.0
            return True
        self.last = now
        return False


def _key_name(code: int) -> str:
    # evdev keeps keyboard keys and mouse buttons in separate tables; BTN_*
    # (e.g. BTN_LEFT) is not present in ecodes.KEY.
    for table in (evdev.ecodes.KEY, evdev.ecodes.BTN):
        name = table.get(code)
        if isinstance(name, str):
            return name
        if isinstance(name, (list, tuple)) and name:
            return name[0]
    return f"KEY_{code}"


def _rel_name(code: int) -> str:
    name = evdev.ecodes.REL.get(code)
    if isinstance(name, str):
        return name
    if isinstance(name, (list, tuple)) and name:
        return name[0]
    return f"REL_{code}"


BY_ID_DIR = Path("/dev/input/by-id")


def _is_suitable(device: InputDevice, kind: str) -> bool:
    capabilities = device.capabilities()
    keys = capabilities.get(evdev.ecodes.EV_KEY, [])
    rels = capabilities.get(evdev.ecodes.EV_REL, [])
    if kind == "keyboard":
        return all(
            key in keys
            for key in (
                evdev.ecodes.KEY_A,
                evdev.ecodes.KEY_SPACE,
                evdev.ecodes.KEY_ENTER,
            )
        )
    return (
        evdev.ecodes.BTN_LEFT in keys
        and evdev.ecodes.REL_X in rels
        and evdev.ecodes.REL_Y in rels
    )


def _by_id_score(name: str, kind: str) -> int:
    """Prefer primary event interfaces and reject secondary if0X interfaces.

    A keyboard commonly exposes a primary ``...-event-kbd`` node plus one or
    more ``...-if01-event-kbd``/``...-event-if01`` accessory nodes.  The latter
    can satisfy the capability check and were being selected before the real
    keyboard.
    """
    lowered = name.lower()
    if "-if0" in lowered:
        return -100
    if kind == "keyboard" and lowered.endswith("-event-kbd"):
        return 100
    if kind == "mouse" and lowered.endswith("-event-mouse"):
        return 100
    return 0


def _fallback_score(device: InputDevice, kind: str) -> int:
    capabilities = device.capabilities()
    keys = capabilities.get(evdev.ecodes.EV_KEY, [])
    if kind == "keyboard":
        # The real keyboard exposes the full key table; accessory nodes do not.
        return len(keys)
    rels = capabilities.get(evdev.ecodes.EV_REL, [])
    return 100 if evdev.ecodes.REL_X in rels else 0


def _pick_best(candidates: list[tuple[int, InputDevice]]) -> InputDevice | None:
    if not candidates:
        return None
    candidates.sort(key=lambda item: item[0], reverse=True)
    best = candidates[0][1]
    for _, other in candidates[1:]:
        other.close()
    return best


def _find_by_id(kind: str) -> InputDevice | None:
    if not BY_ID_DIR.is_dir():
        return None
    candidates: list[tuple[int, InputDevice]] = []
    for entry in sorted(BY_ID_DIR.iterdir()):
        if not entry.is_symlink():
            continue
        score = _by_id_score(entry.name, kind)
        if score <= 0:
            continue
        try:
            device = InputDevice(str(entry))
        except OSError:
            continue
        if _is_suitable(device, kind):
            candidates.append((score, device))
        else:
            device.close()
    return _pick_best(candidates)


def _find_fallback(kind: str) -> InputDevice | None:
    candidates: list[tuple[int, InputDevice]] = []
    for candidate_path in evdev.list_devices():
        try:
            device = InputDevice(candidate_path)
        except OSError:
            continue
        if not _is_suitable(device, kind):
            device.close()
            continue
        candidates.append((_fallback_score(device, kind), device))
    return _pick_best(candidates)


def find_device(path: str | None, kind: str) -> InputDevice:
    """Open a specific input device or pick the primary one automatically."""
    if path:
        device = InputDevice(path)
        LOGGER.info("using %s: %s (%s)", kind, device.name, device.path)
        return device

    device = _find_by_id(kind) or _find_fallback(kind)
    if device is None:
        raise RuntimeError(
            f"no {kind} found; pass --{kind} /dev/input/by-id/... or run as root"
        )
    LOGGER.info("using %s: %s (%s)", kind, device.name, device.path)
    return device


class InputServer:
    def __init__(
        self,
        bridge_host: str,
        bridge_port: int,
        token: str,
        keyboard_path: str | None = None,
        mouse_path: str | None = None,
        hotkey: str = "KEY_F12",
        hotkey_window: float = 0.6,
        invert_wheel: bool = False,
        status_file: str = "/run/local-control/mode",
    ) -> None:
        self.bridge_host = bridge_host
        self.bridge_port = bridge_port
        self.token = token
        self.keyboard_path = keyboard_path
        self.mouse_path = mouse_path
        self.hotkey_name = hotkey
        self.hotkey = DoubleTap(0, hotkey_window)
        self.invert_wheel = invert_wheel
        self.status_file = Path(status_file)

        self.keyboard: InputDevice | None = None
        self.mouse: InputDevice | None = None

        self.mac_mode = False
        self._pending_mac_toggle = False
        self._writer: asyncio.StreamWriter | None = None
        self._queue: asyncio.Queue[bytes] = asyncio.Queue(maxsize=512)

        self._modifiers: set[str] = set()
        self._keys: list[int] = []
        self._mouse_buttons: int = 0
        self._mouse_dx = 0
        self._mouse_dy = 0
        self._mouse_wheel = 0
        self._mouse_dirty = False

    async def run(self) -> None:
        self.hotkey.code = getattr(evdev.ecodes, self.hotkey_name)
        self.keyboard = find_device(self.keyboard_path, "keyboard")
        self.mouse = find_device(self.mouse_path, "mouse")
        LOGGER.info(
            "hotkey: double-tap %s (window %.2fs)",
            self.hotkey_name,
            self.hotkey.window,
        )
        LOGGER.info("start mode: Linux; double-tap the hotkey to send to the Mac")
        self._write_status("linux")

        tasks = [
            asyncio.create_task(self._connect_loop()),
            asyncio.create_task(self._sender()),
            asyncio.create_task(self._read_keyboard()),
            asyncio.create_task(self._read_mouse()),
        ]
        try:
            await asyncio.gather(*tasks)
        finally:
            for task in tasks:
                task.cancel()
            self._grab(False)
            self._write_status("off")
            if self._writer is not None:
                self._writer.close()
                try:
                    await self._writer.wait_closed()
                except (ConnectionError, OSError):
                    pass
            for device in (self.keyboard, self.mouse):
                if device is not None:
                    device.close()

    async def _connect_loop(self) -> None:
        while True:
            writer: asyncio.StreamWriter | None = None
            try:
                reader, writer = await asyncio.open_connection(
                    self.bridge_host, self.bridge_port
                )
                writer.write(encode_hello(self.token))
                await writer.drain()
                line = await asyncio.wait_for(reader.readline(), timeout=5)
                if not line:
                    raise ConnectionError("bridge closed during hello")
                message = decode(line)
                if message.get("type") != "hello" or message.get("ok") is not True:
                    raise ConnectionError(f"bridge rejected hello: {message}")
                self._writer = writer
                LOGGER.info(
                    "connected to bridge %s:%d",
                    self.bridge_host,
                    self.bridge_port,
                )
                # Hold the connection open until the bridge closes it.
                await reader.read()
            except asyncio.CancelledError:
                raise
            except (OSError, ConnectionError, ValueError) as exc:
                LOGGER.warning("bridge connection failed: %s", exc)
            finally:
                self._writer = None
                if writer is not None:
                    writer.close()
                    try:
                        await writer.wait_closed()
                    except (ConnectionError, OSError):
                        pass
            await asyncio.sleep(2)

    async def _sender(self) -> None:
        while True:
            data = await self._queue.get()
            writer = self._writer
            if writer is None:
                continue
            try:
                writer.write(encode_report(data))
                await writer.drain()
            except (ConnectionError, OSError):
                self._writer = None
                LOGGER.warning("lost bridge while sending")

    def _queue_report(self, data: bytes) -> None:
        if not self.mac_mode:
            return
        try:
            self._queue.put_nowait(data)
        except asyncio.QueueFull:
            LOGGER.warning("input queue full; dropping report")

    def _modifier_mask(self) -> int:
        mask = 0
        for name in self._modifiers:
            mask |= MODIFIER_BITS.get(name, 0)
        return mask

    def _keyboard_report(self) -> bytes:
        return combined_report(
            self._modifier_mask(),
            self._keys[:6],
            self._mouse_buttons,
        )

    def _mouse_report(self) -> bytes:
        return combined_report(
            self._modifier_mask(),
            self._keys[:6],
            self._mouse_buttons,
            self._mouse_dx,
            self._mouse_dy,
            self._mouse_wheel,
        )

    def _release(self) -> None:
        self._modifiers.clear()
        self._keys.clear()
        self._mouse_buttons = 0
        self._mouse_dx = 0
        self._mouse_dy = 0
        self._mouse_wheel = 0
        self._mouse_dirty = False
        self._queue_report(combined_report(0, []))

    def _grab(self, enabled: bool) -> None:
        for device, label in (
            (self.keyboard, "keyboard"),
            (self.mouse, "mouse"),
        ):
            if device is None:
                continue
            try:
                if enabled:
                    LOGGER.info("grabbing %s", label)
                    device.grab()
                else:
                    LOGGER.info("ungrabbing %s", label)
                    device.ungrab()
            except OSError as exc:
                LOGGER.warning("could not %s %s: %s", "grab" if enabled else "ungrab", label, exc)

    def _toggle_mode(self) -> None:
        self._release()
        self.mac_mode = not self.mac_mode
        self._grab(self.mac_mode)
        self._write_status("mac" if self.mac_mode else "linux")
        if self.mac_mode:
            LOGGER.info("mode: Mac (keyboard/mouse grabbed)")
        else:
            LOGGER.info("mode: Linux (keyboard/mouse released)")

    def _write_status(self, mode: str) -> None:
        """Write the current mode for the Omarchy bar widget."""
        try:
            self.status_file.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.status_file.with_name(self.status_file.name + ".tmp")
            temporary.write_text(mode + "\n", encoding="utf-8")
            temporary.chmod(0o644)
            temporary.replace(self.status_file)
        except OSError as exc:
            LOGGER.warning("could not write status file %s: %s", self.status_file, exc)

    async def _read_keyboard(self) -> None:
        assert self.keyboard is not None
        async for event in self.keyboard.async_read_loop():
            if event.type != evdev.ecodes.EV_KEY:
                continue
            name = _key_name(event.code)
            LOGGER.debug(
                "key event: code=%d name=%s value=%d", event.code, name, event.value
            )

            if event.code == self.hotkey.code:
                LOGGER.debug("hotkey event: value=%s", event.value)

                # Switching Linux -> Mac: wait for the hotkey release before
                # grabbing the keyboard.  Otherwise the Linux compositor sees
                # the press but never the release and repeats the key forever.
                if event.value == 0 and self._pending_mac_toggle:
                    self._pending_mac_toggle = False
                    LOGGER.info("hotkey released; switching to Mac")
                    self._toggle_mode()
                    continue

                if self.hotkey.feed(event.code, event.value):
                    if self.mac_mode:
                        self._toggle_mode()
                    else:
                        self._pending_mac_toggle = True
                        LOGGER.info("hotkey double-tap; switching to Mac on release")
                    continue

                # Never forward the hotkey itself to either side.
                continue

            if name in MODIFIER_BITS:
                if event.value == 1:
                    self._modifiers.add(name)
                elif event.value == 0:
                    self._modifiers.discard(name)
                if self.mac_mode:
                    self._queue_report(self._keyboard_report())
                continue

            key = KEY_TO_HID.get(name)
            if key is None:
                continue

            if event.value == 1:
                if key not in self._keys and len(self._keys) < 6:
                    self._keys.append(key)
            elif event.value == 0:
                if key in self._keys:
                    self._keys.remove(key)

            if self.mac_mode:
                self._queue_report(self._keyboard_report())

    async def _read_mouse(self) -> None:
        assert self.mouse is not None
        async for event in self.mouse.async_read_loop():
            if event.type == evdev.ecodes.EV_KEY:
                name = _key_name(event.code)
                bit = MOUSE_BUTTON_BITS.get(name)
                if bit is None:
                    continue
                if event.value == 1:
                    self._mouse_buttons |= bit
                elif event.value == 0:
                    self._mouse_buttons &= ~bit
                self._mouse_dirty = True
            elif event.type == evdev.ecodes.EV_REL:
                name = _rel_name(event.code)
                if name == "REL_X":
                    self._mouse_dx += event.value
                elif name == "REL_Y":
                    self._mouse_dy += event.value
                elif name == "REL_WHEEL":
                    self._mouse_wheel += -event.value if self.invert_wheel else event.value
                else:
                    continue
                self._mouse_dirty = True
            elif event.type == evdev.ecodes.EV_SYN:
                if self.mac_mode and self._mouse_dirty:
                    self._queue_report(self._mouse_report())
                    self._mouse_dx = 0
                    self._mouse_dy = 0
                    self._mouse_wheel = 0
                    self._mouse_dirty = False
