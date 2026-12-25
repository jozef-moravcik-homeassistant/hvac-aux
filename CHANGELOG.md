<!--
Integration for AUX HVAC Devices
Author: Jozef Moravcik
email: jozef.moravcik@moravcik.eu
-->

# Changelog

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
