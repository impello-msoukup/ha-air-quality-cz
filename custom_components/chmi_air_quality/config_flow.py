"""Config flow for the ČHMÚ air quality integration."""

from typing import Any

try:
    import probatio as vol
except ImportError:  # Home Assistant versions that still use voluptuous
    import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)
from homeassistant.util.location import distance

from .api import ChmiAirQualityClient, ChmiConnectionError, ChmiError, Station
from .const import CONF_STATIONS, DOMAIN

TITLE = "ČHMÚ Kvalita ovzduší"

# The order in which the components are listed next to a station.
COMPONENT_LABELS = {
    "PM10": "PM10",
    "PM2_5": "PM2,5",
    "NO2": "NO₂",
    "O3": "O₃",
    "SO2": "SO₂",
    "CO": "CO",
    "NOx": "NOₓ",
}


class ChmiConfigFlow(ConfigFlow, domain=DOMAIN):
    """Let the user pick one or more stations."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize the flow."""
        self._stations: dict[str, Station] = {}

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Add the integration."""
        return await self._async_step_stations("user", user_input, [])

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the selected stations."""
        return await self._async_step_stations(
            "reconfigure",
            user_input,
            self._get_reconfigure_entry().data[CONF_STATIONS],
        )

    async def _async_step_stations(
        self, step_id: str, user_input: dict[str, Any] | None, selected: list[str]
    ) -> ConfigFlowResult:
        """Show the list of stations and save the selection."""
        errors: dict[str, str] = {}

        if user_input is not None:
            selected = user_input[CONF_STATIONS]
            if not selected:
                errors[CONF_STATIONS] = "no_station"
            elif step_id == "reconfigure":
                return self.async_update_reload_and_abort(
                    self._get_reconfigure_entry(), data={CONF_STATIONS: selected}
                )
            else:
                return self.async_create_entry(
                    title=TITLE, data={CONF_STATIONS: selected}
                )

        if not self._stations:
            client = ChmiAirQualityClient(async_get_clientsession(self.hass))
            try:
                self._stations = await client.async_get_stations()
            except ChmiConnectionError:
                return self.async_abort(reason="cannot_connect")
            except ChmiError:
                return self.async_abort(reason="invalid_data")

        return self.async_show_form(
            step_id=step_id,
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_STATIONS,
                        default=[code for code in selected if code in self._stations],
                    ): SelectSelector(
                        SelectSelectorConfig(
                            options=_station_options(self.hass, self._stations),
                            multiple=True,
                            mode=SelectSelectorMode.DROPDOWN,
                        )
                    )
                }
            ),
            errors=errors,
        )


def _station_options(
    hass: HomeAssistant, stations: dict[str, Station]
) -> list[SelectOptionDict]:
    """Return the stations sorted by their distance from home."""

    def distance_km(station: Station) -> float:
        meters = distance(
            hass.config.latitude,
            hass.config.longitude,
            station.latitude,
            station.longitude,
        )
        return (meters or 0) / 1000

    return [
        SelectOptionDict(value=station.code, label=_station_label(station, kilometers))
        for kilometers, station in sorted(
            ((distance_km(station), station) for station in stations.values()),
            key=lambda item: (item[0], item[1].name),
        )
    ]


def _station_label(station: Station, kilometers: float) -> str:
    """Return the name of a station with its distance and components."""
    components = ", ".join(
        label
        for component, label in COMPONENT_LABELS.items()
        if component in station.components
    )
    return f"{station.name} ({kilometers:.0f} km): {components}"
