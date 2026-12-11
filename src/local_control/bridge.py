"""BLE HID bridge.

Runs on the machine with a Bluetooth adapter that can act as a BLE peripheral
(the Debian laptop in this setup).  It exposes a HID-over-GATT keyboard/mouse
and accepts 12-byte HID reports from the Linux input server over TCP.
"""

from __future__ import annotations

import asyncio
import logging
import subprocess

from bless import BlessServer, GATTAttributePermissions, GATTCharacteristicProperties

from .gatt import add_report_reference, install_descriptor_support
from .pairing import PairingAgent
from .hid import (
    CONTROL_POINT,
    HID_INFORMATION,
    HID_INFORMATION_UUID,
    HID_CONTROL_POINT_UUID,
    HID_PROTOCOL_MODE_UUID,
    HID_REPORT_MAP_UUID,
    HID_REPORT_REFERENCE_UUID,
    HID_REPORT_UUID,
    HID_SERVICE_UUID,
    KEY_TO_HID,
    PROTOCOL_MODE_REPORT,
    REPORT_LEN,
    REPORT_MAP,
    combined_report,
)
from .protocol import (
    ProtocolError,
    check_hello,
    decode,
    hello_error,
    hello_ok,
    report_data,
)

LOGGER = logging.getLogger(__name__)

# Requiring encryption makes the Mac initiate bonding instead of just
# connecting and silently ignoring the HID service.  A NoInputNoOutput agent
# must be registered with bluetoothd for this to complete.
READ = (
    GATTAttributePermissions.readable
    | GATTAttributePermissions.read_encryption_required
)
WRITE = (
    GATTAttributePermissions.writeable
    | GATTAttributePermissions.write_encryption_required
)


def _require_encryption(
    server, uuid: str, *, read: bool = True, write: bool = False, notify: bool = False
) -> None:
    """Add BlueZ encryption flags to a characteristic.

    ``bless`` ignores GATTAttributePermissions when constructing the BlueZ
    characteristic flags, so the encryption requirement has to be applied
    directly to the backend object.  This is what makes macOS bond before
    reading/subscribing.
    """
    characteristic = server.get_characteristic(uuid)
    if characteristic is None:
        return
    flags = characteristic.gatt._flags
    if read and "encrypt-read" not in flags:
        flags.append("encrypt-read")
    if write and "encrypt-write" not in flags:
        flags.append("encrypt-write")
    if notify and "encrypt-notify" not in flags:
        flags.append("encrypt-notify")


