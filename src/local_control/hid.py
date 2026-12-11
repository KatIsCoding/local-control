"""HID report map, key map, and report helpers for the BLE HID bridge.

The bridge exposes a single composite input report:

    keyboard: modifiers (8 bits), reserved (8 bits), 6 key slots (6 bytes)
    mouse:    5 buttons, 3 bits padding, X, Y, wheel (4 bytes)

There is no report ID.  The Mac sees one keyboard+mouse HID device.  This is
deliberate: ``bless`` 0.2.6 has no public API for adding the Report Reference
descriptor that HID over GATT normally uses per report ID, so we keep one
report and test whether macOS accepts it.
"""

from __future__ import annotations

HID_SERVICE_UUID = "00001812-0000-1000-8000-00805f9b34fb"
HID_INFORMATION_UUID = "00002a4a-0000-1000-8000-00805f9b34fb"
HID_REPORT_MAP_UUID = "00002a4b-0000-1000-8000-00805f9b34fb"
HID_CONTROL_POINT_UUID = "00002a4c-0000-1000-8000-00805f9b34fb"
HID_REPORT_UUID = "00002a4d-0000-1000-8000-00805f9b34fb"
HID_PROTOCOL_MODE_UUID = "00002a4e-0000-1000-8000-00805f9b34fb"
HID_REPORT_REFERENCE_UUID = "00002908-0000-1000-8000-00805f9b34fb"

# HID Information: bcdHID 1.11, bcdDevice 1.00, country 0, flags 0x02
HID_INFORMATION = bytes([0x11, 0x01, 0x00, 0x01, 0x00, 0x02])

# HID Report Map: keyboard + mouse, no report ID.
REPORT_MAP = bytes(
    [
        # Keyboard, application collection
        0x05,
        0x01,  # Usage Page (Generic Desktop)
        0x09,
        0x06,  # Usage (Keyboard)
        0xA1,
        0x01,  # Collection (Application)
        # Modifier byte
        0x05,
        0x07,  # Usage Page (Keyboard/Keypad)
        0x19,
        0xE0,  # Usage Minimum (Left Control)
        0x29,
        0xE7,  # Usage Maximum (Right GUI)
        0x15,
        0x00,  # Logical Minimum (0)
        0x25,
        0x01,  # Logical Maximum (1)
        0x75,
        0x01,  # Report Size (1)
        0x95,
        0x08,  # Report Count (8)
        0x81,
        0x02,  # Input (Data, Variable, Absolute)
        # Reserved byte
        0x95,
        0x01,  # Report Count (1)
        0x75,
        0x08,  # Report Size (8)
        0x81,
        0x01,  # Input (Constant, Array, Absolute)
        # Six key slots
        0x95,
        0x06,  # Report Count (6)
        0x75,
        0x08,  # Report Size (8)
        0x15,
        0x00,  # Logical Minimum (0)
        0x25,
        0x65,  # Logical Maximum (101)
        0x05,
        0x07,  # Usage Page (Keyboard/Keypad)
        0x19,
        0x00,  # Usage Minimum (0)
        0x29,
        0x65,  # Usage Maximum (101)
        0x81,
        0x00,  # Input (Data, Array, Absolute)
        0xC0,  # End Collection
        # Mouse, application collection
        0x05,
        0x01,  # Usage Page (Generic Desktop)
        0x09,
        0x02,  # Usage (Mouse)
        0xA1,
        0x01,  # Collection (Application)
        0x09,
        0x01,  # Usage (Pointer)
        0xA1,
        0x00,  # Collection (Physical)
        # Five buttons
        0x05,
        0x09,  # Usage Page (Button)
        0x19,
        0x01,  # Usage Minimum (1)
        0x29,
        0x05,  # Usage Maximum (5)
        0x15,
        0x00,  # Logical Minimum (0)
        0x25,
        0x01,  # Logical Maximum (1)
        0x95,
        0x05,  # Report Count (5)
        0x75,
        0x01,  # Report Size (1)
        0x81,
        0x02,  # Input (Data, Variable, Absolute)
        # Three bits padding
        0x95,
        0x01,  # Report Count (1)
        0x75,
        0x03,  # Report Size (3)
        0x81,
        0x01,  # Input (Constant, Array, Absolute)
        # X, Y, wheel
        0x05,
        0x01,  # Usage Page (Generic Desktop)
        0x09,
        0x30,  # Usage (X)
        0x09,
        0x31,  # Usage (Y)
        0x09,
        0x38,  # Usage (Wheel)
        0x15,
        0x81,  # Logical Minimum (-127)
        0x25,
        0x7F,  # Logical Maximum (127)
        0x75,
        0x08,  # Report Size (8)
        0x95,
        0x03,  # Report Count (3)
        0x81,
        0x06,  # Input (Data, Variable, Relative)
        0xC0,  # End Collection (Physical)
        0xC0,  # End Collection (Application)
    ]
)

KEYBOARD_REPORT_LEN = 8
MOUSE_REPORT_LEN = 4
REPORT_LEN = KEYBOARD_REPORT_LEN + MOUSE_REPORT_LEN

PROTOCOL_MODE_REPORT = bytes([0x01])
CONTROL_POINT = bytes([0x00])


