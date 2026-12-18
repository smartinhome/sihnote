"""Aktualizacja firmware modułu z poziomu HA (wydania z GitHub).

Integrację aktualizuje Marketplace (dawniej HACS) – własna encja aktualizacji integracji
została usunięta, żeby SIH Note nie pojawiał się w Aktualizacjach dwa razy.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from homeassistant.components.update import UpdateDeviceClass, UpdateEntity, UpdateEntityFeature
from homeassistant.core import CoreState, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.start import async_at_started
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import SihPanelConfigEntry
from .aktualizacje import KoordynatorWydan, Wydanie, klucz_wersji, nowsza
from .const import CONF_BETA, DOMAIN
from .encja import urzadzenie
from .klient import BladModulu
from .panel import PanelManager
from .rynek import async_zgraj_marketplace

_LOGGER = logging.getLogger(__name__)

CZAS_OTA = 600   # s – pobranie, zapis i restart modułu
ODSTEP = 2.0     # s – co tyle pytamy moduł o postęp


async def async_setup_entry(
    hass: HomeAssistant, entry: SihPanelConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    m = entry.runtime_data
    koordynator = KoordynatorWydan(hass, entry)
    # Dawna encja aktualizacji integracji (do 0.12.0) – teraz robi to Marketplace
    rejestr = er.async_get(hass)
    if stara := rejestr.async_get_entity_id("update", DOMAIN, f"{entry.entry_id}_integracja"):
        rejestr.async_remove(stara)
    if not m.klient:
        return
    async_add_entities([FirmwareModulu(koordynator, m)])

    # Marketplace sam sprawdza repozytoria z linku co 48 h – po każdym pobraniu listy wydań mówimy mu o nowym
    blokada = asyncio.Lock()

    async def _zgraj() -> None:
        async with blokada:
            await async_zgraj_marketplace(hass, koordynator.data, True if entry.options.get(CONF_BETA) else None)

    @callback
    def _marketplace(*_: Any) -> None:
        if hass.state is CoreState.running and koordynator.data:   # wcześniej Marketplace może się jeszcze ładować
            entry.async_create_background_task(hass, _zgraj(), f"{DOMAIN} marketplace")

    entry.async_on_unload(koordynator.async_add_listener(_marketplace))
    entry.async_on_unload(async_at_started(hass, _marketplace))
    # Lista wydań w tle – start HA nie czeka na GitHub
    entry.async_create_background_task(hass, koordynator.async_refresh(), f"{DOMAIN} wydania")


class _Aktualizacja(CoordinatorEntity[KoordynatorWydan], UpdateEntity):
    _attr_has_entity_name = True

    def __init__(self, koordynator: KoordynatorWydan, m: PanelManager, klucz: str) -> None:
        super().__init__(koordynator)
        self._m = m
        self._attr_unique_id = f"{m.entry.entry_id}_{klucz}"
        urzadzenie(self, m.hass, m)

    @property
    def _beta(self) -> bool:
        return bool(self._m.entry.options.get(CONF_BETA))

    @property
    def available(self) -> bool:
        return True   # bez GitHub encja pokazuje po prostu zainstalowaną wersję

    def version_is_newer(self, latest_version: str, installed_version: str) -> bool:
        return nowsza(latest_version, installed_version)

    @property
    def _wydanie(self) -> Wydanie | None:
        raise NotImplementedError

    @property
    def release_url(self) -> str | None:
        w = self._wydanie
        return w.url if w else None

    @property
    def release_summary(self) -> str | None:
        w = self._wydanie
        if not w or not w.opis:
            return None
        return w.opis if len(w.opis) <= 255 else w.opis[:252] + "…"

    async def async_release_notes(self) -> str | None:
        w = self._wydanie
        return w.opis if w else None


class FirmwareModulu(_Aktualizacja):
    _attr_translation_key = "firmware"
    _attr_device_class = UpdateDeviceClass.FIRMWARE
    _attr_supported_features = (
        UpdateEntityFeature.INSTALL | UpdateEntityFeature.PROGRESS | UpdateEntityFeature.RELEASE_NOTES
    )

    def __init__(self, koordynator: KoordynatorWydan, m: PanelManager) -> None:
        super().__init__(koordynator, m, "firmware")

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self._m.add_stan_listener(self.async_write_ha_state))

    @property
    def available(self) -> bool:
        return self._m.online or bool(self._attr_in_progress)

    @property
    def _wydanie(self) -> Wydanie | None:
        dane = self.coordinator.data
        return dane.najnowsze(self._beta, firmware=True) if dane else None

    @property
    def installed_version(self) -> str | None:
        return self._m.wersja

    @property
    def latest_version(self) -> str | None:
        w = self._wydanie
        if w and nowsza(w.tag, self._m.wersja):
            return w.tag
        return self._m.wersja

    async def async_install(self, version: str | None, backup: bool, **kwargs: Any) -> None:
        w = self._wydanie
        klient = self._m.klient
        if not w or not klient or not nowsza(w.tag, self._m.wersja):
            raise HomeAssistantError("Brak nowszego firmware do zainstalowania")
        self._postep(0)
        try:
            try:
                await klient.aktualizuj(w.tag)
            except BladModulu as err:
                raise HomeAssistantError(f"Moduł nie zaczął aktualizacji: {err}") from err
            await self._czekaj_na(w.tag, klient)
        finally:
            self._attr_in_progress = False
            self._attr_update_percentage = None
            self.async_write_ha_state()

    async def _czekaj_na(self, tag: str, klient) -> None:
        petla = asyncio.get_running_loop()
        koniec = petla.time() + CZAS_OTA
        cel = klucz_wersji(tag)
        while petla.time() < koniec:
            await asyncio.sleep(ODSTEP)
            if self._m.online and klucz_wersji(self._m.wersja) == cel:
                return   # moduł wrócił z nową wersją
            try:
                st = await klient.stan_aktualizacji()
            except BladModulu:
                continue   # restart modułu
            stan = st.get("state")
            if stan == "failed":
                raise HomeAssistantError(f"Aktualizacja nieudana: {st.get('error') or 'błąd modułu'}")
            if stan == "uptodate":   # moduł pobrał wersję, którą już ma – nie czekać do końca limitu
                raise HomeAssistantError(f"Moduł nie zaktualizował się: {st.get('error') or 'wersja jest aktualna'}")
            if stan in ("downloading", "writing"):
                self._postep(int(st.get("progress") or 0))
            elif stan == "success":
                self._postep(100)
        raise HomeAssistantError("Moduł nie zgłosił nowej wersji po aktualizacji – sprawdź jego stronę")

    @callback
    def _postep(self, procent: int) -> None:
        self._attr_in_progress = True
        self._attr_update_percentage = max(0, min(100, procent))
        self.async_write_ha_state()

