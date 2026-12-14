"""Wybór strony wyświetlanej na panelu (do kart i automatyzacji)."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import SihPanelConfigEntry
from .encja import urzadzenie
from .panel import PanelManager


async def async_setup_entry(
    hass: HomeAssistant, entry: SihPanelConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities([WyborStrony(hass, entry.runtime_data)])


def nazwy_stron(strony: list[dict]) -> list[str]:
    """Nazwy aktywnych stron; powtórzone nazwy dostają numer, żeby dało się je wybrać."""
    wynik: list[str] = []
    for s in strony:
        nazwa = s.get("nazwa") or s.get("id") or "Strona"
        kandydat, n = nazwa, 2
        while kandydat in wynik:
            kandydat = f"{nazwa} ({n})"
            n += 1
        wynik.append(kandydat)
    return wynik


class WyborStrony(SelectEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "strona"

    def __init__(self, hass: HomeAssistant, manager: PanelManager) -> None:
        self._m = manager
        self._attr_unique_id = f"{manager.entry.entry_id}_strona"
        urzadzenie(self, hass, manager)

    @property
    def options(self) -> list[str]:
        return nazwy_stron(self._m.pages)

    @property
    def current_option(self) -> str | None:
        opcje = self.options
        return opcje[self._m.page_index % len(opcje)] if opcje else None

    async def async_select_option(self, option: str) -> None:
        await self._m.async_show_page(self.options.index(option))

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._m.add_strona_listener(self.async_write_ha_state))
