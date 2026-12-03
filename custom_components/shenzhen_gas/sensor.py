"""Account, billing, and meter sensors."""

from decimal import Decimal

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
    entities = [GasSensor(entry, description) for description in descriptions]
    if entry.data.get(CONF_METER):
        entities.append(GasUsageSinceStart(entry, "usage_since_start"))
    async_add_entities(entities)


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
                history = self.coordinator.history
                baseline, _ = history.baseline if history else (None, None)
                return {
                    "bills": data["bills"],
                    "lines": data["bill_lines"],
                    "gas_overview": {
                        "title": self.coordinator.config_entry.title,
                        "payable": data["payable"],
                        "balance": data["balance"],
                        "meter": history is not None,
                        "today": data["today_usage"],
                        "yesterday": data["yesterday_usage"],
                        "usage_since_start": usage_since_start(data["meter_reading"], baseline),
                        "days": data["daily_history"],
                        "months": list(history.available_months) if history else [],
                        "start_date": history.start.isoformat() if history and history.start else None,
                        "statistic_id": history.statistic_id if history else None,
                        "last_refresh": data["last_refresh"],
                    },
                }
        return None

def usage_since_start(current, baseline):
    if current is None or baseline is None or current < baseline:
        return None
    return float(Decimal(str(current)) - Decimal(str(baseline)))


class GasUsageSinceStart(GasEntity, SensorEntity):
    _attr_translation_key = "usage_since_start"
    _attr_native_unit_of_measurement = VOLUME
    _attr_icon = "mdi:meter-gas"

    @property
    def native_value(self):
        current = self.coordinator.data["meter_reading"]
        baseline, _ = self.coordinator.history.baseline
        return usage_since_start(current, baseline)

    @property
    def extra_state_attributes(self):
        history = self.coordinator.history
        baseline, baseline_date = history.baseline
        return {
            "start_date": history.start.isoformat() if history.start else None,
            "starting_meter_reading": baseline,
            "starting_meter_reading_date": baseline_date,
            "current_meter_reading": self.coordinator.data["meter_reading"],
            "history_statistic_id": history.statistic_id,
        }
