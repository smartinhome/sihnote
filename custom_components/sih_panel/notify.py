"""Encja notify.sih_note: powiadomienia z każdej automatyzacji (notify.send_message)."""

from __future__ import annotations

from homeassistant.components.notify import NotifyEntity, NotifyEntityFeature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import SihPanelConfigEntry
from .encja import urzadzenie
from .panel import PanelManager


async def async_setup_entry(
    hass: HomeAssistant, entry: SihPanelConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities([PowiadomienieNote(hass, entry.runtime_data)])


class PowiadomienieNote(NotifyEntity):
    """Tytuł i treść na ekranie; wygląd i czas wyświetlania – z opcji integracji."""

    _attr_has_entity_name = True
    _attr_name = None   # encja nazywa się jak urządzenie: notify.sih_note
    _attr_supported_features = NotifyEntityFeature.TITLE

    def __init__(self, hass: HomeAssistant, manager: PanelManager) -> None:
        self._m = manager
        self._attr_unique_id = f"{manager.entry.entry_id}_powiadomienie"
        urzadzenie(self, hass, manager)

    async def async_send_message(self, message: str, title: str | None = None) -> None:
        await self._m.async_powiadom(message, title or "")
