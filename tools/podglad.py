"""Podgląd stron panelu bez Home Assistant.

    python tools/podglad.py   → docs/podglad-<strona>.png (+ wersja 2×)
                                 (moduł dostaje surowe bajty – tu tylko ich rozmiar)
"""

from __future__ import annotations

from datetime import datetime
import importlib
import io
from pathlib import Path
import sys
import types

ROOT = Path(__file__).resolve().parents[1]
PKG_DIR = ROOT / "custom_components" / "sih_panel"

# Ładujemy moduły rysowania bez __init__.py (który wymaga homeassistant)
pkg = types.ModuleType("sih_panel_offline")
pkg.__path__ = [str(PKG_DIR)]
sys.modules["sih_panel_offline"] = pkg
render = importlib.import_module("sih_panel_offline.render")
pages = importlib.import_module("sih_panel_offline.pages")
uklad = importlib.import_module("sih_panel_offline.uklad")


def main() -> None:
    from PIL import Image

    out = ROOT / "docs"
    out.mkdir(exist_ok=True)
    strony = {"pulpit": uklad.szablon_pulpit("Mielec"), "test": uklad.strona_wbudowana("test")}
    for nr, (klucz, strona) in enumerate(strony.items()):
        dane = render.DanePanelu(
            teraz=datetime(2026, 12, 11, 3, 20),
            pogoda=render.Pogoda(stan="rainy", potem="snowy-rainy", temp=4.9, dzis_max=4.9, dzis_min=-1.2),
            zadania=["Nakarmić kota", "Wynieść śmieci – plastik", "Przypomnienie dla córki"],
            podpis="Mielec",
            wifi_dbm=-62,
            strona=nr,
            stron=len(strony),
        )
        obraz = pages.renderuj(strona, dane)
        (out / f"podglad-{klucz}.png").write_bytes(obraz.podglad)
        img = Image.open(io.BytesIO(obraz.podglad))
        img.resize((img.width * 2, img.height * 2), Image.NEAREST).save(out / f"podglad-{klucz}-2x.png")
        tryb = "4 odcienie" if obraz.szary else "1 bit"
        print(f"{klucz}: podgląd {len(obraz.podglad)} B, do modułu {len(obraz.urzadzenie)} B ({tryb})")


if __name__ == "__main__":
    main()
