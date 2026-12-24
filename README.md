<!--
Integration for AUX HVAC Devices
Author: Jozef Moravcik
email: jozef.moravcik@moravcik.eu
-->

<p align="center">
  <img src="https://raw.githubusercontent.com/jozef-moravcik-homeassistant/hvac-aux/main/custom_components/hvac_aux/brand/logo.png" alt="HVAC AUX" width="320">
</p>

<h1 align="center">HVAC AUX for Home Assistant</h1>

<p align="center">
  <b>Local monitoring and control of AUX heat pumps over Modbus.</b>
</p>

[![GitHub release](https://img.shields.io/github/release/jozef-moravcik-homeassistant/hvac-aux.svg)](https://github.com/jozef-moravcik-homeassistant/hvac-aux/releases)
[![License](https://img.shields.io/github/license/jozef-moravcik-homeassistant/hvac-aux.svg)](LICENSE)

## Features

- Runs locally over Modbus, no cloud and no account.
- Operating mode, target temperature, silent mode, domestic hot water, power limitation and the service parameters of the unit.
- Temperatures, water flow, compressor, valves, pumps, heaters, and error codes with their meaning.
- Heating and cooling power calculated from the water flow and temperatures, energy produced and electricity consumed since midnight.
- Daily COP of heating and cooling. The heat taken back by defrosting is subtracted.
- A separate target temperature is remembered for heating, cooling and the automatic mode.
- Every write is read back and repeated until the unit confirms it.
- When the unit has no power, only one small request is sent every 5 seconds until it is back.
- 10 languages: English, Slovak, Czech, Polish, Ukrainian, German, French, Romanian, Spanish and Italian.

## Supported models

| Model | Default Modbus Device ID |
|---|---|
| AUX Heat Pump 12kW | 128 |
| AUX Heat Pump 14kW | 128 |
| AUX Heat Pump 16kW | 128 |

All three models use the same registers.

## Requirements

- Home Assistant **2026.12** or newer.
- A Modbus RTU connection to the unit. The default line parameters are 9600 baud, 8 data bits, even parity, 1 stop bit.

## Installation

### Marketplace / HACS (custom repository)

1. Open **Marketplace** (or **HACS**) → menu (⋮) → **Custom repositories**.
2. Add `https://github.com/jozef-moravcik-homeassistant/hvac-aux` with type **Integration**.
3. Search for **HVAC AUX**, download it and restart Home Assistant.

### Manual

Copy the folder `custom_components/hvac_aux` into the `custom_components` folder of your configuration and restart Home Assistant.

## Configuration

**Settings → Devices & services → Add integration → HVAC AUX**. Everything except the name can be changed later with the **Configure** button.

| Connection | When to use it |
|---|---|
| Existing Modbus Node | The hub is already defined in `modbus:` in `configuration.yaml`. The right choice when other devices are on the same bus |
| USB Port | A USB to RS485 converter connected to Home Assistant |
| TCP Server / UDP Server | A network to RS485 converter. Enable *RTU over TCP/UDP* only if the converter works in the transparent mode |

*Interval* is how often the measured values are read (5 to 60 s); the parameters are read once a minute. *Number of write attempts* is how many times a write is repeated until the unit confirms it.

## Good to know

- **Entity IDs** are `<platform>.hvac_aux_<number of the device>_<key>`, independent of the language.
- **Operating mode**: cooling and heating can be selected only when *Enable cooling* or *Enable heating* is on.
- **Automatic mode**: the unit accepts a target temperature only while it is switched on and has decided between heating and cooling.
- **Set the clock of the heat pump correctly.** The unit resets its consumption counter by its own clock. The daily sensors compensate for that, and *Heat pump clock deviation* shows the difference (positive when the clock is fast). It is unknown until the first reset is seen. The clock cannot be set over Modbus.
- **COP** is updated with every whole kWh of consumption, as the unit does not report smaller steps. It is 0 before the first kWh of the day.
- **COP by days**: the final values are stored as the statistics `hvac_aux:hvac_aux_1_heating_cop` and `hvac_aux:hvac_aux_1_cooling_cop`:

```yaml
type: statistics-graph
title: Daily COP
chart_type: bar
period: day
days_to_show: 30
stat_types:
  - mean
entities:
  - entity: hvac_aux:hvac_aux_1_heating_cop
    name: Heating
  - entity: hvac_aux:hvac_aux_1_cooling_cop
    name: Cooling
```

- The two settings of the **circulation pump interval** are read only: the controller froze when they were written.

## Troubleshooting

*Communication status* shows whether the unit responds. For more details, turn on **Enable debug logging** on the page of the integration, and attach the downloaded **diagnostics** to an [issue](https://github.com/jozef-moravcik-homeassistant/hvac-aux/issues).

## Disclaimer

This is an unofficial integration, not affiliated with or endorsed by AUX. The service parameters influence the operation of the heat pump; change them only if you know what they do. The software is provided "as is", without warranty of any kind.

## License

[MIT](LICENSE)
