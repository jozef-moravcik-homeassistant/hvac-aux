# Integration for AUX HVAC Devices
# Author: Jozef Moravcik
# email: jozef.moravcik@moravcik.eu

"""Select platform of the HVAC AUX integration."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN
from .coordinator import AuxConfigEntry
from .entity import AuxEntity
from .profiles import AuxSelectDescription

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AuxConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the entities of the selected model."""
    coordinator = entry.runtime_data
    async_add_entities(
        AuxSelect(coordinator, description, "select")
        for description in coordinator.profile.selects
    )


class AuxSelect(AuxEntity, SelectEntity):
    """Select writing one of the known values to a register."""

    entity_description: AuxSelectDescription

    @property
    def current_option(self) -> str | None:
        """Return the selected option."""
        return self.entity_description.values.get(self.raw)

    async def async_select_option(self, option: str) -> None:
        """Select an option."""
        with self.coordinator.write_lock(self.entity_description.register):
            description = self.entity_description
            required = description.requires.get(option)
            if (
                required is not None
                and self.coordinator.online
                and await self.coordinator.async_read_register(required) == 0
            ):
                raise ServiceValidationError(
                    translation_domain=DOMAIN,
                    translation_key=f"{option}_not_enabled",
                )
            raw = next(raw for raw, key in description.values.items() if key == option)
            memory = self.coordinator.setpoints
            if memory is not None and memory.mode_register != description.register:
                memory = None
            changed = memory is not None and await memory.async_before_switch(raw)
            await self.async_write(raw)
            if changed:
                await memory.async_after_switch(raw)
