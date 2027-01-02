"""Constants for the ČHMÚ air quality integration."""

from datetime import timedelta
from typing import Final

DOMAIN: Final = "chmi_air_quality"

CONF_STATIONS: Final = "stations"

MANUFACTURER: Final = "ČHMÚ"
ATTRIBUTION: Final = "Zdroj dat: ČHMÚ, licence CC BY 4.0"
PORTAL_URL: Final = (
    "https://www.chmi.cz/namerena-data/data-z-mericich-stanic/tabulka-kvality-ovzdusi"
)

# New data appear once an hour. Checking more often only asks the server whether
# the file has changed, so a new hour shows up soon after it is published.
SCAN_INTERVAL: Final = timedelta(minutes=15)
# After a failed update, try again after each of these delays. If all of them fail,
# continue with the regular interval.
RETRY_DELAYS: Final = (
    timedelta(minutes=1),
    timedelta(minutes=2),
    timedelta(minutes=3),
)
STATIONS_REFRESH_INTERVAL: Final = timedelta(days=1)

# The constant for this unit was renamed between Home Assistant 2026.3 and 2026.10.
UNIT_MICROGRAMS_PER_CUBIC_METER: Final = "μg/m³"
