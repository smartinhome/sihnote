"""Ustawienia liczbowe: automatyczna zmiana strony co X minut i pełne odświeżenie co N szybkich."""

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
    m = entry.runtime_data
    encje: list[NumberEntity] = [ZmianaStrony(hass, m)]
    if m.klient:
        encje.append(PelneOdswiezenieCo(hass, m))
    async_add_entities(encje)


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


class PelneOdswiezenieCo(NumberEntity):
    """Co tyle szybkich odświeżeń moduł robi jedno pełne (mniej – czystszy obraz, częstsze mignięcie)."""

    _attr_has_entity_name = True
    _attr_translation_key = "pelne_co"
    _attr_icon = "mdi:refresh-auto"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_native_min_value = 1
    _attr_native_max_value = 200
    _attr_native_step = 1
    _attr_mode = NumberMode.BOX

    def __init__(self, hass: HomeAssistant, manager: PanelManager) -> None:
        self._m = manager
        self._attr_unique_id = f"{manager.entry.entry_id}_pelne_co"
        urzadzenie(self, hass, manager)

    @property
    def available(self) -> bool:
        return self._m.online and self._m.pelne_co is not None

    @property
    def native_value(self) -> int | None:
        return self._m.pelne_co

    async def async_set_native_value(self, value: float) -> None:
        await self._m.async_ustaw_pelne_co(int(value))

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._m.add_stan_listener(self.async_write_ha_state))
