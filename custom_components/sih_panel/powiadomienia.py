"""Powiadomienia na ekranie: cały ekran albo pasek u góry nad bieżącą stroną (bez Home Assistant)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from . import ikony
from .render import BLACK, HEIGHT, WHITE, WIDTH, Plotno, font_dla, font_ikony, font_tekst

WYGLADY = ("ekran", "pasek")
MAKS_KOLEJKA = 10
PASEK_H = 60   # wysokość paska (zasłania górę strony)

# Ikona po słowach w tytule i treści (pierwsze dopasowanie; zasady porównania: ikony.pasuje)
IKONY = (
    (("pranie", "prania", "pralk", "pralni", "suszark", "washing", "laundry"), "washing-machine"),
    (("zmywar", "naczyni", "dishwasher"), "dishwasher"),
    (("deszcz", "pada", "padać", "ulewa", "ulewy", "opady", "opadów", "rain", "raining"), "weather-pouring"),
    (("burza", "burze", "burzy", "burzow", "piorun", "storm"), "weather-lightning"),
    (("śnieg", "snieg", "mróz", "mroz", "mrozu", "przymroz", "oblodzen", "gołoled", "snow"), "snowflake"),
    (("wiatr", "wichur", "wind", "windy"), "weather-windy"),
    (("dym", "dymu", "pożar", "pozar", "smoke", "fire"), "fire-alert"),
    (("zalani", "wyciek", "woda", "wody", "wodę", "leak", "water"), "water-alert"),
    (("czad", "czadu", "gaz", "gazu", "carbon", "gas"), "molecule-co"),
    (("alarm", "włama", "wlama", "intruz", "sabotaż", "sabotaz"), "alarm-light"),
    (("dzwonek", "domofon", "gość", "gosc", "goście", "doorbell"), "doorbell"),
    (("paczk", "kurier", "listonosz", "przesył", "przesyl", "package", "parcel"), "package-variant-closed"),
    (("drzwi", "door", "doors"), "door-open"),
    (("okno", "okna", "oknie", "window"), "window-open-variant"),
    (("brama", "bramę", "bramy", "garaż", "garaz", "gate", "garage"), "garage-open-variant"),
    (("bateri", "akumulat", "battery"), "battery-alert-variant-outline"),
    (("temperatur", "gorąco", "goraco", "zimno", "grzan", "temperature"), "thermometer"),
    (("prąd", "prad", "prądu", "pradu", "energi", "zasilan", "power"), "lightning-bolt"),
    (("śmieci", "smieci", "wywóz", "wywoz", "odpady", "trash"), "trash-can-outline"),
    (("urodzin", "imienin", "rocznic", "birthday"), "cake-variant-outline"),
    (("lek", "leki", "leku", "leków", "tabletk", "pigułk", "pigulk", "medic", "pill"), "pill"),
    (("auto", "auta", "samochód", "samochod", "ładowani", "ladowani", "car"), "car-electric-outline"),
    (("kawa", "kawy", "kawę", "ekspres", "coffee"), "coffee-outline"),
    (("pies", "psa", "psy", "kot", "kota", "koty", "karmien", "dog", "cat"), "paw"),
    (("kwiat", "podlej", "podlew", "plant"), "flower-outline"),
    (("odkurz", "sprząt", "sprzat", "vacuum"), "robot-vacuum"),
    (("aktualizac", "update"), "update"),
    (("spotkan", "kalendarz", "termin", "meeting"), "calendar-clock"),
    (("ostrzeż", "ostrzez", "uwaga", "warning"), "alert-outline"),
)
DOMYSLNA_IKONA = "bell-outline"


def dobierz_ikone(*teksty: str) -> str:
    """Ikona po słowach – najpierw z tytułu, potem z treści."""
    for t in teksty:
        for slowa, ikona in IKONY:
            if ikony.pasuje(t, slowa):
                return ikona
    return DOMYSLNA_IKONA


@dataclass
class Powiadomienie:
    tresc: str
    tytul: str = ""
    dopisek: str = ""
    ikona: str = ""
    wyglad: str = "ekran"
    przyszlo: datetime | None = None
    czas: timedelta | None = None          # jak długo pokazywać; None – do zamknięcia przyciskiem
    znika: datetime | None = None          # ustawiane w chwili pokazania
    id: int = field(default=0)

    @property
    def znak(self) -> str:
        nazwa = self.ikona if self.ikona and self.ikona != "brak" else dobierz_ikone(self.tytul, self.tresc)
        return ikony.znak(nazwa) or ikony.znak(DOMYSLNA_IKONA) or ""


def _do_kiedy(p: Powiadomienie) -> str:
    # Godzina, nie „za N min”: obraz się nie zmienia, więc ekran nie odświeża się co minutę
    return f"znika o {p.znika:%H:%M}" if p.znika else ""


def rysuj_ekran(c: Plotno, p: Powiadomienie, teraz: datetime, nr: int, ile: int) -> None:
    """Cały ekran: czarny nagłówek (ikona, tytuł, godzina, licznik), duży tekst, dopisek, stopka."""
    c.d.rectangle((0, 0, WIDTH - 1, HEIGHT - 1), fill=WHITE)
    c.d.rectangle((0, 0, WIDTH - 1, 52), fill=BLACK)
    c.tekst((16, 26), p.znak, font_ikony(36), anchor="lm", fill=WHITE)
    licznik = f"{nr} z {ile}" if ile > 1 else ""
    f16 = font_tekst(16)
    prawa = c.szer(licznik, f16) + 12 if licznik else 0
    tytul = p.tytul or "Powiadomienie"
    c.tekst((62, 10), c.przytnij(tytul, font_tekst(21, True), WIDTH - 62 - 14 - prawa), font_tekst(21, True), fill=WHITE)
    if p.przyszlo:
        c.tekst((62, 33), f"{p.przyszlo:%H:%M}", f16, fill=WHITE)
    if licznik:
        c.tekst((WIDTH - 14, 26), licznik, f16, anchor="rm", fill=WHITE)
    # Treść: największa czcionka, w której mieści się cała (najwyżej 4 wiersze)
    dol = 258 - (26 if p.dopisek else 0)
    miejsce = dol - 64
    for px in (40, 36, 32, 28, 21, 16):
        f = font_dla(px, True)
        krok = px + 10 if px > 21 else px + 6
        linie = c.zawin(p.tresc, f, WIDTH - 28, 99)
        if len(linie) * krok <= miejsce or px == 16:
            linie = linie[: max(1, miejsce // krok)]
            break
    wys = len(linie) * krok
    y = 64 + (miejsce - wys) // 2
    for linia in linie:
        c.tekst((WIDTH // 2, y), c.przytnij(linia, f, WIDTH - 28), f, anchor="ma")
        y += krok
    if p.dopisek:
        c.tekst((WIDTH // 2, dol + 6), c.przytnij(p.dopisek, f16, WIDTH - 28), f16, anchor="ma")
    c.linia(14, 262, WIDTH - 14, 262)
    c.tekst((14, 281), ikony.znak("gesture-tap") or "", font_ikony(21), anchor="lm")
    stopka = " · ".join(t for t in ("dotknij: zamknij", _do_kiedy(p)) if t)
    c.tekst((42, 281), stopka, f16, anchor="lm")


def rysuj_pasek(c: Plotno, p: Powiadomienie, teraz: datetime, nr: int, ile: int) -> None:
    """Pasek u góry nad stroną: biała przerwa, czarny zaokrąglony pasek z ikoną, tytułem i treścią."""
    c.d.rectangle((0, 0, WIDTH - 1, PASEK_H), fill=WHITE)
    c.d.rounded_rectangle((6, 4, WIDTH - 7, PASEK_H - 4), radius=10, fill=BLACK)
    c.tekst((18, PASEK_H // 2), p.znak, font_ikony(34), anchor="lm", fill=WHITE)
    f12, f16, f21 = font_tekst(12), font_tekst(16), font_tekst(21, True)
    prawa = " · ".join(t for t in (f"{nr} z {ile}" if ile > 1 else "", f"{p.przyszlo:%H:%M}" if p.przyszlo else "") if t)
    szer_p = c.szer(prawa, f12) + 10 if prawa else 0
    x, maks = 60, WIDTH - 14 - 60
    if p.tytul:
        c.tekst((x, 12), c.przytnij(p.tytul, f21, maks - szer_p), f21, fill=WHITE)
        c.tekst((x, 36), c.przytnij(p.tresc, f16, maks), f16, fill=WHITE)
    else:
        linie = c.zawin(p.tresc, f16, maks - szer_p, 2)
        y = PASEK_H // 2 - (len(linie) * 18) // 2 + 1
        for linia in linie:
            c.tekst((x, y), linia, f16, fill=WHITE)
            y += 18
    if prawa:
        c.tekst((WIDTH - 16, 14), prawa, f12, anchor="ra", fill=WHITE)
