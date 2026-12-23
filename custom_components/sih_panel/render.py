"""Rysowanie stron panelu e-ink (400×300, 1 bit albo 4 odcienie szarości).

Moduł nie zależy od Home Assistant – dostaje gotowe dane i zwraca obraz,
dzięki czemu można go testować lokalnie (tools/podglad.py).

Do modułu SIH Note idą surowe bajty w formacie pamięci SSD1683 (wiersze od
góry, MSB = lewy piksel, bit 1 = biały). Strona czarno-biała to 15000 B.
Strona szara (4 odcienie) to dwa takie plany po kolei: bit 0 poziomu (pamięć
0x24) i bit 1 (pamięć 0x26) – firmware po długości 30000 B wybiera tryb szarości.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from functools import lru_cache
import io
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from .odjazdy import Rozklad

WIDTH = 400
HEIGHT = 300
FONTS = Path(__file__).parent / "fonts"

BLACK = 0
WHITE = 1

# Odcienie trybu szarego (płótno „L”); poziom panelu = wartość // 85
CZARNY, CIEMNY, JASNY, BIALY = 0, 85, 170, 255


# ── Dane wejściowe ───────────────────────────────────────────────────────────
@dataclass
class Pogoda:
    stan: str | None = None          # np. "rainy"
    potem: str | None = None         # następny inny stan (prognoza godzinowa)
    temp: float | None = None        # bieżąca temperatura
    dzis_max: float | None = None
    dzis_min: float | None = None
    wilgotnosc: float | None = None
    wiatr: float | None = None
    wiatr_jedn: str = "km/h"
    wiatr_kierunek: float | None = None   # stopnie, skąd wieje
    cisnienie: float | None = None
    cisnienie_jedn: str = "hPa"
    odczuwalna: float | None = None
    opady: float | None = None            # prawdopodobieństwo opadów dziś, %
    porywy: float | None = None
    uv: float | None = None
    zachmurzenie: float | None = None     # %
    zasieg: float | None = None           # widoczność
    zasieg_jedn: str = "km"
    rosa: float | None = None             # punkt rosy
    opady_jedn: str = "mm"
    dni: list[Prognoza] = field(default_factory=list)       # prognoza dzienna od dziś
    godziny: list[Prognoza] = field(default_factory=list)   # prognoza godzinowa od teraz


@dataclass
class Prognoza:
    czas: datetime
    stan: str | None = None
    temp: float | None = None             # dzienna: maksimum
    temp_min: float | None = None
    opady: float | None = None            # prawdopodobieństwo, %
    ilosc: float | None = None            # suma opadów (mm)
    wiatr: float | None = None


@dataclass
class StanEncji:
    """Kopia stanu encji HA potrzebna do rysowania (renderer działa poza pętlą HA)."""

    stan: str
    nazwa: str = ""
    jednostka: str | None = None
    klasa: str | None = None        # device_class
    ikona: str | None = None        # mdi:… z encji / rejestru
    precyzja: int | None = None     # wyświetlana precyzja z ustawień encji
    atrybuty: dict = field(default_factory=dict)
    domena: str = ""                # light, sensor, binary_sensor…
    zmieniono: datetime | None = None   # od kiedy trwa obecny stan


@dataclass
class Wydarzenie:
    """Wydarzenie z kalendarza HA (daty lokalne; koniec wyłącznie, jak w HA)."""

    tytul: str
    start: date
    koniec: date
    godzina: str | None = None      # „18:00” dla wydarzeń o godzinie, None = cały dzień


@dataclass
class DanePanelu:
    teraz: datetime
    pogoda: Pogoda = field(default_factory=Pogoda)
    zadania: list[str] = field(default_factory=list)
    podpis: str = ""
    wifi_dbm: float | None = None
    strona: int = 0
    stron: int = 1
    # Dla stron z edytora: stany encji, prognozy i listy zadań po entity_id
    stany: dict[str, StanEncji] = field(default_factory=dict)
    pogody: dict[str, Pogoda] = field(default_factory=dict)
    listy: dict[str, list[str]] = field(default_factory=dict)
    domyslna_pogoda: str | None = None
    domyslne_zadania: str | None = None
    miejsce: tuple[float, float] | None = None    # szerokość i długość geograficzna domu
    kalendarze: dict[str, list[Wydarzenie]] = field(default_factory=dict)
    odjazdy: dict[str, Rozklad] = field(default_factory=dict)     # przystanki (Polish Transport) po entity_id
    # Historia do wykresów: „encja|godziny” → [(czas unix, wartość)] rosnąco
    historie: dict[str, list[tuple[float, float]]] = field(default_factory=dict)
    # Słupki ze statystyk: „encja|okres|agregacja” → [(początek okresu unix, wartość)] rosnąco
    slupki: dict[str, list[tuple[float, float]]] = field(default_factory=dict)
    # Teksty z szablonów HA ({{ … }}) już wyliczone: id elementu → tekst
    teksty: dict[str, str] = field(default_factory=dict)
    # Zdjęcia wczytane z multimediów HA: źródło → obraz w odcieniach szarości (tryb „L”)
    zdjecia: dict[str, Image.Image] = field(default_factory=dict)


# ── Słowniki ─────────────────────────────────────────────────────────────────
DNI = ["poniedziałek", "wtorek", "środa", "czwartek", "piątek", "sobota", "niedziela"]
MIESIACE = [
    "stycznia", "lutego", "marca", "kwietnia", "maja", "czerwca", "lipca",
    "sierpnia", "września", "października", "listopada", "grudnia",
]
MIESIACE_M = [
    "styczeń", "luty", "marzec", "kwiecień", "maj", "czerwiec", "lipiec",
    "sierpień", "wrzesień", "październik", "listopad", "grudzień",
]

STAN_PL = {
    "sunny": "Słonecznie",
    "clear-night": "Bezchmurnie",
    "partlycloudy": "Częściowe zachmurzenie",
    "cloudy": "Pochmurno",
    "fog": "Mgła",
    "hail": "Grad",
    "lightning": "Burza",
    "lightning-rainy": "Burza z deszczem",
    "pouring": "Ulewa",
    "rainy": "Deszcz",
    "snowy": "Śnieg",
    "snowy-rainy": "Śnieg z deszczem",
    "windy": "Wietrznie",
    "windy-variant": "Wietrznie",
    "exceptional": "Ostrzeżenie",
}

# Kody Material Design Icons
IKONA = {
    "sunny": "\U000F0599",
    "clear-night": "\U000F0594",
    "partlycloudy": "\U000F0595",
    "cloudy": "\U000F0590",
    "fog": "\U000F0591",
    "hail": "\U000F0592",
    "lightning": "\U000F0593",
    "lightning-rainy": "\U000F067E",
    "pouring": "\U000F0596",
    "rainy": "\U000F0597",
    "snowy": "\U000F0598",
    "snowy-rainy": "\U000F067F",
    "windy": "\U000F059D",
    "windy-variant": "\U000F059E",
}
IKONA_BRAK = "\U000F0F2F"  # weather-cloudy-alert
WIFI = ["\U000F092F", "\U000F091F", "\U000F0922", "\U000F0925", "\U000F0928"]  # off, 1..4


# ── Płótno z pomocnikami ─────────────────────────────────────────────────────
@lru_cache(maxsize=32)
def _font(nazwa: str, rozmiar: int, waga: int | None = None) -> ImageFont.FreeTypeFont:
    try:
        f = ImageFont.truetype(str(FONTS / nazwa), rozmiar)
    except OSError:
        # czcionka jeszcze niepobrana (brak internetu) – wbudowana czcionka Pillow
        return ImageFont.load_default(rozmiar)
    if waga is not None:
        f.set_variation_by_axes([waga])
    return f


def font_tekst(px: int = 16, gruby: bool = False) -> ImageFont.FreeTypeFont:
    """Drobny tekst: pikselowa TRMNL w natywnym rozmiarze (12, 16 albo 21 px).

    Każdy piksel glifu jest zaprojektowany ręcznie, więc bez wygładzania wychodzi
    ostro – w innych rozmiarach siatka się rozjeżdża, dlatego tylko te trzy.
    """
    if px not in (12, 16, 21):
        raise ValueError(f"TRMNL ma tylko rozmiary 12, 16 i 21 px, nie {px}")
    return _font(f"TRMNL{px}-{'Bold' if gruby else 'Regular'}.ttf", px)


def font_zegar(rozmiar: int, waga: int = 800) -> ImageFont.FreeTypeFont:
    return _font("Nunito.ttf", rozmiar, waga)


def font_ikony(rozmiar: int) -> ImageFont.FreeTypeFont:
    return _font("materialdesignicons-webfont.ttf", rozmiar)


ROZMIARY_PIKSELOWE = (12, 16, 21)


def font_dla(rozmiar: int, gruby: bool = False) -> ImageFont.FreeTypeFont:
    """12/16/21 px – pikselowa TRMNL; inne rozmiary – Nunito (duże napisy, zegar)."""
    if rozmiar in ROZMIARY_PIKSELOWE:
        return font_tekst(rozmiar, gruby)
    return font_zegar(rozmiar, 800 if gruby else 600)


# ── Znaki, których nie ma w czcionce ─────────────────────────────────────────
# Pikselowa TRMNL nie ma m.in. ² ³ ₂, greckiego μ ani cyrylicy, a Nunito strzałek. Bez zastępstwa
# zamiast znaku byłby prostokąt, dlatego brakujące bierzemy z drugiej czcionki albo z ikon MDI.
_ZAMIENNIKI = {
    "μ": "µ", "⋅": "·", "∙": "·", "℃": "°C", "℉": "°F", "′": "'", "″": '"', "`": "'", "⁻": "−",
    "\u2010": "-", "\u2011": "-", "\u202f": "\u00a0", "\u2009": " ", "✔": "✓",
}
_ZNAKI_MDI = {
    "←": "\U000F004D", "↑": "\U000F005D", "→": "\U000F0054", "↓": "\U000F0045", "↗": "\U000F005C", "↘": "\U000F0043",
    "✓": "\U000F012C", "★": "\U000F04CE", "☆": "\U000F04D2",
}


@lru_cache(maxsize=4096)
def _ma_znak(font, znak: str) -> bool:
    """Czy czcionka ma ten znak (brakujący rysuje się tak samo jak znak na pewno nieistniejący)."""
    def rysunek(z: str) -> tuple:
        m = font.getmask(z, mode="1")
        return m.size, bytes(m)

    return rysunek(znak) != rysunek("\U000FFFFE")


@lru_cache(maxsize=1024)
def segmenty(tekst: str, font) -> tuple[tuple[str, Any], ...]:
    """Tekst podzielony na kawałki (tekst, czcionka), z których każdy da się narysować.

    Znak, którego nie ma żadna czcionka (np. emoji w tytule wydarzenia), jest pomijany.
    """
    if tekst.isascii() and "`" not in tekst or any(z >= "\U000F0000" for z in tekst):
        return ((tekst, font),)   # zwykły tekst albo ikona MDI
    rozmiar = int(font.size)
    gruby = "Bold" in str(getattr(font, "path", ""))
    wynik: list[list] = []
    pominiety = False
    for znak in tekst:
        if pominiety and znak == " " and (not wynik or wynik[-1][0].endswith(" ")):
            continue   # „🎂 Urodziny” – bez pustego miejsca po pominiętym znaku
        pominiety = False
        if znak in _ZAMIENNIKI and not _ma_znak(font, znak):
            znak = _ZAMIENNIKI[znak]
        for z in znak:
            if _ma_znak(font, z):
                f = font
            elif _ma_znak(zapas := font_zegar(rozmiar, 800 if gruby else 600), z):
                f = zapas
            elif z in _ZNAKI_MDI:
                z, f = _ZNAKI_MDI[z], font_ikony(rozmiar)
            else:
                pominiety = True
                continue
            if wynik and wynik[-1][1] is f:
                wynik[-1][0] += z
            else:
                wynik.append([z, f])
    return tuple((t, f) for t, f in wynik) or (("", font),)


def szer_tekstu(d, tekst: str, font) -> int:
    return int(sum(d.textlength(t, font=f) for t, f in segmenty(tekst, font)))


def rysuj_tekst(d, xy, tekst: str, font, anchor: str = "la", fill: int = BLACK) -> None:
    """Jak ImageDraw.text, ale z zastępstwem brakujących znaków."""
    czesci = segmenty(tekst, font)
    if len(czesci) == 1 and czesci[0][1] is font:
        d.text(xy, czesci[0][0], font=font, fill=fill, anchor=anchor)
        return
    # Kawałki w różnych czcionkach stoją na wspólnej linii pisma
    x, y = xy
    if anchor[0] != "l":
        x -= szer_tekstu(d, tekst, font) // (2 if anchor[0] == "m" else 1)
    y += d.textbbox((0, 0), "0", font=font, anchor="l" + anchor[1])[1] - d.textbbox((0, 0), "0", font=font, anchor="ls")[1]
    for t, f in czesci:
        if f is not font and t >= "\U000F0000":
            d.text((round(x), y + max(1, int(f.size) // 8)), t, font=f, fill=fill, anchor="ld")
        else:
            d.text((round(x), y), t, font=f, fill=fill, anchor="ls")
        x += d.textlength(t, font=f)


def pogrubiona(font):
    """Gruba odmiana tej samej czcionki w tym samym rozmiarze (ikony bez zmian)."""
    nazwa = Path(str(getattr(font, "path", ""))).name
    if nazwa.startswith("TRMNL"):
        return font_tekst(int(font.size), True)
    return font_zegar(int(font.size), 800) if nazwa == "Nunito.ttf" else font


@dataclass
class Obraz:
    urzadzenie: bytes  # dla modułu: 15000 B (1 bit) albo 2 × 15000 B (plany szarości)
    podglad: bytes     # PNG dla HA (400×300, tak jak wygląda na ekranie)
    szary: bool = False


def _png(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


class _RysikSzary:
    """ImageDraw dla płótna 8-bitowego, w którym elementy rysują kolorem WHITE (1) z trybu 1-bit.

    Elementy układu znają tylko BLACK (0) i WHITE (1); na płótnie szarym biel to 255.
    Odcienie (CIEMNY, JASNY) przechodzą bez zmian.
    """

    def __init__(self, d: ImageDraw.ImageDraw) -> None:
        object.__setattr__(self, "_d", d)

    def __getattr__(self, nazwa: str):
        atr = getattr(self._d, nazwa)
        if not callable(atr):
            return atr

        def wywolaj(*args, **kw):
            for k in ("fill", "outline"):
                if kw.get(k) == WHITE:
                    kw[k] = BIALY
            return atr(*args, **kw)

        return wywolaj

    def __setattr__(self, nazwa: str, wartosc) -> None:
        setattr(self._d, nazwa, wartosc)


class Plotno:
    def __init__(self, szary: bool = False) -> None:
        self.szary = szary
        self.gruby = False     # opcja „Pogrubienie” rysowanego elementu: każdy jego tekst grubą czcionką
        # W trybie szarym płótno 8-bitowe; przy zapisie sprowadzamy je do 4 poziomów
        self.img = Image.new("L" if szary else "1", (WIDTH, HEIGHT), BIALY if szary else WHITE)
        self.d = _RysikSzary(ImageDraw.Draw(self.img)) if szary else ImageDraw.Draw(self.img)
        self.d.fontmode = "1"  # bez wygładzania – ostre krawędzie na e-papierze

    def _czcionka(self, font):
        return pogrubiona(font) if self.gruby else font

    def szer(self, tekst: str, font) -> int:
        font = self._czcionka(font)
        return szer_tekstu(self.d, tekst, font)

    def ramka(self, xy, tekst: str, font, anchor: str = "la") -> tuple[int, int, int, int]:
        """Prostokąt zajmowany przez tekst (anchor od lewej), też z zastąpionymi znakami."""
        font = self._czcionka(font)
        wlasne = "".join(t for t, f in segmenty(tekst, font) if f is font) or "0"
        x0, y0, x1, y1 = self.d.textbbox(xy, wlasne, font=font, anchor=anchor)
        return x0, y0, max(x1, xy[0] + self.szer(tekst, font)) if wlasne != tekst else x1, y1

    def tekst(self, xy, tekst: str, font, anchor: str = "la", fill: int = BLACK, wygladzony: bool = False) -> None:
        # Wygładzanie ma sens tylko w trybie szarym (krawędzie liter w odcieniach)
        if wygladzony and self.szary:
            self.d.fontmode = "L"
        rysuj_tekst(self.d, xy, tekst, self._czcionka(font), anchor, fill)
        self.d.fontmode = "1"

    def przytnij(self, tekst: str, font, max_szer: int) -> str:
        if self.szer(tekst, font) <= max_szer:
            return tekst
        while tekst and self.szer(tekst + "…", font) > max_szer:
            tekst = tekst[:-1]
        return tekst.rstrip() + "…"

    def zawin(self, tekst: str, font, max_szer: int, max_linii: int) -> list[str]:
        linie: list[str] = []
        biezaca = ""
        for slowo in tekst.split():
            proba = f"{biezaca} {slowo}".strip()
            if self.szer(proba, font) <= max_szer:
                biezaca = proba
            else:
                if biezaca:
                    linie.append(biezaca)
                biezaca = slowo
        if biezaca:
            linie.append(biezaca)
        if len(linie) > max_linii:
            linie = linie[:max_linii]
            linie[-1] = self.przytnij(linie[-1] + " …", font, max_szer)
        return [self.przytnij(l, font, max_szer) for l in linie]

    def linia(self, x1, y1, x2, y2, grubosc: int = 1, fill: int = BLACK) -> None:
        self.d.line((x1, y1, x2, y2), fill=fill, width=grubosc)

    def kropki(self, x: int, y: int, ile: int, aktywna: int) -> None:
        """Wskaźnik stron: ● ○ ○"""
        for i in range(ile):
            cx = x + i * 10
            box = (cx - 3, y - 3, cx + 3, y + 3)
            if i == aktywna:
                self.d.ellipse(box, fill=BLACK)
            else:
                self.d.ellipse(box, outline=BLACK)

    def png(self) -> Obraz:
        # Format pamięci SSD1683: wiersze od góry, MSB = lewy piksel, bit 1 = biały
        if not self.szary:
            return Obraz(urzadzenie=self.img.tobytes(), podglad=_png(self.img))
        # 4 poziomy: 0 czarny, 1 ciemnoszary, 2 jasnoszary, 3 biały
        poziomy = self.img.point(lambda v: min(3, (v + 42) // 85))
        podglad = poziomy.point(lambda p: p * 85)
        # Plan 0 = bit 0 poziomu (RAM 0x24), plan 1 = bit 1 (RAM 0x26)
        plany = b"".join(
            poziomy.point(lambda p, b=bit: 255 if p & b else 0).convert("1", dither=Image.Dither.NONE).tobytes()
            for bit in (1, 2)
        )
        return Obraz(urzadzenie=plany, podglad=_png(podglad), szary=True)


def stopnie(v: float | None) -> str:
    if v is None:
        return "--°"
    r = round(v)
    return f"{0 if r == 0 else r}°"


def opis_pogody(p: Pogoda) -> str:
    if not p.stan:
        return "Brak danych pogody"
    teraz = STAN_PL.get(p.stan, p.stan)
    if p.potem and p.potem != p.stan:
        return f"{teraz}, potem {STAN_PL.get(p.potem, p.potem).lower()}"
    return teraz


def poziom_wifi(dbm: float | None) -> str:
    if dbm is None:
        return WIFI[0]
    if dbm >= -55:
        return WIFI[4]
    if dbm >= -65:
        return WIFI[3]
    if dbm >= -75:
        return WIFI[2]
    return WIFI[1]
