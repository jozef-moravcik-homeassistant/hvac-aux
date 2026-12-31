# Integration for AUX HVAC Devices
# Author: Jozef Moravcik
# email: jozef.moravcik@moravcik.eu

"""HVAC AUX: heat pumps and air conditioners AUX connected over Modbus."""

from __future__ import annotations

from itertools import count
import logging

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import (
    ConfigEntryError,
    ConfigEntryNotReady,
    HomeAssistantError,
)
from homeassistant.helpers import entity_registry as er, issue_registry as ir

from .connection import create_connection
from .const import (
    CONF_CONNECTION_TYPE,
    CONF_MODEL,
    CONNECTION_EXISTING_NODE,
    DOMAIN,
    KEY_COMMUNICATION_STATUS,
)
from .coordinator import AuxConfigEntry, AuxCoordinator
from .profiles import PROFILES, DeviceProfile
from .setpoints import setpoint_store

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
]


def next_unique_id(hass: HomeAssistant) -> str:
    """Return hvac_aux_<the lowest free device number>, the prefix of entity IDs."""
    used = {entry.unique_id for entry in hass.config_entries.async_entries(DOMAIN)}
    return next(
        unique_id for n in count(1) if (unique_id := f"{DOMAIN}_{n}") not in used
    )


async def _async_rename_keys(
    hass: HomeAssistant, entry: AuxConfigEntry, keys: dict[str, str]
) -> None:
    """Rename entities, but keep an entity ID changed by the user."""

    @callback
    def renamed(entity: er.RegistryEntry) -> dict[str, str] | None:
        old = entity.unique_id.removeprefix(f"{entry.entry_id}_")
        if (new := keys.get(old)) is None:
            return None
        changes = {"new_unique_id": f"{entry.entry_id}_{new}"}
        if entity.entity_id == f"{entity.domain}.{entry.unique_id}_{old}":
            changes["new_entity_id"] = f"{entity.domain}.{entry.unique_id}_{new}"
        return changes

    await er.async_migrate_entries(hass, entry.entry_id, renamed)


async def async_migrate_entry(hass: HomeAssistant, entry: AuxConfigEntry) -> bool:
    """Migrate an older entry."""
    if entry.version > 1:
        return False
    if entry.minor_version < 2:
        # Entity IDs used to start with the device name
        unique_id = entry.unique_id or next_unique_id(hass)
        hass.config_entries.async_update_entry(
            entry, unique_id=unique_id, minor_version=2
        )

        @callback
        def new_entity_id(entity: er.RegistryEntry) -> dict[str, str] | None:
            key = entity.unique_id.removeprefix(f"{entry.entry_id}_")
            entity_id = f"{entity.domain}.{unique_id}_{key}"
            if entity_id == entity.entity_id:
                return None
            if er.async_get(hass).async_get(entity_id) or hass.states.get(entity_id):
                _LOGGER.warning(
                    "Cannot rename %s, %s already exists", entity.entity_id, entity_id
                )
                return None
            return {"new_entity_id": entity_id}

        await er.async_migrate_entries(hass, entry.entry_id, new_entity_id)
    if entry.minor_version < 3:
        # The COP used to be calculated for heating only
        await _async_rename_keys(hass, entry, {"cop_today": "heating_cop_today"})
        hass.config_entries.async_update_entry(entry, minor_version=3)
    if entry.minor_version < 4:
        await _async_rename_keys(
            hass,
            entry,
            {
                f"{key}_today": f"{key}_daily"
                for key in (
                    "output_heating_energy",
                    "heating_cop",
                    "output_cooling_energy",
                    "cooling_cop",
                )
            },
        )
        hass.config_entries.async_update_entry(entry, minor_version=4)
    if entry.minor_version < 5:
        await _async_rename_keys(
            hass,
            entry,
            {"total_power_consumption_today": "total_power_consumption_daily"},
        )
        hass.config_entries.async_update_entry(entry, minor_version=5)
    return True


