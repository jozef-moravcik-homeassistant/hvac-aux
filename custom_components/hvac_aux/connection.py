# Integration for AUX HVAC Devices
# Author: Jozef Moravcik
# email: jozef.moravcik@moravcik.eu

"""Modbus connection of one AUX unit: a shared hub, USB, TCP or UDP."""

from __future__ import annotations

from abc import ABC, abstractmethod
import asyncio
from collections.abc import Mapping
import logging
import threading
from typing import TYPE_CHECKING, Any

from pymodbus import FramerType
from pymodbus.client import ModbusSerialClient, ModbusTcpClient, ModbusUdpClient

from .const import (
    CONF_BAUDRATE,
    CONF_BYTESIZE,
    CONF_CONNECTION_TYPE,
    CONF_DELAY,
    CONF_DEVICE_ID,
    CONF_HOST,
    CONF_MESSAGE_WAIT,
    CONF_NODE_NAME,
    CONF_PARITY,
    CONF_PORT,
    CONF_RTU_CONVERSION,
    CONF_STOPBITS,
    CONF_TIMEOUT,
    CONNECTION_EXISTING_NODE,
    CONNECTION_TCP,
    CONNECTION_USB,
    DOMAIN,
    PREFIXES,
)

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant


class ModbusError(Exception):
    """A Modbus request failed."""


class _OwnRequestFilter(logging.Filter):
    """Drop what pymodbus logs about requests of this integration.

    It logs an error for every unanswered request, that is every few seconds
    while the unit is switched off. The failures are reported by ModbusError.
    Requests of other integrations run in other threads and are not affected.
    """

    def __init__(self) -> None:
        """Initialize the filter."""
        super().__init__()
        self._local = threading.local()

    def filter(self, record: logging.LogRecord) -> bool:
        """Return whether to log the record."""
        return not getattr(self._local, "active", False)

    def __enter__(self) -> None:
        """Start dropping records of this thread."""
        self._local.active = True

    def __exit__(self, *_: object) -> None:
        """Stop dropping records of this thread."""
        self._local.active = False


_quiet_pymodbus = _OwnRequestFilter()
logging.getLogger("pymodbus.logging").addFilter(_quiet_pymodbus)


def modbus_hubs(hass: HomeAssistant) -> dict[str, Any]:
    """Return the YAML hubs of the core Modbus integration, keyed by name.

    Core has no public API for reading registers through a YAML hub, so its
    hub object is used directly.
    """
    if "modbus" not in hass.config.components:
        return {}
    from homeassistant.components.modbus.const import (  # noqa: PLC0415
        DATA_MODBUS_HUBS,
    )

    return hass.data.get(DATA_MODBUS_HUBS) or {}


class Connection(ABC):
    """Access to the holding registers of one unit."""

    def __init__(self, device_id: int) -> None:
        """Initialize the connection."""
        self._device_id = device_id

    async def read(self, address: int, count: int) -> list[int]:
        """Read registers as unsigned 16-bit values."""
        response = await self._request("read_holding_registers", address, count)
        registers = getattr(response, "registers", None)
        if registers is None or len(registers) != count:
            raise ModbusError(f"Invalid response when reading address {address}")
        return list(registers)

    async def write(self, address: int, value: int) -> None:
        """Write one register."""
        await self._request("write_register", address, value)

    @abstractmethod
    async def _request(self, method: str, address: int, value: int) -> Any:
        """Send one request and return its response."""

    async def close(self) -> None:
        """Close the connection."""


class HubConnection(Connection):
    """Connection shared with other devices through a hub of core Modbus."""

    CALLS = {"read_holding_registers": "holding", "write_register": "write_register"}

    def __init__(self, hass: HomeAssistant, device_id: int, hub_name: str) -> None:
        """Initialize the connection."""
        super().__init__(device_id)
        self._hass = hass
        self._hub_name = hub_name

    async def _request(self, method: str, address: int, value: int) -> Any:
        # Looked up every time: reloading the Modbus YAML creates new hubs.
        hub = modbus_hubs(self._hass).get(self._hub_name)
        if hub is None:
            raise ModbusError(f"Modbus hub {self._hub_name} not found")
        try:
            response = await hub.async_pb_call(
                self._device_id, address, value, self.CALLS[method]
            )
        except Exception as err:
            raise ModbusError(f"Modbus hub {self._hub_name}: {err}") from err
        if response is None:
            raise ModbusError(
                f"No valid response through Modbus hub {self._hub_name}"
                f" (address {address})"
            )
        return response


class _Bus:
    """One serial port or converter, possibly with several units."""

    def __init__(self) -> None:
        """Initialize the bus."""
        self.lock = asyncio.Lock()
        # A cancelled task releases the lock above while its job still runs.
        self.thread_lock = threading.Lock()
        self.owner: ClientConnection | None = None  # the last one that connected


