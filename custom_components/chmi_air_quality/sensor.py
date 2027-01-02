"""Sensors of the ČHMÚ air quality integration."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import INDEX_COMPONENT, StationData
from .const import (
    ATTRIBUTION,
    DOMAIN,
    MANUFACTURER,
    PORTAL_URL,
    UNIT_MICROGRAMS_PER_CUBIC_METER,
)
from .coordinator import ChmiConfigEntry, ChmiCoordinator

# The coordinator downloads data for all entities at once.
PARALLEL_UPDATES = 0

# IDs 1 to 6 from metadata/AirQualityIndex.csv. ID 0 means incomplete data.
INDEX_LEVELS = {1: "1a", 2: "1b", 3: "2a", 4: "2b", 5: "3a", 6: "3b"}


@dataclass(frozen=True, kw_only=True)
class ChmiSensorDescription(SensorEntityDescription):
    """Describe a sensor of a station."""

    # None for a sensor that every station has.
    component: str | None
    value_fn: Callable[[StationData], str | float | datetime | None]


def _concentration(
    key: str, component: str, device_class: SensorDeviceClass | None
) -> ChmiSensorDescription:
    """Describe a concentration sensor."""
    return ChmiSensorDescription(
        key=key,
        translation_key=key,
        component=component,
        device_class=device_class,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UNIT_MICROGRAMS_PER_CUBIC_METER,
        suggested_display_precision=1,
        value_fn=lambda data: data.values.get(component),
    )


def _index_level(data: StationData) -> str | None:
    """Return the level of the index, or None when ČHMÚ has incomplete data."""
    value = data.values.get(INDEX_COMPONENT)
    return None if value is None else INDEX_LEVELS.get(int(value))


SENSORS: tuple[ChmiSensorDescription, ...] = (
    ChmiSensorDescription(
        key="index",
        translation_key="index",
        component=INDEX_COMPONENT,
        device_class=SensorDeviceClass.ENUM,
        options=list(INDEX_LEVELS.values()),
        value_fn=_index_level,
    ),
    _concentration("pm10", "PM10", SensorDeviceClass.PM10),
    _concentration("pm25", "PM2_5", SensorDeviceClass.PM25),
    _concentration("no2", "NO2", SensorDeviceClass.NITROGEN_DIOXIDE),
    _concentration("o3", "O3", SensorDeviceClass.OZONE),
    _concentration("so2", "SO2", SensorDeviceClass.SULPHUR_DIOXIDE),
    _concentration("co", "CO", SensorDeviceClass.CO),
    # Home Assistant has no device class for the sum of nitrogen oxides.
    _concentration("nox", "NOx", None),
    ChmiSensorDescription(
        key="measured_at",
        translation_key="measured_at",
        component=None,
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: data.measured_at,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ChmiConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add a sensor for every component the selected stations measure."""
    coordinator = entry.runtime_data
    known: set[tuple[str, str]] = set()

    @callback
    def add_new_sensors() -> None:
        """Add sensors, including components a station starts to measure later."""
        new = [
            ChmiSensor(coordinator, data, description)
            for code, data in coordinator.data.items()
            for description in SENSORS
            if (code, description.key) not in known
            and (description.component is None or description.component in data.values)
        ]
        known.update(
            (sensor.station_code, sensor.entity_description.key) for sensor in new
        )
        async_add_entities(new)

    add_new_sensors()
    entry.async_on_unload(coordinator.async_add_listener(add_new_sensors))


class ChmiSensor(CoordinatorEntity[ChmiCoordinator], SensorEntity):
    """One value measured at a station."""

    _attr_attribution = ATTRIBUTION
    _attr_has_entity_name = True
    entity_description: ChmiSensorDescription

    def __init__(
        self,
        coordinator: ChmiCoordinator,
        data: StationData,
        description: ChmiSensorDescription,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self.entity_description = description
        self.station_code = data.station.code
        self._attr_unique_id = f"{self.station_code}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, self.station_code)},
            name=data.station.name,
            manufacturer=MANUFACTURER,
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=PORTAL_URL,
        )

    @property
    def available(self) -> bool:
        """Return False during an outage or when the station is no longer published."""
        return (
            self.coordinator.has_current_data
            and self.station_code in self.coordinator.data
        )

    @property
    def native_value(self) -> str | float | datetime | None:
        """Return the latest value."""
        return self.entity_description.value_fn(
            self.coordinator.data[self.station_code]
        )
