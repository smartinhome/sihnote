"""Czcionki pobierane przy pierwszym starcie (jak gfonts w ESPHome).

Nie trzymamy ~2 MB czcionek w paczce integracji: brakujące pliki
ściągamy do katalogu fonts/ obok kodu. Bez internetu renderer użyje
wbudowanej czcionki Pillow.
"""

from __future__ import annotations

import logging
from pathlib import Path

from aiohttp import ClientError, ClientTimeout

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

_LOGGER = logging.getLogger(__name__)

FONTS = Path(__file__).parent / "fonts"

FONT_SOURCES = {
    "Nunito.ttf": "https://github.com/google/fonts/raw/main/ofl/nunito/Nunito%5Bwght%5D.ttf",
    # Czcionki pikselowe TRMNL (Heavyweight Digital Type Foundry, SIL OFL 1.1) – drobny tekst
    **{
        f"TRMNL{px}-{styl}.ttf": f"https://trmnl.com/fonts/TRMNL{px}-{styl}.ttf"
        for px in (12, 16, 21)
        for styl in ("Regular", "Bold")
    },
    "materialdesignicons-webfont.ttf": (
        "https://raw.githubusercontent.com/Templarian/MaterialDesign-Webfont/v7.4.47/fonts/materialdesignicons-webfont.ttf"
    ),
    # Nazwy ikon (mdi:…) → kody znaków w tej samej wersji czcionki
    "mdi_variables.scss": (
        "https://raw.githubusercontent.com/Templarian/MaterialDesign-Webfont/v7.4.47/scss/_variables.scss"
    ),
}


def _missing() -> list[str]:
    FONTS.mkdir(exist_ok=True)
    return [n for n in FONT_SOURCES if not (FONTS / n).is_file()]


def _write(name: str, data: bytes) -> None:
    tmp = FONTS / f"{name}.part"
    tmp.write_bytes(data)
    tmp.replace(FONTS / name)


async def async_ensure_fonts(hass: HomeAssistant) -> None:
    missing = await hass.async_add_executor_job(_missing)
    if not missing:
        return
    session = async_get_clientsession(hass)
    for name in missing:
        try:
            async with session.get(FONT_SOURCES[name], timeout=ClientTimeout(total=60)) as resp:
                resp.raise_for_status()
                data = await resp.read()
        except (ClientError, TimeoutError) as err:
            _LOGGER.warning("Nie udało się pobrać czcionki %s: %s", name, err)
            continue
        ok = b"$mdi-icons" in data if name.endswith(".scss") else data.startswith((b"\x00\x01\x00\x00", b"true", b"OTTO"))
        if not ok:
            _LOGGER.warning("Pobrany plik %s nie wygląda na czcionkę", name)
            continue
        await hass.async_add_executor_job(_write, name, data)
        _LOGGER.info("Pobrano czcionkę %s (%d B)", name, len(data))
    # nowe pliki – wyczyść cache czcionek renderera
    from .ikony import mapa
    from .render import _font, segmenty

    _font.cache_clear()
    segmenty.cache_clear()
    mapa.cache_clear()
