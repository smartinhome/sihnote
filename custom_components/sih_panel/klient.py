"""Połączenie z modułem SIH Note w sieci lokalnej.

Moduł ma proste API HTTP (firmware/components/ha_link):
  GET  /api/info        – kim jest moduł
  POST /api/para        – zapis klucza tej instancji HA (tylko gdy moduł wolny)
  POST /api/obraz       – obraz 1-bit (15000 B) albo 4 odcienie (30000 B)
  GET  /api/zdjecie     – zdjęcie wgrane na stronie modułu (JPEG; zgłoszone zdarzeniem „zdjecie”)
  WS   /api/zdarzenia   – zdarzenia z modułu: przycisk, stan
  POST /api/ota/github  – aktualizacja firmware z wydania na GitHub (?channel=beta&tag=…)
  GET  /api/ota/status  – postęp aktualizacji
  GET  /api/status      – stan modułu (temperatura układu, czujnik przy ekranie…)
  POST /api/reboot      – ponowne uruchomienie
  POST /api/ekran       – ustawienia ekranu, np. {"pelne_co": 30}

HA łączy się do modułu, więc moduł nie musi znać adresu HA.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
import logging
from typing import Any

import aiohttp

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

_LOGGER = logging.getLogger(__name__)

TIMEOUT = aiohttp.ClientTimeout(total=15)
PRZERWY = (2, 5, 10, 30, 60)  # kolejne próby ponownego połączenia (s)


class BladModulu(Exception):
    """Moduł nie odpowiada albo odpowiedział błędem."""

    def __init__(self, komunikat: str, status: int | None = None) -> None:
        super().__init__(komunikat)
        self.status = status


class ZlyKlucz(BladModulu):
    """Moduł odrzucił klucz (odłączony na stronie modułu albo po resecie)."""


class KlientNote:
    def __init__(self, hass: HomeAssistant, host: str, klucz: str | None = None) -> None:
        self.hass = hass
        self.host = host
        self.klucz = klucz

    @property
    def adres(self) -> str:
        host = f"[{self.host}]" if ":" in self.host and not self.host.startswith("[") else self.host
        return f"http://{host}"

    def _naglowki(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.klucz}"} if self.klucz else {}

    async def _json(self, metoda: str, sciezka: str, naglowki: dict[str, str] | None = None, **kw: Any) -> dict:
        sesja = async_get_clientsession(self.hass)
        try:
            async with sesja.request(
                metoda, self.adres + sciezka, headers={**self._naglowki(), **(naglowki or {})}, timeout=TIMEOUT, **kw
            ) as r:
                try:
                    dane = await r.json(content_type=None)
                except ValueError:
                    dane = {}
                if r.status == 401:
                    raise ZlyKlucz(dane.get("error") or "Zły klucz", r.status)
                if r.status >= 400:
                    raise BladModulu(dane.get("error") or f"HTTP {r.status}", r.status)
                return dane if isinstance(dane, dict) else {}
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            raise BladModulu(f"Brak połączenia z {self.host}: {err}") from err

    async def info(self) -> dict:
        return await self._json("GET", "/api/info")

    async def paruj(self, klucz: str) -> dict:
        """Zapisuje klucz w module. 409 = moduł należy już do innego HA."""
        dane = await self._json("POST", "/api/para", json={"token": klucz})
        self.klucz = klucz
        return dane

    async def wyslij(self, obraz: bytes, pelny: bool = False) -> None:
        await self._json(
            "POST",
            "/api/obraz?tryb=" + ("pelny" if pelny else "auto"),
            data=obraz,
            naglowki={"Content-Type": "application/octet-stream"},
        )

    async def pobierz_zdjecie(self) -> bytes:
        sesja = async_get_clientsession(self.hass)
        try:
            async with sesja.get(
                self.adres + "/api/zdjecie", headers=self._naglowki(), timeout=aiohttp.ClientTimeout(total=30)
            ) as r:
                if r.status == 401:
                    raise ZlyKlucz("Zły klucz", r.status)
                if r.status >= 400:
                    raise BladModulu(f"HTTP {r.status}", r.status)
                return await r.read()
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            raise BladModulu(f"Brak połączenia z {self.host}: {err}") from err

    async def aktualizuj(self, tag: str) -> None:
        """Moduł sam pobiera sih-note.bin z wydania o tym tagu i restartuje się.

        Firmware przyjmuje tag tylko w kanale beta (tag musi zawierać „beta”).
        Wydanie oficjalne pobiera bez parametrów – z najnowszego wydania nie-beta."""
        params = {"channel": "beta", "tag": tag} if "beta" in tag else None
        await self._json("POST", "/api/ota/github", params=params)

    async def status(self) -> dict:
        """Stan modułu ze strony modułu: chip_temp, ekran.temp_czujnik, heap, uptime…"""
        return await self._json("GET", "/api/status")

    async def restart(self) -> None:
        await self._json("POST", "/api/reboot")

    async def ustaw_ekran(self, **ustawienia: Any) -> None:
        await self._json("POST", "/api/ekran", json=ustawienia)

    async def stan_aktualizacji(self) -> dict:
        """{"state": idle|downloading|writing|success|failed|uptodate, "progress": 0–100, "error": …}"""
        return await self._json("GET", "/api/ota/status")

    async def nasluch(
        self,
        wiadomosc: Callable[[dict], Any],
        polaczenie: Callable[[bool], Any],
    ) -> None:
        """Utrzymuje WebSocket zdarzeń; po zerwaniu łączy się ponownie (do anulowania zadania)."""
        sesja = async_get_clientsession(self.hass)
        proba = 0
        while True:
            polaczony = False
            try:
                async with sesja.ws_connect(
                    self.adres + "/api/zdarzenia",
                    headers=self._naglowki(),
                    heartbeat=30,
                ) as ws:
                    polaczony = True
                    proba = 0
                    await _wywolaj(polaczenie, True)
                    async for msg in ws:
                        if msg.type == aiohttp.WSMsgType.TEXT:
                            try:
                                dane = msg.json()
                            except ValueError:
                                continue
                            if isinstance(dane, dict):
                                await _wywolaj(wiadomosc, dane)
                        elif msg.type in (aiohttp.WSMsgType.ERROR, aiohttp.WSMsgType.CLOSED):
                            break
            except asyncio.CancelledError:
                raise
            except (aiohttp.ClientError, asyncio.TimeoutError, OSError) as err:
                _LOGGER.debug("SIH Note %s: brak połączenia (%s)", self.host, err)
            if polaczony:
                await _wywolaj(polaczenie, False)
            await asyncio.sleep(PRZERWY[min(proba, len(PRZERWY) - 1)])
            proba += 1


async def _wywolaj(cb: Callable, *arg: Any) -> None:
    wynik = cb(*arg)
    if asyncio.iscoroutine(wynik):
        await wynik
