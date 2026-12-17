"""Ponowne uruchomienie modułu SIH Note."""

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
        async_add_entities([UruchomPonownie(hass, entry.runtime_data)])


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
