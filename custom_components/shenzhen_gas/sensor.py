"""Account, billing, and meter sensors."""

from homeassistant.components.sensor import (
    SensorDeviceClass, SensorEntity, SensorEntityDescription, SensorStateClass,
)
from homeassistant.const import PERCENTAGE, UnitOfVolume

from .const import CONF_METER
from .entity import GasEntity

VOLUME = UnitOfVolume.CUBIC_METERS
MONEY = SensorDeviceClass.MONETARY

ACCOUNT_SENSORS = (
    SensorEntityDescription(key="balance", translation_key="balance", device_class=MONEY,
                            native_unit_of_measurement="CNY"),
    SensorEntityDescription(key="payable", translation_key="payable", device_class=MONEY,
                            native_unit_of_measurement="CNY"),
    SensorEntityDescription(key="bill_amount", translation_key="bill_amount", device_class=MONEY,
                            native_unit_of_measurement="CNY"),
    SensorEntityDescription(key="bill_usage", translation_key="bill_usage",
                            native_unit_of_measurement=VOLUME),
    SensorEntityDescription(key="bill_period", translation_key="bill_period"),
    SensorEntityDescription(key="bill_due", translation_key="bill_due"),
    SensorEntityDescription(key="raw_reading", translation_key="raw_reading",
                            native_unit_of_measurement=VOLUME),
    SensorEntityDescription(key="report_time", translation_key="report_time"),
)
METER_SENSORS = (
    SensorEntityDescription(key="meter_reading", translation_key="meter_reading",
                            native_unit_of_measurement=VOLUME, device_class=SensorDeviceClass.GAS,
                            state_class=SensorStateClass.TOTAL_INCREASING),
    SensorEntityDescription(key="today_usage", translation_key="today_usage",
                            native_unit_of_measurement=VOLUME),
    SensorEntityDescription(key="yesterday_usage", translation_key="yesterday_usage",
                            native_unit_of_measurement=VOLUME),
    SensorEntityDescription(key="reading_date", translation_key="reading_date",
                            device_class=SensorDeviceClass.DATE),
    SensorEntityDescription(key="valve", translation_key="valve"),
    SensorEntityDescription(key="battery", translation_key="battery",
                            native_unit_of_measurement=PERCENTAGE,
                            device_class=SensorDeviceClass.BATTERY),
)


async def async_setup_entry(hass, entry, async_add_entities):
    descriptions = ACCOUNT_SENSORS
    if entry.data.get(CONF_METER):
        descriptions += METER_SENSORS
    async_add_entities(GasSensor(entry, description) for description in descriptions)


class GasSensor(GasEntity, SensorEntity):
    def __init__(self, entry, description):
        super().__init__(entry, description.key)
        self.entity_description = description

    @property
    def native_value(self):
        return self.coordinator.data.get(self.entity_description.key)

    @property
    def extra_state_attributes(self):
        data = self.coordinator.data
        match self.entity_description.key:
            case "reading_date":
                return {"daily_history": data["daily_history"]}
            case "bill_period":
                return {"bills": data["bills"], "lines": data["bill_lines"]}
        return None
