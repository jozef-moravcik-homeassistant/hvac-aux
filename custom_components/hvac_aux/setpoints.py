# Integration for AUX HVAC Devices
# Author: Jozef Moravcik
# email: jozef.moravcik@moravcik.eu

"""Target temperature remembered separately for each operating mode."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.storage import Store

from .const import AUTO_GUESS_TIME, AUTO_SETTLE_TIME, AUTO_WRITE_ATTEMPTS, DOMAIN
from .profiles import SetpointMemoryDescription

if TYPE_CHECKING:
    from .coordinator import AuxCoordinator

_LOGGER = logging.getLogger(__name__)

STORAGE_VERSION = 1
SAVE_DELAY = 1  # s


def setpoint_store(hass: HomeAssistant, entry_id: str) -> Store[dict[str, Any]]:
    """Return the storage of one unit."""
    return Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}")


class SetpointMemory:
    """Remembers the last target temperature of each operating mode.

    The automatic mode has two of them, for heating and for cooling. The unit accepts
    them only while it is switched on, so the right one is written as soon as the
    unit decides what to do.

    Only a temperature set by the user or read from the unit is ever written. When none
    is known for a mode, nothing is written and the one reported by the unit is
    remembered instead.

    A temperature changed on the wired controller is remembered as well. The one
    found right after the mode was changed there is not: the unit adjusts it to the
    limits of the new mode by itself.
    """

    def __init__(
        self, coordinator: AuxCoordinator, description: SetpointMemoryDescription
    ) -> None:
        """Initialize the memory."""
        self.mode_register = description.mode_register
        self.register = description.setpoint_register
        self._coordinator = coordinator
        self._description = description
        profile = coordinator.profile
        self._number = next(
            item for item in profile.numbers if item.register == self.register
        )
        self._modes = next(
            item.values
            for item in profile.selects
            if item.register == self.mode_register
        )
        self._store = setpoint_store(
            coordinator.hass, coordinator.config_entry.entry_id
        )
        self._setpoints: dict[str, Any] = {}
        # The last valid state of the unit, to recognize what has changed
        self._last: list[Any] = [None, None]
        # What the unit does in the automatic mode, as a value of the mode register
        self._activity: int | None = None
        self._auto_since: float | None = None
        self._restore_pending = False
        self._restoring = False

    async def async_load(self) -> None:
        """Load the stored temperatures; unusable data are ignored."""
        data = await self._store.async_load()
        if not isinstance(data, dict):
            return
        if isinstance(setpoints := data.get("setpoints"), dict):
            self._setpoints = dict(setpoints)
        self._last = [data.get("last_mode"), data.get("last_setpoint")]
        if (activity := data.get("auto_activity")) in self._activities:
            self._activity = activity

    async def async_close(self) -> None:
        """Save changes that are waiting to be saved."""
        await self._store.async_save(self.data())

    @callback
    def data(self) -> dict[str, Any]:
        """Return the data to store."""
        return {
            "setpoints": dict(self._setpoints),
            "last_mode": self._last[0],
            "last_setpoint": self._last[1],
            "auto_activity": self._activity,
        }

    @property
    def _activities(self) -> list[int]:
        return list(self._description.activities.values())

    def _key(self, mode: int | None) -> tuple[str | None, int | None]:
        """Return the key of the stored temperature and the mode giving its limits."""
        if mode == self._description.auto_mode:
            if self._activity is None:
                return None, None
            return f"{self._modes[mode]}_{self._modes[self._activity]}", self._activity
        return self._modes.get(mode), mode

    def _limits(self, mode: int | None) -> tuple[float, float]:
        if self._number.limits is not None:
            return self._number.limits({self.mode_register: mode})
        return self._number.native_min_value, self._number.native_max_value

    @property
    def limits(self) -> tuple[float, float]:
        """Return the limits that apply now."""
        mode = self._coordinator.data.get(self.mode_register)
        return self._limits(self._key(mode)[1])

    @property
    def locked(self) -> bool:
        """Return whether the unit is off in auto and refuses any temperature.

        Always taken from the last reading, never stored, so it cannot get stuck.
        """
        registers = self._coordinator.data
        power = registers.get(self._description.power_register)
        return (
            power is not None
            and power != 1
            and registers.get(self.mode_register) == self._description.auto_mode
        )

    def _is_valid(self, mode: int, value: Any) -> bool:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return False
        low, high = self._limits(mode)
        return low <= value <= high

    def _target(self, mode: int) -> float | None:
        """Return the remembered temperature, None when no usable one is known."""
        key, limits_mode = self._key(mode)
        if key is None:
            return None
        value = self._setpoints.get(key)
        return value if self._is_valid(limits_mode, value) else None

    @callback
    def observe(self) -> None:
        """Remember a changed temperature, unless a write is in progress."""
        coordinator = self._coordinator
        if not coordinator.online:
            return
        registers = coordinator.data
        if self._restoring and not self._is_auto_running(registers):
            coordinator.cancel_write(self.register)
        if coordinator.is_locked(self.mode_register):
            return
        self._track_auto(registers)
        if self._restore_pending:
            coordinator.config_entry.async_create_background_task(
                coordinator.hass, self._async_restore(), f"{DOMAIN} restore setpoint"
            )
        else:
            self._remember(registers)

    def _is_auto_running(self, registers: dict[int, int]) -> bool:
        return (
            registers.get(self._description.power_register) == 1
            and registers.get(self.mode_register) == self._description.auto_mode
        )

    @callback
    def _track_auto(self, registers: dict[int, int]) -> None:
        """Find out whether the unit heats or cools in the automatic mode."""
        description = self._description
        if not {description.power_register, self.mode_register} <= registers.keys():
            return
        if not self._is_auto_running(registers):
            self._activity = self._auto_since = None
            self._restore_pending = False
            return
        now = self._coordinator.hass.loop.time()
        if self._auto_since is None:
            self._auto_since = now
            if self._activity is not None:  # known from before the restart
                self._auto_since -= AUTO_GUESS_TIME
        elapsed = now - self._auto_since
        if elapsed < AUTO_SETTLE_TIME:
            return
        activity = description.activities.get(
            registers.get(description.activity_register)
        )
        if activity is None and self._activity is None and elapsed >= AUTO_GUESS_TIME:
            activity = self._guess_activity(registers.get(self.register))
        if activity is not None and activity != self._activity:
            self._activity = activity
            self._restore_pending = self._target(description.auto_mode) is not None

    def _guess_activity(self, raw: int | None) -> int | None:
        """The unit has adjusted the temperature to the limits of its activity."""
        if raw is None:
            return None
        value = self._number.decode(raw)
        possible = [mode for mode in self._activities if self._is_valid(mode, value)]
        return possible[0] if len(possible) == 1 else None

    @callback
    def _remember(self, registers: dict[int, int], *, force: bool = False) -> None:
        if not self._coordinator.online:
            return
        raw = registers.get(self.register)
        if raw is None or registers.get(self.mode_register) not in self._modes:
            return
        key, mode = self._key(registers[self.mode_register])
        if key is None:
            # Auto without a decision, the temperature belongs to no mode
            self._last = [None, None]
            return
        value = self._number.decode(raw)
        if not self._is_valid(mode, value):
            return  # the unit has not adjusted it to the new mode yet
        current = [key, value]
        missing = not self._is_valid(mode, self._setpoints.get(key))
        if current == self._last and not force and not missing:
            return
        if force or missing or self._last[0] == key:
            self._setpoints[key] = value
        self._last = current
        self._store.async_delay_save(self.data, SAVE_DELAY)

    @callback
    def confirm(self) -> None:
        """Remember the temperature that has just been written."""
        registers = self._coordinator.data
        if self._activity is None and self._is_auto_running(registers):
            raw = registers.get(self.register)
            self._activity = self._guess_activity(raw)
            if self._activity is None and raw is not None:
                self._remember_for_all(self._number.decode(raw))
        self._remember(registers, force=True)

    @callback
    def _remember_for_all(self, value: float) -> None:
        """Remember a temperature that suits both heating and cooling in auto."""
        auto = self._modes[self._description.auto_mode]
        for mode in self._activities:
            if self._is_valid(mode, value):
                self._setpoints[f"{auto}_{self._modes[mode]}"] = value
        self._store.async_delay_save(self.data, SAVE_DELAY)

    async def async_check_writable(self) -> None:
        """Raise when the unit would refuse any target temperature."""
        coordinator = self._coordinator
        if not coordinator.online:
            return
        mode = await coordinator.async_read_register(self.mode_register)
        if mode != self._description.auto_mode:
            return
        if await coordinator.async_read_register(self._description.power_register) != 1:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="auto_mode_off"
            )
        # An idle unit may stay undecided for hours, do not refuse it that long
        since = self._auto_since
        if self._activity is None and (
            since is None or coordinator.hass.loop.time() - since < AUTO_GUESS_TIME
        ):
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="auto_mode_undecided"
            )

    async def async_before_switch(self, mode: int) -> bool:
        """Remember the current temperature; return whether to write another one."""
        if not self._coordinator.online:
            return False
        # Both may have been changed on the wired controller since the last reading
        current = await self._coordinator.async_read_register(self.mode_register)
        await self._coordinator.async_read_register(self.register)
        if not self._restore_pending:
            self._remember(self._coordinator.data)
        # In auto it is written when the unit decides what to do
        return mode not in (current, self._description.auto_mode)

    async def async_after_switch(self, mode: int) -> None:
        """Write the remembered temperature of the mode that has just been selected."""
        await self._async_write_remembered(mode)

    async def _async_restore(self) -> None:
        """Write the temperature for what the unit has decided to do in auto."""
        try:
            with self._coordinator.write_lock(self.register):
                self._restore_pending = False
                self._restoring = True
                try:
                    await self._async_write_remembered(
                        self._description.auto_mode, AUTO_WRITE_ATTEMPTS
                    )
                finally:
                    self._restoring = False
        except ServiceValidationError:
            pass  # another write has just started, try again after the next reading
        except HomeAssistantError as err:
            if err.translation_key != "write_cancelled":
                _LOGGER.warning("Cannot set the temperature of the auto mode: %s", err)

    async def _async_write_remembered(
        self, mode: int, attempts: int | None = None
    ) -> None:
        """Write the remembered temperature; never a guessed one."""
        if (target := self._target(mode)) is None:
            return  # the one reported by the unit is remembered after the next reading
        raw = self._number.encode(target)
        await self._coordinator.async_write(self.register, raw, attempts=attempts)
        self.confirm()
