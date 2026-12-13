"""Generic button remotes (model 41): on/off outputs become switches, the rest buttons."""

from __future__ import annotations

import pytest
from aioteleco import TelecoError
from homeassistant.const import ATTR_ENTITY_ID, STATE_OFF, STATE_ON, STATE_UNKNOWN
from homeassistant.core import HomeAssistant, State
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    mock_restore_cache,
)

from custom_components.teleco.const import (
    CONF_CHANNELS,
    CONF_DEVICE,
    CONF_OFF_CHANNEL,
    CONF_ON_CHANNEL,
    DOMAIN,
)

from .conftest import FakeHub, make_entry

SPOT = "Spot\u00a7On\u00a7Off"
GATE = "Gate\u00a7Open\u00a7Stop\u00a7Close"


def entity_id(hass: HomeAssistant, domain: str, unique_id: str) -> str:
    found = er.async_get(hass).async_get_entity_id(domain, DOMAIN, unique_id)
    assert found is not None, f"no {domain} with unique id {unique_id}"
    return found


async def call(hass: HomeAssistant, domain: str, service: str, entity: str) -> None:
    await hass.services.async_call(domain, service, {ATTR_ENTITY_ID: entity}, blocking=True)


@pytest.fixture
async def setup_generic(
    hass: HomeAssistant, generic_hub: FakeHub, options: dict[str, object]
) -> MockConfigEntry:
    entry = make_entry(**options)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


@pytest.fixture
def options() -> dict[str, object]:
    return {}


@pytest.mark.usefixtures("setup_generic")
async def test_on_off_remote_is_a_switch(hass: HomeAssistant) -> None:
    spot = hass.states.get(entity_id(hass, "switch", "456_11"))
    assert spot is not None
    assert spot.state == STATE_UNKNOWN  # the box never reports these devices
    assert spot.attributes["assumed_state"] is True
    assert spot.attributes["on_channel"] == "CH1"
    assert spot.attributes["off_channel"] == "CH2"
    # The ``§`` button texts are not part of the device name.
    device = dr.async_get(hass).async_get_device(identifiers={(DOMAIN, "456_11")})
    assert device is not None
    assert device.name == "Spot"
    # No buttons next to a switch, and the gate is not a switch.
    registry = er.async_get(hass)
    assert registry.async_get_entity_id("button", DOMAIN, "456_11_CH1") is None
    assert registry.async_get_entity_id("switch", DOMAIN, "456_12") is None


@pytest.mark.usefixtures("setup_generic")
async def test_switch_sends_channels(hass: HomeAssistant, generic_hub: FakeHub) -> None:
    spot = entity_id(hass, "switch", "456_11")
    await call(hass, "switch", "turn_on", spot)
    assert hass.states.get(spot).state == STATE_ON
    await call(hass, "switch", "turn_off", spot)
    assert hass.states.get(spot).state == STATE_OFF
    assert generic_hub.sent == [(SPOT, "CHANNEL", "CH1"), (SPOT, "CHANNEL", "CH2")]


@pytest.mark.usefixtures("setup_generic")
async def test_failed_command_keeps_the_state(hass: HomeAssistant, generic_hub: FakeHub) -> None:
    spot = entity_id(hass, "switch", "456_11")
    await call(hass, "switch", "turn_on", spot)

    async def refuse(*args: object) -> None:
        raise TelecoError("box unreachable")

    generic_hub.send_command = refuse  # type: ignore[method-assign]
    with pytest.raises(HomeAssistantError):
        await call(hass, "switch", "turn_off", spot)
    assert hass.states.get(spot).state == STATE_ON


@pytest.mark.usefixtures("setup_generic")
async def test_other_remote_gets_one_button_per_label(
    hass: HomeAssistant, generic_hub: FakeHub
) -> None:
    for channel, text in (("CH1", "open"), ("CH2", "stop"), ("CH3", "close")):
        button = entity_id(hass, "button", f"456_12_{channel}")
        assert hass.states.get(button).name.lower().endswith(text)
        await call(hass, "button", "press", button)
    assert generic_hub.sent == [(GATE, "CHANNEL", c) for c in ("CH1", "CH2", "CH3")]


@pytest.mark.parametrize("options", [{CONF_CHANNELS: {"11": {"on": "CH8", "off": "CH7"}}}])
@pytest.mark.usefixtures("setup_generic")
async def test_channels_can_be_overridden(hass: HomeAssistant, generic_hub: FakeHub) -> None:
    spot = entity_id(hass, "switch", "456_11")
    await call(hass, "switch", "turn_on", spot)
    await call(hass, "switch", "turn_off", spot)
    assert generic_hub.sent == [(SPOT, "CHANNEL", "CH8"), (SPOT, "CHANNEL", "CH7")]


@pytest.mark.parametrize("options", [{CONF_CHANNELS: {"12": {"on": "CH1", "off": "CH3"}}}])
@pytest.mark.usefixtures("setup_generic")
async def test_override_turns_any_remote_into_a_switch(hass: HomeAssistant) -> None:
    assert hass.states.get(entity_id(hass, "switch", "456_12")) is not None
    assert er.async_get(hass).async_get_entity_id("button", DOMAIN, "456_12_CH1") is None


async def test_state_is_restored(hass: HomeAssistant, generic_hub: FakeHub) -> None:
    entry = make_entry()
    entry.add_to_hass(hass)
    # Register the switch first so that its entity id is known, then seed the restore cache.
    registered = er.async_get(hass).async_get_or_create(
        "switch", DOMAIN, "456_11", config_entry=entry, suggested_object_id="spot"
    )
    mock_restore_cache(hass, [State(registered.entity_id, STATE_ON)])
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(registered.entity_id).state == STATE_ON


async def test_options_channels(hass: HomeAssistant, setup_generic: MockConfigEntry) -> None:
    async def choose(device: str, on: str, off: str) -> dict[str, object]:
        result = await hass.config_entries.options.async_init(setup_generic.entry_id)
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {"next_step_id": "channels"}
        )
        assert result["step_id"] == "channels"
        return await hass.config_entries.options.async_configure(
            result["flow_id"],
            {CONF_DEVICE: device, CONF_ON_CHANNEL: on, CONF_OFF_CHANNEL: off},
        )

    result = await choose("11", "CH1", "CH1")  # the same channel twice
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_channels"}

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {CONF_DEVICE: "11", CONF_ON_CHANNEL: "CH4", CONF_OFF_CHANNEL: "CH5"},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert setup_generic.options[CONF_CHANNELS] == {"11": {"on": "CH4", "off": "CH5"}}

    result = await choose("11", "auto", "auto")  # back to the detected buttons
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert setup_generic.options[CONF_CHANNELS] == {}


async def test_options_channels_without_remotes(
    hass: HomeAssistant, setup: MockConfigEntry
) -> None:
    result = await hass.config_entries.options.async_init(setup.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "channels"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "no_remotes"
