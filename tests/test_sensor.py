"""Tests for the setup, updates and sensors."""

from datetime import timedelta
import json
from pathlib import Path

from aiohttp import ClientError
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant, State
from homeassistant.helpers import entity_registry as er
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.chmi_air_quality.api import MEASUREMENTS_URL, STATIONS_URL
from custom_components.chmi_air_quality.const import DOMAIN, RETRY_DELAYS, SCAN_INTERVAL
from custom_components.chmi_air_quality.sensor import INDEX_LEVELS, SENSORS

COMPONENT = Path(__file__).parent.parent / "custom_components" / DOMAIN


def _state(hass: HomeAssistant, unique_id: str) -> State | None:
    """Return the state of a sensor."""
    entity_id = er.async_get(hass).async_get_entity_id("sensor", DOMAIN, unique_id)
    return hass.states.get(entity_id) if entity_id else None


def _value(hass: HomeAssistant, unique_id: str) -> str | None:
    """Return the value of a sensor."""
    state = _state(hass, unique_id)
    return state.state if state else None


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """Set up the integration."""
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def _update(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    after: timedelta = SCAN_INTERVAL,
) -> None:
    """Move the time to the next update."""
    freezer.tick(after + timedelta(seconds=30))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)


async def test_sensors(
    hass: HomeAssistant, mock_chmi: AiohttpClientMocker, config_entry: MockConfigEntry
) -> None:
    """Every station has sensors only for what it measures."""
    await _setup(hass, config_entry)
    assert config_entry.state is ConfigEntryState.LOADED

    assert {
        key: _value(hass, f"ARIE_{key}")
        for key in (description.key for description in SENSORS)
    } == {
        "index": "1a",
        "pm10": "3.8",
        "pm25": "2.8",
        "no2": "5.9",
        "o3": "70.0",
        "so2": "6.1",
        "co": None,
        "nox": "6.5",
        "measured_at": "2027-01-01T18:00:00+00:00",
    }
    state = _state(hass, "ARIE_no2")
    assert state.entity_id == ("sensor.praha_2_riegrovy_sady_nitrogen_dioxide_no2")
    assert state.attributes["unit_of_measurement"] == "μg/m³"
    assert state.attributes["attribution"] == "Zdroj dat: ČHMÚ, licence CC BY 4.0"

    # The station reports an error code for NOx.
    assert _value(hass, "HPLO_nox") == STATE_UNKNOWN
    assert _value(hass, "HPLO_so2") == "1.3"

    # All stations share one download.
    assert mock_chmi.call_count == 2


@pytest.mark.parametrize(
    ("value", "expected"),
    [("0.0", STATE_UNKNOWN), ("7.0", STATE_UNKNOWN)]
    + [(f"{number}.0", level) for number, level in INDEX_LEVELS.items()],
)
async def test_index(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    config_entry: MockConfigEntry,
    stations_json: str,
    measurements_csv: str,
    value: str,
    expected: str,
) -> None:
    """Zero means incomplete data, not clean air."""
    row = "1648829, 2027-01-01T17:00:00Z, 148, "
    assert row in measurements_csv
    aioclient_mock.get(STATIONS_URL, text=stations_json)
    aioclient_mock.get(
        MEASUREMENTS_URL, text=measurements_csv.replace(f"{row}1.0", f"{row}{value}")
    )
    await _setup(hass, config_entry)
    assert _value(hass, "ARIE_index") == expected


