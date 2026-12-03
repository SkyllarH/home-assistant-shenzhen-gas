"""Shenzhen Gas integration."""

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store

from .api import GasClient
from .const import CONF_CHANNEL_ID, CONF_CODE_ID, CONF_METER, DOMAIN, PLATFORMS
from .coordinator import GasCoordinator
from .history import GasHistory

type GasConfigEntry = ConfigEntry[GasCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: GasConfigEntry) -> bool:
    client = GasClient(
        async_get_clientsession(hass), entry.data[CONF_CODE_ID], entry.data[CONF_CHANNEL_ID]
    )
    coordinator = GasCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    if entry.data.get(CONF_METER):
        coordinator.history = GasHistory(hass, entry, client, coordinator)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    if coordinator.history:
        entry.async_create_background_task(hass, coordinator.history.run(), "shenzhen_gas history")
    return True


async def async_remove_entry(hass: HomeAssistant, entry: GasConfigEntry) -> None:
    await Store(hass, 1, f"{DOMAIN}.daily_gas.{entry.entry_id}").async_remove()


async def async_unload_entry(hass: HomeAssistant, entry: GasConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
