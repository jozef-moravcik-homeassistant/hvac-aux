# Integration for AUX HVAC Devices
# Author: Jozef Moravcik
# email: jozef.moravcik@moravcik.eu

"""Sensor platform of the HVAC AUX integration."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from homeassistant.components.recorder.models import (
    StatisticData,
    StatisticMeanType,
    StatisticMetaData,
)
from homeassistant.components.recorder.statistics import async_add_external_statistics
from homeassistant.components.sensor import (
    RestoreSensor,
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.restore_state import ExtraStoredData, RestoredExtraData
from homeassistant.util import dt as dt_util

from .const import ATTR_LAST_MEASURED, DOMAIN, KEY_COMMUNICATION_STATUS
from .coordinator import AuxConfigEntry, AuxCoordinator
from .entity import AuxEntity
from .profiles import (
    AuxCalculatedSensorDescription,
    AuxClockSensorDescription,
    AuxDailyConsumptionSensorDescription,
    AuxDailyCopSensorDescription,
    AuxDailyEnergySensorDescription,
    AuxSensorDescription,
)

PARALLEL_UPDATES = 0

OFFLINE, ONLINE = "0", "1"

COMMUNICATION_STATUS = SensorEntityDescription(
    key=KEY_COMMUNICATION_STATUS,
    device_class=SensorDeviceClass.ENUM,
    options=[OFFLINE, ONLINE],
    entity_category=EntityCategory.DIAGNOSTIC,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AuxConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the entities of the selected model."""
    coordinator = entry.runtime_data
    async_add_entities(
        [AuxCommunicationSensor(coordinator, COMMUNICATION_STATUS, "sensor")]
    )
    async_add_entities(
        AuxSensor(coordinator, description, "sensor")
        for description in coordinator.profile.sensors
    )
    async_add_entities(
        AuxCalculatedSensor(coordinator, description, "sensor")
        for description in coordinator.profile.calculated_sensors
    )
    async_add_entities(
        AuxDailyConsumptionSensor(coordinator, description, "sensor")
        for description in coordinator.profile.daily_consumption_sensors
    )
    async_add_entities(
        AuxClockSensor(coordinator, description, "sensor")
        for description in coordinator.profile.clock_sensors
    )
    async_add_entities(
        AuxDailyEnergySensor(coordinator, description, "sensor")
        for description in coordinator.profile.daily_energy_sensors
    )
    async_add_entities(
        AuxDailyCopSensor(coordinator, description, "sensor")
        for description in coordinator.profile.daily_cop_sensors
    )


class AuxSensor(AuxEntity, SensorEntity):
    """Sensor showing one register."""

    entity_description: AuxSensorDescription

    @property
    def available(self) -> bool:
        """Return whether the register holds a real value."""
        return super().available and self.entity_description.is_valid(self.raw)

    @property
    def native_value(self) -> float | int | str | None:
        """Return the decoded value."""
        return None if self.raw is None else self.entity_description.decode(self.raw)


class AuxCalculatedSensor(AuxEntity, SensorEntity):
    """Sensor calculated from several registers."""

    entity_description: AuxCalculatedSensorDescription

    @property
    def registers(self) -> tuple[int, ...]:
        """Return the registers the entity needs."""
        return self.entity_description.registers

    @property
    def available(self) -> bool:
        """Return whether the value can be calculated."""
        return super().available and self.native_value is not None

    @property
    def native_value(self) -> float | None:
        """Return the calculated value."""
        return self.calculate()

    def calculate(self) -> float | None:
        """Return the value calculated from the registers, None when unknown."""
        values = [self.signed(register) for register in self.registers]
        if None in values:
            return None
        return self.entity_description.calculate(*values)


