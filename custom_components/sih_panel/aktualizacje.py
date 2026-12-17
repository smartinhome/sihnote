"""Wydania SIH Note na GitHub – firmware modułu (`sih-note.bin`).

Tagi vX.Y.Z (stabilne) i vX.Y.Z-betaN. Integrację aktualizuje Marketplace.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import timedelta
import logging
import re

import aiohttp

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import DOMAIN, GH_REPO

_LOGGER = logging.getLogger(__name__)

URL_WYDANIA = f"https://api.github.com/repos/{GH_REPO}/releases?per_page=20"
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


class KoordynatorWydan(DataUpdateCoordinator[Wydania]):
    """Lista wydań z GitHub, odświeżana co 6 h (limit API bez logowania: 60 zapytań/h)."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name=f"{DOMAIN} wydania", update_interval=CO_ILE)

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
            )
            for d in surowe
            if isinstance(d, dict) and d.get("tag_name") and not d.get("draft")
        ]
        return Wydania(lista)

