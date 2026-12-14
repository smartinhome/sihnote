"""Wydania SIH Note na GitHub: firmware modułu i sama integracja.

Każde wydanie (tag vX.Y.Z albo vX.Y.Z-betaN) zawiera firmware (`sih-note.bin`)
i kod integracji w tym samym tagu repozytorium. Wersję integracji w wydaniu
czytamy z jej manifest.json w danym tagu.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, replace
from datetime import timedelta
import io
import json
import logging
from pathlib import Path
import re
import shutil
import zipfile

import aiohttp

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import DOMAIN, GH_REPO

_LOGGER = logging.getLogger(__name__)

URL_WYDANIA = f"https://api.github.com/repos/{GH_REPO}/releases?per_page=20"
URL_MANIFEST = f"https://raw.githubusercontent.com/{GH_REPO}/{{tag}}/custom_components/{DOMAIN}/manifest.json"
URL_ARCHIWUM = f"https://github.com/{GH_REPO}/archive/refs/tags/{{tag}}.zip"
PLIK_FIRMWARE = "sih-note.bin"
CZAS = aiohttp.ClientTimeout(total=30)
CO_ILE = timedelta(hours=6)

_WERSJA = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)(?:-?(?:beta|b)\.?(\d+))?$", re.IGNORECASE)


def klucz_wersji(wersja: str | None) -> tuple[int, int, int, int] | None:
    """v1.2.3 > v1.2.3-beta9 > v1.2.3-beta1; nierozpoznana wersja = None."""
    m = _WERSJA.match((wersja or "").strip())
    if not m:
        return None
    a, b, c, beta = m.groups()
    return int(a), int(b), int(c), int(beta) if beta else 1_000_000


def nowsza(a: str | None, b: str | None) -> bool:
    """Czy wersja a jest nowsza od b (nierozpoznane nigdy nie są nowsze)."""
    ka, kb = klucz_wersji(a), klucz_wersji(b)
    return ka is not None and kb is not None and ka > kb


@dataclass(frozen=True)
class Wydanie:
    tag: str
    beta: bool
    url: str
    opis: str
    firmware: bool            # ma plik sih-note.bin do aktualizacji przez sieć
    integracja: str | None    # wersja integracji w tym tagu (jeśli znana)


@dataclass
class Wydania:
    lista: list[Wydanie]

    def najnowsze(self, beta: bool, firmware: bool = False) -> Wydanie | None:
        """Najnowsze wydanie kanału (stabilny: bez bet; beta: wszystkie)."""
        kandydaci = [
            w for w in self.lista
            if (beta or not w.beta) and (not firmware or w.firmware) and klucz_wersji(w.tag)
        ]
        return max(kandydaci, key=lambda w: klucz_wersji(w.tag), default=None)


async def pobierz_wydania(hass: HomeAssistant) -> list[dict]:
    sesja = async_get_clientsession(hass)
    async with sesja.get(URL_WYDANIA, headers={"Accept": "application/vnd.github+json"}, timeout=CZAS) as r:
        if r.status in (403, 429):
            raise UpdateFailed("GitHub: limit zapytań, kolejna próba później")
        r.raise_for_status()
        dane = await r.json()
    return dane if isinstance(dane, list) else []


async def pobierz_manifest(hass: HomeAssistant, tag: str) -> dict:
    sesja = async_get_clientsession(hass)
    async with sesja.get(URL_MANIFEST.format(tag=tag), timeout=CZAS) as r:
        r.raise_for_status()
        return json.loads(await r.text())


class KoordynatorWydan(DataUpdateCoordinator[Wydania]):
    """Lista wydań z GitHub, odświeżana co 6 h (limit API bez logowania: 60 zapytań/h)."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name=f"{DOMAIN} wydania", update_interval=CO_ILE)
        self._manifesty: dict[str, str | None] = {}

    async def _async_update_data(self) -> Wydania:
        try:
            surowe = await pobierz_wydania(self.hass)
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as err:
            raise UpdateFailed(f"Brak listy wydań z GitHub: {err}") from err
        lista = [
            Wydanie(
                tag=d["tag_name"],
                beta=bool(d.get("prerelease")) or "beta" in d["tag_name"].lower(),
                url=d.get("html_url") or "",
                opis=d.get("body") or "",
                firmware=any(a.get("name") == PLIK_FIRMWARE for a in d.get("assets") or []),
                integracja=None,
            )
            for d in surowe
            if isinstance(d, dict) and d.get("tag_name") and not d.get("draft")
        ]
        wydania = Wydania(lista)
        # Wersja integracji tylko dla najnowszych wydań obu kanałów (najwyżej 2 pobrania)
        for beta in (False, True):
            w = wydania.najnowsze(beta)
            if w and w.tag not in self._manifesty:
                try:
                    self._manifesty[w.tag] = (await pobierz_manifest(self.hass, w.tag)).get("version")
                except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as err:
                    _LOGGER.debug("Brak manifest.json integracji w %s: %s", w.tag, err)
        wydania.lista = [replace(w, integracja=self._manifesty.get(w.tag)) for w in wydania.lista]
        return wydania


