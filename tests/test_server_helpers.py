import time

from local_control.server import DoubleTap, _key_name, _rel_name


def test_key_name_handles_evdev_string_table() -> None:
    assert _key_name(30) == "KEY_A"
    assert _key_name(272) == "BTN_LEFT"


def test_rel_name_handles_evdev_string_table() -> None:
    assert _rel_name(0) == "REL_X"
    assert _rel_name(8) == "REL_WHEEL"


def test_double_tap_detects_two_presses() -> None:
    detector = DoubleTap(88, window=1.0)
    assert detector.feed(88, 1) is False
    assert detector.feed(88, 1) is True


def test_double_tap_ignores_release_and_other_keys() -> None:
    detector = DoubleTap(88, window=1.0)
    assert detector.feed(88, 0) is False
    assert detector.feed(89, 1) is False
    assert detector.feed(88, 1) is False
    assert detector.feed(88, 0) is False
    assert detector.feed(88, 1) is True


def test_double_tap_window_expires(monkeypatch) -> None:
    now = 100.0
    monkeypatch.setattr(time, "monotonic", lambda: now)
    detector = DoubleTap(88, window=0.5)
    assert detector.feed(88, 1) is False
    now = 100.6
    assert detector.feed(88, 1) is False
    now = 100.7
    assert detector.feed(88, 1) is True