class ClientConnection(Connection):
    """Own connection over USB, TCP or UDP.

    Units on the same port or converter take turns. A serial port can be open only
    once, therefore the connection of the other unit is closed first.
    """

    def __init__(
        self,
        hass: HomeAssistant,
        device_id: int,
        connection_type: str,
        settings: Mapping[str, Any],
    ) -> None:
        """Initialize the connection."""
        super().__init__(device_id)
        self._hass = hass
        self._type = connection_type
        self._settings = settings
        self._message_wait = float(settings[CONF_MESSAGE_WAIT]) / 1000
        self._delay = float(settings.get(CONF_DELAY, 0))
        self._client: Any = None
        self._closed = False
        self._bus: _Bus = hass.data.setdefault(f"{DOMAIN}_buses", {}).setdefault(
            (
                connection_type,
                str(settings.get(CONF_HOST, "")).lower(),
                str(settings[CONF_PORT]).removesuffix(".0"),
            ),
            _Bus(),
        )

    def _create_client(self) -> Any:
        settings = self._settings
        # retries=0: the request is repeated by the coordinator instead, with
        # a clean receive buffer.
        common: dict[str, Any] = {
            "timeout": float(settings[CONF_TIMEOUT]),
            "retries": 0,
        }
        if self._type == CONNECTION_USB:
            return ModbusSerialClient(
                port=settings[CONF_PORT],
                baudrate=int(settings[CONF_BAUDRATE]),
                bytesize=int(settings[CONF_BYTESIZE]),
                stopbits=int(settings[CONF_STOPBITS]),
                parity=settings[CONF_PARITY],
                **common,
            )
        if settings[CONF_RTU_CONVERSION]:
            common["framer"] = FramerType.RTU
        client = ModbusTcpClient if self._type == CONNECTION_TCP else ModbusUdpClient
        return client(settings[CONF_HOST], port=int(settings[CONF_PORT]), **common)

    def _connect(self) -> bool:
        """Connect if needed; return whether a new connection was opened."""
        with self._bus.thread_lock, _quiet_pymodbus:
            if self._closed:
                # A request that was waiting must not open the port again
                raise ModbusError("Modbus connection closed")
            if self._client is not None and self._client.connected:
                return False
            self._close_client()
            if self._type == CONNECTION_USB and self._bus.owner is not None:
                self._bus.owner._close_client()  # noqa: SLF001
            self._bus.owner = self
            self._client = self._create_client()
            if not self._client.connect():
                self._close_client()
                target = self._settings.get(CONF_HOST, self._settings[CONF_PORT])
                raise ModbusError(f"Failed to connect to Modbus device {target}")
            return True

    def _close_client(self) -> None:
        if self._client is not None:
            client, self._client = self._client, None
            client.close()

    def _transact(self, method: str, address: int, value: int) -> Any:
        with self._bus.thread_lock, _quiet_pymodbus:
            if self._client is None:
                raise ModbusError("Modbus connection closed")
            try:
                if self._type == CONNECTION_USB:
                    # A late response to an earlier request would be taken for
                    # the response to this one.
                    port = getattr(self._client, "socket", None)
                    if hasattr(port, "reset_input_buffer"):
                        port.reset_input_buffer()
                if method == "read_holding_registers":
                    response = self._client.read_holding_registers(
                        address, count=value, device_id=self._device_id
                    )
                else:
                    response = self._client.write_register(
                        address, value, device_id=self._device_id
                    )
            except Exception:
                self._close_client()
                raise
            if response.isError():
                if not getattr(response, "exception_code", 0):
                    self._close_client()
                raise ModbusError(f"Address {address}: {response}")
            return response

    async def _request(self, method: str, address: int, value: int) -> Any:
        async with self._bus.lock:
            try:
                opened = await self._hass.async_add_executor_job(self._connect)
                if opened and self._delay:
                    await asyncio.sleep(self._delay)
                return await self._hass.async_add_executor_job(
                    self._transact, method, address, value
                )
            except ModbusError:
                raise
            except Exception as err:
                raise ModbusError(f"Address {address}: {err}") from err
            finally:
                # Pause between messages, also before a repeated one
                await asyncio.sleep(self._message_wait)

    def _close(self) -> None:
        with self._bus.thread_lock:
            self._closed = True
            self._close_client()
            if self._bus.owner is self:
                self._bus.owner = None

    async def close(self) -> None:
        """Close the connection; it cannot be used any more."""
        async with self._bus.lock:
            await self._hass.async_add_executor_job(self._close)


def connection_settings(config: Mapping[str, Any]) -> dict[str, Any]:
    """Return the parameters of the selected connection type without prefix."""
    prefix = PREFIXES[config[CONF_CONNECTION_TYPE]]
    return {
        key.removeprefix(prefix): value.strip() if isinstance(value, str) else value
        for key, value in config.items()
        if key.startswith(prefix)
    }


def create_connection(hass: HomeAssistant, config: Mapping[str, Any]) -> Connection:
    """Create the connection described by a config entry."""
    settings = connection_settings(config)
    device_id = int(config[CONF_DEVICE_ID])
    if config[CONF_CONNECTION_TYPE] == CONNECTION_EXISTING_NODE:
        return HubConnection(hass, device_id, settings[CONF_NODE_NAME])
    return ClientConnection(hass, device_id, config[CONF_CONNECTION_TYPE], settings)