class AuxDailyEnergySensor(AuxCalculatedSensor, RestoreSensor):
    """Energy delivered since midnight, the calculated power summed over time.

    Negative power (cooling, defrosting) is not subtracted. The time when the unit
    was offline or Home Assistant did not run is not counted, the power is unknown.
    """

    entity_description: AuxDailyEnergySensorDescription

    def __init__(
        self,
        coordinator: AuxCoordinator,
        description: AuxDailyEnergySensorDescription,
        platform: str,
    ) -> None:
        """Initialize the entity."""
        super().__init__(coordinator, description, platform)
        self._energy = 0.0  # kWh
        self._day: date = dt_util.now().date()
        self._power: float | None = None  # kW, at the time below
        self._time = 0.0

    @property
    def available(self) -> bool:
        """Return True, the energy is known also when the unit is offline."""
        return True

    @property
    def native_value(self) -> float:
        """Return the energy."""
        return round(self._energy, 2)

    async def async_added_to_hass(self) -> None:
        """Restore the energy of today and start counting."""
        await super().async_added_to_hass()
        await self._async_restore()
        self._measure()
        self.async_on_remove(
            async_track_time_change(
                self.hass, self._handle_midnight, hour=0, minute=0, second=0
            )
        )

    async def _async_restore(self) -> None:
        """Restore the energy if it was stored today."""
        state = await self.async_get_last_state()
        if state is None or dt_util.as_local(state.last_updated).date() != self._day:
            return
        data = await self.async_get_last_sensor_data()
        if data is not None and isinstance(data.native_value, (int, float)):
            self._energy = float(data.native_value)

    @callback
    def _handle_coordinator_update(self) -> None:
        """Add the energy delivered since the last update."""
        self._measure()
        super()._handle_coordinator_update()

    @callback
    def _handle_midnight(self, now: datetime) -> None:
        """Start a new day also when there are no updates."""
        self._measure()
        self.async_write_ha_state()

    def _current_power(self) -> float | None:
        """Return the power to be counted in kW."""
        power = self.calculate()
        return None if power is None else max(power, 0)

    @callback
    def _measure(self) -> None:
        """Add the energy since the last measurement, or start a new day."""
        now = self.hass.loop.time()
        power = self._current_power()
        if (today := dt_util.now().date()) != self._day:
            self._day = today
            self._energy = 0.0
        elif power is not None and self._power is not None:
            self._energy += (self._power + power) / 2 * (now - self._time) / 3600
        self._power, self._time = power, now


