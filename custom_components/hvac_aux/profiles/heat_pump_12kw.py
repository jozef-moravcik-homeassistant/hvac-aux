# Integration for AUX HVAC Devices
# Author: Jozef Moravcik
# email: jozef.moravcik@moravcik.eu

"""AUX Heat Pump 12kW: the same as 16kW except for the output power."""

from dataclasses import replace

from .heat_pump_16kw import HEAT_PUMP_16KW

HEAT_PUMP_12KW = replace(HEAT_PUMP_16KW, name="ACHP-H12/5R3HA (Heat Pump 12kW, split)")
