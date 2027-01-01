"""Coordinator for the ČHMÚ air quality integration."""

from datetime import datetime
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import ChmiAirQualityClient, ChmiError, Station, StationData, get_station_data
from .const import CONF_STATIONS, DOMAIN, SCAN_INTERVAL, STATIONS_REFRESH_INTERVAL

_LOGGER = logging.getLogger(__name__)

type ChmiConfigEntry = ConfigEntry[ChmiCoordinator]


class ChmiCoordinator(DataUpdateCoordinator[dict[str, StationData]]):
    """Download data once for all selected stations."""

    config_entry: ChmiConfigEntry

    def __init__(self, hass: HomeAssistant, config_entry: ChmiConfigEntry) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=config_entry,
            name=DOMAIN,
            update_interval=SCAN_INTERVAL,
        )
        self._client = ChmiAirQualityClient(async_get_clientsession(hass))
        self._stations: dict[str, Station] = {}
        self._stations_updated: datetime | None = None
        self._missing: set[str] = set()

    async def _async_update_data(self) -> dict[str, StationData]:
        """Return the latest data of the selected stations by station code."""
        try:
            await self._async_update_stations()
            readings = await self._client.async_get_readings()
        except ChmiError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="update_failed",
                translation_placeholders={"error": str(err)},
            ) from err

        selected: list[str] = self.config_entry.data[CONF_STATIONS]
        self._log_missing({code for code in selected if code not in self._stations})
        return {
            code: get_station_data(self._stations[code], readings)
            for code in selected
            if code in self._stations
        }

    async def _async_update_stations(self) -> None:
        """Refresh the list of stations once a day."""
        now = dt_util.utcnow()
        if (
            self._stations_updated
            and now - self._stations_updated < STATIONS_REFRESH_INTERVAL
        ):
            return
        try:
            self._stations = await self._client.async_get_stations()
        except ChmiError as err:
            if not self._stations:
                raise
            # Measurements still work with the previous list, try again next time.
            _LOGGER.debug("Keeping the previous list of stations: %s", err)
            return
        self._stations_updated = now

    def _log_missing(self, missing: set[str]) -> None:
        """Log once when a selected station is no longer published."""
        if new := missing - self._missing:
            _LOGGER.warning(
                "ČHMÚ no longer publishes the selected stations: %s",
                ", ".join(sorted(new)),
            )
        self._missing = missing
