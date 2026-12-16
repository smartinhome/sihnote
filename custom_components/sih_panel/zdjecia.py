"""Zdjęcia na e-papier: wczytanie, dopasowanie do ramki i rozpraszanie (dithering) do 4 odcieni.

Panel pokazuje 4 poziomy: czarny, ciemnoszary, jasnoszary i biały (0, 85, 170, 255).
Zdjęcie w 256 odcieniach rozpraszamy na te 4 poziomy – błąd zaokrąglenia przenosi się
na sąsiednie piksele, więc z daleka widać płynne przejścia.
"""

from __future__ import annotations

from collections import OrderedDict
import io
from pathlib import Path

from PIL import Image, ImageEnhance, ImageOps

POZIOMY = (0, 85, 170, 255)
MAKS_BOK = 1600          # większe zdjęcia (np. z telefonu) zmniejszamy już przy wczytaniu
ROZSZERZENIA = (".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp")


def _przygotuj(img: Image.Image) -> Image.Image:
    img = ImageOps.exif_transpose(img)          # zdjęcie z telefonu obrócone tak jak na ekranie telefonu
    if img.mode in ("RGBA", "LA", "P"):
        # Przezroczystość na białym tle (jak na papierze)
        rgba = img.convert("RGBA")
        tlo = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        img = Image.alpha_composite(tlo, rgba)
    img = img.convert("L")
    img.thumbnail((MAKS_BOK, MAKS_BOK), Image.Resampling.LANCZOS)
    return img


def wczytaj_plik(sciezka: str | Path) -> Image.Image:
    """Wczytuje zdjęcie z dysku (wywoływać w wątku roboczym)."""
    with Image.open(sciezka) as img:
        img.draft("L", (MAKS_BOK, MAKS_BOK))     # JPEG: dekodowanie od razu w mniejszej rozdzielczości
        return _przygotuj(img)


def wczytaj_bajty(dane: bytes) -> Image.Image:
    with Image.open(io.BytesIO(dane)) as img:
        img.draft("L", (MAKS_BOK, MAKS_BOK))
        return _przygotuj(img)


def _atkinson(img: Image.Image) -> Image.Image:
    """Rozpraszanie Atkinsona: przenosi 3/4 błędu – kontrastowe, czyste światła (lubiane na e-papierze)."""
    w, h = img.size
    px = [float(v) for v in img.tobytes()]
    out = bytearray(w * h)
    sasiedzi = ((1, 0), (2, 0), (-1, 1), (0, 1), (1, 1), (0, 2))
    for y in range(h):
        wiersz = y * w
        for x in range(w):
            i = wiersz + x
            v = px[i]
            p = min(3, max(0, int((v + 42.5) // 85)))
            nowy = POZIOMY[p]
            out[i] = nowy
            blad = (v - nowy) / 8
            if blad:
                for dx, dy in sasiedzi:
                    xx, yy = x + dx, y + dy
                    if 0 <= xx < w and yy < h:
                        px[yy * w + xx] += blad
    return Image.frombytes("L", (w, h), bytes(out))


def _floyd_steinberg(img: Image.Image) -> Image.Image:
    paleta = Image.new("P", (1, 1))
    paleta.putpalette([c for v in POZIOMY for c in (v, v, v)] * 64)
    return img.convert("RGB").quantize(palette=paleta, dither=Image.Dither.FLOYDSTEINBERG).convert("L")


def _bez_rozpraszania(img: Image.Image) -> Image.Image:
    return img.point(lambda v: POZIOMY[min(3, (v + 42) // 85)])


def przetworz(
    img: Image.Image, w: int, h: int, dopasowanie: str = "wypelnij", dithering: str = "atkinson",
    jasnosc: int = 0, kontrast: int = 0, autokontrast: bool = True,
) -> Image.Image:
    """Zdjęcie w ramce w×h, w 4 odcieniach (tryb „L”, wartości 0/85/170/255)."""
    w, h = max(1, w), max(1, h)
    if dopasowanie == "zmiesc":
        maly = ImageOps.contain(img, (w, h), Image.Resampling.LANCZOS)
        ramka = Image.new("L", (w, h), 255)
        ramka.paste(maly, ((w - maly.width) // 2, (h - maly.height) // 2))
        maska = Image.new("1", (w, h), 0)
        maska.paste(1, ((w - maly.width) // 2, (h - maly.height) // 2,
                        (w - maly.width) // 2 + maly.width, (h - maly.height) // 2 + maly.height))
    else:
        ramka = ImageOps.fit(img, (w, h), Image.Resampling.LANCZOS, centering=(0.5, 0.5))
        maska = None
    if autokontrast:
        ramka = ImageOps.autocontrast(ramka, cutoff=1, mask=maska)
    if jasnosc:
        ramka = ImageEnhance.Brightness(ramka).enhance(1 + jasnosc / 100)
    if kontrast:
        ramka = ImageEnhance.Contrast(ramka).enhance(1 + kontrast / 100)
    if dithering == "fs":
        wynik = _floyd_steinberg(ramka)
    elif dithering == "brak":
        wynik = _bez_rozpraszania(ramka)
    else:
        wynik = _atkinson(ramka)
    if maska is not None:
        # Pasy wokół zmniejszonego zdjęcia zostają czysto białe
        biel = Image.new("L", (w, h), 255)
        wynik = Image.composite(wynik, biel, maska)
    return wynik


# Gotowe ramki – rozpraszanie liczy się raz, a strona rysuje się co minutę
_PAMIEC: OrderedDict[tuple, tuple[Image.Image, Image.Image]] = OrderedDict()


def przetworz_pamiec(img: Image.Image, w: int, h: int, **opcje) -> Image.Image:
    klucz = (id(img), w, h, tuple(sorted(opcje.items())))
    if (wpis := _PAMIEC.get(klucz)) and wpis[0] is img:
        _PAMIEC.move_to_end(klucz)
        return wpis[1]
    wynik = przetworz(img, w, h, **opcje)
    _PAMIEC[klucz] = (img, wynik)
    while len(_PAMIEC) > 12:
        _PAMIEC.popitem(last=False)
    return wynik
