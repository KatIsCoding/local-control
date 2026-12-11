"""Newline-delimited JSON protocol between the Linux input server and the BLE bridge."""

from __future__ import annotations

import json
from typing import Any

from .hid import REPORT_LEN

PROTOCOL_VERSION = 1
MAX_LINE = 16 * 1024


class ProtocolError(ValueError):
    """Raised when a peer sends an invalid message."""


def encode(message: dict[str, Any]) -> bytes:
    """Encode one message as a compact JSON line."""
    return json.dumps(message, separators=(",", ":")).encode("utf-8") + b"\n"


def decode(line: bytes | str) -> dict[str, Any]:
    """Decode one JSON line, enforcing a size limit and object shape."""
    if isinstance(line, bytes):
        if len(line) > MAX_LINE:
            raise ProtocolError("message too large")
        try:
            text = line.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ProtocolError("message is not UTF-8") from exc
    else:
        text = line

    if not text.strip():
        raise ProtocolError("empty message")

    try:
        message = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ProtocolError("invalid JSON") from exc

    if not isinstance(message, dict):
        raise ProtocolError("message must be a JSON object")
    return message


def hello(token: str) -> bytes:
    """Build the client hello message."""
    return encode(
        {
            "v": PROTOCOL_VERSION,
            "type": "hello",
            "token": token,
        }
    )


def hello_ok() -> bytes:
    """Build the bridge's hello acknowledgement."""
    return encode({"v": PROTOCOL_VERSION, "type": "hello", "ok": True})


def hello_error(reason: str) -> bytes:
    """Build the bridge's hello rejection."""
    return encode({"v": PROTOCOL_VERSION, "type": "error", "reason": reason})


def report(data: bytes) -> bytes:
    """Build an input-report message from a 12-byte HID report."""
    if len(data) != REPORT_LEN:
        raise ProtocolError(f"report must be {REPORT_LEN} bytes, got {len(data)}")
    return encode({"type": "report", "data": list(data)})


def report_data(message: dict[str, Any]) -> bytes:
    """Validate and extract the 12-byte HID report from a report message."""
    if message.get("type") != "report":
        raise ProtocolError("expected a report message")
    data = message.get("data")
    if not isinstance(data, list) or len(data) != REPORT_LEN:
        raise ProtocolError(f"report data must be a list of {REPORT_LEN} bytes")
    if any(not isinstance(value, int) or not 0 <= value <= 255 for value in data):
        raise ProtocolError("report data values must be integers in 0..255")
    return bytes(data)


def check_hello(message: dict[str, Any], token: str) -> None:
    """Validate a hello message against the expected protocol version and token."""
    if message.get("type") != "hello":
        raise ProtocolError("expected a hello message")
    if message.get("v") != PROTOCOL_VERSION:
        raise ProtocolError("unsupported protocol version")
    if message.get("token") != token:
        raise ProtocolError("invalid token")
