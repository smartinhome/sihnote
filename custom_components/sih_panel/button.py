"""Przyciski modułu: następna strona, pełne odświeżenie ekranu, ponowne uruchomienie."""

from __future__ import annotations

from homeassistant.components.button import ButtonDeviceClass, ButtonEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import SihPanelConfigEntry
from .encja import urzadzenie
from .panel import PanelManager


async def async_setup_entry(
    hass: HomeAssistant, entry: SihPanelConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    if entry.runtime_data.klient:
        m = entry.runtime_data
        async_add_entities([NastepnaStrona(hass, m), PelneOdswiezenie(hass, m), UruchomPonownie(hass, m)])


class UruchomPonownie(ButtonEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "restart"
    _attr_device_class = ButtonDeviceClass.RESTART
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, hass: HomeAssistant, manager: PanelManager) -> None:
        self._m = manager
        self._attr_unique_id = f"{manager.entry.entry_id}_restart"
        urzadzenie(self, hass, manager)

    @property
    def available(self) -> bool:
        return self._m.online

    async def async_press(self) -> None:
        await self._m.async_restart_modulu()

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._m.add_stan_listener(self.async_write_ha_state))


class NastepnaStrona(ButtonEntity):
    """Jak dotknięcie przycisku na module – do kart na pulpicie i automatyzacji."""

    _attr_has_entity_name = True
    _attr_translation_key = "nastepna_strona"
    _attr_icon = "mdi:page-next-outline"

    def __init__(self, hass: HomeAssistant, manager: PanelManager) -> None:
        self._m = manager
        self._attr_unique_id = f"{manager.entry.entry_id}_nastepna_strona"
        urzadzenie(self, hass, manager)

    async def async_press(self) -> None:
        await self._m.async_next_page(1)


class PelneOdswiezenie(ButtonEntity):
    """Bieżąca strona od nowa pełnym odświeżeniem – czyści ślady poprzednich obrazów."""

    _attr_has_entity_name = True
    _attr_translation_key = "pelne_odswiezenie"
    _attr_icon = "mdi:refresh"

    def __init__(self, hass: HomeAssistant, manager: PanelManager) -> None:
        self._m = manager
        self._attr_unique_id = f"{manager.entry.entry_id}_pelne_odswiezenie"
        urzadzenie(self, hass, manager)

    @property
    def available(self) -> bool:
        return self._m.online

    async def async_press(self) -> None:
        await self._m.async_push(pelny=True)

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._m.add_stan_listener(self.async_write_ha_state))