# Linux input key name -> HID keyboard usage ID (Usage Page 0x07).
KEY_TO_HID: dict[str, int] = {
    "KEY_A": 0x04,
    "KEY_B": 0x05,
    "KEY_C": 0x06,
    "KEY_D": 0x07,
    "KEY_E": 0x08,
    "KEY_F": 0x09,
    "KEY_G": 0x0A,
    "KEY_H": 0x0B,
    "KEY_I": 0x0C,
    "KEY_J": 0x0D,
    "KEY_K": 0x0E,
    "KEY_L": 0x0F,
    "KEY_M": 0x10,
    "KEY_N": 0x11,
    "KEY_O": 0x12,
    "KEY_P": 0x13,
    "KEY_Q": 0x14,
    "KEY_R": 0x15,
    "KEY_S": 0x16,
    "KEY_T": 0x17,
    "KEY_U": 0x18,
    "KEY_V": 0x19,
    "KEY_W": 0x1A,
    "KEY_X": 0x1B,
    "KEY_Y": 0x1C,
    "KEY_Z": 0x1D,
    "KEY_1": 0x1E,
    "KEY_2": 0x1F,
    "KEY_3": 0x20,
    "KEY_4": 0x21,
    "KEY_5": 0x22,
    "KEY_6": 0x23,
    "KEY_7": 0x24,
    "KEY_8": 0x25,
    "KEY_9": 0x26,
    "KEY_0": 0x27,
    "KEY_ENTER": 0x28,
    "KEY_ESC": 0x29,
    "KEY_BACKSPACE": 0x2A,
    "KEY_TAB": 0x2B,
    "KEY_SPACE": 0x2C,
    "KEY_MINUS": 0x2D,
    "KEY_EQUAL": 0x2E,
    "KEY_LEFTBRACE": 0x2F,
    "KEY_RIGHTBRACE": 0x30,
    "KEY_BACKSLASH": 0x31,
    "KEY_SEMICOLON": 0x33,
    "KEY_APOSTROPHE": 0x34,
    "KEY_GRAVE": 0x35,
    "KEY_COMMA": 0x36,
    "KEY_DOT": 0x37,
    "KEY_SLASH": 0x38,
    "KEY_CAPSLOCK": 0x39,
    "KEY_F1": 0x3A,
    "KEY_F2": 0x3B,
    "KEY_F3": 0x3C,
    "KEY_F4": 0x3D,
    "KEY_F5": 0x3E,
    "KEY_F6": 0x3F,
    "KEY_F7": 0x40,
    "KEY_F8": 0x41,
    "KEY_F9": 0x42,
    "KEY_F10": 0x43,
    "KEY_F11": 0x44,
    "KEY_F12": 0x45,
    "KEY_SYSRQ": 0x46,
    "KEY_SCROLLLOCK": 0x47,
    "KEY_PAUSE": 0x48,
    "KEY_INSERT": 0x49,
    "KEY_HOME": 0x4A,
    "KEY_PAGEUP": 0x4B,
    "KEY_DELETE": 0x4C,
    "KEY_END": 0x4D,
    "KEY_PAGEDOWN": 0x4E,
    "KEY_RIGHT": 0x4F,
    "KEY_LEFT": 0x50,
    "KEY_DOWN": 0x51,
    "KEY_UP": 0x52,
    "KEY_NUMLOCK": 0x53,
    "KEY_KPSLASH": 0x54,
    "KEY_KPASTERISK": 0x55,
    "KEY_KPMINUS": 0x56,
    "KEY_KPPLUS": 0x57,
    "KEY_KPENTER": 0x58,
    "KEY_KP1": 0x59,
    "KEY_KP2": 0x5A,
    "KEY_KP3": 0x5B,
    "KEY_KP4": 0x5C,
    "KEY_KP5": 0x5D,
    "KEY_KP6": 0x5E,
    "KEY_KP7": 0x5F,
    "KEY_KP8": 0x60,
    "KEY_KP9": 0x61,
    "KEY_KP0": 0x62,
    "KEY_KPDOT": 0x63,
    "KEY_102ND": 0x64,
    "KEY_COMPOSE": 0x65,
    "KEY_POWER": 0x66,
    "KEY_KPEQUAL": 0x67,
}

# Linux modifier key name -> bit in the HID modifier byte.
MODIFIER_BITS: dict[str, int] = {
    "KEY_LEFTCTRL": 0x01,
    "KEY_LEFTSHIFT": 0x02,
    "KEY_LEFTALT": 0x04,
    "KEY_LEFTMETA": 0x08,
    "KEY_RIGHTCTRL": 0x10,
    "KEY_RIGHTSHIFT": 0x20,
    "KEY_RIGHTALT": 0x40,
    "KEY_RIGHTMETA": 0x80,
}

# Linux mouse button name -> bit in the HID mouse button byte.
MOUSE_BUTTON_BITS: dict[str, int] = {
    "BTN_LEFT": 0x01,
    "BTN_RIGHT": 0x02,
    "BTN_MIDDLE": 0x04,
    "BTN_SIDE": 0x08,
    "BTN_EXTRA": 0x10,
}


def clamp_int(value: int, low: int = -127, high: int = 127) -> int:
    """Clamp a relative axis value to the HID signed-byte range."""
    return max(low, min(high, int(value)))


def keyboard_report(modifiers: int, keys: list[int]) -> bytes:
    """Build the 8-byte keyboard portion of the composite report."""
    report = bytearray(KEYBOARD_REPORT_LEN)
    report[0] = modifiers & 0xFF
    for index, key in enumerate(keys[:6]):
        report[2 + index] = key & 0xFF
    return bytes(report)


def mouse_report(buttons: int, dx: int, dy: int, wheel: int) -> bytes:
    """Build the 4-byte mouse portion of the composite report."""
    return bytes(
        [
            buttons & 0x1F,
            clamp_int(dx) & 0xFF,
            clamp_int(dy) & 0xFF,
            clamp_int(wheel) & 0xFF,
        ]
    )


def combined_report(
    modifiers: int,
    keys: list[int],
    buttons: int = 0,
    dx: int = 0,
    dy: int = 0,
    wheel: int = 0,
) -> bytes:
    """Build the 12-byte composite HID input report."""
    return keyboard_report(modifiers, keys) + mouse_report(buttons, dx, dy, wheel)
