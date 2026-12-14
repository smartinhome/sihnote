"""Encja zdarzeń przycisku dotykowego modułu (do automatyzacji)."""

from __future__ import annotations

from homeassistant.components.event import EventDeviceClass, EventEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import SihPanelConfigEntry
from .const import TYPY_DOTKNIEC
from .encja import urzadzenie
from .panel import PanelManager


async def async_setup_entry(
    hass: HomeAssistant, entry: SihPanelConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    if entry.runtime_data.klient:
        async_add_entities([Przycisk(hass, entry.runtime_data)])


class Przycisk(EventEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "przycisk"
    _attr_device_class = EventDeviceClass.BUTTON
    _attr_event_types = TYPY_DOTKNIEC

    def __init__(self, hass: HomeAssistant, manager: PanelManager) -> None:
        self._m = manager
        self._attr_unique_id = f"{manager.entry.entry_id}_przycisk"
        urzadzenie(self, hass, manager)

    @property
    def available(self) -> bool:
        return self._m.online

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._m.add_przycisk_listener(self._dotyk))
        self.async_on_remove(self._m.add_stan_listener(self.async_write_ha_state))

    @callback
    def _dotyk(self, typ: str) -> None:
        if typ in TYPY_DOTKNIEC:
            self._trigger_event(typ)
            self.async_write_ha_state()
