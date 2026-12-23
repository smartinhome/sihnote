"""Zarządzanie jednym panelem: dane z HA, strony, przycisk, wysyłka obrazu."""

from __future__ import annotations

import asyncio
import copy
import hashlib
from collections.abc import Callable
from datetime import datetime, timedelta
import logging
from pathlib import Path
import random
import time
from typing import Any

import aiohttp
from PIL import Image

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import CALLBACK_TYPE, Event, EventStateChangedData, HassJob, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.importlib import async_import_module
from homeassistant.helpers.event import (
    async_call_later,
    async_track_state_change_event,
    async_track_time_change,
    async_track_time_interval,
)
from homeassistant.helpers.storage import Store
from homeassistant.helpers.template import Template
from homeassistant.util import dt as dt_util

from .const import (
    CONF_DEVICE_ID,
    CONF_LABEL,
    CONF_MODUL_ID,
    CONF_PAGES,
    CONF_POW_MIN,
    CONF_POW_WYGLAD,
    CONF_TODO,
    CONF_TOKEN,
    CONF_WEATHER,
    DOMAIN,
    EVENT_BUTTON,
    NAZWA,
)
from . import odjazdy, uklad, zdjecia
from .klient import BladModulu, KlientNote, ZlyKlucz
from .pages import renderuj
from .powiadomienia import MAKS_KOLEJKA, Powiadomienie
from .render import DanePanelu, Pogoda, Prognoza, StanEncji, Wydarzenie
from .zmiany import PamiecZmian

_LOGGER = logging.getLogger(__name__)

# Zmiana encji na stronie: krótka zwłoka zbiera kilka zmian naraz (np. scena
# włącza 5 świateł), a odstęp chroni e-papier przed czujnikami raportującymi co sekundę.
ZWLOKA_ZMIANY = 0.5
MIN_ODSTEP_ZMIAN = 5.0

FOLDER_ZDJEC = "sihnote"          # podfolder lokalnych multimediów HA na zdjęcia z modułu i edytora
MAKS_ZDJECIE = 30 * 1024 * 1024
PONOW_ZDJECIE_S = 300             # nieudane wczytanie zdjęcia – następna próba po 5 min
ODSWIEZ_KAMERE_S = 900            # obraz z kamery / encji image: nowa klatka co 15 min (pełne odświeżenie ekranu)


def _float(v: Any) -> float | None:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


