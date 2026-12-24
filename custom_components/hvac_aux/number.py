# Integration for AUX HVAC Devices
# Author: Jozef Moravcik
# email: jozef.moravcik@moravcik.eu

"""Number platform of the HVAC AUX integration."""

from __future__ import annotations

from typing import Any

from homeassistant.components.number import NumberEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import ATTR_SETPOINT_LOCKED
from .coordinator import AuxConfigEntry
from .entity import AuxEntity
from .profiles import AuxNumberDescription
from .setpoints import SetpointMemory

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AuxConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the entities of the selected model."""
    coordinator = entry.runtime_data
    async_add_entities(
        AuxNumber(coordinator, description, "number")
        for description in coordinator.profile.numbers
    )


class AuxNumber(AuxEntity, NumberEntity):
    """Number writing a register."""

    entity_description: AuxNumberDescription

    @property
    def _memory(self) -> SetpointMemory | None:
        """Return the memory when this is the target temperature."""
        memory = self.coordinator.setpoints
        if memory is None or memory.register != self.entity_description.register:
            return None
        return memory

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return the attributes, with the lock of the target temperature."""
        attributes = super().extra_state_attributes
        if (memory := self._memory) is None:
            return attributes
        return {**(attributes or {}), ATTR_SETPOINT_LOCKED: memory.locked}

    @property
    def _limits(self) -> tuple[float, float]:
        description = self.entity_description
        if description.limits is not None:
            if (memory := self._memory) is not None:
                return memory.limits
            return description.limits(self.coordinator.data)
        return description.native_min_value, description.native_max_value

    @property
    def native_min_value(self) -> float:
        """Return the lowest value."""
        return self._limits[0]

    @property
    def native_max_value(self) -> float:
        """Return the highest value."""
        return self._limits[1]

    @property
    def native_value(self) -> float | None:
        """Return the decoded value."""
        return None if self.raw is None else self.entity_description.decode(self.raw)

    async def async_set_native_value(self, value: float) -> None:
        """Write the value."""
        with self.coordinator.write_lock(self.entity_description.register):
            if (memory := self._memory) is not None:
                await memory.async_check_writable()
            await self.async_write(self.entity_description.encode(value))
            if memory is not None:
                memory.confirm()
