# Integration for AUX HVAC Devices
# Author: Jozef Moravcik
# email: jozef.moravcik@moravcik.eu

"""AUX Heat Pump 10kW, the base of the 4kW, 6kW and 8kW models.

The same as 16kW, but it also measures the input current of the inverter. The 12kW
to 16kW models always report 0 there.
"""

from dataclasses import replace

from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.const import UnitOfElectricCurrent

from .heat_pump_16kw import HEAT_PUMP_16KW, SENSORS, _sensor

HEAT_PUMP_10KW = replace(
    HEAT_PUMP_16KW,
    name="ACHP-H10/4R3HA (Heat Pump 10kW, split)",
    sensors=(
        *SENSORS,
        _sensor(
            "inverter_input_current", 48, 0.1,
            device_class=SensorDeviceClass.CURRENT,
            native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
        ),
    ),
)