def _yaml_hub_issue_id(entry: AuxConfigEntry) -> str:
    return f"yaml_hub_deprecated_{entry.entry_id}"


def _update_yaml_hub_issue(
    hass: HomeAssistant, entry: AuxConfigEntry, connection_type: str
) -> None:
    """Tell the user of a YAML hub to select another type of connection."""
    if connection_type != CONNECTION_EXISTING_NODE:
        ir.async_delete_issue(hass, DOMAIN, _yaml_hub_issue_id(entry))
        return
    ir.async_create_issue(
        hass,
        DOMAIN,
        _yaml_hub_issue_id(entry),
        breaks_in_ha_version="2027.10.0",
        is_fixable=False,
        severity=ir.IssueSeverity.WARNING,
        translation_key="yaml_hub_deprecated",
        translation_placeholders={"name": entry.title},
    )


async def async_setup_entry(hass: HomeAssistant, entry: AuxConfigEntry) -> bool:
    """Set up one AUX unit."""
    config = {**entry.data, **entry.options}
    profile = PROFILES[config[CONF_MODEL]]
    _update_yaml_hub_issue(hass, entry, config[CONF_CONNECTION_TYPE])
    try:
        connection = create_connection(hass, entry, config)
    except ValueError as err:
        raise ConfigEntryError(
            translation_domain=DOMAIN,
            translation_key="unsupported_connection",
            translation_placeholders={"parameter": str(err)},
        ) from err
    except HomeAssistantError as err:
        # Used by another device with different parameters
        raise ConfigEntryNotReady(str(err)) from err
    coordinator = AuxCoordinator(hass, entry, config, profile, connection)
    try:
        if coordinator.setpoints is not None:
            await coordinator.setpoints.async_load()
        await coordinator.async_config_entry_first_refresh()
    except BaseException:
        await coordinator.async_close()
        raise
    entry.runtime_data = coordinator
    if coordinator.setpoints is not None:
        coordinator.setpoints.observe()
        entry.async_on_unload(
            coordinator.async_add_listener(coordinator.setpoints.observe)
        )
    _remove_stale_entities(hass, entry, profile)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: AuxConfigEntry) -> bool:
    """Unload one AUX unit."""
    if unloaded := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        await entry.runtime_data.async_close()
        if entry.runtime_data.setpoints is not None:
            await entry.runtime_data.setpoints.async_close()
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: AuxConfigEntry) -> None:
    """Delete what was stored for a removed unit."""
    ir.async_delete_issue(hass, DOMAIN, _yaml_hub_issue_id(entry))
    await setpoint_store(hass, entry.entry_id).async_remove()


def _remove_stale_entities(
    hass: HomeAssistant, entry: AuxConfigEntry, profile: DeviceProfile
) -> None:
    """Remove entities that the selected model does not have."""
    current = {
        (platform, f"{entry.entry_id}_{description.key}")
        for platform, descriptions in (
            (Platform.BINARY_SENSOR, profile.binary_sensors),
            (Platform.NUMBER, profile.numbers),
            (Platform.SELECT, profile.selects),
            (Platform.SENSOR, profile.sensors),
            (Platform.SENSOR, profile.calculated_sensors),
            (Platform.SENSOR, profile.daily_consumption_sensors),
            (Platform.SENSOR, profile.clock_sensors),
            (Platform.SENSOR, profile.daily_energy_sensors),
            (Platform.SENSOR, profile.daily_cop_sensors),
            (Platform.SWITCH, profile.switches),
        )
        for description in descriptions
    }
    current.add((Platform.SENSOR, f"{entry.entry_id}_{KEY_COMMUNICATION_STATUS}"))
    registry = er.async_get(hass)
    for entity in er.async_entries_for_config_entry(registry, entry.entry_id):
        if (entity.domain, entity.unique_id) not in current:
            registry.async_remove(entity.entity_id)
