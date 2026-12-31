<!--
Integration for AUX HVAC Devices
Author: Jozef Moravcik
email: jozef.moravcik@moravcik.eu
-->

# Changelog

## 1.1.0

### Changed

- USB, TCP and UDP connections are opened by the Modbus integration of Home Assistant (`async_get_unit`), which shares one connection between all integrations that use the same port or converter. Configured devices keep their settings.
- The integration does not need its own Modbus library any more.

### Deprecated

- **Existing Modbus Node** (a hub defined in YAML) is no longer offered to new devices, because Home Assistant is ending access to these hubs in version 2027.10. Devices already configured this way keep working until then, and a repair issue explains how to change the connection.

### Removed

- RTU over UDP, 5 and 6 data bits and parity *Mark*, which the Modbus integration of Home Assistant does not support. A device with such a setting has to be reconfigured.

## 1.0.2

### Fixed

- The integration no longer writes a guessed target temperature to the heat pump. When no temperature was remembered for an operating mode yet, the middle of the range was written (45 °C for heating, 15 °C for cooling): after the first switch to that mode, and in the automatic mode also shortly after a new installation. Now only a temperature set by the user or read from the heat pump is written; if there is none, nothing is written and the one reported by the heat pump is remembered.

## 1.0.1

### Added

- Heat pump models 4 kW, 6 kW, 8 kW and 10 kW.
- The example cards grey out and lock a setting while its new value is being written to the heat pump (requires card-mod).
- Documentation of all entity attributes.

### Changed

- The models are listed under their product names, e.g. *ACHP-H16/5R3HA (Heat Pump 16kW, split)*. Configured devices keep their model.
- Faster confirmation of changes: after a write, the register is read repeatedly and the change is confirmed as soon as the heat pump shows the new value. The write is repeated only if the value does not appear within 8 seconds, so there are fewer unnecessary writes.
- The default *Number of write attempts* is 10 instead of 30. Configured devices keep their value; it can be changed with the **Configure** button.

### Removed

- The sensor *Inverter input current* of the 12 kW, 14 kW and 16 kW models, because these units always report 0. The entity is removed automatically after the update; remove it from your dashboards as well.

## 1.0.0

- Initial version.
