# Integration for AUX HVAC Devices
# Author: Jozef Moravcik
# email: jozef.moravcik@moravcik.eu

"""AUX Heat Pump 16kW, the base of the 12kW and 14kW models."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from homeassistant.components.binary_sensor import BinarySensorDeviceClass
from homeassistant.components.number import NumberDeviceClass, NumberMode
from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass
from homeassistant.const import (
    PERCENTAGE,
    REVOLUTIONS_PER_MINUTE,
    EntityCategory,
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfEnergy,
    UnitOfFrequency,
    UnitOfPower,
    UnitOfPressure,
    UnitOfTemperature,
    UnitOfTime,
    UnitOfVolumeFlowRate,
)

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

REG_POWER = 0
REG_MODE = 1
REG_SETPOINT = 2
REG_RATED_POWER = 40  # followed by the operating mode of the outdoor unit
REG_CONTROLLER_SOFTWARE = 90
MODE_AUTO = 0
MODE_COOLING = 1
MODE_HEATING = 4
REG_ODU_MODE = 41
ODU_COOLING, ODU_HEATING, ODU_DHW = 1, 2, 3

# Disconnected temperature probes report -99.9 °C
MIN_TEMPERATURE = -60

ODU_MODES = {0: "stop", 1: "cooling", 2: "heating", 3: "dhw"}
EMISSIONS = {1: "radiators", 2: "floor_heating", 3: "fan_coil_unit"}

# Error codes from the manuals "R32 Split Type - Air to water Heat Pump" (08/2022
# and 2023-05-25), part 12; they describe 0x32 differently, both meanings are used.
# H on the display is sent as B and J as D: H4 is 0xB4, J2 is 0xD2.
IDU_ERRORS = {
    0x00: "no_error",
    0x7D: "expansion_board_communication",
    0x7E: "floor_heating_inlet_sensor",
    0x7F: "solar_sensor",
    0x93: "final_outlet_sensor",
    0x94: "inlet_sensor",
    0x95: "outlet_sensor",
    0x96: "water_tank_sensor",
    0x97: "anti_freezing_low_pressure",
    0x98: "flow_switch_early_closing",
    0xA3: "refrigerant_liquid_sensor",
    0xA4: "refrigerant_gas_sensor",
    0xA5: "water_pump",
    0xA7: "water_flow",
    0xA8: "eeprom",
    0xA9: "outdoor_unit_communication",
    0xAA: "controller_communication",
    0xAF: "electric_heating_overheat",
}
ODU_ERRORS = {
    0x00: "no_error",
    0x0D: "forced_operation",
    0x31: "module_protection",
    0x32: "driver_hardware",
    0x33: "driver_software_protection",
    0x35: "overcurrent",
    0x36: "ac_voltage",
    0x37: "module_temperature_sensor",
    0x39: "module_overheat",
    0x3B: "fan",
    0x3E: "compressor_start",
    0x3F: "pfc",
    0xB1: "high_pressure_switch",
    0xB4: "low_pressure",
    0xC1: "outdoor_temperature_sensor",
    0xC2: "defrost_sensor",
    0xC3: "discharge_sensor",
    0xC6: "suction_sensor",
    0xD2: "indoor_unit_communication",
    0xD3: "driver_communication",
    0xD4: "fan_driver_communication",
    0xD5: "unit_count",
    0xD7: "eeprom",
    0xDB: "forced_operation",
    0xE1: "four_way_valve",
    0xE3: "discharge_temperature_high",
    0xF1: "high_pressure_sensor",
    0xF3: "high_pressure",
    0xFB: "discharge_temperature_low",
}


def _setpoint_limits(registers: Mapping[int, int]) -> tuple[float, float]:
    """Limits of the operating mode; in auto of what the unit has decided for."""
    limits = {MODE_COOLING: (5, 25), MODE_HEATING: (25, 65)}
    return limits.get(registers.get(REG_MODE), (5, 65))


def _error_code(raw: int) -> str:
    return f"0x{raw & 0xFFFF:02X} ({raw})"


def _error(errors: Mapping[int, str]):
    """Meaning of an error code, or the code itself when it is not documented."""
    return lambda raw: errors.get(raw) or f"Error Code: {_error_code(raw)}"


def _software(base: int):
    """Version of the software; the controller counts minor versions differently."""
    return lambda raw: f"0x{raw & 0xFFFF:02X} (V{raw // base}.{raw % base})"


def _heating_power(
    dhw_valve: int, valve: int, flow: int, inlet: int, outlet: int
) -> float | None:
    """Heat delivered to the water in kW, negative while cooling or defrosting.

    Valve MV2 is open while the unit heats or cools, MV1_1 while it heats domestic
    hot water. The circulation pump runs also without them, as a frost protection,
    and then the unit delivers no heat.
    """
    if 1 not in (dhw_valve, valve):
        return 0
    t_in, t_out = inlet * 0.1, outlet * 0.1
    if t_in < MIN_TEMPERATURE or t_out < MIN_TEMPERATURE:
        return None
    if flow <= 0 or t_in <= 0 or t_out <= 0:
        return 0
    average = (t_in + t_out) / 2
    # Specific heat capacity of water in J/(kg*K), 1 m3 is taken as 1000 kg
    capacity = 4217.6 - 3.4159 * average + 0.03847 * average**2
    return round(flow * 0.01 * (t_out - t_in) * capacity / 3600, 2)


def _net_heating_power(activity: int, *values: int) -> float | None:
    """Heat in kW for the COP: negative while defrosting, without cooling."""
    if activity == ODU_COOLING:
        return 0
    power = _heating_power(*values)
    if power is None or activity:
        return power
    return max(power, 0)  # stopped: the cold left after cooling is not a loss


def _cooling_power(activity: int, *values: int) -> float | None:
    """Heat taken from the water in kW while the unit is cooling, otherwise 0."""
    if activity != ODU_COOLING:
        return 0
    power = _heating_power(*values)
    return -power if power else power


def _sensor(key: str, register: int, scale: float = 1, **kwargs: Any):
    kwargs.setdefault("state_class", SensorStateClass.MEASUREMENT)
    return AuxSensorDescription(key=key, register=register, scale=scale, **kwargs)


def _temperature(key: str, register: int):
    return _sensor(
        key,
        register,
        0.1,
        minimum=MIN_TEMPERATURE,
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=1,
    )


def _text(key: str, register: int, convert):
    return AuxSensorDescription(
        key=key,
        register=register,
        convert=convert,
        entity_category=EntityCategory.DIAGNOSTIC,
    )


def _running(key: str, register: int):
    return AuxBinarySensorDescription(
        key=key, register=register, device_class=BinarySensorDeviceClass.RUNNING
    )


def _valve(key: str, register: int):
    return AuxBinarySensorDescription(
        key=key, register=register, device_class=BinarySensorDeviceClass.OPENING
    )


def _switch(key: str, register: int, **kwargs: Any):
    return AuxSwitchDescription(
        key=key, register=register, entity_category=EntityCategory.CONFIG, **kwargs
    )


def _emission(key: str, register: int):
    return AuxSelectDescription(
        key=key,
        register=register,
        values=EMISSIONS,
        options=list(EMISSIONS.values()),
        entity_category=EntityCategory.CONFIG,
    )


def _number(key: str, register: int, low: float, high: float, **kwargs: Any):
    return AuxNumberDescription(
        key=key,
        register=register,
        native_min_value=low,
        native_max_value=high,
        native_step=kwargs.get("scale", 1),
        mode=NumberMode.BOX,
        entity_category=EntityCategory.CONFIG,
        **kwargs,
    )


def _degrees(key: str, register: int, low: float, high: float):
    return _number(
        key,
        register,
        low,
        high,
        device_class=NumberDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
    )


def _hysteresis(key: str, register: int):
    return _number(
        key,
        register,
        2,
        10,
        device_class=NumberDeviceClass.TEMPERATURE_DELTA,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
    )


def _minutes(key: str, register: int, low: float, high: float, scale: float = 1):
    return _number(
        key,
        register,
        low,
        high,
        scale=scale,
        device_class=NumberDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
    )


SENSORS = (
    _sensor(
        "power_of_outdoor_unit", 40, 0.1,
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.KILO_WATT,
    ),
    AuxSensorDescription(
        key="outdoor_unit_operating_mode",
        register=REG_ODU_MODE,
        device_class=SensorDeviceClass.ENUM,
        options=list(ODU_MODES.values()),
        convert=ODU_MODES.get,
    ),
    _sensor(
        "compressor_frequency", 42, 0.1,
        device_class=SensorDeviceClass.FREQUENCY,
        native_unit_of_measurement=UnitOfFrequency.HERTZ,
    ),
    _sensor("fan_speed", 43, native_unit_of_measurement=REVOLUTIONS_PER_MINUTE),
    _sensor("expansion_valve", 44),
    _sensor(
        "compressor_current", 45, 0.1,
        device_class=SensorDeviceClass.CURRENT,
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
    ),
    _sensor(
        "target_frequency", 46, 0.1,
        device_class=SensorDeviceClass.FREQUENCY,
        native_unit_of_measurement=UnitOfFrequency.HERTZ,
    ),
    _sensor(
        "dc_bus_voltage", 47,
        device_class=SensorDeviceClass.VOLTAGE,
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
    ),
    _sensor(
        "inverter_input_current", 48, 0.1,
        device_class=SensorDeviceClass.CURRENT,
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
    ),
    _temperature("inverter_module_temperature", 49),
    _temperature("suction_temperature", 50),
    _temperature("discharge_temperature", 51),
    _temperature("outdoor_exchanger_temperature", 52),
    _temperature("outdoor_temperature", 53),
    _sensor(
        "compressor_pressure", 54, 0.01,
        device_class=SensorDeviceClass.PRESSURE,
        native_unit_of_measurement=UnitOfPressure.BAR,
        suggested_display_precision=2,
    ),
    _temperature("two_b", 63),
    _temperature("plate_water_input_temperature", 64),
    _temperature("plate_water_output_temperature", 65),
    _temperature("water_tank_temperature", 66),
    _temperature("plate_fluid_output_temperature", 67),
    _temperature("plate_fluid_input_temperature", 68),
    _temperature("room_temperature", 69),
    _text("odu_error_code", 70, _error_code),
    _text("idu_error_code", 71, _error_code),
    _text("odu_error", 70, _error(ODU_ERRORS)),
    _text("idu_error", 71, _error(IDU_ERRORS)),
    _text("odu_software", 72, _software(16)),
    _text("idu_software", 73, _software(16)),
    _temperature("target_water_temperature", 81),
    _temperature("second_zone_target_water_temperature", 82),
    _temperature("buffer_tank_temperature", 83),
    _temperature("under_floor_heating_inlet_water_temperature", 84),
    _temperature("solar_temperature", 85),
    _sensor(
        "water_flow", 86, 0.01,
        device_class=SensorDeviceClass.VOLUME_FLOW_RATE,
        native_unit_of_measurement=UnitOfVolumeFlowRate.CUBIC_METERS_PER_HOUR,
        suggested_display_precision=2,
    ),
    _text("wired_controller_software", 90, _software(19)),
    # Writing of these two is not verified, therefore they are read only.
    _sensor(
        "t_pump_on", 296,
        state_class=None,
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    _sensor(
        "t_pump_off", 297,
        state_class=None,
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
)

# MV1_1, MV2, water flow, inlet, outlet B
HEATING_POWER_REGISTERS = (55, 57, 86, 64, 63)
NET_POWER_REGISTERS = (REG_ODU_MODE, *HEATING_POWER_REGISTERS)
REG_CONSUMPTION = 87  # today, in whole kWh; reset by the clock of the unit

CALCULATED_SENSORS = (
    AuxCalculatedSensorDescription(
        key="output_heating_power",
        registers=HEATING_POWER_REGISTERS,
        calculate=_heating_power,
        state_class=SensorStateClass.MEASUREMENT,
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.KILO_WATT,
        suggested_display_precision=1,
    ),
    AuxCalculatedSensorDescription(
        key="output_cooling_power",
        registers=NET_POWER_REGISTERS,
        calculate=_cooling_power,
        state_class=SensorStateClass.MEASUREMENT,
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.KILO_WATT,
        suggested_display_precision=1,
    ),
)

DAILY_CONSUMPTION_SENSORS = (
    AuxDailyConsumptionSensorDescription(
        key="total_power_consumption_daily",
        register=REG_CONSUMPTION,
        state_class=SensorStateClass.TOTAL_INCREASING,
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
    ),
)

CLOCK_SENSORS = (
    AuxClockSensorDescription(
        key="clock_deviation",
        counter_register=REG_CONSUMPTION,
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
)

DAILY_ENERGY_SENSORS = (
    AuxDailyEnergySensorDescription(
        key="output_heating_energy_daily",
        registers=HEATING_POWER_REGISTERS,
        calculate=_heating_power,
        state_class=SensorStateClass.TOTAL_INCREASING,
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=2,
    ),
    AuxDailyEnergySensorDescription(
        key="output_cooling_energy_daily",
        registers=NET_POWER_REGISTERS,
        calculate=_cooling_power,
        state_class=SensorStateClass.TOTAL_INCREASING,
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=2,
    ),
)

DAILY_COP_SENSORS = (
    AuxDailyCopSensorDescription(
        key="heating_cop_daily",
        registers=NET_POWER_REGISTERS,
        calculate=_net_heating_power,
        consumption_register=REG_CONSUMPTION,
        activity_register=REG_ODU_MODE,
        activities=frozenset({ODU_HEATING, ODU_DHW}),
        statistic="heating_cop",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
    ),
    AuxDailyCopSensorDescription(
        key="cooling_cop_daily",
        registers=NET_POWER_REGISTERS,
        calculate=_cooling_power,
        consumption_register=REG_CONSUMPTION,
        activity_register=REG_ODU_MODE,
        activities=frozenset({ODU_COOLING}),
        statistic="cooling_cop",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
    ),
)

BINARY_SENSORS = (
    _valve("magnetic_valve_1_1", 55),
    _valve("magnetic_valve_1_2", 56),
    _valve("magnetic_valve_2", 57),
    _running("internal_water_pump", 58),
    _running("external_water_pump", 59),
    _running("water_pump_for_dhw", 60),
    _running("pipe_backup_heater", 61),
    _running("tank_backup_heater", 62),
    _valve("magnetic_valve_3_1", 74),
    _valve("magnetic_valve_3_2", 75),
    _running("water_pump_s", 76),
    _running("water_pump_flh", 77),
    _running("plate_e_heater", 78),
    _running("et_e_heater", 79),
    _running("gas", 80),
    _running("defrost", 88),
    _running("chassis_heater", 89),
    _running("pipe_backup_heater_1", 101),
    _running("pipe_backup_heater_2", 102),
)

SWITCHES = (
    AuxSwitchDescription(key="on_off", register=REG_POWER, off_always=True),
    _switch("dhw_mode_on_off", 200),
    _switch("dhw_desinfect", 201),
    _switch("dhw_priority_on_off", 202),
    _switch("dhw_pump_on_off", 203),
    _switch(
        "cool_mode_on_off", 213,
        locked_on=(REG_MODE, MODE_COOLING, "cooling_in_use"),
    ),
    _switch(
        "heat_mode_on_off", 224,
        locked_on=(REG_MODE, MODE_HEATING, "heating_in_use"),
    ),
)

SELECTS = (
    AuxSelectDescription(
        key="indoor_unit_operating_mode",
        register=REG_MODE,
        values={MODE_AUTO: "auto", MODE_COOLING: "cooling", MODE_HEATING: "heating"},
        options=["auto", "cooling", "heating"],
        requires={"cooling": 213, "heating": 224},
    ),
    AuxSelectDescription(
        key="silent_mode",
        register=13,
        values={0: "off", 1: "type_1", 2: "type_2"},
        options=["off", "type_1", "type_2"],
    ),
    _emission("c_emission_1", 222),
    _emission("c_emission_2", 223),
    _emission("h_emission_1", 233),
    _emission("h_emission_2", 234),
)

NUMBERS = (
    AuxNumberDescription(
        key="temperature_setpoint",
        register=REG_SETPOINT,
        scale=0.1,
        native_min_value=5,
        native_max_value=65,
        native_step=0.5,
        limits=_setpoint_limits,
        device_class=NumberDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
    ),
    # Domestic hot water
    _degrees("tao_dhwmax", 204, 35, 43),
    _degrees("tao_dhwmin", 205, -25, 5),
    _degrees("twt_di", 206, 60, 70),
    _minutes("t_tbh_delay", 207, 0, 240),
    _minutes("t_di_hightemp", 208, 5, 60),
    _minutes("t_di_max", 209, 90, 300, 10),
    _minutes("t_dhwhp_restrict", 210, 10, 600, 10),
    _minutes("t_dhwhp_max", 211, 10, 600, 10),
    _minutes("dhw_pump_run_time", 212, 5, 120, 5),
    # Cooling
    _degrees("tao_cmax", 214, 30, 60),
    _degrees("tao_cmin", 215, -5, 25),
    _degrees("tsetac_c1", 216, 5, 25),
    _degrees("tsetac_c2", 217, 5, 25),
    _degrees("tao_c1", 218, -5, 46),
    _degrees("tao_c2", 219, -5, 46),
    _hysteresis("dtsc_off", 220),
    _hysteresis("dtsc_on", 221),
    # Heating
    _degrees("tao_hmax", 225, 20, 35),
    _degrees("tao_hmin", 226, -25, 15),
    _degrees("tsetac_h1", 227, 25, 60),
    _degrees("tsetac_h2", 228, 25, 60),
    _degrees("tao_h1", 229, -25, 35),
    _degrees("tao_h2", 230, -25, 35),
    _hysteresis("dtsh_off", 231),
    _hysteresis("dtsh_on", 232),
    # Automatic mode: cools above the first outdoor temperature, heats below the other
    _degrees("tao_autocmin", 235, 20, 35),
    _degrees("tao_autohmax", 236, 10, 17),
    # Others
    _number(
        "power_input_setting", 271, 10, 100,
        scale=10, zero_means=100, native_unit_of_measurement=PERCENTAGE,
    ),
    _degrees("tao_pump_on", 274, -25, 10),
)

# Codes used in the documentation and on the display of the unit
SERVICE_CODES = {
    0: "indoor unit (ON/OFF)",
    1: "indoor unit running mode",
    2: "indoor unit setting temperature",
    13: "SILENT MODE",
    40: "OUD CAP",
    41: "OUD OPERATE MODE",
    42: "COMP FREQUENCY",
    43: "FAN SPEED",
    44: "EXPANSION VALVE",
    45: "COMP CURRENT",
    46: "TARGET FREQUENCY",
    47: "DC BUS VOLTAGE",
    48: "INV INPUT CURRENT",
    49: "INV MODULE TEMP",
    50: "SUCTION TEMP",
    51: "DISCHARGE TEMP",
    52: "EXCHANGE TEMP",
    53: "OUTDOOR TEMP",
    54: "COMP PRESSURE",
    55: "MV1_1",
    56: "MV1_2",
    57: "MV2",
    58: "PUMP_I",
    59: "PUMP_O",
    60: "PUMP_D",
    61: "PIPE BACKUP HEATER",
    62: "TANK BACKUP HEATER",
    63: "Two_B",
    64: "PLATE W-IN TEMP",
    65: "PLATE W-OUT TEMP",
    66: "WATER TANK TEMP",
    67: "PLATE F-OUT TEMP",
    68: "PLATE F-IN TEMP",
    69: "ROOM TEMP",
    70: "ODU ERROR CODE",
    71: "IDU ERROR CODE",
    72: "ODU SOFTWARE",
    73: "IDU SOFTWARE",
    74: "MV3_1",
    75: "MV3_2",
    76: "PUMP_S",
    77: "PUMP_FLH",
    78: "PLATE E-HEATER",
    79: "ET E-HEATER",
    80: "GAS",
    81: "TARGET WATER TEMP",
    82: "SECOND ZONE TARGET WATER TEMP",
    83: "BUFFER TANK TEMP",
    84: "UNDER FLOOR HEATING INLET WATER TEMP",
    85: "SOLAR TEMP",
    86: "WATER FLOW",
    87: "TOTAL POWER CONSUM OF TODAY",
    88: "DEFROST",
    89: "CHASSIS HEATER",
    90: "Wired Controller Software",
    101: "PIPE BACKUP HEATER 1",
    102: "PIPE BACKUP HEATER 2",
    200: "DHW MODE",
    201: "DISINFECT",
    202: "DHW PRIORITY",
    203: "DHW PUMP",
    204: "Tao_DHWMAX",
    205: "Tao_DHWMIN",
    206: "Twt_DI",
    207: "t_TBH_DELAY",
    208: "t_DI_HIGHTEMP",
    209: "t_DI_MAX",
    210: "t_DHWHP_RESTRICT",
    211: "t_DHWHP_MAX",
    212: "DHW PUMP RUN TIME",
    213: "COOL MODE",
    214: "Tao_CMAX",
    215: "Tao_CMIN",
    216: "TsetAC_C1",
    217: "TsetAC_C2",
    218: "Tao_C1",
    219: "Tao_C2",
    220: "dTSC-OFF",
    221: "dTSC-ON",
    222: "ZONE1 C_EMISSION",
    223: "ZONE2 C_EMISSION",
    224: "HEAT MODE",
    225: "Tao_HMAX",
    226: "Tao_HMIN",
    227: "TsetAC_H1",
    228: "TsetAC_H2",
    229: "Tao_H1",
    230: "Tao_H2",
    231: "dTSH-OFF",
    232: "dTSH-ON",
    233: "ZONE1 H_EMISSION",
    234: "ZONE2 H_EMISSION",
    235: "Tao_AUTOCMIN",
    236: "Tao_AUTOHMAX",
    271: "POWER INPUT LIMITATION",
    274: "Tao_PUMP_ON",
    296: "t_PUMP_ON",
    297: "t_PUMP_OFF",
}

HEAT_PUMP_16KW = DeviceProfile(
    name="AUX Heat Pump 16kW",
    device_id=128,
    ping=RegisterBlock(REG_RATED_POWER, 2),
    # The controller starts about 30 s later than the outdoor unit
    alive_registers=(REG_RATED_POWER, REG_CONTROLLER_SOFTWARE),
    blocks=(
        RegisterBlock(40, 57),  # measured values
        RegisterBlock(0, 18),  # control
        RegisterBlock(101, 2),  # backup heaters
        RegisterBlock(200, 104, parameters=True),
        # 384-385 exist too, but no entity uses them
    ),
    sensors=SENSORS,
    calculated_sensors=CALCULATED_SENSORS,
    daily_consumption_sensors=DAILY_CONSUMPTION_SENSORS,
    clock_sensors=CLOCK_SENSORS,
    daily_energy_sensors=DAILY_ENERGY_SENSORS,
    daily_cop_sensors=DAILY_COP_SENSORS,
    binary_sensors=BINARY_SENSORS,
    switches=SWITCHES,
    selects=SELECTS,
    numbers=NUMBERS,
    write_groups=(
        frozenset({REG_MODE, 213, 224}),  # mode, cooling, heating enabled
        frozenset({REG_MODE, REG_SETPOINT}),
    ),
    setpoint_memory=SetpointMemoryDescription(
        mode_register=REG_MODE,
        setpoint_register=REG_SETPOINT,
        power_register=REG_POWER,
        activity_register=REG_ODU_MODE,
        auto_mode=MODE_AUTO,
        activities={1: MODE_COOLING, 2: MODE_HEATING},
    ),
    service_codes=SERVICE_CODES,
)
