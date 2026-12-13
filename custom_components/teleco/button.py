"""Scenarios (buttons of the box device) and the buttons of generic remotes."""

from __future__ import annotations

from aioteleco import Device, Scenario
from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import CONF_CHANNELS
from .coordinator import TelecoConfigEntry, TelecoCoordinator
from .entity import TelecoDeviceEntity, TelecoEntity, box_device_info
from .generic import RemoteButton, buttons, is_button_remote, resolve_on_off, send_channel

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TelecoConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data.coordinator
    entities: list[ButtonEntity] = [
        TelecoScenarioButton(coordinator, scenario)
        for scenario in entry.runtime_data.data.scenarios
    ]
    overrides = entry.options.get(CONF_CHANNELS, {})
    for device in entry.runtime_data.data.devices.values():
        # A remote whose buttons read as On / Off is a switch (see switch.py).
        if not is_button_remote(device) or resolve_on_off(device, overrides.get(str(device.id))):
            continue
        entities.extend(TelecoRemoteButton(coordinator, device, b) for b in buttons(device))
    async_add_entities(entities)


class TelecoScenarioButton(TelecoEntity, ButtonEntity):
    """Runs a scenario of the installation."""

    def __init__(self, coordinator: TelecoCoordinator, scenario: Scenario) -> None:
        super().__init__(coordinator)
        self.scenario = scenario
        installation = coordinator.installation
        self._attr_unique_id = (
            f"{installation.id_installation}_scenario_{scenario.id_installation_scenario}"
        )
        self._attr_name = scenario.description
        self._attr_device_info = box_device_info(coordinator)

    async def async_press(self) -> None:
        await self._command(
            self.coordinator.hub.run_scenario(self.coordinator.installation, self.scenario)
        )


class TelecoRemoteButton(TelecoDeviceEntity[Device], ButtonEntity):
    """One labelled button of a generic remote."""

    def __init__(
        self, coordinator: TelecoCoordinator, device: Device, button: RemoteButton
    ) -> None:
        super().__init__(coordinator, device)
        self._channel = button.channel
        self._attr_unique_id = f"{self._attr_unique_id}_{button.channel}"
        self._attr_name = button.text

    async def async_press(self) -> None:
        await self._command(send_channel(self.device, self._channel))
