# Integration for AUX HVAC Devices
# Author: Jozef Moravcik
# email: jozef.moravcik@moravcik.eu

"""Binary sensor platform of the HVAC AUX integration."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import AuxConfigEntry
from .entity import AuxEntity
from .profiles import AuxBinarySensorDescription

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AuxConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the entities of the selected model."""
    coordinator = entry.runtime_data
    async_add_entities(
        AuxBinarySensor(coordinator, description, "binary_sensor")
        for description in coordinator.profile.binary_sensors
    )


class AuxBinarySensor(AuxEntity, BinarySensorEntity):
    """Binary sensor showing one register."""

    entity_description: AuxBinarySensorDescription

    @property
    def is_on(self) -> bool | None:
        """Return whether the register is 1."""
        return None if self.raw is None else self.raw == 1
