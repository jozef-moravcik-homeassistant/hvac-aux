# Integration for AUX HVAC Devices
# Author: Jozef Moravcik
# email: jozef.moravcik@moravcik.eu

"""Modbus connection of one AUX unit: USB, TCP, UDP or a YAML hub."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from modbus_connection import (
    ModbusExceptionError,
    ModbusSerialParams,
    ModbusTcpParams,
    ModbusUdpParams,
)

from homeassistant.components.modbus import async_get_unit

from .const import (
    BYTESIZES,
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
    PARITIES,
    PREFIXES,
)

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant

type ModbusParams = ModbusSerialParams | ModbusTcpParams | ModbusUdpParams

# The line speed that core gives to RTU over TCP. All integrations must ask for
# the same one to share the connection; it does not change the real speed.
RTU_OVER_TCP_BAUDRATE = 115200
# A link that is open but does not answer is opened again after so many requests.
FAILURES_BEFORE_RECONNECT = 5


class ModbusError(Exception):
    """A Modbus request failed."""


def modbus_hubs(hass: HomeAssistant) -> dict[str, Any]:
    """Return the YAML hubs of the core Modbus integration, keyed by name.

    A port used by such a hub cannot be opened by async_get_unit as well, so a
    unit on the same line has to use the hub. Core has no public API for that:
    get_hub is deprecated, therefore the hub object is used directly.
    """
    if "modbus" not in hass.config.components:
        return {}
    from homeassistant.components.modbus.const import (  # noqa: PLC0415
        DATA_MODBUS_HUBS,
    )

    return hass.data.get(DATA_MODBUS_HUBS) or {}


class Connection(ABC):
    """Access to the holding registers of one unit."""

    async def read(self, address: int, count: int) -> list[int]:
        """Read registers as unsigned 16-bit values."""
        registers = await self._read(address, count)
        if registers is None or len(registers) != count:
            raise ModbusError(f"Invalid response when reading address {address}")
        return list(registers)

    @abstractmethod
    async def _read(self, address: int, count: int) -> list[int] | None:
        """Send a request to read registers."""

    @abstractmethod
    async def write(self, address: int, value: int) -> None:
        """Write one register."""

    async def close(self) -> None:
        """Close the connection."""


class HubConnection(Connection):
    """Connection shared with YAML devices through a hub of core Modbus."""

    def __init__(self, hass: HomeAssistant, device_id: int, hub_name: str) -> None:
        """Initialize the connection."""
        self._device_id = device_id
        self._hass = hass
        self._hub_name = hub_name

    async def _read(self, address: int, count: int) -> list[int] | None:
        response = await self._request("holding", address, count)
        return getattr(response, "registers", None)

    async def write(self, address: int, value: int) -> None:
        """Write one register."""
        await self._request("write_register", address, value)

    async def _request(self, call: str, address: int, value: int) -> Any:
        # Looked up every time: reloading the Modbus YAML creates new hubs.
        hub = modbus_hubs(self._hass).get(self._hub_name)
        if hub is None:
            raise ModbusError(f"Modbus hub {self._hub_name} not found")
        try:
            response = await hub.async_pb_call(self._device_id, address, value, call)
        except Exception as err:
            raise ModbusError(f"Modbus hub {self._hub_name}: {err}") from err
        if response is None:
            raise ModbusError(
                f"No valid response through Modbus hub {self._hub_name}"
                f" (address {address})"
            )
        return response


class UnitConnection(Connection):
    """Connection over USB, TCP or UDP, opened and shared by core Modbus.

    Core opens the link with the first request and again after it is lost, and
    closes it when the last config entry using it is unloaded.
    """

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        device_id: int,
        params: ModbusParams,
        settings: Mapping[str, Any],
    ) -> None:
        """Initialize the connection; nothing is sent yet.

        Raises HomeAssistantError if the port or converter is already used by
        another device with different parameters.
        """
        self._unit = async_get_unit(hass, entry, params, device_id)
        self._unit.set_message_spacing(float(settings[CONF_MESSAGE_WAIT]) / 1000)
        self._unit.require_timeout(float(settings[CONF_TIMEOUT]))
        self._unit.require_connect_delay(float(settings.get(CONF_DELAY, 0)))
        # RTU responses are not numbered: a late one would be taken for the
        # response to the next request.
        self._max_failures = (
            1 if isinstance(params, ModbusSerialParams) else FAILURES_BEFORE_RECONNECT
        )
        self._failures = 0  # requests without a response in a row
        self._closed = False

    async def _read(self, address: int, count: int) -> list[int] | None:
        return await self._request("read_holding_registers", address, count)

    async def write(self, address: int, value: int) -> None:
        """Write one register."""
        await self._request("write_register", address, value)

    async def _request(self, method: str, address: int, value: int) -> Any:
        if self._closed:
            raise ModbusError("Modbus connection closed")
        try:
            if self._failures >= self._max_failures:
                self._failures = 0
                await self._unit.disconnect()
            # Counted in advance, so that a cancelled request counts as well
            self._failures += 1
            response = await getattr(self._unit, method)(address, value)
        except ModbusExceptionError as err:
            self._failures = 0  # the unit has answered
            raise ModbusError(f"Address {address}: {err}") from err
        except Exception as err:
            raise ModbusError(f"Address {address}: {err}") from err
        self._failures = 0
        return response

    async def close(self) -> None:
        """Stop using the connection; core closes it with the config entry."""
        if not self._closed:
            self._closed = True
            # The link may stay open for other devices
            self._unit.set_message_spacing(0)
            self._unit.require_timeout(None)
            self._unit.require_connect_delay(None)


def connection_settings(config: Mapping[str, Any]) -> dict[str, Any]:
    """Return the parameters of the selected connection type without prefix."""
    prefix = PREFIXES[config[CONF_CONNECTION_TYPE]]
    return {
        key.removeprefix(prefix): value.strip() if isinstance(value, str) else value
        for key, value in config.items()
        if key.startswith(prefix)
    }


def modbus_params(connection_type: str, settings: Mapping[str, Any]) -> ModbusParams:
    """Return the parameters of the link for core Modbus.

    Raises ValueError if core does not support them.
    """
    if connection_type == CONNECTION_USB:
        if str(settings[CONF_BYTESIZE]) not in BYTESIZES:
            raise ValueError(f"data size {settings[CONF_BYTESIZE]}")
        if settings[CONF_PARITY] not in {parity["value"] for parity in PARITIES}:
            raise ValueError(f"parity {settings[CONF_PARITY]}")
        return ModbusSerialParams(
            device=settings[CONF_PORT],
            baudrate=int(settings[CONF_BAUDRATE]),
            bytesize=int(settings[CONF_BYTESIZE]),
            parity=settings[CONF_PARITY],
            stopbits=int(settings[CONF_STOPBITS]),
        )
    host, port = settings[CONF_HOST], int(settings[CONF_PORT])
    rtu = settings.get(CONF_RTU_CONVERSION, False)
    if connection_type == CONNECTION_TCP:
        if not rtu:
            return ModbusTcpParams(host=host, port=port)
        address = f"[{host}]" if ":" in host else host
        return ModbusSerialParams(
            device=f"socket://{address.lower()}:{port}", baudrate=RTU_OVER_TCP_BAUDRATE
        )
    if rtu:
        raise ValueError("RTU over UDP")
    return ModbusUdpParams(host=host, port=port)


def create_connection(
    hass: HomeAssistant, entry: ConfigEntry, config: Mapping[str, Any]
) -> Connection:
    """Create the connection described by a config entry."""
    settings = connection_settings(config)
    device_id = int(config[CONF_DEVICE_ID])
    connection_type = config[CONF_CONNECTION_TYPE]
    if connection_type == CONNECTION_EXISTING_NODE:
        return HubConnection(hass, device_id, settings[CONF_NODE_NAME])
    params = modbus_params(connection_type, settings)
    return UnitConnection(hass, entry, device_id, params, settings)