# ── Instalacja integracji ───────────────────────────────────────────────────

async def pobierz_archiwum(hass: HomeAssistant, tag: str) -> bytes:
    sesja = async_get_clientsession(hass)
    async with sesja.get(URL_ARCHIWUM.format(tag=tag), timeout=aiohttp.ClientTimeout(total=180)) as r:
        r.raise_for_status()
        return await r.read()


def pliki_integracji(archiwum: bytes) -> dict[str, bytes]:
    """Pliki custom_components/sih_panel z archiwum repozytorium (ścieżki względne)."""
    pliki: dict[str, bytes] = {}
    with zipfile.ZipFile(io.BytesIO(archiwum)) as z:
        for nazwa in z.namelist():
            czesci = nazwa.split("/")
            # <katalog-repo>/custom_components/sih_panel/<ścieżka>
            if len(czesci) < 4 or czesci[1] != "custom_components" or czesci[2] != DOMAIN or not czesci[-1]:
                continue
            wzgledna = czesci[3:]
            if any(c in ("", ".", "..", "__pycache__") for c in wzgledna) or "\\" in nazwa:
                continue
            pliki["/".join(wzgledna)] = z.read(nazwa)
    if "manifest.json" not in pliki or "__init__.py" not in pliki:
        raise ValueError("W archiwum nie ma integracji SIH Note")
    manifest = json.loads(pliki["manifest.json"])
    if manifest.get("domain") != DOMAIN:
        raise ValueError("Archiwum zawiera inną integrację")
    return pliki


def podmien_integracje(pliki: dict[str, bytes], cel: Path, robocze: Path) -> None:
    """Zapisuje nową wersję obok, przenosi pobrane czcionki i podmienia katalog.

    Poprzednia wersja zostaje w <config>/.sih_panel_poprzednia (poza custom_components,
    żeby HA nie wczytał jej jako drugiej integracji).
    """
    nowa = robocze / ".sih_panel_nowa"
    kopia = robocze / ".sih_panel_poprzednia"
    shutil.rmtree(nowa, ignore_errors=True)
    for sciezka, tresc in pliki.items():
        p = nowa / sciezka
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(tresc)
    # Czcionki pobierane przy pierwszym starcie nie są w repozytorium – zostają
    stare_czcionki = cel / "fonts"
    if stare_czcionki.is_dir():
        for f in stare_czcionki.iterdir():
            if f.is_file() and not (nowa / "fonts" / f.name).exists():
                (nowa / "fonts").mkdir(exist_ok=True)
                shutil.copy2(f, nowa / "fonts" / f.name)
    shutil.rmtree(kopia, ignore_errors=True)
    shutil.move(str(cel), str(kopia))
    try:
        shutil.move(str(nowa), str(cel))
    except OSError:
        shutil.move(str(kopia), str(cel))   # przywróć poprzednią wersję
        raise
