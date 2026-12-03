"""Refresh gas data on demand."""

from homeassistant.components.button import ButtonEntity

from .entity import GasEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([GasRefresh(entry, "refresh")])


class GasRefresh(GasEntity, ButtonEntity):
    _attr_translation_key = "refresh"
    _attr_icon = "mdi:refresh"

    async def async_press(self):
        await self.coordinator.async_request_refresh()
