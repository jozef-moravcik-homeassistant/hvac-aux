# Integration for AUX HVAC Devices
# Author: Jozef Moravcik
# email: jozef.moravcik@moravcik.eu

"""AUX Heat Pump 14kW: the same as 16kW except for the output power."""

from dataclasses import replace

from .heat_pump_16kw import HEAT_PUMP_16KW

HEAT_PUMP_14KW = replace(HEAT_PUMP_16KW, name="ACHP-H14/5R3HA (Heat Pump 14kW, split)")
