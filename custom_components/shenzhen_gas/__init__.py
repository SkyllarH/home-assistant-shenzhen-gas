"""Shenzhen Gas integration."""

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import GasClient
from .const import CONF_CHANNEL_ID, CONF_CODE_ID, PLATFORMS
from .coordinator import GasCoordinator

type GasConfigEntry = ConfigEntry[GasCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: GasConfigEntry) -> bool:
    client = GasClient(
        async_get_clientsession(hass), entry.data[CONF_CODE_ID], entry.data[CONF_CHANNEL_ID]
    )
    coordinator = GasCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: GasConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
