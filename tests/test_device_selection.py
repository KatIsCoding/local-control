from local_control.server import _by_id_score


def test_primary_keyboard_scores_highest() -> None:
    assert (
        _by_id_score(
            "usb-Logitech_LogiG_TKL_MKeyboard-event-kbd", "keyboard"
        )
        == 100
    )


def test_secondary_keyboard_interface_is_rejected() -> None:
    assert (
        _by_id_score(
            "usb-Logitech_LogiG_TKL_MKeyboard-event-if01", "keyboard"
        )
        < 0
    )
    assert (
        _by_id_score(
            "usb-04d9_USB_Gaming_Mouse-if01-event-kbd", "keyboard"
        )
        < 0
    )


def test_primary_mouse_scores_highest() -> None:
    assert (
        _by_id_score("usb-04d9_USB_Gaming_Mouse-event-mouse", "mouse") == 100
    )


def test_secondary_mouse_interfaces_are_rejected() -> None:
    assert (
        _by_id_score("usb-04d9_USB_Gaming_Mouse-event-if02", "mouse") < 0
    )
    assert (
        _by_id_score("usb-04d9_USB_Gaming_Mouse-if01-event-kbd", "mouse") < 0
    )


def test_wrong_kind_scores_zero() -> None:
    assert _by_id_score("usb-04d9_USB_Gaming_Mouse-event-mouse", "keyboard") == 0
    assert _by_id_score("usb-Logitech_LogiG_TKL_MKeyboard-event-kbd", "mouse") == 0
