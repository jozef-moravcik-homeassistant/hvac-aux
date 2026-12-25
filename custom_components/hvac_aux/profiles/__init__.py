# Integration for AUX HVAC Devices
# Author: Jozef Moravcik
# email: jozef.moravcik@moravcik.eu

"""Profiles of the supported models.

To add a model, create a module with a DeviceProfile and list it in PROFILES.
The key is stored in the configuration of devices and must never change.
"""

from .base import (
    AuxBinarySensorDescription,
    AuxCalculatedSensorDescription,
    AuxClockSensorDescription,
    AuxDailyConsumptionSensorDescription,
    AuxDailyCopSensorDescription,
    AuxDailyEnergySensorDescription,
    AuxNumberDescription,
    AuxSelectDescription,
    AuxSensorDescription,
    AuxSwitchDescription,
    DeviceProfile,
    RegisterBlock,
    SetpointMemoryDescription,
)
from .heat_pump_4kw import HEAT_PUMP_4KW
from .heat_pump_6kw import HEAT_PUMP_6KW
from .heat_pump_8kw import HEAT_PUMP_8KW
from .heat_pump_10kw import HEAT_PUMP_10KW
from .heat_pump_12kw import HEAT_PUMP_12KW
from .heat_pump_14kw import HEAT_PUMP_14KW
from .heat_pump_16kw import HEAT_PUMP_16KW

DEFAULT_MODEL = "heat_pump_16kw"
PROFILES: dict[str, DeviceProfile] = {
    "heat_pump_4kw": HEAT_PUMP_4KW,
    "heat_pump_6kw": HEAT_PUMP_6KW,
    "heat_pump_8kw": HEAT_PUMP_8KW,
    "heat_pump_10kw": HEAT_PUMP_10KW,
    "heat_pump_12kw": HEAT_PUMP_12KW,
    "heat_pump_14kw": HEAT_PUMP_14KW,
    DEFAULT_MODEL: HEAT_PUMP_16KW,
}

__all__ = [
    "DEFAULT_MODEL",
    "PROFILES",
    "AuxBinarySensorDescription",
    "AuxCalculatedSensorDescription",
    "AuxClockSensorDescription",
    "AuxDailyConsumptionSensorDescription",
    "AuxDailyCopSensorDescription",
    "AuxDailyEnergySensorDescription",
    "AuxNumberDescription",
    "AuxSelectDescription",
    "AuxSensorDescription",
    "AuxSwitchDescription",
    "DeviceProfile",
    "RegisterBlock",
    "SetpointMemoryDescription",
]
