<!--
Integration for AUX HVAC Devices
Author: Jozef Moravcik
email: jozef.moravcik@moravcik.eu
-->

# ♨️ HVAC AUX - AUX Heat Pump Integration for Home Assistant
## Local monitoring and control of AUX heat pumps over Modbus

[![Version](https://img.shields.io/badge/version-1.1.0-blue.svg)](https://github.com/jozef-moravcik-homeassistant/hvac-aux/releases)
[![HACS](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://github.com/hacs/integration)
[![License](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

---

<p align="center">
  <img src="docs/images/banner.png" width="850" alt="AUX heat pumps for Home Assistant">
</p>

## 📋 Introduction

**HVAC AUX** is a Home Assistant custom integration for **monitoring, control and configuration of AUX heat pumps**. It connects directly to the Modbus line of the unit and makes the whole heat pump available in Home Assistant: its operating data, its control and its service settings.

On top of the data provided by the unit, the integration calculates the energy data that the unit itself does not offer over Modbus, such as the heating and cooling power, the energy produced and the COP.

### ✨ Key Features

- 🏠 **100 % local communication** – The integration communicates with the device exclusively over the local Modbus line. No cloud and no account are needed.
- 📡 **Complete monitoring** – Up to 56 sensors (depending on the model) are read from the AUX device at regular intervals, from the operating state through temperatures to error messages.
- 🎛️ **Control and configuration** – The heat pump can be controlled and fully configured from Home Assistant, with 43 adjustable settings. Every change is verified by reading it back from the device.
- ⚡ **Energy data** – The integration calculates energy data that AUX devices do not provide over Modbus from the source data of the unit, including the daily COP of heating and cooling.
- 🩺 **Connection monitoring** – The connection is checked continuously. During an outage, reading is suspended until the device responds again, so the Modbus line is not overloaded and the log is not flooded with errors.
- 🔌 **Flexible connection** – USB, TCP, UDP, or a Modbus hub already defined in Home Assistant and shared with other devices.
- 🚀 **Planned extension** – This version supports AUX heat pumps. Support for AUX air conditioners is planned for future versions.
- 🌍 **10 languages** – English, Slovak, Czech, Polish, Ukrainian, German, French, Romanian, Spanish and Italian.

---

## 📑 Table of Contents

1. [Supported Devices](#-supported-devices)
2. [Installation](#-installation)
   - [Via Marketplace](#via-marketplace-recommended)
   - [Manual Installation](#manual-installation)
   - [Adding Devices](#adding-devices)
3. [Configuration](#-configuration)
   - [Basic Settings](#basic-settings)
   - [Modbus Connection](#modbus-connection)
   - [Communication](#communication)
4. [Entities](#-entities)
   - [Control](#control)
   - [Sensors](#sensors)
   - [Settings](#settings)
   - [Entity IDs](#entity-ids)
   - [Attributes](#attributes)
   - [Locking of a setting during a write](#locking-of-a-setting-during-a-write)
5. [Energy Data and COP](#-energy-data-and-cop)
6. [Operating Modes](#-operating-modes)
7. [Connection Outage](#-connection-outage)
8. [Troubleshooting](#-troubleshooting)
9. [Support](#-support)

---

## 🧩 Supported Devices

| Model |
|-------|
| **ACHP-H04/4R3HA** (Heat Pump 4kW, split) |
| **ACHP-H06/4R3HA** (Heat Pump 6kW, split) |
| **ACHP-H08/4R3HA** (Heat Pump 8kW, split) |
| **ACHP-H10/4R3HA** (Heat Pump 10kW, split) |
| **ACHP-H12/5R3HA** (Heat Pump 12kW, split) |
| **ACHP-H14/5R3HA** (Heat Pump 14kW, split) |
| **ACHP-H16/5R3HA** (Heat Pump 16kW, split) |

You can add any number of devices. The default Modbus Device ID of all models is **128**.

> ℹ️ Some models do not provide certain data. The list of entities is therefore adapted automatically to the selected model of the heat pump.

> ℹ️ Support for AUX air conditioners is planned for future versions.

---

## 🔧 Installation

> ℹ️ **Requirements:** Home Assistant **2026.12.0** or newer and a Modbus connection to the heat pump (an RS485 converter to USB or Ethernet).

### Via Marketplace (Recommended)

1. Open **Marketplace** (HACS) in your Home Assistant
2. Search **HVAC AUX** and click the **Download** button
#### If you can't find HVAC AUX in Marketplace, follow next steps ####
3. Click the **3 dots** menu in the top right corner in **Marketplace**
4. Select **Custom repositories**
5. Add repository URL: `https://github.com/jozef-moravcik-homeassistant/hvac-aux`
6. Category: **Integration**
7. Click **Download**
8. Restart Home Assistant

### Manual Installation

1. Download the integration from [GitHub](https://github.com/jozef-moravcik-homeassistant/hvac-aux)
2. Copy the `hvac_aux` folder to your `custom_components` directory:
   ```
   config/
   └── custom_components/
       └── hvac_aux/
           ├── __init__.py
           ├── manifest.json
           ├── config_flow.py
           └── ...
   ```
3. Restart Home Assistant

### Adding Devices

1. Go to **Settings** → **Devices & Services**
2. Click **+ Add Integration** and search for **HVAC AUX**
3. Follow the steps described in [Configuration](#-configuration)

![HVAC AUX integration page](docs/images/integration_page.png)

![HVAC AUX device info](docs/images/device_info.png)

All parameters except the device name can be changed later with the **Configure** button (⚙️) of the device.

---

## 🧰 Configuration

### Basic Settings

![Configuration: AUX device](docs/images/config_device.png)

| Parameter | Default | Description |
|-----------|---------|-------------|
| **Device name** | AUX Heat Pump | Name of the device in Home Assistant |
| **Model** | ACHP-H16/5R3HA (Heat Pump 16kW, split) | Model of the heat pump, see the list below |
| **Modbus Device ID** | 128 | Modbus address of the heat pump (1-254) |

The parameter **Model** offers all supported heat pumps:

![Configuration: list of models](docs/images/config_device_models.png)

### Modbus Connection

![Configuration: Modbus connection](docs/images/config_modbus_connection_type.png)

| Connection | Description |
|------------|-------------|
| **Existing Modbus Node** | A hub of the Home Assistant **Modbus** integration (defined in YAML). Use it when other Modbus devices on the same line are defined in YAML. |
| **USB Port** | USB/RS485 converter connected directly to the Home Assistant host |
| **TCP Server** | Ethernet/RS485 converter or gateway, over TCP |
| **UDP Server** | Ethernet/RS485 converter or gateway, over UDP (the gateway must convert Modbus to RTU itself) |

Several AUX units, or other integrations that use the shared connections of Home Assistant, can use the same port or converter: enter the same connection parameters for each of them. Home Assistant opens a single connection and the devices take turns.

---

**Existing Modbus Node (shared HUB)**

![Configuration: Existing Modbus Node](docs/images/config_modbus_existing_node.png)

| Parameter | Description |
|-----------|-------------|
| **Modbus Node** | The `name:` of the hub in your Modbus YAML. The list shows all available hubs. |

---

**USB Port (serial)**

![Configuration: Modbus - USB port](docs/images/config_modbus_usb.png)

| Parameter | Default | Description |
|-----------|---------|-------------|
| **USB Port** | - | Serial port of the converter, e.g. `/dev/ttyUSB0` |
| **Baud Rate / Data Size / Stop Bits / Parity** | 9600 / 8 / 1 / Even | Parameters of the serial line. The defaults match the AUX heat pump. |
| **Delay in seconds** | 0 | Waiting time after the port is opened, before the first message |
| **Message Wait in milliseconds** | 100 | Pause between two Modbus messages |
| **Timeout in seconds** | 1 | How long to wait for the response (decimal values allowed) |

> 💡 A USB port can be opened by only one program at a time. If the same converter is also used by a hub of the Modbus integration (YAML), use **Existing Modbus Node** instead of **USB Port**.

---

**TCP Server / UDP Server**

![Configuration: Modbus - TCP server](docs/images/config_modbus_tcp.png)

| Parameter | Default | Description |
|-----------|---------|-------------|
| **IP Address / Hostname** | - | Address of the converter or gateway |
| **Port** | 502 | Port of the converter or gateway |
| **Message Wait in milliseconds** | 100 | Pause between two Modbus messages |
| **Timeout in seconds** | 1 | How long to wait for the response (decimal values allowed) |
| **RTU over TCP** | OFF | Only for TCP, see below |

The setting **RTU over TCP** must be the *opposite* of the conversion setting of the gateway:

| Gateway "Modbus TCP ⇄ RTU conversion" | Integration "RTU over TCP" | Result |
|---|---|---|
| ON (gateway converts) | **OFF** | ✅ works |
| OFF (transparent mode) | **ON** | ✅ works |
| ON | ON | ❌ |
| OFF | OFF | ❌ |

### Communication

![Configuration: Communication](docs/images/config_communication.png)

| Parameter | Default | Description |
|-----------|---------|-------------|
| **Interval [s]** | 5 | How often the operating data are read (5-60 s). The settings of the heat pump change rarely, so they are read once a minute. |
| **Number of write attempts** | 10 | How many times a write is repeated until the heat pump confirms the new value (5-100) |

The heat pump shows a new value only a few seconds after it was written. The integration therefore reads the changed register repeatedly and confirms the change as soon as the new value appears. Only if it does not appear within 8 seconds is the write repeated.

---

## 📊 Entities

The following pictures show an example dashboard in Home Assistant. They were taken with a heat pump simulator, so the values are only illustrative.

The code of each card is linked below its picture. To use it:

1. Open your dashboard, click **Edit** (✏️) and then **+ Add card** → **Manual**
2. Paste the content of the file and save the card

> ℹ️ The blue headers in the pictures are additional styling of the example dashboard and are not part of the code.

> 🔒 The cards with settings contain a `card_mod` section, which locks a row while its value is being written, see [Locking of a setting during a write](#locking-of-a-setting-during-a-write).

> 💡 The number in the entity IDs (`hvac_aux_1_...`) is the number of the device. Change it if you want to show another device.

### Control

![Card: Heat pump control](docs/images/card_control.png)

📄 Code of this card: [card_control.yaml](docs/card_control.yaml)

### Sensors

![Card: Heat pump sensors](docs/images/card_sensors.png)

📄 Code of this card: [card_sensors.yaml](docs/card_sensors.yaml)

> ℹ️ *Inverter input current* exists only for the 4 kW to 10 kW models. For the other models, delete it from the code of the card.

### Settings

> ⚠️ **Important:** These are the service settings of the heat pump and they influence its operation. Change them only if you know what they do; their meaning is described in the documentation of the heat pump.

**Domestic hot water (DHW)**

![Card: Settings - DHW mode](docs/images/card_settings_dhw.png)

📄 Code of this card: [card_settings_dhw.yaml](docs/card_settings_dhw.yaml)

**Heating**

![Card: Settings - Heating mode](docs/images/card_settings_heating.png)

📄 Code of this card: [card_settings_heating.yaml](docs/card_settings_heating.yaml)

**Cooling**

![Card: Settings - Cooling mode](docs/images/card_settings_cooling.png)

📄 Code of this card: [card_settings_cooling.yaml](docs/card_settings_cooling.yaml)

**Automatic mode**

![Card: Settings - Automatic mode](docs/images/card_settings_automatic.png)

📄 Code of this card: [card_settings_automatic.yaml](docs/card_settings_automatic.yaml)

**Other parameters**

![Card: Settings - Other parameters](docs/images/card_settings_other.png)

📄 Code of this card: [card_settings_other.yaml](docs/card_settings_other.yaml)

> ℹ️ The two circulation pump intervals are read only: the controller of the heat pump froze when they were written.

### Entity IDs

Entity IDs have the form `<platform>.hvac_aux_<number>_<key>`, e.g. `sensor.hvac_aux_1_outdoor_temperature`. They depend neither on the device name nor on the language, so automations and dashboards keep working when either is changed.

### Attributes

Besides their value, the entities have attributes. You can see them in **Developer tools** → **States** and use them in templates, automations and cards.

**Description of the entity**

| Attribute | Entities | Description |
|-----------|----------|-------------|
| `modbus_register_address` | All entities read from the heat pump | Address of the Modbus register |
| `service_code` | Those that have a code | Code used in the documentation and on the display of the heat pump |
| `access` | All entities read from the heat pump | `R` = read only, `W/R` = can be changed |
| `last_measured` | *Heat pump clock deviation* | When the deviation of the clock was last measured |

**State of a write**

| Attribute | Entities | Description |
|-----------|----------|-------------|
| `write_in_progress` | All that can be changed | `true` from the moment you change the value until the heat pump confirms it or all attempts fail. Meanwhile, another change of the entity is refused with an error message. |
| `write_cancellable` | Switch *ON/OFF* of the heat pump | `true` while the heat pump is being switched on. It can be switched off immediately, without waiting for the end of the write. |
| `setpoint_locked` | *Temperature setpoint* | `true` when the heat pump is switched off in the automatic mode. It accepts no target temperature then. |

Some settings depend on each other and are therefore locked together: while the operating mode is being changed, `write_in_progress` is also `true` for *Temperature setpoint*, *Enable heating* and *Enable cooling*. A change of any of these three locks the operating mode in the same way.

> ℹ️ The attributes about writing are not stored in the history of Home Assistant, so they do not enlarge the database.

### Locking of a setting during a write

It takes several seconds until the heat pump confirms a new value. The example cards use the attributes above to show this: the row being written is **greyed out and cannot be clicked** until the write is finished.

This requires [card-mod](https://github.com/thomasloven/lovelace-card-mod), which can be installed from HACS. Without it the cards work as well, but the rows are not locked; the integration itself still refuses another change of the same setting.

To use it in your own card of the type `entities`, add this section at the end of its code:

```yaml
card_mod:
  style: |
    /* Lock the row while its value is being written to the heat pump */
    {% for row in config.entities if row.entity is defined and state_attr(row.entity, 'write_in_progress') %}
    #states > *:nth-child({{ config.entities.index(row) + 1 }}) {
      pointer-events: none;
      opacity: 0.4;
    }
    {% endfor %}
```

The card [card_control.yaml](docs/card_control.yaml) contains an extended version:

- The switch *ON/OFF* stays clickable while the heat pump is being switched on (`write_cancellable`), so it can be switched off at once.
- The target temperature is locked, with an explanation below it, while the heat pump is switched off in the automatic mode (`setpoint_locked`).

---

## ⚡ Energy Data and COP

The heat pump provides only its electricity consumption of the day in whole kWh. The integration calculates the rest:

| Data | How it is calculated |
|------|----------------------|
| **Heating / cooling power** | From the water flow and the inlet and outlet water temperature |
| **Heating / cooling energy - daily** | The power summed over time since midnight |
| **Electricity consumption - daily** | Counted since midnight of Home Assistant, regardless of the clock of the heat pump |
| **COP - daily** | The energy divided by the electricity consumed, separately for heating and cooling. The heat taken back from the water by **defrosting is subtracted**. |

- The COP is updated with every whole kWh consumed, because the heat pump does not report smaller steps. It is 0 before the first kWh of the day.
- The daily values are kept over a restart of Home Assistant.
- Energy produced while Home Assistant is not running or the heat pump is offline is not counted.

### COP by day

The final COP of each day is stored in the long-term statistics, so it can be shown in a graph:

![Card: COP by day](docs/images/card_cop_by_day.png)

📄 Code of this card: [card_cop_by_day.yaml](docs/card_cop_by_day.yaml)

### Clock of the heat pump

> ⚠️ **Keep the clock of the heat pump set correctly.** It cannot be set over Modbus, only on the controller of the heat pump.

The heat pump resets its consumption counter at midnight by its own clock. The integration detects this moment and shows the difference in the sensor **Heat pump clock deviation** (in minutes, positive when the clock is fast). The value is unknown until the first reset is detected.

---

## 🔄 Operating Modes

- **Heating** and **Cooling** can be selected only when *Enable heating* or *Enable cooling* is on. The one that is in use cannot be disabled.
- A **separate target temperature** is remembered for heating, cooling and the automatic mode, and is restored when the mode is changed. Only a temperature that you have set or that was read from the heat pump is restored. When a mode is used for the first time, nothing is written: the heat pump keeps its own temperature, so check it and set the one you need.
- In the **automatic mode**, the heat pump itself decides between heating and cooling. It accepts a target temperature only while it is switched on and has made this decision.

---

## 📡 Connection Outage

When the heat pump stops responding (e.g. during a power outage):

1. **Communication status** changes to *Offline* and the entities read from the heat pump become unavailable.
2. Regular reading stops. Only one small request is sent every 5 seconds to find out whether the heat pump is back.
3. A single message is written to the log.
4. As soon as the heat pump responds, all data are read again automatically.

---

## 🩺 Troubleshooting

| Problem | Solution |
|---------|----------|
| **Communication status is Offline** | Check the wiring (A/B), the Modbus Device ID and the parameters of the line. With an Ethernet converter, check the setting *RTU over TCP*. |
| **"No Modbus nodes found"** | No hub is defined in the Modbus integration. Define one in YAML or choose another type of connection. |
| **"The device is already in use" / setup is retried** | Another device uses the same port or converter with different connection parameters. Set the same ones for both. |
| **"No free serial ports found"** | The USB converter is not connected, or Home Assistant does not see it. |
| **A setting cannot be changed** | The heat pump did not confirm the new value. Try again, or raise *Number of write attempts*. |
| **"The previous change is still being written to the unit"** | The same or a dependent setting is just being written. Wait a few seconds until the write is finished. |
| **A row of the card is greyed out** | Its value is being written, or it is the target temperature while the heat pump is off in the automatic mode, see [Attributes](#attributes). |
| **Daily COP is 0** | The heat pump has not consumed the first kWh of the day yet. |

For more details, use **Enable debug logging** and **Download diagnostics** on the page of the integration.

---

## 💬 Support

### 📧 Contact & Links

- **GitHub Repository**: [https://github.com/jozef-moravcik-homeassistant/hvac-aux](https://github.com/jozef-moravcik-homeassistant/hvac-aux)
- **Issues & Bug Reports**: [GitHub Issues](https://github.com/jozef-moravcik-homeassistant/hvac-aux/issues)
- **Author**: Jozef Moravcik
- **Email**: jozef.moravcik@moravcik.eu

### 🐛 Reporting Issues

When reporting issues, please include:
1. Home Assistant version
2. HVAC AUX integration version and the model of the heat pump
3. Type of the Modbus connection
4. Relevant log entries from Settings → System → Logs
5. Downloaded diagnostics of the integration
6. Steps to reproduce the issue

### ⭐ Support Me

If you find this integration useful, please consider:
- ⭐ **Star the repository** on GitHub
- 🐛 **Report bugs** or suggest features
- 📝 **Share your experience** with the community

---

## 📜 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

This is an unofficial integration. It is not affiliated with or endorsed by AUX.

---

<div align="center">

**[⬆ Back to Top](#️-hvac-aux---aux-heat-pump-integration-for-home-assistant)**

Made with ❤️ for the Home Assistant community

</div>
