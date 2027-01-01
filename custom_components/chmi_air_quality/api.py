"""Client for the ČHMÚ open data on air quality.

This module does not depend on Home Assistant.
"""

import asyncio
from collections.abc import Callable
import csv
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
import json
import math
from typing import Any, Final

from aiohttp import ClientError, ClientSession, ClientTimeout

BASE_URL: Final = "https://opendata.chmi.cz/air_quality/now"
MEASUREMENTS_URL: Final = f"{BASE_URL}/data/airquality_1h_avg_CZ.csv"
STATIONS_URL: Final = f"{BASE_URL}/metadata/metadata.json"

REQUEST_TIMEOUT: Final = ClientTimeout(total=30)

INDEX_COMPONENT: Final = "INDX"
MEASUREMENT_PERIOD: Final = timedelta(hours=1)

# Codes from metadata/ValueType.csv. The remaining codes mark rejected values
# and error codes, which must never be shown as a measurement.
VALID_VALUE_TYPES: Final = frozenset(
    {
        8,  # operational data
        9,  # verified data
        10,  # below the detection limit, operational data
        11,  # below the detection limit, verified data
        148,  # air quality index
    }
)


class ChmiError(Exception):
    """The ČHMÚ data could not be downloaded or understood."""


class ChmiConnectionError(ChmiError):
    """The ČHMÚ server could not be reached."""


class ChmiDataError(ChmiError):
    """The ČHMÚ server returned data in an unexpected format."""


@dataclass(frozen=True, slots=True)
class Registration:
    """One measured component at a station."""

    component: str
    has_real_time_data: bool


@dataclass(frozen=True, slots=True)
class Station:
    """A monitoring station."""

    code: str
    name: str
    latitude: float
    longitude: float
    registrations: dict[str, Registration]

    @property
    def components(self) -> set[str]:
        """Return the components the station is declared to report."""
        return {
            registration.component
            for registration in self.registrations.values()
            if registration.has_real_time_data
        }


@dataclass(frozen=True, slots=True)
class Reading:
    """One hourly value. The value is None when ČHMÚ reports an error."""

    start: datetime
    value: float | None


@dataclass(frozen=True, slots=True)
class StationData:
    """The latest values of one station."""

    station: Station
    values: dict[str, float | None]
    measured_at: datetime | None


@dataclass(slots=True)
class _CachedFile[T]:
    """The last successfully parsed version of a file."""

    etag: str | None
    content: T


class ChmiAirQualityClient:
    """Download the current air quality data."""

    def __init__(self, session: ClientSession) -> None:
        """Initialize the client."""
        self._session = session
        self._cache: dict[str, _CachedFile[Any]] = {}

    async def async_get_stations(self) -> dict[str, Station]:
        """Return all monitoring stations by their code."""
        return await self._async_get(STATIONS_URL, parse_stations)

    async def async_get_readings(self) -> dict[str, Reading]:
        """Return the latest readings by their registration ID."""
        return await self._async_get(MEASUREMENTS_URL, parse_readings)

    async def _async_get[T](self, url: str, parse: Callable[[str], T]) -> T:
        """Download and parse a file, unless it has not changed since last time."""
        cached: _CachedFile[T] | None = self._cache.get(url)
        headers = {}
        if cached and cached.etag:
            headers["If-None-Match"] = cached.etag

        try:
            async with self._session.get(
                url, headers=headers, timeout=REQUEST_TIMEOUT
            ) as response:
                if cached and response.status == HTTPStatus.NOT_MODIFIED:
                    return cached.content
                response.raise_for_status()
                body = await response.read()
                etag = response.headers.get("ETag")
        except (ClientError, TimeoutError) as err:
            raise ChmiConnectionError(f"Error downloading {url}: {err!r}") from err

        try:
            # The list of stations has 1.5 MB, parse it outside of the event loop.
            content = await asyncio.get_running_loop().run_in_executor(
                None, lambda: parse(body.decode("utf-8-sig"))
            )
        except (AttributeError, KeyError, TypeError, ValueError) as err:
            raise ChmiDataError(f"Unexpected content of {url}: {err!r}") from err

        self._cache[url] = _CachedFile(etag, content)
        return content


def parse_stations(text: str) -> dict[str, Station]:
    """Parse metadata.json."""
    stations = {}
    for locality in json.loads(text)["data"]["Localities"]:
        localization = locality["Localization"]
        registrations = {
            str(measurement["IdRegistration"]): Registration(
                component=measurement["ComponentCode"],
                # The index is published for every station that has it, although
                # the metadata claim the opposite.
                has_real_time_data=measurement["HasRealTimeData"] == "Ano"
                or measurement["ComponentCode"] == INDEX_COMPONENT,
            )
            for program in locality["MeasuringPrograms"]
            for measurement in program["Measurements"]
            if measurement["DateTo"] is None
        }
        if not locality["Active"] or not registrations:
            continue
        code = locality["LocalityCode"]
        stations[code] = Station(
            code=code,
            name=locality["Name"],
            latitude=float(localization["LatAsNumber"]),
            longitude=float(localization["LonAsNumber"]),
            registrations=registrations,
        )
    if not stations:
        raise ValueError("no stations found")
    return stations


def parse_readings(text: str) -> dict[str, Reading]:
    """Parse airquality_1h_avg_CZ.csv and keep the latest hour of each registration."""
    readings: dict[str, Reading] = {}
    for row in csv.DictReader(text.splitlines(), skipinitialspace=True):
        registration_id = row["idRegistration"]
        start = datetime.fromisoformat(row["startTime"])
        if start.tzinfo is None:
            start = start.replace(tzinfo=UTC)
        previous = readings.get(registration_id)
        if previous and previous.start >= start:
            continue
        readings[registration_id] = Reading(
            start, _parse_value(row["idValueType"], row["value"])
        )
    if not readings:
        raise ValueError("no measurements found")
    return readings


def _parse_value(value_type: str, value: str) -> float | None:
    """Return the measured value, or None if it is not valid."""
    if int(value_type) not in VALID_VALUE_TYPES:
        return None
    try:
        number = float(value)
    except ValueError:
        return None
    return number if math.isfinite(number) and number >= 0 else None


def get_station_data(station: Station, readings: dict[str, Reading]) -> StationData:
    """Combine a station with its latest readings."""
    values: dict[str, float | None] = dict.fromkeys(station.components)
    reported = [
        (registration.component, readings[registration_id])
        for registration_id, registration in station.registrations.items()
        if registration_id in readings
    ]
    measured_at = None
    if reported:
        latest = max(reading.start for _, reading in reported)
        measured_at = latest + MEASUREMENT_PERIOD
        for component, reading in reported:
            values.setdefault(component, None)
            # Never mix values from different hours under one measurement time.
            if reading.start == latest and reading.value is not None:
                values[component] = reading.value
    return StationData(station=station, values=values, measured_at=measured_at)
