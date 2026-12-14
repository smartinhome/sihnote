"""Generuje firmware/components/ekran/czcionki.c z pikselowych czcionek TRMNL (OFL).

Czcionki służą tylko ekranom stanu modułu (punkt dostępowy, dodawanie do HA).
Treść stron rysuje Home Assistant. Uruchom po zmianie zestawu znaków:

    python tools/gen_czcionki.py
"""

from __future__ import annotations

from pathlib import Path

from PIL import ImageFont

ROOT = Path(__file__).resolve().parent.parent
FONTS = ROOT / "custom_components" / "sih_panel" / "fonts"
OUT = ROOT / "firmware" / "components" / "ekran"

ZNAKI = "".join(chr(c) for c in range(32, 127)) + "ąćęłńóśźżĄĆĘŁŃÓŚŹŻ→•…–°„”·"

CZCIONKI = [
    ("tekst", "TRMNL16-Regular.ttf", 16),
    ("tekst_gruby", "TRMNL16-Bold.ttf", 16),
    ("tytul", "TRMNL21-Bold.ttf", 21),
]


def glify(plik: str, rozmiar: int) -> tuple[list[tuple], bytearray, int, int]:
    font = ImageFont.truetype(str(FONTS / plik), rozmiar)
    wznios, zejscie = font.getmetrics()
    lista, bity = [], bytearray()
    for znak in sorted(set(ZNAKI), key=ord):
        maska, (dx, dy) = font.getmask2(znak, mode="1", anchor="ls")
        w, h = maska.size
        krok = round(font.getlength(znak))
        poz = len(bity)
        wiersz = (w + 7) // 8
        for y in range(h):
            for bx in range(wiersz):
                b = 0
                for bit in range(8):
                    x = bx * 8 + bit
                    if x < w and maska.getpixel((x, y)):
                        b |= 0x80 >> bit
                bity.append(b)
        lista.append((ord(znak), w, h, dx, dy, krok, poz))
    return lista, bity, wznios, zejscie


def main() -> None:
    c = [
        "// Wygenerowane przez tools/gen_czcionki.py – nie edytować ręcznie.",
        "// Czcionki TRMNL (SIL Open Font License 1.1, plik OFL-TRMNL.txt).",
        '#include "czcionki.h"',
        "",
    ]
    for nazwa, plik, rozmiar in CZCIONKI:
        lista, bity, wznios, zejscie = glify(plik, rozmiar)
        c.append(f"static const uint8_t {nazwa}_bity[{len(bity)}] = {{")
        for i in range(0, len(bity), 16):
            c.append("    " + ", ".join(f"0x{b:02X}" for b in bity[i:i + 16]) + ",")
        c.append("};")
        c.append(f"static const glif_t {nazwa}_glify[{len(lista)}] = {{")
        for kod, w, h, dx, dy, krok, poz in lista:
            c.append(f"    {{0x{kod:04X}, {w}, {h}, {dx}, {dy}, {krok}, {poz}}},")
        c.append("};")
        c.append(
            f"const czcionka_t CZ_{nazwa.upper()} = {{ {nazwa}_glify, {len(lista)}, {nazwa}_bity, "
            f"{wznios}, {zejscie} }};"
        )
        c.append("")
    (OUT / "czcionki.c").write_text("\n".join(c), encoding="utf-8", newline="\n")
    print(f"Zapisano {OUT / 'czcionki.c'}")


if __name__ == "__main__":
    main()
