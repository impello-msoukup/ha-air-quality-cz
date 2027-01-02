# ČHMÚ Kvalita ovzduší for Home Assistant

[Česky](README.cs.md)

Shows current air quality from the monitoring stations of the Czech Hydrometeorological Institute (ČHMÚ) in Home Assistant. It covers the Czech Republic only, needs no account or API key, and uses only the [ČHMÚ open data](https://opendata.chmi.cz/air_quality/).

This is a community project. It is not affiliated with or endorsed by ČHMÚ.

## Requirements

Home Assistant 2026.3.0 or newer.

## Installation

### HACS

1. In HACS, open the menu and select **Custom repositories**.
2. Add `https://github.com/impello-msoukup/ha-air-quality-cz` as an **Integration**.
3. Download **ČHMÚ Kvalita ovzduší** and restart Home Assistant.

### Manual

1. Copy the folder `custom_components/chmi_air_quality` to `custom_components` in your Home Assistant configuration folder.
2. Restart Home Assistant.

## Setup

1. In Home Assistant, go to **Settings → Devices & services → Add integration** and search for **ČHMÚ Kvalita ovzduší**.
2. Select one or more stations. They are sorted by distance from your home, and each one lists the pollutants it measures.

The nearest station may not measure everything. If a pollutant is missing, add another station.

You can change the stations later with **Reconfigure** in the menu of the integration. Stations you remove from the list are deleted from Home Assistant together with their sensors.

## Entities

Each station is one device. It has sensors only for what it measures.

| Sensor | What it shows | Unit | Stations |
| --- | --- | --- | ---: |
| Air quality index | Overall rating in levels 1A to 3B | | 90 |
| PM10 particles | Dust and other particles up to 10 µm | µg/m³ | 82 |
| PM2.5 fine particles | Particles up to 2.5 µm | µg/m³ | 57 |
| Nitrogen dioxide (NO₂) | Gas mainly linked to road traffic | µg/m³ | 66 |
| Ground-level ozone (O₃) | Irritating gas formed in sunlight | µg/m³ | 57 |
| Sulphur dioxide (SO₂) | Gas from burning fuels that contain sulphur | µg/m³ | 44 |
| Carbon monoxide (CO) | Poisonous gas from incomplete combustion | µg/m³ | 13 |
| Nitrogen oxides (NOₓ) | Sum of nitric oxide and nitrogen dioxide | µg/m³ | 66 |
| Measurement time | End of the hour the values belong to | | 99 |

Concentrations are hourly averages. The number of stations is as of 1 January 2027.

- [Pollutants and the index explained](docs/pollutants.md): where the pollutants come from, how they affect health and how to read the index.
- [What each station measures](docs/stations.md): all 99 stations by region.

### When a sensor has no value

| State | Meaning |
| --- | --- |
| Unknown | ČHMÚ has no valid value for this hour, for example because of a device fault. For the index, the data are incomplete. |
| Unavailable | The ČHMÚ server does not respond even after three retries, or ČHMÚ no longer publishes the station. |

### Automation example

This sends a notification when the index reaches level 3A or 3B. Replace the sensor and the notification action with your own.

```yaml
triggers:
  - trigger: state
    entity_id: sensor.praha_2_riegrovy_sady_air_quality_index
    to:
      - "3a"
      - "3b"
actions:
  - action: notify.notify
    data:
      message: "Air quality is degraded to poor."
```

## How often data is read

ČHMÚ publishes new values about 30 minutes after the end of each hour. The integration asks every 15 minutes whether the file has changed and downloads it only if it has, usually once an hour. One file covers all stations, so their number does not matter. The list of stations is refreshed once a day.

If reading the values fails, it is repeated up to three times: after 1 minute, then after another 2 minutes and another 3 minutes. If that does not help, the integration tries again at the regular interval of 15 minutes. During the retries the sensors keep their last values. They become unavailable only after the third retry fails, and stay so until a read succeeds.

## Known limitations

- Current values are operational. ČHMÚ verifies them later.
- There is no forecast, map or smog warning.
- Some stations list the index but do not have complete data for it. They are marked with ○ in the [list of stations](docs/stations.md).
- If ČHMÚ stops updating the file, the sensors keep the last values. Check the **Measurement time** sensor.

## Removal

Go to **Settings → Devices & services**, open the integration and select **Delete** in its menu. Then remove it in HACS, or delete the folder you copied, and restart Home Assistant.

## Troubleshooting

If a value looks wrong, compare it with the [ČHMÚ table of current values](https://www.chmi.cz/namerena-data/data-z-mericich-stanic/tabulka-kvality-ovzdusi) first. Report problems as an [issue](https://github.com/impello-msoukup/ha-air-quality-cz/issues) with the name of the station and the time.

## Development

The tests need Python 3.14 and use saved ČHMÚ data, so they do not need internet access.

```bash
python3.14 -m venv .venv
.venv/bin/pip install -r requirements_test.txt
.venv/bin/python -m pytest
.venv/bin/ruff check .
```

To add a language, copy `translations/en.json` to a file named after the language code and translate the texts.

## Data source

[Czech Hydrometeorological Institute](https://www.chmi.cz/), licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

## License

The code is licensed under [MIT](LICENSE).