class PanelManager:
    """Jeden fizyczny panel – moduł SIH Note w sieci lokalnej."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        opts = {**entry.data, **entry.options}
        self.host: str | None = entry.data.get(CONF_HOST)
        self.modul_id: str | None = entry.data.get(CONF_MODUL_ID)
        self.klient = KlientNote(hass, self.host, entry.data.get(CONF_TOKEN)) if self.host else None
        # Stary wpis (panel z ESPHome) wskazuje urządzenie ESPHome; moduł dostaje własne urządzenie
        self.device_id: str | None = entry.data.get(CONF_DEVICE_ID)
        self.online = False          # WebSocket zdarzeń z modułem otwarty
        self.rssi: int | None = None
        self.temp_uklad: float | None = None   # czujnik w krzemie ESP32-C3
        self.czas_pracy: int | None = None     # sekundy od startu modułu
        self.temp_ekran: int | None = None     # czujnik sterownika e-papieru (odczyt przy odświeżeniu)
        self.pelne_co: int | None = None       # co tyle szybkich odświeżeń jedno pełne (ustawienie modułu)
        self._status_task: asyncio.Task | None = None
        self.wersja: str | None = None
        self.beta = False            # opcja „także wersje beta” przy starcie wpisu (wykrycie zmiany)
        self.weather: str | None = opts.get(CONF_WEATHER)
        self.todo: str | None = opts.get(CONF_TODO) or None
        self.label: str = opts.get(CONF_LABEL) or ""
        self._stare_strony: list[str] | None = opts.get(CONF_PAGES)  # sprzed edytora – tylko do 1. zapisu
        self.page_index = 0
        # Strony z edytora (zapisywane w .storage/sih_panel.<entry_id>)
        self._store: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}")
        self.strony: list[dict] = []
        self._zmiany = PamiecZmian(hass, entry, f"{DOMAIN}.{entry.entry_id}.zmiany")

        self._prognozy: dict[str, tuple[list[dict], list[dict]]] = {}  # encja → (dzienna, godzinowa)
        self._listy: dict[str, list[str]] = {}                          # encja todo → zadania
        self._todo_unsub: CALLBACK_TYPE | None = None
        self._kalendarze: dict[str, list[Wydarzenie]] = {}                # encja calendar → wydarzenia
        self._kal_unsub: CALLBACK_TYPE | None = None
        self._historie: dict[str, list[tuple[float, float]]] = {}       # „encja|godziny” → punkty
        self._slupki: dict[str, list[tuple[float, float]]] = {}         # „encja|okres|agregacja” → statystyki
        self._rozklady: dict[str, odjazdy.Rozklad] = {}      # przystanek → ostatnie znane odjazdy
        # Powiadomienia na ekranie: kolejka (pierwsze jest pokazywane) i odliczanie do zniknięcia
        self._powiadomienia: list[Powiadomienie] = []
        self._pow_cancel: CALLBACK_TYPE | None = None
        self._pow_nr = 0
        self.pow_wyglad: str = opts.get(CONF_POW_WYGLAD) or "ekran"
        self.pow_min: int = int(opts.get(CONF_POW_MIN, 30))
        # Warunki stron: dostępność przy ostatnim sprawdzeniu (pojawienie się strony, zniknięcie bieżącej)
        self._dostepnosc: dict[str, bool] = {}
        self._warunki_unsub: CALLBACK_TYPE | None = None
        self._zdjecia: dict[str, tuple[Image.Image, Any]] = {}          # źródło → (obraz „L”, znacznik pliku)
        self._zdjecia_bledy: dict[str, float] = {}                      # źródło → kiedy się nie udało
        self._powrot_cancel: CALLBACK_TYPE | None = None   # powrót na stronę domyślną po bezczynności
        self._chwila_cancel: CALLBACK_TYPE | None = None   # koniec strony pokazanej „na chwilę”
        self._rotacja_cancel: CALLBACK_TYPE | None = None  # następna automatyczna zmiana strony
        self.zmiana_co = 0                                 # automatyczna zmiana strony co tyle minut (0 – wyłączona)
        self._encje_unsub: CALLBACK_TYPE | None = None   # stany encji z bieżącej strony
        self._zmiana_cancel: CALLBACK_TYPE | None = None
        self._ostatnia_zmiana = 0.0                       # time.monotonic() ostatniej wysyłki po zmianie
        self._na_panelu: str | None = None                # skrót obrazu, który moduł ostatnio dostał

        self._unsub: list[CALLBACK_TYPE] = []
        self._nasluch: asyncio.Task | None = None
        self._render_lock = asyncio.Lock()
        self._wysylka_lock = asyncio.Lock()
        self.last_png: bytes | None = None
        self.last_render: datetime | None = None
        self._listeners: list[Callable[[], None]] = []         # nowy podgląd
        self._stan_listeners: list[Callable[[], None]] = []    # połączenie, sygnał Wi-Fi
        self._przycisk_listeners: list[Callable[[str], None]] = []
        self._strona_listeners: list[Callable[[], None]] = []   # zmiana strony albo listy stron

    # ── Cykl życia ──────────────────────────────────────────────────────────
    async def async_start(self) -> None:
        await self._load_pages()
        await self._zmiany.async_load()
        self._zmiany.sledz(uklad.ze_zmiana(self.strony))
        self._planuj_powrot()
        self._planuj_rotacje()
        await self.hass.async_add_executor_job(self._utworz_folder_zdjec)
        self._zarejestruj_urzadzenie()
        hass = self.hass
        self._unsub.append(async_track_time_change(hass, self._on_minute, second=0))
        self._unsub.append(async_track_time_interval(hass, self._refresh_forecast, timedelta(minutes=30)))
        self._unsub.append(async_track_time_interval(hass, self._refresh_todo, timedelta(minutes=10)))
        self._unsub.append(async_track_time_interval(hass, self._refresh_calendars, timedelta(minutes=30)))
        self._unsub.append(async_track_time_interval(hass, self._refresh_histories, timedelta(minutes=5)))
        # Po północy nowy zakres dni (siatka miesiąca, „za ile dni”)
        self._unsub.append(async_track_time_change(hass, self._po_polnocy, hour=0, minute=0, second=5))
        self._subscribe_todo()
        self._subscribe_entities()
        self._subscribe_warunki()

        await self._refresh_forecast()
        await self._refresh_todo()
        await self._refresh_calendars()
        await self._refresh_histories()
        self._dostepnosc = self._dostepnosc_stron()
        await self.async_render()
        if self.klient:
            # Po połączeniu (_on_polaczenie) od razu wysyłamy obraz
            self._nasluch = self.entry.async_create_background_task(
                hass, self.klient.nasluch(self._on_wiadomosc, self._on_polaczenie), f"{DOMAIN} {self.host}"
            )
        else:
            _LOGGER.warning(
                "Panel „%s” czeka na moduł SIH Note: wgraj firmware SIH Note i dodaj wykryty moduł "
                "(Ustawienia → Urządzenia i usługi) – strony zostaną przeniesione",
                self.entry.title,
            )

    @callback
    def _zarejestruj_urzadzenie(self) -> None:
        if not self.modul_id or not self.klient:
            return
        dev = dr.async_get(self.hass).async_get_or_create(
            config_entry_id=self.entry.entry_id,
            identifiers={(DOMAIN, self.modul_id)},
            manufacturer="SmartInHome",
            model="SIH Note 4,2″",
            name=NAZWA,
            configuration_url=self.klient.adres,
        )
        self.device_id = dev.id

    @callback
    def async_stop(self) -> None:
        for unsub in self._unsub:
            unsub()
        self._unsub.clear()
        self._zmiany.stop()
        if self._nasluch:
            self._nasluch.cancel()
            self._nasluch = None
        if self._todo_unsub:
            self._todo_unsub()
            self._todo_unsub = None
        if self._kal_unsub:
            self._kal_unsub()
            self._kal_unsub = None
        if self._encje_unsub:
            self._encje_unsub()
            self._encje_unsub = None
        if self._warunki_unsub:
            self._warunki_unsub()
            self._warunki_unsub = None
        if self._pow_cancel:
            self._pow_cancel()
            self._pow_cancel = None
        if self._zmiana_cancel:
            self._zmiana_cancel()
            self._zmiana_cancel = None
        self._anuluj_chwile()
        if self._powrot_cancel:
            self._powrot_cancel()
            self._powrot_cancel = None
        if self._rotacja_cancel:
            self._rotacja_cancel()
            self._rotacja_cancel = None

    # ── Strony z edytora ────────────────────────────────────────────────────
    async def _load_pages(self) -> None:
        dane = await self._store.async_load()
        strony = None
        if dane and dane.get("strony"):
            try:
                strony = uklad.waliduj(dane["strony"])
            except Exception as err:  # noqa: BLE001 – uszkodzony zapis nie może wyłączyć panelu
                _LOGGER.error("Zapisane strony są nieprawidłowe (%s) – wczytuję stronę domyślną", err)
        if strony is None:
            strony = uklad.poczatkowe(self._stare_strony, self.label)
            self.strony = strony
            await self._store.async_save(self._do_zapisu())
        self.strony = strony
        self.zmiana_co = int((dane or {}).get("zmiana_co") or 0)
        # Strona sprzed restartu HA
        biezaca = (dane or {}).get("biezaca")
        aktywne = [s["id"] for s in self.pages]
        self.page_index = aktywne.index(biezaca) if biezaca in aktywne else 0
        self._powiadom_strona()   # encje powstają przed wczytaniem stron

    def _do_zapisu(self) -> dict[str, Any]:
        return {
            "strony": self.strony,
            "biezaca": self.current_page.get("id") if self.strony else None,
            "zmiana_co": self.zmiana_co,
        }

    async def async_save_pages(self, strony: list[dict]) -> list[dict]:
        """Zapis z edytora: walidacja, zapis na dysk, odświeżenie danych i panelu."""
        biezaca = self.current_page.get("id") if self.strony else None
        strony = uklad.waliduj(strony)
        self.strony = strony
        aktywne = [s["id"] for s in self.pages]
        self.page_index = aktywne.index(biezaca) if biezaca in aktywne else 0
        await self._store.async_save(self._do_zapisu())
        self._zmiany.sledz(uklad.ze_zmiana(strony))
        self._powiadom_strona()
        self._planuj_powrot()
        self._planuj_rotacje()
        self._subscribe_todo()
        self._subscribe_entities()
        self._subscribe_warunki()
        await self._ensure_sources(self.strony)
        self._dostepnosc = self._dostepnosc_stron()
        await self.async_push()
        return strony

    @property
    def pages(self) -> list[dict]:
        """Strony przełączane przyciskiem (aktywne); co najmniej jedna."""
        return [s for s in self.strony if s.get("aktywna", True)] or self.strony[:1]

    def _sources(self, strony: list[dict]) -> tuple[set[str], set[str], set[str]]:
        encje: set[str] = set()
        pogody: set[str] = set()
        listy: set[str] = set()
        for s in strony:
            e, p, l = uklad.zrodla(s)
            encje |= e
            pogody |= {x or self.weather or "" for x in p}
            listy |= {x or self.todo or "" for x in l}
        pogody.discard("")
        listy.discard("")
        if self.weather:
            pogody.add(self.weather)
        if self.todo:
            listy.add(self.todo)
        return encje, pogody, listy

    async def _ensure_sources(self, strony: list[dict]) -> None:
        """Pobierz prognozy / zadania dla encji, których jeszcze nie znamy (nowe elementy)."""
        _, pogody, listy = self._sources(strony)
        for w in pogody - self._prognozy.keys():
            await self._refresh_weather(w)
        for t in listy - self._listy.keys():
            await self._refresh_list(t)
        for k in self._calendars(strony) - self._kalendarze.keys():
            await self._refresh_calendar(k)
        for encja, godz in self._charts(strony):
            if uklad.klucz_wykresu(encja, godz) not in self._historie:
                await self._refresh_history(encja, godz)
        for encja, okres, agr in self._bars(strony):
            if uklad.klucz_slupkow(encja, okres, agr) not in self._slupki:
                await self._refresh_slupki(encja, okres, agr)

    # ── Zdjęcia ─────────────────────────────────────────────────────────────
    def _folder_zdjec(self) -> tuple[str, Path] | None:
        """(id katalogu multimediów, ścieżka podfolderu sihnote)."""
        katalogi = self.hass.config.media_dirs
        if not katalogi:
            return None
        klucz = "local" if "local" in katalogi else next(iter(katalogi))
        return klucz, Path(katalogi[klucz]) / FOLDER_ZDJEC

    def _utworz_folder_zdjec(self) -> None:
        if (f := self._folder_zdjec()) is None:
            return
        try:
            f[1].mkdir(parents=True, exist_ok=True)
        except OSError as err:
            _LOGGER.debug("Nie utworzono folderu zdjęć %s: %s", f[1], err)

    async def _zaladuj_zdjecia(self, strona: dict) -> None:
        potrzebne = uklad.zdjecia(strona)
        pokazy = uklad.pokazy(strona)
        for zrodlo in potrzebne:
            if not await self._zaladuj_pokaz(zrodlo, *pokazy.get(zrodlo, (60, False))):
                await self._zaladuj_zdjecie(zrodlo)
        # Pamięć: zostają zdjęcia z zapisanych stron i bieżącego podglądu
        uzywane = potrzebne.union(*(uklad.zdjecia(s) for s in self.strony))
        for zrodlo in [z for z in self._zdjecia if z not in uzywane][: max(0, len(self._zdjecia) - 6)]:
            self._zdjecia.pop(zrodlo, None)

    def _folder_lokalny(self, zrodlo: str) -> Path | None:
        """media-source://media_source/<katalog>/<ścieżka> → ścieżka na dysku (bez sprawdzania, czy to folder)."""
        if not zrodlo.startswith("media-source://media_source/"):
            return None
        if Path(zrodlo).suffix.lower() in zdjecia.ROZSZERZENIA:
            return None
        katalog, _, rel = zrodlo.removeprefix("media-source://media_source/").partition("/")
        if (baza := self.hass.config.media_dirs.get(katalog)) is None:
            return None
        sciezka = (Path(baza) / rel).resolve()
        if Path(baza).resolve() not in (sciezka, *sciezka.parents):
            return None   # poza folderem multimediów
        return sciezka

    async def _zaladuj_pokaz(self, zrodlo: str, co_ile: int, losowo: bool) -> bool:
        """Pokaz slajdów: źródło to folder – co co_ile minut inne zdjęcie. False = to nie folder."""
        if (folder := self._folder_lokalny(zrodlo)) is None:
            return False

        def wybierz() -> tuple[Path, float] | None:
            if not folder.is_dir():
                return None
            pliki = sorted(
                (p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in zdjecia.ROZSZERZENIA),
                key=lambda p: p.name.lower(),
            )
            if not pliki:
                return None
            slot = int(time.time() // (max(1, co_ile) * 60))
            # losowo: ta sama kolejność w obrębie slotu (nie skacze przy każdym rysowaniu)
            i = random.Random(slot).randrange(len(pliki)) if losowo else slot % len(pliki)
            return pliki[i], pliki[i].stat().st_mtime

        try:
            wybor = await self.hass.async_add_executor_job(wybierz)
        except OSError as err:
            _LOGGER.warning("Nie odczytano folderu zdjęć %s: %s", folder, err)
            return True
        if wybor is None:
            if not await self.hass.async_add_executor_job(folder.is_dir):
                return False   # nie folder – zwykły plik bez rozszerzenia
            self._zdjecia.pop(zrodlo, None)   # pusty folder – ramka z podpowiedzią
            return True
        plik, mtime = wybor
        if (w := self._zdjecia.get(zrodlo)) and w[1] == (str(plik), mtime):
            return True
        try:
            img = await self.hass.async_add_executor_job(zdjecia.wczytaj_plik, plik)
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Nie wczytano zdjęcia %s: %s", plik, err)
            return True
        self._zdjecia[zrodlo] = (img, (str(plik), mtime))
        return True

    async def _zaladuj_zdjecie(self, zrodlo: str) -> None:
        teraz = time.monotonic()
        if teraz - self._zdjecia_bledy.get(zrodlo, -PONOW_ZDJECIE_S) < PONOW_ZDJECIE_S:
            return
        try:
            sciezka: Path | None = None
            url = zrodlo
            # Kamera i encja image dają w multimediach strumień – bierzemy z encji pojedynczą klatkę
            for domena in ("camera", "image"):
                if zrodlo.startswith(f"media-source://{domena}/"):
                    if (w := self._zdjecia.get(zrodlo)) and teraz - w[1] < ODSWIEZ_KAMERE_S:
                        return
                    modul = await async_import_module(self.hass, f"homeassistant.components.{domena}")
                    klatka = await modul.async_get_image(self.hass, zrodlo.split("/", 3)[3])
                    img = await self.hass.async_add_executor_job(zdjecia.wczytaj_bajty, klatka.content)
                    self._zdjecia_bledy.pop(zrodlo, None)
                    self._zdjecia[zrodlo] = (img, teraz)
                    return
            if zrodlo.startswith("media-source://"):
                from homeassistant.components import media_source  # noqa: PLC0415 – tylko gdy są zdjęcia
                media = await media_source.async_resolve_media(self.hass, zrodlo, None)
                sciezka = getattr(media, "path", None)
                url = media.url
            if sciezka is not None:
                znacznik = await self.hass.async_add_executor_job(lambda: Path(sciezka).stat().st_mtime)
                if (w := self._zdjecia.get(zrodlo)) and w[1] == znacznik:
                    return
                img = await self.hass.async_add_executor_job(zdjecia.wczytaj_plik, sciezka)
            else:
                if zrodlo in self._zdjecia:
                    return
                znacznik = 0.0
                img = await self.hass.async_add_executor_job(zdjecia.wczytaj_bajty, await self._pobierz(url))
        except Exception as err:  # noqa: BLE001 – złe zdjęcie nie może zatrzymać panelu
            self._zdjecia_bledy[zrodlo] = teraz
            self._zdjecia.pop(zrodlo, None)
            _LOGGER.warning("Nie wczytano zdjęcia %s: %s", zrodlo, err)
            return
        self._zdjecia_bledy.pop(zrodlo, None)
        self._zdjecia[zrodlo] = (img, znacznik)

    async def _pobierz(self, url: str) -> bytes:
        if url.startswith("/"):
            from homeassistant.components.media_player.browse_media import (  # noqa: PLC0415
                async_process_play_media_url,
            )
            url = async_process_play_media_url(self.hass, url)
        sesja = async_get_clientsession(self.hass)
        async with sesja.get(url, timeout=aiohttp.ClientTimeout(total=30)) as r:
            r.raise_for_status()
            dane = await r.content.read(MAKS_ZDJECIE + 1)
        if len(dane) > MAKS_ZDJECIE:
            raise HomeAssistantError("Zdjęcie jest za duże")
        return dane

    async def async_pokaz_zdjecie(self, zrodlo: str, na_ile: timedelta | None = None) -> None:
        """Strona „Zdjęcie” na cały ekran z tym zdjęciem (tworzona przy pierwszym użyciu) i przejście na nią."""
        strony = copy.deepcopy(self.strony)
        for s in strony:
            if s["id"] == uklad.ID_STRONY_ZDJECIA:
                s["aktywna"] = True
                el = next((e for e in s["elementy"] if e.get("typ") == "zdjecie"), None)
                if el:
                    el["zrodlo"] = zrodlo
                else:
                    s["elementy"].insert(0, uklad.strona_zdjecia(zrodlo)["elementy"][0])
                break
        else:
            if len(strony) >= uklad.MAX_STRON:
                raise HomeAssistantError(f"Panel ma już {uklad.MAX_STRON} stron – usuń którąś w edytorze")
            strony.append(uklad.strona_zdjecia(zrodlo))
        poprzednia = self.current_page["id"] if self.strony else None
        await self.async_save_pages(strony)
        await self.async_show_page(uklad.ID_STRONY_ZDJECIA, na_ile, wroc_do=poprzednia)

    async def _zdjecie_z_modulu(self) -> None:
        """Zdjęcie wgrane na stronie modułu: zapis w multimediach HA (folder sihnote) i pokazanie."""
        if not self.klient or (folder := self._folder_zdjec()) is None:
            return
        try:
            dane = await self.klient.pobierz_zdjecie()
            await self.hass.async_add_executor_job(zdjecia.wczytaj_bajty, dane)   # czy to w ogóle obraz
            nazwa = f"sihnote-{dt_util.now().strftime('%Y%m%d-%H%M%S')}.jpg"

            def zapisz() -> None:
                folder[1].mkdir(parents=True, exist_ok=True)
                (folder[1] / nazwa).write_bytes(dane)

            await self.hass.async_add_executor_job(zapisz)
            await self.async_pokaz_zdjecie(f"media-source://media_source/{folder[0]}/{FOLDER_ZDJEC}/{nazwa}")
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Nie udało się odebrać zdjęcia z SIH Note: %s", err)

    def _charts(self, strony: list[dict]) -> set[tuple[str, int]]:
        wynik: set[tuple[str, int]] = set()
        for s in strony:
            wynik |= uklad.wykresy(s)
        return wynik

    def _bars(self, strony: list[dict]) -> set[tuple[str, str, str]]:
        wynik: set[tuple[str, str, str]] = set()
        for s in strony:
            wynik |= uklad.slupki(s)
        return wynik

    def _calendars(self, strony: list[dict]) -> set[str]:
        wynik: set[str] = set()
        for s in strony:
            wynik |= uklad.kalendarze(s)
        return wynik

    @callback
    def _subscribe_todo(self) -> None:
        if self._todo_unsub:
            self._todo_unsub()
            self._todo_unsub = None
        _, _, listy = self._sources(self.strony)
        if listy:
            self._todo_unsub = async_track_state_change_event(self.hass, sorted(listy), self._on_todo_changed)
        if self._kal_unsub:
            self._kal_unsub()
            self._kal_unsub = None
        if kal := self._calendars(self.strony):
            self._kal_unsub = async_track_state_change_event(self.hass, sorted(kal), self._on_calendar_changed)

    @callback
    def _subscribe_entities(self) -> None:
        """Słuchaj encji widocznych na bieżącej stronie – ich zmiana od razu trafia na panel."""
        if self._encje_unsub:
            self._encje_unsub()
            self._encje_unsub = None
        if not self.strony:
            return
        encje, pogody, _ = uklad.zrodla(self.current_page)
        encje |= {p or self.weather or "" for p in pogody}
        encje |= self._encje_zbiorcze(self.current_page)
        encje.discard("")
        if encje:
            self._encje_unsub = async_track_state_change_event(self.hass, sorted(encje), self._on_entity_changed)

    @callback
    def _on_entity_changed(self, event: Event[EventStateChangedData]) -> None:
        if self._zmiana_cancel is not None:
            return  # wysyłka już zaplanowana – pokaże też tę zmianę
        czekaj = max(ZWLOKA_ZMIANY, MIN_ODSTEP_ZMIAN - (time.monotonic() - self._ostatnia_zmiana))
        self._zmiana_cancel = async_call_later(
            self.hass, czekaj, HassJob(self._po_zmianie, "sih_panel zmiana encji", cancel_on_shutdown=True)
        )

    async def _po_zmianie(self, _now: datetime) -> None:
        self._zmiana_cancel = None
        # Zmiana niewidoczna na ekranie (np. ta sama wartość po zaokrągleniu) nie jest wysyłana
        if await self.async_push():
            self._ostatnia_zmiana = time.monotonic()

    # ── Dane z HA ───────────────────────────────────────────────────────────
    async def _get_forecast(self, encja: str, typ: str) -> list[dict]:
        try:
            resp = await self.hass.services.async_call(
                "weather", "get_forecasts", {"type": typ},
                target={"entity_id": encja}, blocking=True, return_response=True,
            )
        except (HomeAssistantError, ValueError) as err:
            _LOGGER.debug("Prognoza %s dla %s niedostępna: %s", typ, encja, err)
            return []
        return (resp or {}).get(encja, {}).get("forecast", []) or []

    async def _refresh_weather(self, encja: str) -> None:
        self._prognozy[encja] = (await self._get_forecast(encja, "daily"), await self._get_forecast(encja, "hourly"))

    async def _refresh_forecast(self, _now: datetime | None = None) -> None:
        _, pogody, _ = self._sources(self.strony)
        for encja in pogody:
            await self._refresh_weather(encja)

    async def _refresh_list(self, encja: str) -> None:
        try:
            resp = await self.hass.services.async_call(
                "todo", "get_items", {"status": ["needs_action"]},
                target={"entity_id": encja}, blocking=True, return_response=True,
            )
        except (HomeAssistantError, ValueError) as err:
            _LOGGER.debug("Lista zadań %s niedostępna: %s", encja, err)
            return
        items = (resp or {}).get(encja, {}).get("items", []) or []
        self._listy[encja] = [i.get("summary", "") for i in items if i.get("summary")]

    async def _refresh_calendar(self, encja: str) -> None:
        """Wydarzenia od początku siatki bieżącego miesiąca (z końcówką poprzedniego) na ~2 miesiące naprzód."""
        teraz = dt_util.now()
        od = teraz.replace(day=1, hour=0, minute=0, second=0, microsecond=0) - timedelta(days=6)
        do = teraz.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=70)
        try:
            resp = await self.hass.services.async_call(
                "calendar", "get_events",
                {"start_date_time": od.isoformat(), "end_date_time": do.isoformat()},
                target={"entity_id": encja}, blocking=True, return_response=True,
            )
        except (HomeAssistantError, ValueError) as err:
            _LOGGER.debug("Kalendarz %s niedostępny: %s", encja, err)
            return
        wynik: list[Wydarzenie] = []
        for e in (resp or {}).get(encja, {}).get("events", []) or []:
            start, koniec = str(e.get("start", "")), str(e.get("end", ""))
            tytul = str(e.get("summary") or "").strip()
            if not tytul:
                continue
            if len(start) == 10:                     # cały dzień: daty, koniec wyłącznie
                d0 = dt_util.parse_date(start)
                d1 = dt_util.parse_date(koniec) if len(koniec) == 10 else None
                if d0 is None:
                    continue
                wynik.append(Wydarzenie(tytul, d0, d1 if d1 and d1 > d0 else d0 + timedelta(days=1)))
            else:
                t0 = dt_util.parse_datetime(start)
                t1 = dt_util.parse_datetime(koniec) if koniec else None
                if t0 is None:
                    continue
                t0 = dt_util.as_local(t0)
                # Koniec o północy nie zajmuje już następnego dnia (20:00–00:00 to jeden dzień)
                k = (dt_util.as_local(t1) - timedelta(seconds=1)).date() if t1 else t0.date()
                wynik.append(Wydarzenie(tytul, t0.date(), max(k, t0.date()) + timedelta(days=1), f"{t0:%H:%M}"))
        self._kalendarze[encja] = wynik

    async def _refresh_history(self, encja: str, godziny: int) -> None:
        """Historia liczbowa encji z recordera, zredukowana do ~400 punktów."""
        try:
            from homeassistant.components.recorder import get_instance, history
        except ImportError:
            return
        teraz = dt_util.utcnow()
        start = teraz - timedelta(hours=godziny)
        try:
            stany = await get_instance(self.hass).async_add_executor_job(
                lambda: history.state_changes_during_period(
                    self.hass, start, teraz, encja, no_attributes=True, include_start_time_state=True,
                )
            )
        except Exception as err:  # noqa: BLE001 – brak recordera / encji nie może zatrzymać panelu
            _LOGGER.debug("Historia %s niedostępna: %s", encja, err)
            return
        punkty: list[tuple[float, float]] = []
        for s in stany.get(encja, []):
            try:
                v = float(s.state)
            except (TypeError, ValueError):
                continue
            punkty.append((max(s.last_changed.timestamp(), start.timestamp()), v))
        # Redukcja: średnie w 400 przedziałach czasu (wykres ma najwyżej 400 kolumn)
        if len(punkty) > 400:
            krok = godziny * 3600 / 400
            t0 = start.timestamp()
            kosze: dict[int, list[float]] = {}
            for t, v in punkty:
                kosze.setdefault(int((t - t0) // krok), []).append(v)
            punkty = [(t0 + (k + 0.5) * krok, sum(vs) / len(vs)) for k, vs in sorted(kosze.items())]
        self._historie[uklad.klucz_wykresu(encja, godziny)] = punkty

    async def _refresh_histories(self, _now: datetime | None = None) -> None:
        for encja, godz in self._charts(self.strony):
            await self._refresh_history(encja, godz)
        for encja, okres, agr in self._bars(self.strony):
            await self._refresh_slupki(encja, okres, agr)

    def _agregacja(self, encja: str, agr: str) -> str:
        """„auto”: liczniki (state_class total/total_increasing) – suma, czujniki – średnia."""
        if agr != "auto":
            return agr
        st = self.hass.states.get(encja)
        klasa = st.attributes.get("state_class") if st else None
        return "suma" if klasa in ("total", "total_increasing") else "srednia"

    async def _refresh_slupki(self, encja: str, okres: str, agr: str) -> None:
        """Statystyki długoterminowe (jak panel Energia): zmiana w okresie albo max/średnia/min."""
        try:
            from homeassistant.components.recorder import get_instance, statistics
        except ImportError:
            return
        ile, per = uklad.OKRESY.get(okres, uklad.OKRESY["7d"])
        teraz = dt_util.now()
        if per == "hour":
            start = teraz.replace(minute=0, second=0, microsecond=0) - timedelta(hours=ile - 1)
        elif per == "day":
            start = dt_util.start_of_local_day() - timedelta(days=ile - 1)
        else:
            r, m = divmod(teraz.year * 12 + teraz.month - 1 - (ile - 1), 12)
            start = dt_util.start_of_local_day().replace(year=r, month=m + 1, day=1)
        rodzaj = self._agregacja(encja, agr)
        pole = {"suma": "change", "max": "max", "srednia": "mean", "min": "min"}.get(rodzaj, "mean")
        try:
            wynik = await get_instance(self.hass).async_add_executor_job(
                statistics.statistics_during_period, self.hass, dt_util.as_utc(start), None, {encja}, per, None, {pole},
            )
        except Exception as err:  # noqa: BLE001 – brak recordera / statystyk nie może zatrzymać panelu
            _LOGGER.debug("Statystyki %s niedostępne: %s", encja, err)
            return
        punkty: list[tuple[float, float]] = []
        for w in wynik.get(encja, []):
            v, ts = w.get(pole), w.get("start")
            if v is None or ts is None:
                continue
            punkty.append((ts.timestamp() if isinstance(ts, datetime) else float(ts), float(v)))
        punkty.sort()
        godzina = teraz.replace(minute=0, second=0, microsecond=0)
        poczatek = godzina if per == "hour" else dt_util.start_of_local_day()
        if per == "month":
            poczatek = poczatek.replace(day=1)
        await self._dolicz_biezaca_godzine(encja, rodzaj, pole, punkty, poczatek, godzina)
        self._slupki[uklad.klucz_slupkow(encja, okres, agr)] = punkty

    async def _dolicz_biezaca_godzine(
        self, encja: str, rodzaj: str, pole: str, punkty: list[tuple[float, float]], poczatek: datetime, godzina: datetime,
    ) -> None:
        """Statystyki długoterminowe mają tylko pełne godziny – trwającą dolicza się z 5-minutowych.

        Bez tego słupek bieżącej godziny byłby zawsze pusty, a „dziś” spóźnione nawet o godzinę.
        """
        from homeassistant.components.recorder import get_instance, statistics  # noqa: PLC0415

        try:
            wynik = await get_instance(self.hass).async_add_executor_job(
                statistics.statistics_during_period, self.hass, dt_util.as_utc(godzina), None, {encja}, "5minute", None, {pole},
            )
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Statystyki 5-minutowe %s niedostępne: %s", encja, err)
            return
        nowe = [float(w[pole]) for w in wynik.get(encja, []) if w.get(pole) is not None]
        if not nowe:
            return
        t0 = poczatek.timestamp()
        dotad = punkty.pop()[1] if punkty and punkty[-1][0] >= t0 else None
        if rodzaj == "suma":
            v = sum(nowe) + (dotad or 0.0)
        elif rodzaj in ("max", "min"):
            v = (max if rodzaj == "max" else min)(nowe if dotad is None else [*nowe, dotad])
        else:
            v = sum(nowe) / len(nowe)
            if dotad is not None:   # średnia ważona czasem: pełne godziny i trwająca
                pelne, reszta = (godzina.timestamp() - t0) / 3600, len(nowe) / 12
                v = (dotad * pelne + v * reszta) / (pelne + reszta)
        punkty.append((t0, v))

    async def _refresh_calendars(self, _now: datetime | None = None) -> None:
        for encja in self._calendars(self.strony):
            await self._refresh_calendar(encja)

    async def _po_polnocy(self, _now: datetime) -> None:
        await self._refresh_calendars()
        await self.async_push()

    async def _refresh_todo(self, _now: datetime | None = None) -> None:
        _, _, listy = self._sources(self.strony)
        for encja in listy:
            await self._refresh_list(encja)

    @callback
    def _pogoda(self, encja: str, teraz: datetime) -> Pogoda:
        pogoda = Pogoda()
        if st := self.hass.states.get(encja):
            if st.state not in (STATE_UNKNOWN, STATE_UNAVAILABLE):
                pogoda.stan = st.state
            atr = st.attributes
            pogoda.temp = _float(atr.get("temperature"))
            pogoda.wilgotnosc = _float(atr.get("humidity"))
            pogoda.wiatr = _float(atr.get("wind_speed"))
            pogoda.wiatr_jedn = str(atr.get("wind_speed_unit") or "km/h")
            pogoda.wiatr_kierunek = _float(atr.get("wind_bearing"))
            pogoda.cisnienie = _float(atr.get("pressure"))
            pogoda.cisnienie_jedn = str(atr.get("pressure_unit") or "hPa")
            pogoda.odczuwalna = _float(atr.get("apparent_temperature"))
            pogoda.porywy = _float(atr.get("wind_gust_speed"))
            pogoda.uv = _float(atr.get("uv_index"))
            pogoda.zachmurzenie = _float(atr.get("cloud_coverage"))
            pogoda.zasieg = _float(atr.get("visibility"))
            pogoda.zasieg_jedn = str(atr.get("visibility_unit") or "km")
            pogoda.rosa = _float(atr.get("dew_point"))
            pogoda.opady_jedn = str(atr.get("precipitation_unit") or "mm")
        dzienna, godzinowa = self._prognozy.get(encja, ([], []))
        dzis = teraz.date()
        for f in dzienna:
            dt = dt_util.parse_datetime(str(f.get("datetime", "")))
            if not dt:
                continue
            dt = dt_util.as_local(dt)
            if dt.date() < dzis:
                continue
            p = Prognoza(czas=dt, stan=f.get("condition"), temp=_float(f.get("temperature")),
                         temp_min=_float(f.get("templow")), opady=_float(f.get("precipitation_probability")),
                         ilosc=_float(f.get("precipitation")), wiatr=_float(f.get("wind_speed")))
            if dt.date() == dzis and pogoda.dzis_max is None:
                pogoda.dzis_max, pogoda.dzis_min, pogoda.opady = p.temp, p.temp_min, p.opady
            if len(pogoda.dni) < 8:
                pogoda.dni.append(p)
        for f in godzinowa:
            dt = dt_util.parse_datetime(str(f.get("datetime", "")))
            if not dt or dt_util.as_local(dt) < teraz - timedelta(minutes=59):
                continue
            pogoda.godziny.append(Prognoza(czas=dt_util.as_local(dt), stan=f.get("condition"),
                                           temp=_float(f.get("temperature")),
                                           opady=_float(f.get("precipitation_probability")),
                                           ilosc=_float(f.get("precipitation")), wiatr=_float(f.get("wind_speed"))))
            if len(pogoda.godziny) >= 48:
                break
        # „potem”: pierwszy inny stan w prognozie godzinowej na najbliższe 12 h
        koniec = teraz + timedelta(hours=12)
        for f in godzinowa:
            dt = dt_util.parse_datetime(str(f.get("datetime", "")))
            if not dt or dt <= teraz or dt > koniec:
                continue
            if (c := f.get("condition")) and c != pogoda.stan:
                pogoda.potem = c
                break
        return pogoda

    @callback
    def _encje_zbiorcze(self, strona: dict) -> set[str]:
        """Encje, których element szuka sam: czujniki baterii oraz otwarte okna i drzwi."""
        wynik: set[str] = set()
        if uklad.ma_baterie(strona):
            wynik |= {s.entity_id for s in self.hass.states.async_all("sensor")
                      if s.attributes.get("device_class") == "battery"}
        if uklad.ma_otwarte(strona):
            wynik |= {s.entity_id for s in self.hass.states.async_all("binary_sensor")
                      if s.attributes.get("device_class") in uklad.KLASY_OTWARCIA}
        return wynik

    @callback
    def _stan(self, encja: str) -> StanEncji | None:
        st = self.hass.states.get(encja)
        if st is None:
            return None
        wpis = er.async_get(self.hass).async_get(encja)
        precyzja = None
        ikona = st.attributes.get("icon")
        if wpis:
            ikona = wpis.icon or ikona or wpis.original_icon
            opcje = wpis.options.get("sensor", {})
            precyzja = opcje.get("display_precision", opcje.get("suggested_display_precision"))
        proste = {k: v for k, v in st.attributes.items() if isinstance(v, (str, int, float, bool))}
        return StanEncji(
            stan=st.state,
            nazwa=st.name,
            jednostka=st.attributes.get("unit_of_measurement"),
            klasa=st.attributes.get("device_class"),
            ikona=ikona,
            precyzja=precyzja if isinstance(precyzja, int) else None,
            atrybuty=proste,
            domena=st.domain,
            zmieniono=dt_util.as_local(self._zmiany.od_kiedy(st)),
        )

    @callback
    def _rozklad(self, encja: str, teraz: datetime) -> odjazdy.Rozklad | None:
        """Odjazdy z encji; przy przerwie w danych przewoźnika – ostatnie znane."""
        st = self.hass.states.get(encja)
        if st is not None and odjazdy.ATRYBUT in st.attributes:
            r = odjazdy.z_atrybutow(st.attributes, teraz, st.name)
            self._rozklady[encja] = r
            return r
        if (stary := self._rozklady.get(encja)) is not None:
            return odjazdy.ostatni_znany(stary)
        return None if st is None or st.state in ("unavailable", "unknown") else odjazdy.Rozklad(st.name, poprawny=False)

    @callback
    def _szablony(self, strona: dict) -> dict[str, str]:
        """Szablony HA w elementach Tekst – liczone przy każdym rysowaniu (co minutę i po zmianach)."""
        wynik: dict[str, str] = {}
        for el_id, tekst in uklad.szablony(strona).items():
            try:
                wynik[el_id] = str(Template(tekst, self.hass).async_render(parse_result=False))
            except Exception as err:  # noqa: BLE001 – zły szablon nie może zatrzymać panelu
                _LOGGER.debug("Szablon %s: %s", el_id, err)
                wynik[el_id] = "błąd szablonu"
        return wynik

    @callback
    def _snapshot(self, strona: dict | None = None) -> DanePanelu:
        teraz = dt_util.now()
        strona = strona if strona is not None else self.current_page
        encje, pogody, listy = self._sources([strona])

        # Wskaźnik stron liczy tylko strony w rotacji (z bieżącą, nawet gdy pokazana mimo warunku)
        aktywne = [s["id"] for s in self.pages if s["id"] == strona.get("id") or self._dostepnosc.get(s["id"], True)]
        return DanePanelu(
            teraz=teraz,
            pogoda=self._pogoda(self.weather, teraz) if self.weather else Pogoda(),
            zadania=list(self._listy.get(self.todo or "", [])),
            podpis=self.label,
            wifi_dbm=float(self.rssi) if self.online and self.rssi is not None else None,
            strona=aktywne.index(strona["id"]) if strona.get("id") in aktywne else self.page_index,
            stron=len(aktywne),
            stany={
                e: s for e in encje | self._encje_zbiorcze(strona)
                if (s := self._stan(e)) is not None
            },
            pogody={p: self._pogoda(p, teraz) for p in pogody},
            listy={t: list(self._listy.get(t, [])) for t in listy},
            domyslna_pogoda=self.weather,
            domyslne_zadania=self.todo,
            miejsce=(self.hass.config.latitude, self.hass.config.longitude),
            kalendarze={k: list(self._kalendarze.get(k, [])) for k in uklad.kalendarze(strona)},
            odjazdy={e: r for e in uklad.odjazdy(strona) if (r := self._rozklad(e, teraz)) is not None},
            teksty=self._szablony(strona),
            zdjecia={z: self._zdjecia[z][0] for z in uklad.zdjecia(strona) if z in self._zdjecia},
            historie={
                uklad.klucz_wykresu(e, g): list(self._historie.get(uklad.klucz_wykresu(e, g), []))
                for e, g in uklad.wykresy(strona)
            },
            slupki={
                uklad.klucz_slupkow(e, o, a): list(self._slupki.get(uklad.klucz_slupkow(e, o, a), []))
                for e, o, a in uklad.slupki(strona)
            },
        )

    # ── Render i wysyłka ────────────────────────────────────────────────────
    @property
    def current_page(self) -> dict:
        return self.pages[self.page_index % len(self.pages)]

    async def async_preview(self, strona: dict, pozycja: list[int] | None = None) -> bytes:
        """Podgląd strony z edytora (bez zapisu i bez wysyłki na panel)."""
        strona = uklad.waliduj([strona])[0]
        await self._ensure_sources([strona])
        await self._zaladuj_zdjecia(strona)
        dane = self._snapshot(strona)
        if pozycja:
            dane.strona, dane.stron = pozycja[0], max(1, pozycja[1])
        obraz = await self.hass.async_add_executor_job(renderuj, strona, dane)
        return obraz.podglad

    async def async_render(self) -> bytes:
        """Rysuje bieżącą stronę; zwraca dane dla modułu, podgląd PNG zostaje w last_png."""
        async with self._render_lock:
            await self._zaladuj_zdjecia(self.current_page)
            dane = self._snapshot()
            pow_ = (self._powiadomienia[0], 1, len(self._powiadomienia)) if self._powiadomienia else None
            obraz = await self.hass.async_add_executor_job(renderuj, self.current_page, dane, pow_)
            self.last_png = obraz.podglad
            self.last_render = dane.teraz
        for listener in self._listeners:
            listener()
        return obraz.urzadzenie

    @callback
    def add_listener(self, cb: Callable[[], None]) -> CALLBACK_TYPE:
        self._listeners.append(cb)
        return lambda: self._listeners.remove(cb)

    @callback
    def add_stan_listener(self, cb: Callable[[], None]) -> CALLBACK_TYPE:
        self._stan_listeners.append(cb)
        return lambda: self._stan_listeners.remove(cb)

    @callback
    def add_strona_listener(self, cb: Callable[[], None]) -> CALLBACK_TYPE:
        self._strona_listeners.append(cb)
        return lambda: self._strona_listeners.remove(cb)

    @callback
    def _powiadom_strona(self) -> None:
        for cb in self._strona_listeners:
            cb()

    @callback
    def add_przycisk_listener(self, cb: Callable[[str], None]) -> CALLBACK_TYPE:
        self._przycisk_listeners.append(cb)
        return lambda: self._przycisk_listeners.remove(cb)

    async def async_push(self, pelny: bool = False) -> bool:
        """Rysuje stronę i wysyła ją do modułu, jeśli różni się od tej na ekranie.

        pelny=True: wyślij zawsze, z pełnym odświeżeniem ekranu (czyści ślady).
        Zwraca True, gdy obraz trafił do modułu.
        """
        dane = await self.async_render()
        if not self.klient or not self.online:
            return False  # moduł niepołączony – po połączeniu dostanie aktualny obraz
        skrot = hashlib.sha1(dane).hexdigest()
        async with self._wysylka_lock:
            if skrot == self._na_panelu and not pelny:
                return False
            try:
                await self.klient.wyslij(dane, pelny)
            except ZlyKlucz:
                self._zly_klucz()
                return False
            except BladModulu as err:
                _LOGGER.debug("Nie wysłano obrazu do SIH Note: %s", err)
                return False
            self._na_panelu = skrot
        return True

    @callback
    def _zly_klucz(self) -> None:
        _LOGGER.warning("SIH Note %s odrzucił klucz (odłączony na stronie modułu?) – potrzebne ponowne parowanie", self.host)
        self.online = False
        if self._nasluch:
            self._nasluch.cancel()
            self._nasluch = None
        self._powiadom()
        self.entry.async_start_reauth(self.hass)

    @callback
    def _powiadom(self) -> None:
        for cb in self._stan_listeners:
            cb()

    # ── Moduł ───────────────────────────────────────────────────────────────
    async def _on_polaczenie(self, ok: bool) -> None:
        self.online = ok
        self._powiadom()
        if ok:
            _LOGGER.debug("SIH Note %s połączony", self.host)
            self._na_panelu = None  # moduł mógł się zrestartować – dostaje bieżący obraz
            await self.async_push()

    async def _on_wiadomosc(self, dane: dict) -> None:
        typ = dane.get("typ")
        if typ in ("witaj", "stan"):
            if isinstance(dane.get("rssi"), int):
                self.rssi = dane["rssi"]
            wersja = dane.get("wersja")
            if wersja and wersja != self.wersja and self.device_id:
                self.wersja = wersja
                dr.async_get(self.hass).async_update_device(self.device_id, sw_version=wersja)
            self._powiadom()
            # Moduł zgłasza stan co minutę – wtedy też temperatury (osobne zapytanie, nie blokuje zdarzeń)
            if self.klient and not (self._status_task and not self._status_task.done()):
                self._status_task = self.entry.async_create_background_task(
                    self.hass, self._odczytaj_status(), f"{DOMAIN} stan modułu"
                )
        elif typ == "przycisk" and isinstance(dane.get("akcja"), str):
            await self._przycisk(dane["akcja"])
        elif typ == "zdjecie":
            self.entry.async_create_task(self.hass, self._zdjecie_z_modulu(), f"{DOMAIN} zdjęcie")

    async def _odczytaj_status(self) -> None:
        try:
            st = await self.klient.status()
        except BladModulu as err:
            _LOGGER.debug("Stan modułu %s niedostępny: %s", self.host, err)
            return
        t = st.get("chip_temp")
        self.temp_uklad = round(float(t), 1) if isinstance(t, (int, float)) and -40 <= t <= 125 else None
        up = st.get("uptime")
        self.czas_pracy = int(up) if isinstance(up, (int, float)) and up >= 0 else None
        e = (st.get("ekran") or {}).get("temp_czujnik")
        self.temp_ekran = e if isinstance(e, int) and -40 <= e <= 85 else None   # -128 – jeszcze bez odczytu
        pc = (st.get("ekran") or {}).get("pelne_co")
        self.pelne_co = pc if isinstance(pc, int) and pc > 0 else None
        self._powiadom()

    async def async_ustaw_pelne_co(self, ile: int) -> None:
        """Co tyle szybkich odświeżeń moduł robi jedno pełne (zapis w module, jak na jego stronie)."""
        if not self.klient:
            raise HomeAssistantError("Panel nie ma modułu SIH Note")
        try:
            await self.klient.ustaw_ekran(pelne_co=int(ile))
        except BladModulu as err:
            raise HomeAssistantError(f"Moduł nie zapisał ustawienia: {err}") from err
        self.pelne_co = int(ile)
        self._powiadom()

    async def async_restart_modulu(self) -> None:
        if not self.klient:
            raise HomeAssistantError("Panel nie ma modułu SIH Note")
        try:
            await self.klient.restart()
        except BladModulu as err:
            raise HomeAssistantError(f"Moduł nie odpowiada: {err}") from err

    async def _przycisk(self, typ: str) -> None:
        self.hass.bus.async_fire(
            EVENT_BUTTON, {"device_id": self.device_id, "typ": typ, "strona": self.current_page["nazwa"]}
        )
        for cb in self._przycisk_listeners:
            cb(typ)
        if self._powiadomienia:
            # Dotknięcie przy powiadomieniu zamyka je (strona się nie zmienia)
            await self.async_zamknij_powiadomienie()
            return
        if typ == "single":
            await self.async_next_page(1)
        elif typ == "double":
            await self.async_next_page(-1)
        elif typ == "long":
            await self.async_show_page(self._indeks_domyslnej())

    # ── Strony ──────────────────────────────────────────────────────────────
    def _indeks_domyslnej(self) -> int:
        """Numer strony domyślnej wśród przełączanych (bez zaznaczonej – pierwsza)."""
        return next((i for i, s in enumerate(self.pages) if s.get("domyslna")), 0)

    @callback
    def _anuluj_chwile(self) -> None:
        if self._chwila_cancel:
            self._chwila_cancel()
            self._chwila_cancel = None

    @callback
    def _planuj_powrot(self) -> None:
        """Po każdej zmianie strony: odlicz od nowa czas do powrotu na stronę domyślną."""
        if self._powrot_cancel:
            self._powrot_cancel()
            self._powrot_cancel = None
        if not self.strony or self.zmiana_co:   # przy automatycznej zmianie stron powrót nie ma sensu
            return
        dom = self._indeks_domyslnej()
        minuty = self.pages[dom].get("powrot_min", 0)
        if not minuty or self.page_index % len(self.pages) == dom:
            return

        async def wroc(_now: datetime) -> None:
            self._powrot_cancel = None
            await self.async_show_page(self._indeks_domyslnej())

        self._powrot_cancel = async_call_later(
            self.hass, minuty * 60, HassJob(wroc, "sih_panel powrót na stronę domyślną", cancel_on_shutdown=True)
        )

    @callback
    def _planuj_rotacje(self) -> None:
        """Odlicz od nowa czas do następnej automatycznej zmiany strony.

        Wołane po każdej zmianie strony, więc ręczna zmiana (przycisk, akcja) daje pełny czas.
        """
        if self._rotacja_cancel:
            self._rotacja_cancel()
            self._rotacja_cancel = None
        minuty = self.czas_strony()
        if not minuty or len(self.pages) < 2:
            return

        async def dalej(_now: datetime) -> None:
            self._rotacja_cancel = None
            # Strona „na chwilę” i powiadomienie na cały ekran mają pierwszeństwo – zmiana po ich końcu
            if self._chwila_cancel or any(p.wyglad == "ekran" for p in self._powiadomienia):
                self._planuj_rotacje()
                return
            await self.async_next_page(1)

        self._rotacja_cancel = async_call_later(
            self.hass, minuty * 60, HassJob(dalej, "sih_panel automatyczna zmiana strony", cancel_on_shutdown=True)
        )

    def czas_strony(self) -> int:
        """Ile minut bieżąca strona jest w rotacji: własny czas strony albo „Zmiana strony co”."""
        if not self.strony:
            return self.zmiana_co
        return int(self.current_page.get("czas_min") or 0) or self.zmiana_co

    async def async_ustaw_zmiane(self, minuty: int) -> None:
        """Automatyczna zmiana strony co `minuty` (0 – wyłączona); zapamiętywana z układem stron."""
        self.zmiana_co = max(0, int(minuty))
        await self._store.async_save(self._do_zapisu())
        self._planuj_rotacje()
        self._planuj_powrot()
        self._powiadom_strona()

    async def async_show_page(
        self, page: str | int, na_ile: timedelta | None = None, wroc_do: str | None = None
    ) -> None:
        """Strona po numerze, identyfikatorze, nazwie albo kluczu strony wbudowanej.

        na_ile: po tym czasie panel wraca na stronę sprzed zmiany (wroc_do: jej id, gdy znana wcześniej).
        """
        pages = self.pages
        poprzednia = wroc_do or (self.current_page["id"] if pages else None)
        if isinstance(page, str) and page.strip().lstrip("-").isdigit():
            page = int(page)
        if isinstance(page, int):
            self.page_index = page % len(pages)
        else:
            szukana = page.strip().lower()
            for i, s in enumerate(pages):
                if szukana in (s["id"].lower(), s["nazwa"].lower(), str(s.get("klucz", "")).lower()):
                    self.page_index = i
                    break
            else:
                _LOGGER.warning("Nie ma aktywnej strony „%s”", page)
                return
        # Każda zmiana strony (przycisk, akcja, edytor) kończy poprzednie „na chwilę”
        self._anuluj_chwile()
        if na_ile and na_ile.total_seconds() > 0 and poprzednia and poprzednia != self.current_page["id"]:

            async def koniec(_now: datetime) -> None:
                self._chwila_cancel = None
                if poprzednia in [s["id"] for s in self.pages]:
                    await self.async_show_page(poprzednia)

            self._chwila_cancel = async_call_later(
                self.hass, na_ile.total_seconds(), HassJob(koniec, "sih_panel koniec strony na chwilę", cancel_on_shutdown=True)
            )
        self._planuj_powrot()
        self._planuj_rotacje()
        self._subscribe_entities()
        await self._store.async_save(self._do_zapisu())   # strona po restarcie HA
        self._powiadom_strona()
        await self.async_push()

    async def async_next_page(self, step: int = 1) -> None:
        """O `step` stron w rotacji – strony bez spełnionego warunku są pomijane."""
        n = len(self.pages)
        teraz = dt_util.now()
        i = self.page_index % n
        kier = 1 if step >= 0 else -1
        for _ in range(abs(step)):
            for _ in range(n):
                i = (i + kier) % n
                if self._dostepna(self.pages[i], teraz):
                    break
        await self.async_show_page(i)

    # ── Warunki stron ───────────────────────────────────────────────────────
    def _dostepna(self, strona: dict, teraz: datetime | None = None) -> bool:
        encje, _, _ = uklad.zrodla(strona)
        if (e := uklad.encja_warunku(strona)):
            encje.add(e)
        stany = {e: s for e in encje if (s := self._stan(e)) is not None}
        return uklad.strona_dostepna(strona, stany, self._kalendarze, teraz or dt_util.now())

    def _dostepnosc_stron(self) -> dict[str, bool]:
        teraz = dt_util.now()
        return {s["id"]: self._dostepna(s, teraz) for s in self.pages}

    @callback
    def _subscribe_warunki(self) -> None:
        """Encje z warunków stron (i elementów stron z „pomiń pustą”) – zmiana od razu sprawdza rotację."""
        if self._warunki_unsub:
            self._warunki_unsub()
            self._warunki_unsub = None
        encje: set[str] = set()
        for s in self.pages:
            if (e := uklad.encja_warunku(s)):
                encje.add(e)
            if s.get("pomin_puste"):
                encje |= {el["pokaz_encja"] for el in s.get("elementy", []) if el.get("pokaz_encja")}
        if encje:
            self._warunki_unsub = async_track_state_change_event(self.hass, sorted(encje), self._on_warunek)

    async def _on_warunek(self, _event: Event[EventStateChangedData]) -> None:
        await self._sprawdz_warunki()

    async def _sprawdz_warunki(self) -> bool:
        """Strona, która właśnie się pojawiła z opcją „pokaż od razu” – na ekran; bieżąca, która zniknęła – dalej.

        Zwraca True, gdy strona została już narysowana (nie trzeba rysować jej drugi raz).
        """
        stare, nowe = self._dostepnosc, self._dostepnosc_stron()
        self._dostepnosc = nowe
        if not self.strony or stare == nowe:
            return False
        biezaca = self.current_page["id"]
        for s in self.pages:
            if s.get("od_razu") and nowe.get(s["id"]) and stare.get(s["id"]) is False and s["id"] != biezaca:
                await self.async_show_page(s["id"])
                return True
        if stare.get(biezaca) and not nowe.get(biezaca) and any(nowe.values()):
            await self.async_next_page(1)
            return True
        await self.async_push()   # wskaźnik stron
        return True

    # ── Powiadomienia ───────────────────────────────────────────────────────
    @property
    def powiadomienia(self) -> list[Powiadomienie]:
        return list(self._powiadomienia)

    async def async_powiadom(
        self, tresc: str, tytul: str = "", *, dopisek: str = "", ikona: str = "",
        wyglad: str | None = None, na_ile: timedelta | None = None,
    ) -> None:
        """Powiadomienie na ekranie. Kolejne czekają w kolejce; dotknięcie przycisku zamyka bieżące."""
        teraz = dt_util.now()
        if na_ile is None:
            na_ile = timedelta(minutes=self.pow_min)
        self._pow_nr += 1
        czas = na_ile if na_ile.total_seconds() > 0 else None
        pierwsze = not self._powiadomienia
        p = Powiadomienie(
            tresc=str(tresc).strip(), tytul=str(tytul or "").strip(), dopisek=str(dopisek or "").strip(),
            ikona=str(ikona or "").strip(), wyglad=wyglad or self.pow_wyglad, przyszlo=teraz,
            czas=czas, znika=teraz + czas if czas and pierwsze else None, id=self._pow_nr,
        )
        self._powiadomienia.append(p)
        del self._powiadomienia[:-MAKS_KOLEJKA]
        self._planuj_znikanie()
        self._powiadom()
        # Pierwsze powiadomienie z pełnym odświeżeniem – czysty obraz widoczny z daleka
        await self.async_push(pelny=pierwsze)

    async def async_zamknij_powiadomienie(self, wszystkie: bool = False) -> bool:
        if not self._powiadomienia:
            return False
        bylo_ekran = self._powiadomienia[0].wyglad == "ekran"
        if wszystkie:
            self._powiadomienia.clear()
        else:
            self._powiadomienia.pop(0)
        self._planuj_znikanie()
        self._powiadom()
        # Powrót z czarnego ekranu powiadomienia na stronę – pełne odświeżenie bez śladów
        await self.async_push(pelny=bylo_ekran and not self._powiadomienia)
        return True

    @callback
    def _planuj_znikanie(self) -> None:
        if self._pow_cancel:
            self._pow_cancel()
            self._pow_cancel = None
        if not self._powiadomienia:
            return
        # Czas liczy się od pokazania – czekające w kolejce nie znika, zanim ktoś je zobaczy
        p = self._powiadomienia[0]
        if p.czas and p.znika is None:
            p.znika = dt_util.now() + p.czas
        if p.znika is None:
            return
        za = max(0.0, (p.znika - dt_util.now()).total_seconds())
        self._pow_cancel = async_call_later(
            self.hass, za + 0.1, HassJob(self._po_czasie, "sih_panel koniec powiadomienia", cancel_on_shutdown=True)
        )

    async def _po_czasie(self, now: datetime) -> None:
        self._pow_cancel = None
        teraz = max(dt_util.utcnow(), now)   # czas z licznika HA (w testach przesuwany)
        if self._powiadomienia and (z := self._powiadomienia[0].znika) and z <= teraz:
            await self.async_zamknij_powiadomienie()
        else:
            self._planuj_znikanie()

    # ── Zdarzenia ───────────────────────────────────────────────────────────
    async def _on_minute(self, _now: datetime) -> None:
        # Godziny pokazywania i warunki z kalendarza zmieniają się z czasem
        if not await self._sprawdz_warunki():
            await self.async_push()

    async def _on_calendar_changed(self, event: Event[EventStateChangedData]) -> None:
        await self._refresh_calendar(event.data["entity_id"])
        if not await self._sprawdz_warunki():
            await self.async_push()

    async def _on_todo_changed(self, event: Event[EventStateChangedData]) -> None:
        await self._refresh_list(event.data["entity_id"])
        await self.async_push()
