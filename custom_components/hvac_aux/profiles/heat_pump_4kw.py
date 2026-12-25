# Integration for AUX HVAC Devices
# Author: Jozef Moravcik
# email: jozef.moravcik@moravcik.eu

"""AUX Heat Pump 4kW: the same as 10kW except for the output power."""

from dataclasses import replace

from .heat_pump_10kw import HEAT_PUMP_10KW

HEAT_PUMP_4KW = replace(
    HEAT_PUMP_10KW, name="ACHP-H04/4R3HA (Heat Pump 4kW, split)"
)
