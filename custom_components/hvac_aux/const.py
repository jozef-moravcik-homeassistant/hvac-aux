# Integration for AUX HVAC Devices
# Author: Jozef Moravcik
# email: jozef.moravcik@moravcik.eu

"""Constants of the HVAC AUX integration."""

DOMAIN = "hvac_aux"
MANUFACTURER = "Jozef Moravčík"

# Shown as "Service code", "Modbus register address" and "Access"
ATTR_SERVICE_CODE = "service_code"
ATTR_REGISTER_ADDRESS = "modbus_register_address"
ATTR_ACCESS = "access"
# When the deviation of the clock was measured
ATTR_LAST_MEASURED = "last_measured"
# True while a new value is being written; cards use it to lock the row
ATTR_WRITING = "write_in_progress"
# True while the unit is being switched on; it can be switched off even then
ATTR_CANCELLABLE = "write_cancellable"
# True while the unit would refuse the target temperature; cards lock the row
ATTR_SETPOINT_LOCKED = "setpoint_locked"
ACCESS_READ, ACCESS_WRITE = "R", "W/R"
WRITABLE_PLATFORMS = ("switch", "select", "number")

CONF_MODEL = "model"

# Modbus connection (the same options as Modbus Node in Heating Coil Controller)
CONF_CONNECTION_TYPE = "modbus_connection_type"
CONNECTION_EXISTING_NODE = "existing_node"
CONNECTION_USB = "usb"
CONNECTION_TCP = "tcp"
CONNECTION_UDP = "udp"
CONNECTION_TYPES = [
    CONNECTION_EXISTING_NODE,
    CONNECTION_USB,
    CONNECTION_TCP,
    CONNECTION_UDP,
]

# The parameters of each connection type are stored with a prefix, so that they
# are kept when the type is switched.
PREFIXES = {
    CONNECTION_EXISTING_NODE: "node_",
    CONNECTION_USB: "usb_",
    CONNECTION_TCP: "tcp_",
    CONNECTION_UDP: "udp_",
}

CONF_DEVICE_ID = "modbus_device_id"
CONF_NODE_NAME = "modbus_node_name"
CONF_PORT = "port"
CONF_BAUDRATE = "baudrate"
CONF_BYTESIZE = "bytesize"
CONF_STOPBITS = "stopbits"
CONF_PARITY = "parity"
CONF_DELAY = "delay"
CONF_MESSAGE_WAIT = "message_wait_millisecond"
CONF_TIMEOUT = "timeout"
CONF_HOST = "host"
CONF_RTU_CONVERSION = "rtu_conversion"

MIN_DEVICE_ID = 1
MAX_DEVICE_ID = 254

DEFAULT_BAUDRATE = 9600
DEFAULT_BYTESIZE = 8
DEFAULT_STOPBITS = 1
DEFAULT_PARITY = "E"  # serial line of the AUX unit: 9600 8E1
DEFAULT_DELAY = 0
DEFAULT_MESSAGE_WAIT = 100
DEFAULT_TIMEOUT = 1
DEFAULT_TCP_PORT = 502
DEFAULT_RTU_CONVERSION = False

BAUDRATES = [
    300, 600, 1200, 2400, 4800, 9600, 14400, 19200, 38400, 56000, 57600, 115200,
    128000, 230400, 256000,
]
BYTESIZES = [5, 6, 7, 8]
STOPBITS = [1, 2]
PARITIES = [
    {"value": "N", "label": "N – None"},
    {"value": "E", "label": "E – Even"},
    {"value": "O", "label": "O – Odd"},
    {"value": "M", "label": "M – Mark"},
]

# Communication settings
CONF_INTERVAL = "interval"
MIN_INTERVAL, MAX_INTERVAL, DEFAULT_INTERVAL = 5, 60, 5  # s
CONF_WRITE_ATTEMPTS = "write_attempts"
MIN_WRITE_ATTEMPTS, MAX_WRITE_ATTEMPTS, DEFAULT_WRITE_ATTEMPTS = 5, 100, 10

READ_ATTEMPTS = 5
# While the unit is offline, only one small request is sent this often.
PING_INTERVAL = 5  # s
KEY_COMMUNICATION_STATUS = "communication_status"
# Parameters change rarely; a block of them is read this often and right after
# a write. A failed one is not tried again sooner than after the other interval.
PARAMETER_INTERVAL = 60  # s
PARAMETER_RETRY_INTERVAL = 60  # s
# Writing: the unit takes a value at once but shows it 1.6 to about 5 s later, so the
# register is read repeatedly and written again only when the value does not appear.
WRITE_VERIFY_DELAY = 1.2  # s, from the write to the first reading
WRITE_VERIFY_INTERVAL = 0.2  # s, between readings
WRITE_VERIFY_TIMEOUT = 8  # s, from the write to its repetition
# A write replacing an unfinished one: until then the register may still show the
# value from before both of them, which would look like a confirmation.
WRITE_REPLACE_DELAY = 6  # s
# Automatic mode after switching on: the activity of the unit is not reliable before
# the first time; without any activity, the target temperature decides after the other
AUTO_SETTLE_TIME = 10  # s
AUTO_GUESS_TIME = 30  # s
AUTO_WRITE_ATTEMPTS = 10
