# Integration for AUX HVAC Devices
# Author: Jozef Moravcik
# email: jozef.moravcik@moravcik.eu

"""Base entity of the HVAC AUX integration."""

from __future__ import annotations

from typing import Any

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import EntityDescription
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import (
    ACCESS_READ,
    ACCESS_WRITE,
    ATTR_ACCESS,
    ATTR_CANCELLABLE,
    ATTR_REGISTER_ADDRESS,
    ATTR_SERVICE_CODE,
    ATTR_SETPOINT_LOCKED,
    ATTR_WRITING,
    DOMAIN,
    MANUFACTURER,
    WRITABLE_PLATFORMS,
)
from .coordinator import AuxCoordinator


class AuxEntity(CoordinatorEntity[AuxCoordinator]):
    """Entity backed by one register."""

    _attr_has_entity_name = True
    # No need to store them in the database
    _unrecorded_attributes = frozenset(
        {
            ATTR_SERVICE_CODE,
            ATTR_REGISTER_ADDRESS,
            ATTR_ACCESS,
            ATTR_WRITING,
            ATTR_CANCELLABLE,
            ATTR_SETPOINT_LOCKED,
        }
    )

    def __init__(
        self, coordinator: AuxCoordinator, description: EntityDescription, platform: str
    ) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self.entity_description = description
        self._attr_translation_key = description.key
        self._attr_unique_id = f"{entry.entry_id}_{description.key}"
        # hvac_aux_<device number>_<key>, independent of the language and device name
        self.entity_id = f"{platform}.{entry.unique_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer=MANUFACTURER,
            model=coordinator.profile.name,
        )
        self._writable = platform in WRITABLE_PLATFORMS
        register = getattr(description, "register", None)
        if register is not None:
            # Registers 296 and 297 are not in the documentation and writing them
            # freezes the unit. They are sensors, therefore R.
            self._attr_extra_state_attributes = {
                ATTR_REGISTER_ADDRESS: register,
                ATTR_ACCESS: ACCESS_WRITE if self._writable else ACCESS_READ,
            }
            if code := coordinator.profile.service_codes.get(register):
                self._attr_extra_state_attributes[ATTR_SERVICE_CODE] = code

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return the attributes, with the lock of an entity that can be changed."""
        attributes = super().extra_state_attributes
        if not self._writable:
            return attributes
        locked = self.coordinator.is_locked(self.entity_description.register)
        return {**(attributes or {}), ATTR_WRITING: locked}

    @property
    def available(self) -> bool:
        """Return whether the registers were read."""
        return (
            super().available
            and self.coordinator.online
            and all(register in self.coordinator.data for register in self.registers)
        )

    @property
    def raw(self) -> int | None:
        """Return the register as a signed number."""
        return self.signed(self.entity_description.register)

    @property
    def registers(self) -> tuple[int, ...]:
        """Return the registers the entity needs."""
        return (self.entity_description.register,)

    def signed(self, register: int) -> int | None:
        """Return a register as a signed number."""
        value = self.coordinator.data.get(register)
        if value is None:
            return None
        return value - 65536 if value > 32767 else value

    async def async_write(self, value: int, *, urgent: bool = False) -> None:
        """Write the register."""
        await self.coordinator.async_write(
            self.entity_description.register, value, urgent=urgent
        )
