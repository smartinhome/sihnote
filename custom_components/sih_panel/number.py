"""Automatyczna zmiana strony co X minut (0 – wyłączona), do ustawienia w HA i w automatyzacjach."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import EntityCategory, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import SihPanelConfigEntry
from .encja import urzadzenie
from .panel import PanelManager


async def async_setup_entry(
    hass: HomeAssistant, entry: SihPanelConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities([ZmianaStrony(hass, entry.runtime_data)])


class ZmianaStrony(NumberEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "zmiana_co"
    _attr_icon = "mdi:timer-sync-outline"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_native_min_value = 0
    _attr_native_max_value = 1440
    _attr_native_step = 1
    _attr_native_unit_of_measurement = UnitOfTime.MINUTES
    _attr_mode = NumberMode.BOX

    def __init__(self, hass: HomeAssistant, manager: PanelManager) -> None:
        self._m = manager
        self._attr_unique_id = f"{manager.entry.entry_id}_zmiana_co"
        urzadzenie(self, hass, manager)

    @property
    def native_value(self) -> float:
        return self._m.zmiana_co

    async def async_set_native_value(self, value: float) -> None:
        await self._m.async_ustaw_zmiane(int(value))

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._m.add_strona_listener(self.async_write_ha_state))
