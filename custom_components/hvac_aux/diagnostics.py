# Integration for AUX HVAC Devices
# Author: Jozef Moravcik
# email: jozef.moravcik@moravcik.eu

"""Diagnostics of the HVAC AUX integration."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from .const import CONF_HOST, CONNECTION_TCP, CONNECTION_UDP, PREFIXES
from .coordinator import AuxConfigEntry

TO_REDACT = {PREFIXES[CONNECTION_TCP] + CONF_HOST, PREFIXES[CONNECTION_UDP] + CONF_HOST}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: AuxConfigEntry
) -> dict[str, Any]:
    """Return the configuration and all registers."""
    coordinator = entry.runtime_data
    return {
        "config": async_redact_data({**entry.data, **entry.options}, TO_REDACT),
        "online": coordinator.online,
        "setpoints": coordinator.setpoints and coordinator.setpoints.data(),
        "registers": {
            str(block.address): [
                coordinator.data.get(address)
                for address in range(block.address, block.address + block.count)
            ]
            for block in coordinator.profile.blocks
        },
    }