async def test_outage_and_recovery(
    hass: HomeAssistant,
    mock_chmi: AiohttpClientMocker,
    config_entry: MockConfigEntry,
    measurements_csv: str,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Sensors are unavailable during a longer outage and recover on their own."""
    await _setup(hass, config_entry)

    mock_chmi.clear_requests()
    mock_chmi.get(MEASUREMENTS_URL, exc=ClientError())
    await _update(hass, freezer)
    # The last values are kept until the third retry fails.
    for delay in RETRY_DELAYS:
        assert _value(hass, "ARIE_pm10") == "3.8"
        await _update(hass, freezer, delay)
    assert _value(hass, "ARIE_pm10") == STATE_UNAVAILABLE

    # Another series of retries does not bring the old values back.
    await _update(hass, freezer)
    for delay in RETRY_DELAYS:
        assert _value(hass, "ARIE_pm10") == STATE_UNAVAILABLE
        await _update(hass, freezer, delay)
    assert _value(hass, "ARIE_pm10") == STATE_UNAVAILABLE

    mock_chmi.clear_requests()
    mock_chmi.get(MEASUREMENTS_URL, text=measurements_csv)
    await _update(hass, freezer)
    assert _value(hass, "ARIE_pm10") == "3.8"


async def test_retries(
    hass: HomeAssistant,
    mock_chmi: AiohttpClientMocker,
    config_entry: MockConfigEntry,
    measurements_csv: str,
    freezer: FrozenDateTimeFactory,
) -> None:
    """A failed update is repeated after 1, 2 and 3 minutes, then after 15."""
    await _setup(hass, config_entry)

    async def calls_by_minute(minutes: int) -> list[int]:
        """Return the minutes in which the server was asked."""
        asked = []
        for minute in range(1, minutes + 1):
            before = mock_chmi.call_count
            freezer.tick(timedelta(minutes=1))
            async_fire_time_changed(hass)
            await hass.async_block_till_done(wait_background_tasks=True)
            if mock_chmi.call_count > before:
                asked.append(minute)
        return asked

    mock_chmi.clear_requests()
    mock_chmi.get(MEASUREMENTS_URL, exc=ClientError())
    await _update(hass, freezer)
    assert mock_chmi.call_count == 1

    # The regular update 15 minutes after the last retry starts a new series.
    assert await calls_by_minute(27) == [1, 3, 6, 21, 22, 24, 27]
    assert _value(hass, "ARIE_pm10") == STATE_UNAVAILABLE

    # After a success the regular interval is used and the retries start over.
    mock_chmi.clear_requests()
    mock_chmi.get(MEASUREMENTS_URL, text=measurements_csv)
    assert await calls_by_minute(16) == [15]
    assert _value(hass, "ARIE_pm10") == "3.8"

    mock_chmi.clear_requests()
    mock_chmi.get(MEASUREMENTS_URL, exc=ClientError())
    assert await calls_by_minute(15) == [14, 15]

    # A retry that succeeds returns to the regular interval.
    mock_chmi.clear_requests()
    mock_chmi.get(MEASUREMENTS_URL, text=measurements_csv)
    assert await calls_by_minute(17) == [2, 17]
    assert _value(hass, "ARIE_pm10") == "3.8"


async def test_server_down_at_start(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    config_entry: MockConfigEntry,
) -> None:
    """Home Assistant tries again when ČHMÚ is down during the start."""
    aioclient_mock.get(STATIONS_URL, exc=ClientError())
    await _setup(hass, config_entry)
    assert config_entry.state is ConfigEntryState.SETUP_RETRY


async def test_list_of_stations_unavailable_later(
    hass: HomeAssistant,
    mock_chmi: AiohttpClientMocker,
    config_entry: MockConfigEntry,
    measurements_csv: str,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Measurements keep working with the previous list of stations."""
    await _setup(hass, config_entry)

    mock_chmi.clear_requests()
    mock_chmi.get(STATIONS_URL, status=500)
    mock_chmi.get(MEASUREMENTS_URL, text=measurements_csv)
    await _update(hass, freezer, timedelta(days=1))
    assert mock_chmi.call_count == 2
    assert _value(hass, "ARIE_pm10") == "3.8"


async def test_station_disappears(
    hass: HomeAssistant,
    mock_chmi: AiohttpClientMocker,
    config_entry: MockConfigEntry,
    stations_json: str,
    measurements_csv: str,
    freezer: FrozenDateTimeFactory,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A station removed by ČHMÚ does not affect the other ones."""
    await _setup(hass, config_entry)

    metadata = json.loads(stations_json)
    metadata["data"]["Localities"] = [
        locality
        for locality in metadata["data"]["Localities"]
        if locality["LocalityCode"] != "HPLO"
    ]
    mock_chmi.clear_requests()
    mock_chmi.get(STATIONS_URL, text=json.dumps(metadata))
    mock_chmi.get(MEASUREMENTS_URL, text=measurements_csv)
    await _update(hass, freezer, timedelta(days=1))
    await _update(hass, freezer)

    assert _value(hass, "HPLO_pm10") == STATE_UNAVAILABLE
    assert _value(hass, "ARIE_pm10") == "3.8"
    assert caplog.text.count("no longer publishes the selected stations: HPLO") == 1


async def test_new_component(
    hass: HomeAssistant,
    mock_chmi: AiohttpClientMocker,
    config_entry: MockConfigEntry,
    stations_json: str,
    measurements_csv: str,
    freezer: FrozenDateTimeFactory,
) -> None:
    """A component that a station starts to measure gets a sensor."""
    await _setup(hass, config_entry)
    assert _state(hass, "ARIE_co") is None

    metadata = json.loads(stations_json)
    for locality in metadata["data"]["Localities"]:
        if locality["LocalityCode"] == "ARIE":
            locality["MeasuringPrograms"][0]["Measurements"].append(
                {
                    "IdRegistration": 42,
                    "ComponentCode": "CO",
                    "HasRealTimeData": "Ano",
                    "DateTo": None,
                }
            )
    mock_chmi.clear_requests()
    mock_chmi.get(STATIONS_URL, text=json.dumps(metadata))
    mock_chmi.get(
        MEASUREMENTS_URL,
        text=f"{measurements_csv}42, 2027-01-01T17:00:00Z, 8, 250.0\n",
    )
    await _update(hass, freezer, timedelta(days=1))
    assert _value(hass, "ARIE_co") == "250.0"


async def test_unload(
    hass: HomeAssistant, mock_chmi: AiohttpClientMocker, config_entry: MockConfigEntry
) -> None:
    """The integration can be unloaded."""
    await _setup(hass, config_entry)
    assert await hass.config_entries.async_unload(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.state is ConfigEntryState.NOT_LOADED


@pytest.mark.parametrize("language", ["cs", "en"])
def test_translations(language: str) -> None:
    """Every sensor and every level of the index has a name in both languages."""
    sensors = json.loads(
        (COMPONENT / "translations" / f"{language}.json").read_text(encoding="utf-8")
    )["entity"]["sensor"]
    assert set(sensors) == {description.key for description in SENSORS}
    assert list(sensors["index"]["state"]) == list(INDEX_LEVELS.values())