class AuxDailyCopSensor(AuxDailyEnergySensor):
    """Coefficient of performance of heating or cooling since midnight.

    The unit counts the electricity in whole kWh and resets it by its own clock,
    which can be more than an hour off. Therefore the steps of its counter are
    counted here since midnight, the same time as the energy. The COP is calculated
    at each step: only then the consumption is known exactly.

    The heat taken back from the water by defrosting is subtracted. The consumption
    of a stopped unit belongs to what the unit was doing before.

    The history of the sensor does not show the final COP of each day, therefore it
    is also stored as a statistic hvac_aux:hvac_aux_<n>_<statistic>, one value a day.
    """

    entity_description: AuxDailyCopSensorDescription

    _consumption = 0  # kWh
    _counter: int | None = None  # last value of the register
    _activity: int | None = None  # the last one except for a stopped unit
    _cop: float = 0

    @property
    def native_value(self) -> float:
        """Return the COP, 0 before the first kWh of the day.

        An unknown state would look like an error to the user.
        """
        return self._cop

    @property
    def extra_restore_state_data(self) -> ExtraStoredData:
        """Return the values needed to continue after a restart."""
        return RestoredExtraData(
            {
                "day": self._day.isoformat(),
                "energy": self._energy,
                "consumption": self._consumption,
                "counter": self._counter,
                "activity": self._activity,
                "cop": self._cop,
            }
        )

    async def _async_restore(self) -> None:
        """Restore the values if they were stored today.

        The time of the last state does not tell it: the COP stays 0 for days when
        the unit does not run, and until the first kWh of the day.
        """
        if (extra := await self.async_get_last_extra_data()) is None:
            return
        data = extra.as_dict()
        if data.get("day") != self._day.isoformat():
            return
        self._energy = data["energy"]
        self._consumption = data["consumption"]
        self._counter = data["counter"]
        self._activity = data["activity"]
        self._cop = data["cop"]

    def _current_power(self) -> float | None:
        """Return the power in kW, negative while defrosting."""
        return self.calculate()

    @callback
    def _store_statistic(self) -> None:
        """Store the COP of the day; the last one of the day is the final one."""
        if "recorder" not in self.hass.config.components:
            return
        entry = self.coordinator.config_entry
        statistic = self.entity_description.statistic
        label = statistic.replace("_cop", " COP")
        async_add_external_statistics(
            self.hass,
            StatisticMetaData(
                mean_type=StatisticMeanType.ARITHMETIC,
                has_sum=False,
                name=f"{entry.title} {label}",
                source=DOMAIN,
                statistic_id=f"{DOMAIN}:{entry.unique_id}_{statistic}",
                unit_class=None,
                unit_of_measurement=None,
            ),
            [
                StatisticData(
                    start=dt_util.start_of_local_day(self._day),
                    mean=self._cop,
                    min=self._cop,
                    max=self._cop,
                )
            ],
        )

    @callback
    def _measure(self) -> None:
        """Add the energy and calculate the COP when the consumption grows."""
        day = self._day
        super()._measure()
        description = self.entity_description
        counter = self.signed(description.consumption_register)
        self._activity = self.signed(description.activity_register) or self._activity
        if self._day != day:
            self._consumption = 0
            self._cop = 0
        elif (
            counter is not None
            and self._counter is not None
            and counter > self._counter
            and self._activity in description.activities
        ):
            # One step only: more of them were made while the heat was not measured
            self._consumption += 1
            self._cop = max(round(self._energy / self._consumption, 2), 0)
            if self._cop:
                self._store_statistic()
        if counter is not None:
            self._counter = counter


class AuxDailyConsumptionSensor(AuxEntity, RestoreSensor):
    """Electricity consumed since midnight in whole kWh.

    The unit resets its counter by its own clock, which can be more than an hour
    off. Therefore the steps of the counter are added here since midnight.
    """

    entity_description: AuxDailyConsumptionSensorDescription

    _energy: int | None = None  # kWh, None before the first value
    _counter: int | None = None  # last value of the register
    _before_reset: int | None = None  # value lost by the last reset

    def __init__(
        self,
        coordinator: AuxCoordinator,
        description: AuxDailyConsumptionSensorDescription,
        platform: str,
    ) -> None:
        """Initialize the entity."""
        super().__init__(coordinator, description, platform)
        self._day: date = dt_util.now().date()

    @property
    def available(self) -> bool:
        """Return True, the energy is known also when the unit is offline."""
        return True

    @property
    def native_value(self) -> int:
        """Return the energy."""
        return self._energy or 0

    @property
    def extra_restore_state_data(self) -> ExtraStoredData:
        """Return the values needed to continue after a restart."""
        return RestoredExtraData(
            {
                "day": self._day.isoformat(),
                "energy": self._energy,
                "counter": self._counter,
                "before_reset": self._before_reset,
            }
        )

    async def async_added_to_hass(self) -> None:
        """Restore the energy of today and start counting."""
        await super().async_added_to_hass()
        extra = await self.async_get_last_extra_data()
        # Older versions did not store the day
        if extra is not None and "day" in (data := extra.as_dict()):
            if data["day"] == self._day.isoformat():
                self._energy = data["energy"]
                self._counter = data["counter"]
                self._before_reset = data["before_reset"]
            else:
                self._energy = 0
        self._measure()
        self.async_on_remove(
            async_track_time_change(
                self.hass, self._handle_midnight, hour=0, minute=0, second=0
            )
        )

    @callback
    def _handle_coordinator_update(self) -> None:
        """Add the energy consumed since the last update."""
        self._measure()
        super()._handle_coordinator_update()

    @callback
    def _handle_midnight(self, now: datetime) -> None:
        """Start a new day also when there are no updates."""
        self._measure()
        self.async_write_ha_state()

    @callback
    def _measure(self) -> None:
        """Add the growth of the counter, or start a new day."""
        counter = self.raw
        if (today := dt_util.now().date()) != self._day:
            self._day = today
            self._energy = 0
            # What was consumed before midnight is not known when offline
            self._counter = counter
            return
        if counter is None:
            return
        last, self._counter = self._counter, counter
        if self._energy is None:
            # The first start: the counter of the unit is the best estimate
            self._energy = counter
        elif last is None or counter == last:
            return
        elif counter < last:
            self._before_reset = last
            self._energy += counter
        else:
            before, self._before_reset = self._before_reset, None
            if before is not None and counter >= before and counter - last > 1:
                # Not a reset, the counter only showed a wrong value for a while
                last += before
            self._energy = max(self._energy + counter - last, 0)


