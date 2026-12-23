"""„Podpowiedzi”: krótka lista tego, co dziś ważne, wybrana z danych, które panel i tak ma.

Zwykłe reguły, bez internetu: pogoda, otwarte okna, kalendarz, dni wolne, baterie.
Najważniejsze na górze – ile się zmieści, decyduje rysowanie.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta

from . import swieta
from .ikony import IKONY_ODPADOW, ikona_wydarzenia
from .render import DanePanelu, Pogoda, StanEncji, Wydarzenie, stopnie

BURZA = {"lightning", "lightning-rainy"}
SNIEG = {"snowy", "snowy-rainy"}
DESZCZ = {"rainy", "pouring", "hail"} | BURZA | SNIEG
HORYZONT_H = 12          # na tyle godzin naprzód patrzy pogoda
SZANSA_OPADOW = 60       # % – gdy prognoza podaje tylko prawdopodobieństwo


@dataclass(frozen=True)
class Podpowiedz:
    waga: int            # mniejsza = ważniejsza
    ikona: str
    tekst: str


def _o(czas: datetime, teraz: datetime) -> str:
    return f"{'jutro ' if czas.date() > teraz.date() else ''}ok. {czas.hour}:00"


def _lista(nazwy: list[str], ile: int = 3) -> str:
    reszta = len(nazwy) - ile
    if reszta <= 0:
        return ", ".join(nazwy)
    return ", ".join(nazwy[: ile - 1]) + f" i {reszta + 1} inne"


def _opady(p: Pogoda, teraz: datetime) -> tuple[str, datetime | None, datetime | None]:
    """(rodzaj: „” | deszcz | śnieg | burza, od kiedy – None gdy już pada, do kiedy)."""
    def rodzaj(stan: str | None) -> str:
        return "burza" if stan in BURZA else "śnieg" if stan in SNIEG else "deszcz"

    koniec = teraz + timedelta(hours=HORYZONT_H)
    godziny = [g for g in p.godziny if teraz < g.czas <= koniec]
    if p.stan in DESZCZ:
        return rodzaj(p.stan), None, next((g.czas for g in godziny if g.stan not in DESZCZ), None)
    for g in godziny:
        if g.stan in DESZCZ or (g.opady or 0) >= SZANSA_OPADOW:
            return rodzaj(g.stan), g.czas, None
    return "", None, None


def z_pogody(p: Pogoda, teraz: datetime) -> list[Podpowiedz]:
    wynik = []
    rodzaj, od, do = _opady(p, teraz)
    if rodzaj:
        ikona = {"burza": "weather-lightning", "śnieg": "weather-snowy", "deszcz": "umbrella-outline"}[rodzaj]
        if od is not None:
            tekst = f"Weź parasol: deszcz {_o(od, teraz)}" if rodzaj == "deszcz" else f"{rodzaj.capitalize()} {_o(od, teraz)}"
        elif do is not None:
            tekst = f"{rodzaj.capitalize()} do {_o(do, teraz).replace('jutro ok.', 'jutra, ok.')}"
        else:
            tekst = f"{rodzaj.capitalize()} przez najbliższe godziny"
        wynik.append(Podpowiedz(10 if rodzaj == "burza" else 20, ikona, tekst))
    # Temperatura: tylko to, czego nie widać z okna – pierwszy przymrozek, duży mróz, upał
    temp = [(g.temp, g.czas) for g in p.godziny if g.temp is not None and teraz < g.czas <= teraz + timedelta(hours=14)]
    if temp:
        zimno, cieplo = min(t for t, _ in temp), max(t for t, _ in temp)
        if zimno <= -10:
            wynik.append(Podpowiedz(35, "snowflake-alert", f"Silny mróz: do {stopnie(zimno)}"))
        elif zimno <= 0 and p.temp is not None and p.temp > 0:
            kiedy = next(cz for t, cz in temp if t <= 0)
            wynik.append(Podpowiedz(45, "snowflake", f"Przymrozek {_o(kiedy, teraz)}, do {stopnie(zimno)}"))
        if cieplo >= 30:
            wynik.append(Podpowiedz(35, "thermometer-high", f"Upał: do {stopnie(cieplo)}"))
    return wynik


def z_okien(otwarte: list[str], p: Pogoda | None, teraz: datetime) -> list[Podpowiedz]:
    if not otwarte:
        return []
    if p is not None:
        rodzaj, od, _ = _opady(p, teraz)
        if rodzaj and (od is None or od - teraz <= timedelta(hours=3)):
            kiedy = "pada" if od is None else f"{rodzaj} {_o(od, teraz)}"
            return [Podpowiedz(5, "window-open-variant", f"Zamknij, {kiedy}: {_lista(otwarte)}")]
    return [Podpowiedz(50, "window-open-variant", f"Otwarte: {_lista(otwarte)}")]


def z_kalendarza(wydarzenia: list[Wydarzenie], teraz: datetime) -> list[Podpowiedz]:
    dzis, jutro = teraz.date(), teraz.date() + timedelta(days=1)
    wynik, odpady = [], {dzis: [], jutro: []}
    for w in sorted(wydarzenia, key=lambda w: (w.start, w.godzina or "")):
        if w.start not in odpady:
            continue
        ikona = ikona_wydarzenia(w.tytul)
        if ikona in IKONY_ODPADOW:
            if w.tytul not in odpady[w.start]:
                odpady[w.start].append(w.tytul)
        elif w.start == jutro:
            wynik.append(Podpowiedz(40, ikona, f"Jutro{f' {w.godzina}' if w.godzina else ''}: {w.tytul}"))
        elif not w.godzina or w.godzina > f"{teraz:%H:%M}":
            wynik.append(Podpowiedz(30, ikona, f"Dziś{f' {w.godzina}' if w.godzina else ''}: {w.tytul}"))
    if odpady[dzis] and teraz.hour < 12:
        wynik.append(Podpowiedz(15, "trash-can-outline", f"Dziś odbiór: {_lista(odpady[dzis])}"))
    if odpady[jutro]:
        # Wieczorem ważniejsze – trzeba wystawić
        wynik.append(Podpowiedz(15 if teraz.hour >= 16 else 25, "trash-can-outline", f"Wystaw na jutro: {_lista(odpady[jutro])}"))
    return wynik


def z_dni_wolnych(dzis: date) -> list[Podpowiedz]:
    wolne = swieta.swieta(dzis + timedelta(days=1), inne=False, nietypowe=False)
    return [Podpowiedz(28, "calendar-star", f"Jutro wolne: {wolne[0][0]}")] if wolne else []


def z_baterii(slabe: list[tuple[str, float, StanEncji]]) -> list[Podpowiedz]:
    if not slabe:
        return []
    if len(slabe) == 1:
        return [Podpowiedz(60, "battery-alert-variant-outline", f"Słaba bateria: {slabe[0][0]} ({round(slabe[0][1])}%)")]
    return [Podpowiedz(60, "battery-alert-variant-outline", f"Słabe baterie: {_lista([n for n, _, _ in slabe])}")]


def zbierz(d: DanePanelu, *, pogoda: Pogoda | None, otwarte: list[str] | None, wydarzenia: list[Wydarzenie],
           wolne: bool, slabe: list[tuple[str, float, StanEncji]]) -> list[Podpowiedz]:
    """Wszystkie podpowiedzi od najważniejszej; None albo pusta lista – ta część wyłączona."""
    wynik = z_pogody(pogoda, d.teraz) if pogoda else []
    wynik += z_okien(otwarte or [], pogoda, d.teraz) + z_kalendarza(wydarzenia, d.teraz) + z_baterii(slabe)
    if wolne:
        wynik += z_dni_wolnych(d.teraz.date())
    return sorted(wynik, key=lambda x: x.waga)
