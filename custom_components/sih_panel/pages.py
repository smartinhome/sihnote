"""Rysowanie strony panelu.

Strony układa się w edytorze (panel „SIH Panel” w pasku bocznym HA) z elementów
– rysuje je elementy.py. Strony wbudowane (rysowane kodem, np. test 4 odcieni)
są zarejestrowane w STRONY.
"""

from __future__ import annotations

from collections.abc import Callable

from .elementy import rysuj_uklad
from .powiadomienia import Powiadomienie, rysuj_ekran, rysuj_pasek
from .uklad import ma_zdjecie
from .render import (
    BIALY,
    CIEMNY,
    CZARNY,
    JASNY,
    HEIGHT,
    IKONA,
    WIDTH,
    DanePanelu,
    Obraz,
    Plotno,
    font_ikony,
    font_tekst,
    font_zegar,
)


def _stopka(c: Plotno, d: DanePanelu) -> None:
    """Wspólny dół każdej strony: linia, wskaźnik stron, podpis."""
    y = 270
    c.linia(14, y, WIDTH - 14, y)
    if d.stron > 1:
        c.kropki(20, y + 15, d.stron, d.strona)
    if d.podpis:
        f = font_tekst(16)
        c.tekst((WIDTH - 14, y + 7), c.przytnij(d.podpis, f, 260), f, anchor="ra")


def strona_test(c: Plotno, d: DanePanelu) -> None:
    """Strona testowa w 4 odcieniach: pejzaż, ikona w szarości, próbki, wygładzony tekst.

    Drobny tekst zawsze czarny – cienkie kreski w szarości są na panelu nieczytelne;
    odcienie tylko na większych powierzchniach.

    Strona szara odświeża cały ekran (ok. 5 s), więc nie ma na niej zegara –
    treść się nie zmienia i urządzenie nie rysuje jej co minutę od nowa.
    """
    c.tekst((14, 10), "Strona testowa", font_tekst(16, gruby=True))
    c.tekst((WIDTH - 14, 13), "4 odcienie szarości", font_tekst(16), anchor="ra")

    # ── Pejzaż w ramce ──────────────────────────────────────────────────────
    x0, y0, x1, y1 = 14, 34, WIDTH - 14, 196
    g = c.d
    g.ellipse((282, 50, 334, 102), fill=JASNY, outline=CIEMNY, width=2)  # słońce
    c.tekst((34, 40), IKONA["cloudy"], font_ikony(60), fill=JASNY)  # chmura: ikona MDI w szarości
    for bx, by in ((150, 70), (172, 62), (196, 74)):  # ptaki
        g.line((bx - 7, by - 4, bx, by, bx + 7, by - 4), fill=CIEMNY, width=2)
    # dalekie góry – jasne, bliższe – ciemne, najbliższe wzgórza – czarne
    g.polygon(
        [(x0, 150), (60, 118), (105, 138), (160, 96), (215, 132), (255, 110), (300, 140), (345, 104),
         (x1, 128), (x1, y1), (x0, y1)],
        fill=JASNY,
    )
    g.polygon(
        [(x0, 170), (50, 150), (95, 162), (150, 126), (200, 160), (250, 138), (310, 168), (355, 146),
         (x1, 160), (x1, y1), (x0, y1)],
        fill=CIEMNY,
    )
    for px, py in ((150, 126), (250, 138), (355, 146)):  # śnieg na szczytach
        g.polygon([(px, py), (px - 10, py + 9), (px - 4, py + 7), (px, py + 11), (px + 5, py + 7), (px + 10, py + 9)],
                  fill=BIALY)
    g.polygon([(x0, 184), (70, 172), (140, 186), (220, 170), (300, 188), (x1, 176), (x1, y1), (x0, y1)], fill=CZARNY)
    g.rectangle((x0, y0, x1, y1), outline=CZARNY)

    # ── Próbki odcieni ──────────────────────────────────────────────────────
    f_m = font_tekst(12)
    for i, (v, nazwa) in enumerate(((CZARNY, "czarny"), (CIEMNY, "ciemny"), (JASNY, "jasny"), (BIALY, "biały"))):
        x = 14 + i * 48
        g.rectangle((x, 206, x + 40, 228), fill=v, outline=CZARNY)
        c.tekst((x + 20, 233), nazwa, f_m, anchor="ma")

    # ── Tekst wygładzony (krawędzie w odcieniach) i ostry (1 bit) ───────────
    f_aa = font_zegar(40)
    c.tekst((250, 222), "Aa", f_aa, anchor="mm", wygladzony=True)
    c.tekst((340, 222), "Aa", f_aa, anchor="mm")
    c.tekst((250, 246), "gładki", f_m, anchor="ma")
    c.tekst((340, 246), "ostry", f_m, anchor="ma")

    _stopka(c, d)


# Strony wbudowane: klucz → (nazwa, funkcja rysująca, czy 4 odcienie)
STRONY: dict[str, tuple[str, Callable[[Plotno, DanePanelu], None], bool]] = {
    "test": ("Strona testowa: grafika w 4 odcieniach", strona_test, True),
}


def renderuj(strona: dict, dane: DanePanelu, powiadomienie: tuple[Powiadomienie, int, int] | None = None) -> Obraz:
    """Rysuje stronę (słownik z edytora) – PNG dla panelu i podgląd dla HA.

    powiadomienie: (powiadomienie, numer, ile w kolejce) – cały ekran albo pasek nad stroną.
    """
    if powiadomienie and powiadomienie[0].wyglad == "ekran":
        c = Plotno()
        rysuj_ekran(c, powiadomienie[0], dane.teraz, powiadomienie[1], powiadomienie[2])
        return c.png()
    if strona.get("typ") == "wbudowana" and strona.get("klucz") in STRONY:
        _, rysuj, szary = STRONY[strona["klucz"]]
        c = Plotno(szary)
        rysuj(c, dane)
    else:
        c = Plotno(ma_zdjecie(strona))   # zdjęcie → cała strona w 4 odcieniach
        rysuj_uklad(c, strona, dane)
    if powiadomienie:
        rysuj_pasek(c, powiadomienie[0], dane.teraz, powiadomienie[1], powiadomienie[2])
    return c.png()


__all__ = ["STRONY", "renderuj", "HEIGHT", "WIDTH"]
