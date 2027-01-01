"""Tests for the config flow."""

from aiohttp import ClientError
from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.chmi_air_quality.api import STATIONS_URL
from custom_components.chmi_air_quality.const import CONF_STATIONS, DOMAIN


def _options(result: dict) -> list[dict[str, str]]:
    """Return the offered stations."""
    return result["data_schema"].schema[CONF_STATIONS].config["options"]


async def test_select_more_stations(
    hass: HomeAssistant, mock_chmi: AiohttpClientMocker
) -> None:
    """Stations are sorted by distance and more of them can be selected."""
    hass.config.latitude = 50.08
    hass.config.longitude = 14.44

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    options = _options(result)
    assert len(options) == 5
    assert options[0] == {
        "value": "ARIE",
        "label": "Praha 2-Riegrovy sady (0 km): PM10, PM2,5, NO₂, O₃, SO₂, NOₓ",
    }

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_STATIONS: []}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {CONF_STATIONS: "no_station"}

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_STATIONS: ["ARIE", "TOPO"]}
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "ČHMÚ Kvalita ovzduší"
    assert result["data"] == {CONF_STATIONS: ["ARIE", "TOPO"]}


@pytest.mark.parametrize(
    ("response", "reason"),
    [({"exc": ClientError()}, "cannot_connect"), ({"text": "{}"}, "invalid_data")],
)
async def test_server_problem_and_recovery(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    stations_json: str,
    response: dict,
    reason: str,
) -> None:
    """Without the list of stations the flow ends and can be started again."""
    aioclient_mock.get(STATIONS_URL, **response)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == reason

    aioclient_mock.clear_requests()
    aioclient_mock.get(STATIONS_URL, text=stations_json)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM


async def test_only_one_entry(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    """The integration can be added only once."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "single_instance_allowed"


async def test_change_stations(
    hass: HomeAssistant, mock_chmi: AiohttpClientMocker, config_entry: MockConfigEntry
) -> None:
    """Changing the selection adds new stations and removes the old ones."""
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    result = await config_entry.start_reconfigure_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["data_schema"]({}) == {CONF_STATIONS: ["ARIE", "HPLO"]}

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_STATIONS: ["ARIE", "LUHL"]}
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"

    devices = dr.async_entries_for_config_entry(
        dr.async_get(hass), config_entry.entry_id
    )
    assert {device.name for device in devices} == {"Praha 2-Riegrovy sady", "Uhelná"}


async def test_change_stations_skips_closed(
    hass: HomeAssistant, mock_chmi: AiohttpClientMocker
) -> None:
    """A station that no longer exists is not preselected."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_STATIONS: ["ARIE", "GONE"]})
    entry.add_to_hass(hass)
    result = await entry.start_reconfigure_flow(hass)
    assert result["data_schema"]({}) == {CONF_STATIONS: ["ARIE"]}
