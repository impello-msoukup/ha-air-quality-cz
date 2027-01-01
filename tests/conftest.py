"""Fixtures for the ČHMÚ air quality tests."""

from pathlib import Path

from homeassistant.core import HomeAssistant
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.chmi_air_quality.api import MEASUREMENTS_URL, STATIONS_URL
from custom_components.chmi_air_quality.const import CONF_STATIONS, DOMAIN

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Let Home Assistant load the integration from this repository."""


@pytest.fixture
def stations_json() -> str:
    """Return five stations from the real metadata.json."""
    return (FIXTURES / "metadata.json").read_text(encoding="utf-8")


@pytest.fixture
def measurements_csv() -> str:
    """Return the real measurements of the same stations."""
    return (FIXTURES / "measurements.csv").read_text(encoding="utf-8")


@pytest.fixture
def mock_chmi(
    aioclient_mock: AiohttpClientMocker, stations_json: str, measurements_csv: str
) -> AiohttpClientMocker:
    """Serve the fixtures instead of the ČHMÚ server."""
    aioclient_mock.get(STATIONS_URL, text=stations_json)
    aioclient_mock.get(MEASUREMENTS_URL, text=measurements_csv)
    return aioclient_mock


@pytest.fixture
def config_entry(hass: HomeAssistant) -> MockConfigEntry:
    """Return an entry with two selected stations."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_STATIONS: ["ARIE", "HPLO"]})
    entry.add_to_hass(hass)
    return entry
