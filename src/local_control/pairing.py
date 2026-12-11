"""BlueZ pairing agent.

Registers a NoInputNoOutput org.bluez.Agent1 with bluetoothd so a BLE central
(the Mac) can complete bonding.  Without this, macOS can show an endless
"connecting" spinner because no agent answers the pairing request.
"""

from __future__ import annotations

import logging

from dbus_next.aio import MessageBus
from dbus_next.constants import BusType
from dbus_next.service import ServiceInterface, method

LOGGER = logging.getLogger(__name__)

AGENT_PATH = "/org/bluez/local_control/agent"
AGENT_MANAGER = "org.bluez.AgentManager1"


class Agent1(ServiceInterface):
    """org.bluez.Agent1 implementation for NoInputNoOutput pairing."""

    def __init__(self) -> None:
        super().__init__("org.bluez.Agent1")

    @method()
    def Release(self):  # noqa: N802
        LOGGER.info("pairing agent released")

    @method()
    def RequestPinCode(self, device: "o") -> "s":  # noqa: N802
        LOGGER.info("pin code requested by %s", device)
        return "0000"

    @method()
    def DisplayPinCode(self, device: "o", pincode: "s"):  # noqa: N802
        LOGGER.info("display pin %s for %s", pincode, device)

    @method()
    def RequestPasskey(self, device: "o") -> "u":  # noqa: N802
        LOGGER.info("passkey requested by %s", device)
        return 0

    @method()
    def DisplayPasskey(self, device: "o", passkey: "u", entered: "q"):  # noqa: N802
        pass

    @method()
    def RequestConfirmation(self, device: "o", passkey: "u"):  # noqa: N802
        LOGGER.info("confirming pairing with %s (passkey %d)", device, passkey)

    @method()
    def RequestAuthorization(self, device: "o"):  # noqa: N802
        LOGGER.info("authorizing pairing with %s", device)

    @method()
    def AuthorizeService(self, device: "o", uuid: "s"):  # noqa: N802
        LOGGER.info("authorizing service %s on %s", uuid, device)

    @method()
    def Cancel(self):  # noqa: N802
        LOGGER.info("pairing cancelled")


class PairingAgent:
    """Owns the system bus connection and AgentManager1 registration."""

    def __init__(self) -> None:
        self.bus: MessageBus | None = None
        self.agent: Agent1 | None = None
        self.manager = None

    async def start(self) -> None:
        self.bus = await MessageBus(bus_type=BusType.SYSTEM).connect()
        self.agent = Agent1()
        self.bus.export(AGENT_PATH, self.agent)

        introspection = await self.bus.introspect("org.bluez", "/org/bluez")
        obj = self.bus.get_proxy_object("org.bluez", "/org/bluez", introspection)
        self.manager = obj.get_interface(AGENT_MANAGER)
        await self.manager.call_register_agent(AGENT_PATH, "NoInputNoOutput")
        await self.manager.call_request_default_agent(AGENT_PATH)
        LOGGER.info("Bluetooth pairing agent registered")

    async def stop(self) -> None:
        if self.bus is None:
            return
        if self.manager is not None:
            try:
                await self.manager.call_unregister_agent(AGENT_PATH)
            except Exception:  # pragma: no cover - best effort
                LOGGER.debug("could not unregister pairing agent", exc_info=True)
        if self.agent is not None:
            try:
                self.bus.unexport(AGENT_PATH, self.agent)
            except Exception:  # pragma: no cover - best effort
                LOGGER.debug("could not unexport pairing agent", exc_info=True)
        self.bus.disconnect()
        self.bus = None
        self.agent = None
        self.manager = None
