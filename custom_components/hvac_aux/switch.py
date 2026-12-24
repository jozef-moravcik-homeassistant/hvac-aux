# Integration for AUX HVAC Devices
# Author: Jozef Moravcik
# email: jozef.moravcik@moravcik.eu

"""Switch platform of the HVAC AUX integration."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import ATTR_CANCELLABLE, DOMAIN
from .coordinator import AuxConfigEntry
from .entity import AuxEntity
from .profiles import AuxSwitchDescription

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AuxConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the entities of the selected model."""
    coordinator = entry.runtime_data
    async_add_entities(
        AuxSwitch(coordinator, description, "switch")
        for description in coordinator.profile.switches
    )


class AuxSwitch(AuxEntity, SwitchEntity):
    """Switch writing 1 or 0 to a register."""

    entity_description: AuxSwitchDescription

    @property
    def is_on(self) -> bool | None:
        """Return whether the register is 1.

        A unit being switched on is shown as on, so that it can be switched off.
        """
        if self.coordinator.is_cancellable(self.entity_description.register):
            return True
        return None if self.raw is None else self.raw == 1

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return the attributes."""
        attributes = super().extra_state_attributes
        if not self.entity_description.off_always:
            return attributes
        cancellable = self.coordinator.is_cancellable(self.entity_description.register)
        return {**(attributes or {}), ATTR_CANCELLABLE: cancellable}

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn on."""
        description = self.entity_description
        with self.coordinator.write_lock(
            description.register, cancellable=description.off_always
        ):
            await self.async_write(1)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn off, unless the selected operating mode needs it."""
        description = self.entity_description
        with self.coordinator.write_lock(
            description.register, cancel=description.off_always
        ):
            if locked_on := description.locked_on:
                register, value, error = locked_on
                if (
                    self.coordinator.online
                    and await self.coordinator.async_read_register(register) == value
                ):
                    raise ServiceValidationError(
                        translation_domain=DOMAIN, translation_key=error
                    )
            await self.async_write(0, urgent=description.off_always)
