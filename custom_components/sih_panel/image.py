"""Encja obrazu – podgląd tego, co jest na panelu (do kart w dashboardzie HA)."""

from __future__ import annotations

from homeassistant.components.image import ImageEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import SihPanelConfigEntry
from .encja import urzadzenie
from .panel import PanelManager


async def async_setup_entry(
    hass: HomeAssistant, entry: SihPanelConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities([PodgladPanelu(hass, entry.runtime_data)])


class PodgladPanelu(ImageEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "podglad"
    _attr_content_type = "image/png"

    def __init__(self, hass: HomeAssistant, manager: PanelManager) -> None:
        super().__init__(hass)
        self._m = manager
        self._attr_unique_id = f"{manager.entry.entry_id}_podglad"
        urzadzenie(self, hass, manager)

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._m.add_listener(self._updated))

    @callback
    def _updated(self) -> None:
        self._attr_image_last_updated = self._m.last_render
        self.async_write_ha_state()

    async def async_image(self) -> bytes | None:
        if self._m.last_png is None:
            await self._m.async_render()
        return self._m.last_png
