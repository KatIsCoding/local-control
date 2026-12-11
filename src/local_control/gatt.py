"""Minimal BlueZ GATT extension for the HID Report Reference descriptor.

`bless 0.2.6` has no public API for descriptors.  Its BlueZ backend, however,
builds the characteristic object from
``bless.backends.bluezdbus.dbus.service.BlueZGattCharacteristic``.  We replace
that class with a subclass exposing the BlueZ ``Descriptors`` property and
attach a real ``org.bluez.GattDescriptor1`` beneath the HID Report
characteristic.
"""

from __future__ import annotations

from typing import Any

from dbus_next.constants import PropertyAccess
from dbus_next.service import ServiceInterface, dbus_property, method

import bless.backends.bluezdbus.dbus.service as service_module
from bless.backends.bluezdbus.dbus.characteristic import BlueZGattCharacteristic

GATT_DESCRIPTOR_INTERFACE = "org.bluez.GattDescriptor1"


class GattDescriptor(ServiceInterface):
    """A read-only GATT descriptor (used for HID Report Reference)."""

    interface_name = GATT_DESCRIPTOR_INTERFACE

    def __init__(
        self,
        path: str,
        uuid: str,
        flags: list[str],
        value: bytes,
        characteristic_path: str,
    ) -> None:
        self.path = path
        self._uuid = uuid
        self._flags = list(flags)
        self._value = bytearray(value)
        self._characteristic_path = characteristic_path
        super().__init__(self.interface_name)

    @dbus_property(access=PropertyAccess.READ)
    def UUID(self) -> "s":  # noqa: N802
        return self._uuid

    @dbus_property(access=PropertyAccess.READ)
    def Characteristic(self) -> "o":  # noqa: N802
        return self._characteristic_path

    @dbus_property()
    def Value(self) -> "ay":  # noqa: N802
        return bytes(self._value)

    @Value.setter  # type: ignore
    def Value(self, value: "ay"):  # noqa: N802
        self._value = bytearray(value)

    @dbus_property(access=PropertyAccess.READ)
    def Flags(self) -> "as":  # noqa: N802
        return self._flags

    @method()
    def ReadValue(self, options: "a{sv}") -> "ay":  # noqa: N802
        return bytes(self._value)

    @method()
    def WriteValue(self, value: "ay", options: "a{sv}"):  # noqa: N802
        self._value = bytearray(value)


class CharacteristicWithDescriptors(BlueZGattCharacteristic):
    """BlueZGattCharacteristic plus the BlueZ ``Descriptors`` property."""

    @dbus_property(access=PropertyAccess.READ)
    def Descriptors(self) -> "ao":  # noqa: N802
        return [descriptor.path for descriptor in self.descriptors]


def install_descriptor_support() -> None:
    """Patch bless's BlueZ service to use the descriptor-aware class."""
    service_module.BlueZGattCharacteristic = CharacteristicWithDescriptors


def add_report_reference(
    server: Any,
    report_characteristic_uuid: str,
    report_reference_uuid: str,
    report_id: int = 0,
    report_type: int = 1,
) -> None:
    """Attach a HID Report Reference descriptor to the Report characteristic.

    report_type 1 = input.  report_id 0 means the report map has no report IDs.
    """
    characteristic = server.get_characteristic(report_characteristic_uuid)
    if characteristic is None:
        raise RuntimeError("HID Report characteristic not found")

    gatt_characteristic = characteristic.gatt
    path = f"{gatt_characteristic.path}/desc0000"
    descriptor = GattDescriptor(
        path=path,
        uuid=report_reference_uuid,
        flags=["read"],
        value=bytes([report_id, report_type]),
        characteristic_path=gatt_characteristic.path,
    )
    gatt_characteristic.descriptors.append(descriptor)
    server.bus.export(path, descriptor)
