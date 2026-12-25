# Integration for AUX HVAC Devices
# Author: Jozef Moravcik
# email: jozef.moravcik@moravcik.eu

"""AUX Heat Pump 8kW: the same as 10kW except for the output power."""

from dataclasses import replace

from .heat_pump_10kw import HEAT_PUMP_10KW

HEAT_PUMP_8KW = replace(
    HEAT_PUMP_10KW, name="ACHP-H08/4R3HA (Heat Pump 8kW, split)"
)
