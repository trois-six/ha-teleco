"""Generic remotes that are plain on/off outputs (lights, pumps...)."""

from __future__ import annotations

from typing import Any

from aioteleco import Device
from homeassistant.components.switch import SwitchEntity
from homeassistant.const import STATE_ON
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from .const import CONF_CHANNELS
from .coordinator import TelecoConfigEntry, TelecoCoordinator
from .entity import TelecoDeviceEntity
from .generic import is_button_remote, resolve_on_off, send_channel

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TelecoConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data.coordinator
    overrides = entry.options.get(CONF_CHANNELS, {})
    entities: list[TelecoChannelSwitch] = []
    for device in entry.runtime_data.data.devices.values():
        if not is_button_remote(device):
            continue
        if channels := resolve_on_off(device, overrides.get(str(device.id))):
            entities.append(TelecoChannelSwitch(coordinator, device, *channels))
    async_add_entities(entities)


class TelecoChannelSwitch(TelecoDeviceEntity[Device], SwitchEntity, RestoreEntity):
    """An on/off output driven by two channels of a generic remote.

    The box never reports the state of these devices (the app only has two buttons), so
    the state is assumed: it is whatever Home Assistant sent last, and is restored after a
    restart. Using the app or a physical remote is not noticed.
    """

    _attr_assumed_state = True

    def __init__(
        self, coordinator: TelecoCoordinator, device: Device, on_channel: str, off_channel: str
    ) -> None:
        super().__init__(coordinator, device)
        self._on_channel = on_channel
        self._off_channel = off_channel
        self._attr_extra_state_attributes = {
            "on_channel": on_channel,
            "off_channel": off_channel,
        }

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if (last := await self.async_get_last_state()) is not None:
            self._attr_is_on = last.state == STATE_ON

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._command(send_channel(self.device, self._on_channel))
        self._attr_is_on = True
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._command(send_channel(self.device, self._off_channel))
        self._attr_is_on = False
        self.async_write_ha_state()
