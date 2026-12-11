from local_control.hid import (
    KEY_TO_HID,
    MODIFIER_BITS,
    REPORT_LEN,
    REPORT_MAP,
    combined_report,
    keyboard_report,
    mouse_report,
)


def test_report_map_looks_like_keyboard_and_mouse() -> None:
    assert REPORT_MAP[0:2] == bytes([0x05, 0x01])
    assert bytes([0x09, 0x06]) in REPORT_MAP  # keyboard usage
    assert bytes([0x09, 0x02]) in REPORT_MAP  # mouse usage
    assert REPORT_MAP[-1] == 0xC0


def test_report_lengths() -> None:
    assert len(keyboard_report(0, [])) == 8
    assert len(mouse_report(0, 0, 0, 0)) == 4
    assert len(combined_report(0, [])) == REPORT_LEN == 12


def test_keyboard_report_places_keys() -> None:
    report = keyboard_report(0x02, [KEY_TO_HID["KEY_A"], KEY_TO_HID["KEY_B"]])
    assert report[0] == 0x02
    assert report[1] == 0
    assert report[2] == 0x04
    assert report[3] == 0x05
    assert report[4:] == b"\x00\x00\x00\x00"


def test_mouse_report_clamps_and_buttons() -> None:
    report = mouse_report(0x01, 300, -300, 1)
    assert report[0] == 0x01
    assert report[1] == 0x7F
    assert report[2] == 0x81
    assert report[3] == 0x01


def test_modifier_bits() -> None:
    assert MODIFIER_BITS["KEY_LEFTCTRL"] == 0x01
    assert MODIFIER_BITS["KEY_LEFTSHIFT"] == 0x02
    assert MODIFIER_BITS["KEY_LEFTMETA"] == 0x08
    assert MODIFIER_BITS["KEY_RIGHTMETA"] == 0x80
