"""The ČHMÚ air quality integration."""

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr

from .const import CONF_STATIONS, DOMAIN
from .coordinator import ChmiConfigEntry, ChmiCoordinator

PLATFORMS: list[Platform] = [Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: ChmiConfigEntry) -> bool:
    """Set up the integration from a config entry."""
    coordinator = ChmiCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    _remove_deselected_stations(hass, entry)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ChmiConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


def _remove_deselected_stations(hass: HomeAssistant, entry: ChmiConfigEntry) -> None:
    """Remove devices of stations the user no longer wants."""
    selected = {(DOMAIN, code) for code in entry.data[CONF_STATIONS]}
    device_registry = dr.async_get(hass)
    for device in dr.async_entries_for_config_entry(device_registry, entry.entry_id):
        if not device.identifiers & selected:
            device_registry.async_remove_device(device.id)
