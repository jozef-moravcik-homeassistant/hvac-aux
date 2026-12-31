# Integration for AUX HVAC Devices
# Author: Jozef Moravcik
# email: jozef.moravcik@moravcik.eu

"""Config flow of the HVAC AUX integration.

The steps are shared by adding a device and by its later configuration.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import serial.tools.list_ports
import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_NAME
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    BooleanSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
)

from . import next_unique_id
from .connection import connection_settings, modbus_hubs
from .const import (
    BAUDRATES,
    BYTESIZES,
    CONF_BAUDRATE,
    CONF_BYTESIZE,
    CONF_CONNECTION_TYPE,
    CONF_DELAY,
    CONF_DEVICE_ID,
    CONF_HOST,
    CONF_INTERVAL,
    CONF_MESSAGE_WAIT,
    CONF_MODEL,
    CONF_NODE_NAME,
    CONF_PARITY,
    CONF_PORT,
    CONF_RTU_CONVERSION,
    CONF_STOPBITS,
    CONF_TIMEOUT,
    CONF_WRITE_ATTEMPTS,
    CONNECTION_EXISTING_NODE,
    CONNECTION_TCP,
    CONNECTION_TYPES,
    CONNECTION_UDP,
    CONNECTION_USB,
    DEFAULT_BAUDRATE,
    DEFAULT_BYTESIZE,
    DEFAULT_DELAY,
    DEFAULT_INTERVAL,
    DEFAULT_MESSAGE_WAIT,
    DEFAULT_PARITY,
    DEFAULT_RTU_CONVERSION,
    DEFAULT_STOPBITS,
    DEFAULT_TCP_PORT,
    DEFAULT_TIMEOUT,
    DEFAULT_WRITE_ATTEMPTS,
    DOMAIN,
    MAX_DEVICE_ID,
    MAX_INTERVAL,
    MAX_WRITE_ATTEMPTS,
    MIN_DEVICE_ID,
    MIN_INTERVAL,
    MIN_WRITE_ATTEMPTS,
    PARITIES,
    PREFIXES,
    STOPBITS,
)
from .profiles import DEFAULT_MODEL, PROFILES


def _number(low: float, high: float, step: float = 1) -> NumberSelector:
    return NumberSelector(
        NumberSelectorConfig(min=low, max=high, step=step, mode=NumberSelectorMode.BOX)
    )


def _dropdown(options: list[Any]) -> SelectSelector:
    if options and not isinstance(options[0], dict):
        options = [str(option) for option in options]
    return SelectSelector(
        SelectSelectorConfig(options=options, mode=SelectSelectorMode.DROPDOWN)
    )


def _same_device(config: Mapping[str, Any], other: Mapping[str, Any]) -> bool:
    """Return whether both configurations address the same unit."""

    def target(values: Mapping[str, Any]) -> tuple[Any, ...]:
        settings = connection_settings(values)
        return (
            values[CONF_CONNECTION_TYPE],
            int(values[CONF_DEVICE_ID]),
            *(
                str(settings.get(key, "")).lower().removesuffix(".0")
                for key in (CONF_NODE_NAME, CONF_HOST, CONF_PORT)
            ),
        )

    return target(config) == target(other)


class AuxFlowSteps:
    """Steps common to both flows."""

    _config: dict[str, Any]
    _entry: ConfigEntry | None = None

    async def _finish(self) -> ConfigFlowResult:
        raise NotImplementedError

    def _device_schema(self) -> dict[Any, Any]:
        """Return the fields describing the device itself."""
        return {
            vol.Required(
                CONF_MODEL, default=self._config.get(CONF_MODEL, DEFAULT_MODEL)
            ): _dropdown(
                [
                    SelectOptionDict(value=key, label=profile.name)
                    for key, profile in PROFILES.items()
                ]
            ),
            vol.Required(
                CONF_DEVICE_ID,
                default=self._config.get(
                    CONF_DEVICE_ID, PROFILES[DEFAULT_MODEL].device_id
                ),
            ): _number(MIN_DEVICE_ID, MAX_DEVICE_ID),
        }

    async def async_step_modbus_connection_type(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Select the type of the connection."""
        errors = {}
        types = CONNECTION_TYPES
        if self._config.get(CONF_CONNECTION_TYPE) == CONNECTION_EXISTING_NODE:
            # Not offered to new devices
            types = [CONNECTION_EXISTING_NODE, *CONNECTION_TYPES]
        if user_input is not None:
            self._config.update(user_input)
            connection_type = user_input[CONF_CONNECTION_TYPE]
            if connection_type == CONNECTION_EXISTING_NODE:
                if modbus_hubs(self.hass):
                    return await self.async_step_modbus_existing_node()
                errors["base"] = "no_modbus_nodes"
            elif connection_type == CONNECTION_USB:
                return await self.async_step_modbus_usb()
            elif connection_type == CONNECTION_TCP:
                return await self.async_step_modbus_tcp()
            else:
                return await self.async_step_modbus_udp()
        return self.async_show_form(
            step_id="modbus_connection_type",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_CONNECTION_TYPE,
                        default=self._config.get(CONF_CONNECTION_TYPE, CONNECTION_TCP),
                    ): SelectSelector(
                        SelectSelectorConfig(
                            options=types,
                            mode=SelectSelectorMode.LIST,
                            translation_key="modbus_connection_type",
                        )
                    )
                }
            ),
            errors=errors,
        )

    async def _connection_step(
        self,
        connection_type: str,
        fields: dict[str, tuple[Any, Any]],
        user_input: dict[str, Any] | None,
        base_error: str | None = None,
    ) -> ConfigFlowResult:
        """Show or process the fields {key: (default, selector)} of a connection."""
        prefix = PREFIXES[connection_type]
        if user_input is not None:
            self._config.update(
                {
                    prefix + key: value.strip() if isinstance(value, str) else value
                    for key, value in user_input.items()
                }
            )
            if not any(
                entry is not self._entry
                and _same_device(self._config, {**entry.data, **entry.options})
                for entry in self.hass.config_entries.async_entries(DOMAIN)
            ):
                return await self.async_step_communication()
            base_error = "already_configured"
        return self.async_show_form(
            step_id=f"modbus_{connection_type}",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        key, default=self._config.get(prefix + key, default)
                    ): selector
                    for key, (default, selector) in fields.items()
                }
            ),
            errors={"base": base_error} if base_error else {},
        )

    async def async_step_modbus_existing_node(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Select a hub of the core Modbus integration."""
        hubs = sorted(modbus_hubs(self.hass))
        key = PREFIXES[CONNECTION_EXISTING_NODE] + CONF_NODE_NAME
        if self._config.get(key) not in hubs:
            self._config.pop(key, None)
        return await self._connection_step(
            CONNECTION_EXISTING_NODE,
            {CONF_NODE_NAME: (hubs[0] if hubs else "", _dropdown(hubs))},
            user_input,
        )

    async def async_step_modbus_usb(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Set the parameters of a serial port."""
        ports = await self.hass.async_add_executor_job(
            lambda: sorted(p.device for p in serial.tools.list_ports.comports())
        )
        # A configured port stays selectable while the converter is unplugged
        stored = self._config.get(PREFIXES[CONNECTION_USB] + CONF_PORT)
        if ports and stored and stored not in ports:
            ports.append(stored)
        return await self._connection_step(
            CONNECTION_USB,
            {
                CONF_PORT: (
                    ports[0] if ports else "",
                    _dropdown(ports) if ports else TextSelector(),
                ),
                CONF_BAUDRATE: (str(DEFAULT_BAUDRATE), _dropdown(BAUDRATES)),
                CONF_BYTESIZE: (str(DEFAULT_BYTESIZE), _dropdown(BYTESIZES)),
                CONF_STOPBITS: (str(DEFAULT_STOPBITS), _dropdown(STOPBITS)),
                CONF_PARITY: (DEFAULT_PARITY, _dropdown(PARITIES)),
                CONF_DELAY: (DEFAULT_DELAY, _number(0, 3600)),
                CONF_MESSAGE_WAIT: (DEFAULT_MESSAGE_WAIT, _number(0, 10000)),
                CONF_TIMEOUT: (DEFAULT_TIMEOUT, _number(0.1, 300, 0.1)),
            },
            user_input,
            None if ports else "no_serial_ports",
        )

    @staticmethod
    def _network_fields() -> dict[str, tuple[Any, Any]]:
        return {
            CONF_HOST: ("", TextSelector()),
            CONF_PORT: (DEFAULT_TCP_PORT, _number(1, 65535)),
            CONF_MESSAGE_WAIT: (DEFAULT_MESSAGE_WAIT, _number(0, 10000)),
            CONF_TIMEOUT: (DEFAULT_TIMEOUT, _number(0.1, 300, 0.1)),
        }

    async def async_step_modbus_tcp(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Set the parameters of a TCP connection."""
        return await self._connection_step(
            CONNECTION_TCP,
            {
                **self._network_fields(),
                CONF_RTU_CONVERSION: (DEFAULT_RTU_CONVERSION, BooleanSelector()),
            },
            user_input,
        )

    async def async_step_modbus_udp(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Set the parameters of a UDP connection."""
        if user_input is not None:
            # RTU over UDP was possible before version 1.1.0
            self._config.pop(PREFIXES[CONNECTION_UDP] + CONF_RTU_CONVERSION, None)
        return await self._connection_step(
            CONNECTION_UDP, self._network_fields(), user_input
        )

    async def async_step_communication(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Set how often to read and how many times to repeat a write."""
        if user_input is not None:
            self._config.update({key: int(value) for key, value in user_input.items()})
            return await self._finish()
        return self.async_show_form(
            step_id="communication",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_INTERVAL,
                        default=self._config.get(CONF_INTERVAL, DEFAULT_INTERVAL),
                    ): _number(MIN_INTERVAL, MAX_INTERVAL),
                    vol.Required(
                        CONF_WRITE_ATTEMPTS,
                        default=self._config.get(
                            CONF_WRITE_ATTEMPTS, DEFAULT_WRITE_ATTEMPTS
                        ),
                    ): _number(MIN_WRITE_ATTEMPTS, MAX_WRITE_ATTEMPTS),
                }
            ),
        )


class AuxConfigFlow(AuxFlowSteps, ConfigFlow, domain=DOMAIN):
    """Add a device."""

    VERSION = 1
    MINOR_VERSION = 5

    def __init__(self) -> None:
        """Initialize the flow."""
        self._config = {}
        self._name = ""

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Enter the name, model and Modbus address."""
        if user_input is not None:
            self._config.update(user_input)
            self._name = self._config.pop(CONF_NAME).strip() or "AUX"
            return await self.async_step_modbus_connection_type()
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_NAME, default="AUX Heat Pump"): TextSelector(),
                    **self._device_schema(),
                }
            ),
        )

    async def _finish(self) -> ConfigFlowResult:
        await self.async_set_unique_id(next_unique_id(self.hass))
        return self.async_create_entry(title=self._name, data=self._config)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> AuxOptionsFlow:
        """Return the flow behind the Configure button."""
        return AuxOptionsFlow()


class AuxOptionsFlow(AuxFlowSteps, OptionsFlowWithReload):
    """Change the configuration of a device."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the model and Modbus address."""
        if user_input is not None:
            self._config.update(user_input)
            return await self.async_step_modbus_connection_type()
        self._entry = self.config_entry
        self._config = {**self.config_entry.data, **self.config_entry.options}
        return self.async_show_form(
            step_id="init", data_schema=vol.Schema(self._device_schema())
        )

    async def _finish(self) -> ConfigFlowResult:
        return self.async_create_entry(data=self._config)
