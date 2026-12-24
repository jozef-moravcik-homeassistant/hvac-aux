# Integration for AUX HVAC Devices
# Author: Jozef Moravcik
# email: jozef.moravcik@moravcik.eu

"""Building blocks of a model profile."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

from homeassistant.components.binary_sensor import BinarySensorEntityDescription
from homeassistant.components.number import NumberEntityDescription
from homeassistant.components.select import SelectEntityDescription
from homeassistant.components.sensor import SensorEntityDescription
from homeassistant.components.switch import SwitchEntityDescription


@dataclass(frozen=True)
class RegisterBlock:
    """Uninterrupted range of holding registers read by one request (max. 125)."""

    address: int
    count: int
    parameters: bool = False  # rarely changing settings, read less often


@dataclass(frozen=True, kw_only=True)
class AuxSensorDescription(SensorEntityDescription):
    """Sensor: the register multiplied by scale, or converted by convert."""

    register: int
    scale: float = 1
    minimum: float | None = None  # a lower value means a disconnected probe
    convert: Callable[[int], str | float | None] | None = None

    def decode(self, raw: int) -> float | int | str | None:
        """Return the value of the signed register."""
        if self.convert is not None:
            return self.convert(raw)
        return raw if self.scale == 1 else round(raw * self.scale, 2)

    def is_valid(self, raw: int) -> bool:
        """Return whether the register holds a real value."""
        return self.minimum is None or raw * self.scale >= self.minimum


@dataclass(frozen=True, kw_only=True)
class AuxDailyConsumptionSensorDescription(SensorEntityDescription):
    """Electricity since midnight, counted from a counter of the unit in whole kWh."""

    register: int


@dataclass(frozen=True, kw_only=True)
class AuxClockSensorDescription(SensorEntityDescription):
    """Deviation of the clock of the unit in minutes, positive when it is fast."""

    counter_register: int  # a counter that the unit resets at its midnight


@dataclass(frozen=True, kw_only=True)
class AuxCalculatedSensorDescription(SensorEntityDescription):
    """Sensor calculated from several registers."""

    registers: tuple[int, ...]
    # Gets the signed registers in the order above, None means unavailable
    calculate: Callable[..., float | None]


@dataclass(frozen=True, kw_only=True)
class AuxDailyEnergySensorDescription(AuxCalculatedSensorDescription):
    """Energy in kWh since midnight; calculate returns the power in kW."""


@dataclass(frozen=True, kw_only=True)
class AuxDailyCopSensorDescription(AuxDailyEnergySensorDescription):
    """Energy since midnight divided by the electricity consumed since midnight."""

    consumption_register: int  # counter of the unit in whole kWh
    activity_register: int  # what the unit is doing now, 0 when it is stopped
    activities: frozenset[int]  # its values when the consumption belongs here
    statistic: str  # name of the statistic with the final value of each day


@dataclass(frozen=True, kw_only=True)
class AuxBinarySensorDescription(BinarySensorEntityDescription):
    """Binary sensor: on when the register is 1."""

    register: int


@dataclass(frozen=True, kw_only=True)
class AuxSwitchDescription(SwitchEntityDescription):
    """Switch: writes 1 or 0."""

    register: int
    # (register, value, translation key of the error): the switch cannot be
    # turned off while the register holds the value
    locked_on: tuple[int, int, str] | None = None
    # Turning off is never blocked by a write, it cancels turning on
    off_always: bool = False


@dataclass(frozen=True, kw_only=True)
class AuxSelectDescription(SelectEntityDescription):
    """Select: {value of the register: option}."""

    register: int
    values: Mapping[int, str]
    # {option: register that must not be 0}; the unit ignores the option otherwise
    requires: Mapping[str, int] = field(default_factory=dict)


@dataclass(frozen=True, kw_only=True)
class AuxNumberDescription(NumberEntityDescription):
    """Number: the register multiplied by scale."""

    register: int
    scale: float = 1
    zero_means: float | None = None  # value the unit stores as 0
    # Limits depending on other registers, instead of the fixed ones
    limits: Callable[[Mapping[int, int]], tuple[float, float]] | None = None

    def decode(self, raw: int) -> float:
        """Return the value of the signed register."""
        if raw == 0 and self.zero_means is not None:
            return self.zero_means
        return round(raw * self.scale, 2)

    def encode(self, value: float) -> int:
        """Return the register for a value."""
        if value == self.zero_means:
            return 0
        return round(value / self.scale)


@dataclass(frozen=True, kw_only=True)
class SetpointMemoryDescription:
    """Registers needed to remember the target temperature of each operating mode.

    In the automatic mode the unit decides itself between heating and cooling and
    accepts a target temperature only while it is switched on.
    """

    mode_register: int  # register of a select
    setpoint_register: int  # register of a number
    power_register: int
    activity_register: int  # what the unit is doing now
    auto_mode: int  # value of mode_register
    # {value of activity_register: the corresponding value of mode_register}
    activities: Mapping[int, int]


@dataclass(frozen=True, kw_only=True)
class DeviceProfile:
    """Everything that depends on the model."""

    name: str
    device_id: int  # default Modbus address
    # Small request finding out whether the unit is online
    ping: RegisterBlock
    # Never 0 while the unit runs. When the unit has no power, its bus may
    # still answer, but with zeros only.
    alive_registers: tuple[int, ...]
    # The unit is considered offline when the first block cannot be read. That
    # block has to contain all alive_registers.
    blocks: tuple[RegisterBlock, ...]
    sensors: tuple[AuxSensorDescription, ...] = ()
    calculated_sensors: tuple[AuxCalculatedSensorDescription, ...] = ()
    daily_consumption_sensors: tuple[AuxDailyConsumptionSensorDescription, ...] = ()
    clock_sensors: tuple[AuxClockSensorDescription, ...] = ()
    daily_energy_sensors: tuple[AuxDailyEnergySensorDescription, ...] = ()
    daily_cop_sensors: tuple[AuxDailyCopSensorDescription, ...] = ()
    binary_sensors: tuple[AuxBinarySensorDescription, ...] = ()
    switches: tuple[AuxSwitchDescription, ...] = ()
    selects: tuple[AuxSelectDescription, ...] = ()
    numbers: tuple[AuxNumberDescription, ...] = ()
    # Registers depending on each other: while one is written, all are locked
    write_groups: tuple[frozenset[int], ...] = ()
    setpoint_memory: SetpointMemoryDescription | None = None
    # {register: code used in the documentation and on the display of the unit}
    service_codes: Mapping[int, str] = field(default_factory=dict)
