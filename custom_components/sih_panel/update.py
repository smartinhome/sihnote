"""Aktualizacje z poziomu HA: firmware modułu i sama integracja (wydania z GitHub)."""

from __future__ import annotations

import asyncio
from pathlib import Path
import json
import logging
from typing import Any

from homeassistant.components.update import UpdateDeviceClass, UpdateEntity, UpdateEntityFeature
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import WERSJA, SihPanelConfigEntry
from .aktualizacje import (
    KoordynatorWydan,
    Wydanie,
    klucz_wersji,
    nowsza,
    pliki_integracji,
    pobierz_archiwum,
    podmien_integracje,
)
from .const import CONF_BETA, DOMAIN
from .encja import urzadzenie
from .klient import BladModulu
from .panel import PanelManager

_LOGGER = logging.getLogger(__name__)

KATALOG = Path(__file__).parent
WLASCICIEL = f"{DOMAIN}_integracja"   # hass.data: wpis, przy którym jest encja aktualizacji integracji
ISSUE_RESTART = "restart_po_aktualizacji"
CZAS_OTA = 600   # s – pobranie, zapis i restart modułu
ODSTEP = 2.0     # s – co tyle pytamy moduł o postęp


async def async_setup_entry(
    hass: HomeAssistant, entry: SihPanelConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    m = entry.runtime_data
    koordynator = KoordynatorWydan(hass, entry)
    encje: list[UpdateEntity] = []
    if m.klient:
        encje.append(FirmwareModulu(koordynator, m))
    # Integracja jest jedna na cały HA – encja przy pierwszym module
    if hass.data.get(WLASCICIEL) in (None, entry.entry_id):
        hass.data[WLASCICIEL] = entry.entry_id

        @callback
        def _zwolnij() -> None:
            hass.data.pop(WLASCICIEL, None)

        entry.async_on_unload(_zwolnij)
        encje.append(IntegracjaSihNote(koordynator, m))
    async_add_entities(encje)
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


class IntegracjaSihNote(_Aktualizacja):
    _attr_translation_key = "integracja"
    _attr_supported_features = UpdateEntityFeature.INSTALL | UpdateEntityFeature.RELEASE_NOTES

    def __init__(self, koordynator: KoordynatorWydan, m: PanelManager) -> None:
        super().__init__(koordynator, m, "integracja")
        self._zainstalowana: str | None = None   # czeka na restart HA

    @property
    def _wydanie(self) -> Wydanie | None:
        dane = self.coordinator.data
        return dane.najnowsze(self._beta) if dane else None

    @property
    def installed_version(self) -> str:
        return self._zainstalowana or WERSJA

    @property
    def latest_version(self) -> str:
        w = self._wydanie
        if w and w.integracja and nowsza(w.integracja, self.installed_version):
            return w.integracja
        return self.installed_version

    async def async_install(self, version: str | None, backup: bool, **kwargs: Any) -> None:
        w = self._wydanie
        if not w or not w.integracja or not nowsza(w.integracja, self.installed_version):
            raise HomeAssistantError("Brak nowszej wersji integracji do zainstalowania")
        self._attr_in_progress = True
        self.async_write_ha_state()
        hass = self.hass
        try:
            try:
                archiwum = await pobierz_archiwum(hass, w.tag)
            except Exception as err:  # noqa: BLE001 – każdy błąd sieci to „nie pobrano”
                raise HomeAssistantError(f"Nie pobrano wydania {w.tag}: {err}") from err
            try:
                pliki = await hass.async_add_executor_job(pliki_integracji, archiwum)
                nowa = json.loads(pliki["manifest.json"]).get("version")
                await hass.async_add_executor_job(
                    podmien_integracje, pliki, KATALOG, Path(hass.config.config_dir)
                )
            except (OSError, ValueError) as err:
                raise HomeAssistantError(f"Nie zainstalowano integracji: {err}") from err
            _LOGGER.info("Zainstalowano integrację SIH Note %s (%s) – potrzebny restart HA", nowa, w.tag)
            self._zainstalowana = nowa or w.integracja
            ir.async_create_issue(
                hass,
                DOMAIN,
                ISSUE_RESTART,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key=ISSUE_RESTART,
                translation_placeholders={"wersja": self._zainstalowana},
            )
        finally:
            self._attr_in_progress = False
            self.async_write_ha_state()
