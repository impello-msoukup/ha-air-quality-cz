"""Tests for the ČHMÚ client."""

from datetime import UTC, datetime

from aiohttp import ClientError
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
import pytest
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.chmi_air_quality.api import (
    MEASUREMENTS_URL,
    ChmiAirQualityClient,
    ChmiConnectionError,
    ChmiDataError,
    get_station_data,
    parse_readings,
    parse_stations,
)

HEADER = "idRegistration, startTime, idValueType, value\n"


def test_stations(stations_json: str) -> None:
    """Only registrations that are still valid are used."""
    stations = parse_stations(stations_json)
    assert set(stations) == {"ARIE", "HPLO", "PPLX", "LUHL", "TOPO"}
    assert stations["ARIE"].name == "Praha 2-Riegrovy sady"
    # PPLX also lists the same components with a registration that ended in 2025.
    assert "2209091" not in stations["PPLX"].registrations
    assert stations["LUHL"].components == {"PM10", "PM2_5"}
    assert "INDX" in stations["ARIE"].components


def test_station_data(stations_json: str, measurements_csv: str) -> None:
    """Values are matched with the components of a station."""
    stations = parse_stations(stations_json)
    readings = parse_readings(measurements_csv)

    data = get_station_data(stations["ARIE"], readings)
    assert data.values == {
        "INDX": 1.0,
        "NO2": 5.9,
        "NOx": 6.5,
        "O3": 70.0,
        "PM10": 3.8,
        "PM2_5": 2.8,
        "SO2": 6.1,
    }
    # The hour starts at 17:00 and the average is complete at 18:00.
    assert data.measured_at == datetime(2027, 1, 1, 18, tzinfo=UTC)

    # The error code -5002 is not a measurement. SO2 is published, although the
    # metadata claim that the station does not report it.
    data = get_station_data(stations["HPLO"], readings)
    assert data.values["NOx"] is None
    assert data.values["SO2"] == 1.3


def test_station_without_readings(stations_json: str) -> None:
    """A station missing in the measurements has no values."""
    data = get_station_data(parse_stations(stations_json)["LUHL"], {})
    assert data.values == {"PM10": None, "PM2_5": None}
    assert data.measured_at is None


def test_old_hour_is_not_mixed_with_new(stations_json: str) -> None:
    """A component that is an hour late is not shown with the new time."""
    readings = parse_readings(
        HEADER
        + "1659400, 2027-01-01T17:00:00Z, 8, 3.9\n"
        + "1659405, 2027-01-01T16:00:00Z, 8, 1.5\n"
    )
    data = get_station_data(parse_stations(stations_json)["LUHL"], readings)
    assert data.values == {"PM10": 3.9, "PM2_5": None}


@pytest.mark.parametrize(
    ("value_type", "value", "expected"),
    [
        ("8", "3.5", 3.5),
        ("8", "0.0", 0.0),
        ("9", "3.5", 3.5),
        ("10", "0.5", 0.5),
        ("11", "0.5", 0.5),
        ("148", "2.0", 2.0),
        ("5", "3.5", None),
        ("6", "-5003.0", None),
        ("7", "3.5", None),
        ("99", "3.5", None),
        ("8", "-1.0", None),
        ("8", "", None),
        ("8", "nan", None),
    ],
)
def test_value_types(value_type: str, value: str, expected: float | None) -> None:
    """Rejected values and error codes are dropped."""
    readings = parse_readings(
        f"{HEADER}1, 2027-01-01T17:00:00Z, {value_type}, {value}\n"
    )
    assert readings["1"].value == expected


def test_latest_hour_wins() -> None:
    """Only the latest hour is used, regardless of the order of rows."""
    readings = parse_readings(
        HEADER
        + "1, 2027-01-01T16:00:00Z, 8, 1\n"
        + "1, 2027-01-01T17:00:00Z, 8, 2\n"
        + "1, 2027-01-01T15:00:00Z, 8, 3\n"
    )
    assert readings["1"].value == 2


@pytest.mark.parametrize("body", ["", HEADER, "<html>Error</html>", "a,b\n1,2\n"])
async def test_unexpected_content(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, body: str
) -> None:
    """Something else than the expected CSV is reported as a data error."""
    aioclient_mock.get(MEASUREMENTS_URL, text=body)
    client = ChmiAirQualityClient(async_get_clientsession(hass))
    with pytest.raises(ChmiDataError):
        await client.async_get_readings()


@pytest.mark.parametrize(
    "response", [{"exc": ClientError()}, {"exc": TimeoutError()}, {"status": 503}]
)
async def test_connection_error(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, response: dict
) -> None:
    """Network and server errors are reported as a connection error."""
    aioclient_mock.get(MEASUREMENTS_URL, **response)
    client = ChmiAirQualityClient(async_get_clientsession(hass))
    with pytest.raises(ChmiConnectionError):
        await client.async_get_readings()


async def test_unchanged_file_is_not_downloaded_again(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, measurements_csv: str
) -> None:
    """The second request asks only whether the file has changed."""
    aioclient_mock.get(MEASUREMENTS_URL, text=measurements_csv, headers={"ETag": '"1"'})
    client = ChmiAirQualityClient(async_get_clientsession(hass))
    first = await client.async_get_readings()

    aioclient_mock.clear_requests()
    aioclient_mock.get(MEASUREMENTS_URL, status=304)
    assert await client.async_get_readings() == first
    assert aioclient_mock.mock_calls[0][3]["If-None-Match"] == '"1"'