class AuxClockSensor(AuxEntity, RestoreSensor):
    """Deviation of the clock of the unit in minutes, positive when it is fast.

    The clock cannot be read. But the unit resets its counter of the electricity
    consumed today at its midnight, and that moment is seen when it is not 0.
    """

    entity_description: AuxClockSensorDescription

    _deviation: int | None = None
    _measured: str | None = None
    _counter: int | None = None  # last value of the register, None after a gap
    # Values before the last reset: the counter, the deviation and its time
    _before_reset: tuple[int, int | None, str | None] | None = None

    @property
    def registers(self) -> tuple[int, ...]:
        """Return the registers the entity needs."""
        return (self.entity_description.counter_register,)

    @property
    def available(self) -> bool:
        """Return True, the last deviation is known also when the unit is offline."""
        return True

    @property
    def native_value(self) -> int | None:
        """Return the deviation, None until the first reset was seen."""
        return self._deviation

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return when the deviation was measured."""
        return {ATTR_LAST_MEASURED: self._measured}

    @property
    def extra_restore_state_data(self) -> ExtraStoredData:
        """Return the values to be shown after a restart."""
        return RestoredExtraData(
            {"deviation": self._deviation, "measured": self._measured}
        )

    async def async_added_to_hass(self) -> None:
        """Restore the last deviation."""
        await super().async_added_to_hass()
        if (extra := await self.async_get_last_extra_data()) is not None:
            data = extra.as_dict()
            self._deviation = data["deviation"]
            self._measured = data["measured"]
        self._measure()

    @callback
    def _handle_coordinator_update(self) -> None:
        """Look for a reset of the counter."""
        self._measure()
        super()._handle_coordinator_update()

    @callback
    def _measure(self) -> None:
        """Calculate the deviation when the counter was reset right now."""
        counter = self.signed(self.entity_description.counter_register)
        last, self._counter = self._counter, counter
        if counter is None or last is None or counter == last:
            return
        if counter == 0:
            self._before_reset = (last, self._deviation, self._measured)
            now = dt_util.now()
            minutes = now.hour * 60 + now.minute + now.second / 60
            # A reset before midnight means that the clock is fast
            self._deviation = round(1440 - minutes if minutes > 720 else -minutes)
            self._measured = now.isoformat(timespec="seconds")
        elif self._before_reset is not None:
            before, deviation, measured = self._before_reset
            self._before_reset = None
            if last == 0 and counter >= before and counter > 1:
                # Not a reset, the counter only showed a wrong value for a while
                self._deviation, self._measured = deviation, measured


class AuxCommunicationSensor(AuxEntity, SensorEntity):
    """Whether the unit communicates: 1 online, 0 offline."""

    @property
    def available(self) -> bool:
        """Return True, the status is known also when the unit is offline."""
        return True

    @property
    def native_value(self) -> str:
        """Return the status."""
        return ONLINE if self.coordinator.online else OFFLINE
