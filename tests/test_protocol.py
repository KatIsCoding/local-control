import pytest

from local_control.protocol import (
    ProtocolError,
    check_hello,
    decode,
    encode,
    hello,
    report,
    report_data,
)


def test_hello_round_trip() -> None:
    message = decode(hello("secret"))
    check_hello(message, "secret")
    assert message["type"] == "hello"
    assert message["v"] == 1
    assert message["token"] == "secret"


def test_hello_rejects_bad_token() -> None:
    message = decode(hello("nope"))
    with pytest.raises(ProtocolError):
        check_hello(message, "secret")


def test_report_round_trip() -> None:
    data = bytes(range(12))
    message = decode(report(data))
    assert report_data(message) == data


def test_report_rejects_wrong_size() -> None:
    with pytest.raises(ProtocolError):
        report(b"\x00" * 8)


def test_decode_rejects_non_object() -> None:
    with pytest.raises(ProtocolError):
        decode(b"[1,2,3]\n")


def test_encode_is_single_line() -> None:
    encoded = encode({"type": "ping"})
    assert encoded.endswith(b"\n")
    assert encoded.count(b"\n") == 1
