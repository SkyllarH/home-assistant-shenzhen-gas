from homeassistant.const import Platform

DOMAIN = "shenzhen_gas"
PLATFORMS = [Platform.SENSOR, Platform.BINARY_SENSOR, Platform.BUTTON]
CONF_CODE_ID = "code_id"
CONF_CHANNEL_ID = "channel_id"
CONF_ACCOUNT = "account"
CONF_METER = "meter"
CONF_START_DATE = "start_date"
CONF_START_READING = "start_reading"
