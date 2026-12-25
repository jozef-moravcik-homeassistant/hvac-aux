# Integration for AUX HVAC Devices
# Author: Jozef Moravcik
# email: jozef.moravcik@moravcik.eu

"""AUX Heat Pump 6kW: the same as 10kW except for the output power."""

from dataclasses import replace

from .heat_pump_10kw import HEAT_PUMP_10KW

HEAT_PUMP_6KW = replace(
    HEAT_PUMP_10KW, name="ACHP-H06/4R3HA (Heat Pump 6kW, split)"
)