class BleHidBridge:
    """Advertise a BLE HID keyboard/mouse and forward reports from a TCP peer."""

    def __init__(
        self,
        name: str,
        host: str,
        port: int,
        token: str,
        demo: bool = False,
    ) -> None:
        self.name = name
        self.host = host
        self.port = port
        self.token = token
        self.demo = demo
        self.server: BlessServer | None = None
        self.pairing_agent: PairingAgent | None = None
        self._client_tasks: set[asyncio.Task[None]] = set()

    async def run(self) -> None:
        await self._start_ble()
        tcp = await asyncio.start_server(self._handle_client, self.host, self.port)
        LOGGER.info("TCP bridge listening on %s:%d", self.host, self.port)

        demo_task: asyncio.Task[None] | None = None
        if self.demo:
            demo_task = asyncio.create_task(self._demo())
            self._client_tasks.add(demo_task)
            demo_task.add_done_callback(self._client_tasks.discard)

        try:
            async with tcp:
                await tcp.serve_forever()
        finally:
            if demo_task is not None:
                demo_task.cancel()
            await self._stop_ble()

    async def _start_ble(self) -> None:
        # The adapter has to be pairable for the Mac to initiate pairing.
        try:
            await asyncio.to_thread(
                subprocess.run,
                ["bluetoothctl", "pairable", "on"],
                check=False,
                capture_output=True,
                text=True,
                timeout=5,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            LOGGER.warning("could not set pairable: %s", exc)

        # Register the pairing agent before the GATT server so macOS can
        # bond as soon as it connects.
        self.pairing_agent = PairingAgent()
        try:
            await self.pairing_agent.start()
        except Exception:
            LOGGER.exception("could not register Bluetooth pairing agent")
            self.pairing_agent = None

        install_descriptor_support()
        server = BlessServer(name=self.name)
        server.read_request_func = self._read_request
        server.write_request_func = self._write_request

        await server.add_new_service(HID_SERVICE_UUID)
        await server.add_new_characteristic(
            HID_SERVICE_UUID,
            HID_INFORMATION_UUID,
            GATTCharacteristicProperties.read,
            bytearray(HID_INFORMATION),
            READ,
        )
        await server.add_new_characteristic(
            HID_SERVICE_UUID,
            HID_REPORT_MAP_UUID,
            GATTCharacteristicProperties.read,
            bytearray(REPORT_MAP),
            READ,
        )
        await server.add_new_characteristic(
            HID_SERVICE_UUID,
            HID_REPORT_UUID,
            GATTCharacteristicProperties.read | GATTCharacteristicProperties.notify,
            bytearray(REPORT_LEN),
            READ,
        )
        await server.add_new_characteristic(
            HID_SERVICE_UUID,
            HID_PROTOCOL_MODE_UUID,
            GATTCharacteristicProperties.read | GATTCharacteristicProperties.write,
            bytearray(PROTOCOL_MODE_REPORT),
            READ | WRITE,
        )
        await server.add_new_characteristic(
            HID_SERVICE_UUID,
            HID_CONTROL_POINT_UUID,
            GATTCharacteristicProperties.write,
            bytearray(CONTROL_POINT),
            WRITE,
        )

        # HID over GATT requires this descriptor so the host can bind the
        # Report characteristic to the report ID/type from the report map.
        add_report_reference(server, HID_REPORT_UUID, HID_REPORT_REFERENCE_UUID)

        # bless ignores GATTAttributePermissions when building the BlueZ
        # characteristic flags, so add the encryption flags by hand.  This
        # forces macOS to bond before reading or subscribing.
        _require_encryption(server, HID_INFORMATION_UUID)
        _require_encryption(server, HID_REPORT_MAP_UUID)
        _require_encryption(server, HID_REPORT_UUID, notify=True)
        _require_encryption(server, HID_PROTOCOL_MODE_UUID, write=True)
        _require_encryption(server, HID_CONTROL_POINT_UUID, write=True)

        started = await server.start()
        if not started:
            raise RuntimeError("bless failed to start the GATT server")
        self.server = server
        LOGGER.info("BLE HID advertising as %r", self.name)
        LOGGER.info("Pair it from the Mac: System Settings -> Bluetooth")

    async def _stop_ble(self) -> None:
        if self.server is not None:
            try:
                await self.server.stop()
            except Exception:  # pragma: no cover - best effort shutdown
                LOGGER.exception("error stopping BLE server")
            self.server = None
        if self.pairing_agent is not None:
            try:
                await self.pairing_agent.stop()
            except Exception:  # pragma: no cover - best effort shutdown
                LOGGER.exception("error stopping pairing agent")
            self.pairing_agent = None

    def _read_request(self, characteristic) -> bytearray:
        return bytearray(characteristic.value)

    def _write_request(self, characteristic, value) -> None:
        uuid = getattr(characteristic, "uuid", "unknown")
        LOGGER.debug("write request for %s: %s", uuid, bytes(value).hex())

    async def _handle_client(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        peer = writer.get_extra_info("peername")
        LOGGER.info("input server connected from %s", peer)
        try:
            line = await asyncio.wait_for(reader.readline(), timeout=10)
            message = decode(line)
            check_hello(message, self.token)
            writer.write(hello_ok())
            await writer.drain()

            while True:
                line = await reader.readline()
                if not line:
                    break
                message = decode(line)
                data = report_data(message)
                await self._send_report(data)
        except (ProtocolError, asyncio.TimeoutError) as exc:
            LOGGER.warning("rejecting input client %s: %s", peer, exc)
            try:
                writer.write(hello_error(str(exc)))
                await writer.drain()
            except (ConnectionError, OSError):
                pass
        except ConnectionError:
            LOGGER.info("input server %s disconnected", peer)
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except (ConnectionError, OSError):
                pass
            LOGGER.info("input server %s closed", peer)

    async def _send_report(self, data: bytes) -> None:
        if len(data) != REPORT_LEN:
            LOGGER.warning("ignoring report with %d bytes", len(data))
            return
        if self.server is None:
            return
        characteristic = self.server.get_characteristic(HID_REPORT_UUID)
        if characteristic is None:
            LOGGER.warning("HID report characteristic is not available")
            return
        characteristic.value = bytearray(data)
        self.server.update_value(HID_SERVICE_UUID, HID_REPORT_UUID)

    async def _demo(self) -> None:
        assert self.server is not None
        LOGGER.info("demo: waiting for the Mac to connect/pair…")
        while not await self.server.is_connected():
            await asyncio.sleep(0.5)
        LOGGER.info("demo: Mac connected; focus a text field on the Mac")
        await asyncio.sleep(1.5)
        for char in "hello":
            key = KEY_TO_HID[f"KEY_{char.upper()}"]
            await self._send_report(combined_report(0, [key]))
            await asyncio.sleep(0.12)
            await self._send_report(combined_report(0, []))
            await asyncio.sleep(0.08)
        LOGGER.info("demo: sent 'hello'")
