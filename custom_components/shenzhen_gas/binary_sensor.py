"""Read-only connectivity sensor."""

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity

from .const import CONF_METER
from .entity import GasEntity


async def async_setup_entry(hass, entry, async_add_entities):
    if entry.data.get(CONF_METER):
        async_add_entities([GasOnline(entry, "online")])


class GasOnline(GasEntity, BinarySensorEntity):
    _attr_translation_key = "online"
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY

    @property
    def is_on(self):
        return self.coordinator.data["online"]
