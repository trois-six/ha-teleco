"""Generic button remotes (``idDevicemodel`` 41): a device made of numbered channels.

The Daisy app shows these as ``GenericDevice1..7``: the label is the device name followed
by one text per button, all separated by ``§`` (``Spot§On§Off``). The cloud lists the
raw channel commands of the device (``CHANNEL`` / ``CH1`` ... ``CH8``, there is no
``CH6``) and the n-th button drives the n-th channel in ascending order.

Whether a remote is a plain on/off output is not stated by the cloud, so it is read from
the button texts, and can be overridden per device in the integration options.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from typing import Final

from aioteleco import Device
from aioteleco.const import CommandAction

MODEL_BUTTON_REMOTE: Final = 41
LABEL_SEPARATOR: Final = "§"

# Button texts that mean "turn on" / "turn off" (compared case- and accent-insensitively).
ON_WORDS: Final = frozenset(
    {"on", "turn on", "acceso", "accendi", "accendere", "allume", "allumer", "an", "ein"}
    | {"einschalten", "encender", "encendido", "zapnout", "ligar", "ligado"}
)
OFF_WORDS: Final = frozenset(
    {"off", "turn off", "spento", "spegni", "spegnere", "eteint", "eteindre", "aus"}
    | {"ausschalten", "apagar", "apagado", "vypnout", "desligar", "desligado"}
)


@dataclass(frozen=True, slots=True)
class RemoteButton:
    """One labelled button of a generic remote and the channel it drives."""

    position: int  # 1-based position in the label
    text: str
    channel: str  # "CH1" ... "CH8"


def is_button_remote(device: Device) -> bool:
    return device.model == MODEL_BUTTON_REMOTE


def display_name(device: Device) -> str:
    """The device name without its ``§`` button texts."""
    name = device.name.split(LABEL_SEPARATOR, 1)[0].strip()
    return name or device.name


def _channel_number(channel: str) -> int:
    digits = channel.removeprefix("CH")
    return int(digits) if digits.isdigit() else 0


def channels(device: Device) -> list[str]:
    """The channels the device accepts, ascending (``CH1``, ``CH2`` ... ``CH8``)."""
    found = {
        command.lowlevel_command
        for command in device.info.commands
        if command.command_action == CommandAction.CHANNEL
        and command.lowlevel_command.startswith("CH")
        and _channel_number(command.lowlevel_command) > 0
    }
    return sorted(found, key=_channel_number)


def buttons(device: Device) -> list[RemoteButton]:
    """The labelled buttons, each paired with its channel (unlabelled ones are skipped)."""
    texts = device.name.split(LABEL_SEPARATOR)[1:]
    available = channels(device)
    return [
        RemoteButton(position, text.strip(), available[position - 1])
        for position, text in enumerate(texts, start=1)
        if text.strip() and position <= len(available)
    ]


def _normalise(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(c for c in decomposed if not unicodedata.combining(c)).strip()


def detect_on_off(device: Device) -> tuple[str, str] | None:
    """``(on_channel, off_channel)`` when the button texts read as On and Off."""
    on = off = None
    for button in buttons(device):
        word = _normalise(button.text)
        if word in ON_WORDS and on is None:
            on = button.channel
        elif word in OFF_WORDS and off is None:
            off = button.channel
    return (on, off) if on and off else None


def resolve_on_off(device: Device, override: dict[str, str] | None) -> tuple[str, str] | None:
    """The channels to use as On and Off: the user's choice, else the detected ones."""
    if override:
        available = channels(device)
        on, off = override.get("on"), override.get("off")
        if on in available and off in available and on != off:
            return on, off
    return detect_on_off(device)


async def send_channel(device: Device, channel: str) -> None:
    """Press a channel, exactly as the app does for a button of a generic remote."""
    await device.send(CommandAction.CHANNEL, channel)
