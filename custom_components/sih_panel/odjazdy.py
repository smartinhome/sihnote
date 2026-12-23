"""Odjazdy komunikacji miejskiej i kolei z encji integracji „Polish Transport”.

Encja (np. sensor.…_odjazdy) ma w atrybucie `departures` listę odjazdów, a obok
nazwę przystanku i komunikaty przewoźnika:
https://github.com/toczke/polish-public-transport-card

Bez Home Assistant – używa tego i integracja, i lokalny podgląd edytora.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
import re
from typing import Any

ATRYBUT = "departures"
_SAMA_GODZINA = re.compile(r"^(\d{1,2}):(\d{2})(?::\d{2})?$")


@dataclass
class Odjazd:
    linia: str
    kierunek: str
    czas: datetime                      # przewidywany (z opóźnieniem), a bez danych na żywo – z rozkładu
    planowy: datetime
    na_zywo: bool = False
    odwolany: bool = False
    rodzaj: str = "bus"                 # bus, tram, train
    pojazd: str = ""                    # numer pojazdu albo pociągu
    stanowisko: str = ""
    niskopodlogowy: bool = False
    rower: bool = False
    klimatyzacja: bool = False
    przystanek: str = ""

    @property
    def opoznienie(self) -> int:
        """Minuty po czasie (ujemne – przed czasem), liczone z godzin, które widać na ekranie."""
        return _minuty(self.planowy, self.czas) if self.na_zywo else 0

    def za_ile(self, teraz: datetime) -> int:
        """Pełne minuty do odjazdu, zgodne z zegarem: 13:26 → 13:54 to 28 minut."""
        return _minuty(teraz, self.czas)


@dataclass
class Rozklad:
    przystanek: str = ""
    odjazdy: list[Odjazd] = field(default_factory=list)
    komunikaty: list[str] = field(default_factory=list)
    odswiezono: datetime | None = None
    nieaktualny: bool = False           # przewoźnik nie odpowiada, to ostatnie znane dane
    poprawny: bool = True               # encja ma listę odjazdów


def _minuty(od: datetime, do: datetime) -> int:
    od, do = (x.replace(second=0, microsecond=0) for x in (od, do))
    return round((do - od).total_seconds() / 60)


def czytaj_czas(tekst: Any, teraz: datetime) -> datetime | None:
    """Data ISO albo sama godzina „13:54” → czas lokalny (teraz musi mieć strefę)."""
    tekst = str(tekst or "").strip()
    if m := _SAMA_GODZINA.match(tekst):
        h, minuta = int(m[1]), int(m[2])
        if h > 23 or minuta > 59:
            return None
        t = teraz.replace(hour=h, minute=minuta, second=0, microsecond=0)
        return t + timedelta(days=1) if t < teraz - timedelta(hours=1) else t   # po północy
    try:
        t = datetime.fromisoformat(tekst.replace("Z", "+00:00"))
    except ValueError:
        return None
    return t.replace(tzinfo=teraz.tzinfo) if t.tzinfo is None else t.astimezone(teraz.tzinfo)


def _tekst(v: Any) -> str:
    return "" if v is None else " ".join(str(v).split())


def z_atrybutow(atr: Mapping[str, Any], teraz: datetime, nazwa: str = "") -> Rozklad:
    """Atrybuty encji → rozkład. Wpis bez linii albo godziny jest pomijany."""
    lista = atr.get(ATRYBUT)
    przystanek = _tekst(atr.get("stop_name")) or nazwa
    if not isinstance(lista, (list, tuple)):
        return Rozklad(przystanek, poprawny=False)
    odjazdy = []
    for o in lista:
        if not isinstance(o, Mapping):
            continue
        planowy = czytaj_czas(o.get("theoretical_time"), teraz)
        czas = czytaj_czas(o.get("estimated_time"), teraz) or planowy
        if czas is None or not (linia := _tekst(o.get("route"))):
            continue
        odjazdy.append(Odjazd(
            linia=linia, kierunek=_tekst(o.get("headsign")), czas=czas, planowy=planowy or czas,
            na_zywo=o.get("realtime") is True, odwolany=o.get("cancelled") is True,
            rodzaj=_tekst(o.get("vehicle_type")).lower() or "bus",
            pojazd=_tekst(o.get("train_number") or o.get("vehicle_code")),
            stanowisko=_tekst(o.get("platform")),
            niskopodlogowy=o.get("wheelchair_accessible") is True, rower=o.get("bike_allowed") is True,
            klimatyzacja=o.get("air_conditioning") is True, przystanek=przystanek,
        ))
    komunikaty = []
    alerty = atr.get("alerts")
    for a in alerty if isinstance(alerty, (list, tuple)) else ():
        if isinstance(a, Mapping) and (tytul := _tekst(a.get("title")) or _tekst(a.get("content"))):
            linie = a.get("lines")
            linie = ", ".join(_tekst(x) for x in linie[:4]) if isinstance(linie, (list, tuple)) else ""
            # Identyfikatory linii bywają techniczne („mielec_12”) – wtedy tylko przeszkadzają
            komunikaty.append(f"{linie}: {tytul}" if linie and "_" not in linie and len(linie) <= 20 else tytul)
    return Rozklad(
        przystanek, _bez_powtorzen(odjazdy), list(dict.fromkeys(komunikaty)),
        czytaj_czas(atr.get("offline_saved_at") or atr.get("last_update"), teraz), atr.get("offline") is True,
    )


def ostatni_znany(r: Rozklad) -> Rozklad:
    """Rozkład zapamiętany, gdy encja jest niedostępna: godziny zostają, ale już nie „na żywo”."""
    return replace(r, odjazdy=[replace(o, na_zywo=False) for o in r.odjazdy], komunikaty=[], nieaktualny=True)


def _zgodne(a: str, b: str) -> bool:
    a, b = a.lower(), b.lower()
    return not a or not b or a.startswith(b) or b.startswith(a)


def _bez_powtorzen(odjazdy: list[Odjazd]) -> list[Odjazd]:
    """Ten sam kurs podany dwa razy (z rozkładu i na żywo) – zostaje wersja na żywo."""
    wynik: dict[tuple, list[Odjazd]] = {}
    for o in odjazdy:
        grupa = wynik.setdefault((o.linia, o.planowy.replace(second=0, microsecond=0)), [])
        for i, inny in enumerate(grupa):
            if _zgodne(o.kierunek, inny.kierunek):
                if o.na_zywo and not inny.na_zywo:
                    grupa[i] = o
                break
        else:
            grupa.append(o)
    return [o for grupa in wynik.values() for o in grupa]


def _slowa(tekst: Any) -> list[str]:
    return [s.strip().lower() for s in str(tekst or "").split(",") if s.strip()]


def wybierz(rozklady: list[Rozklad], teraz: datetime, *, linie: str = "", bez_linii: str = "", kierunki: str = "",
            bez_kierunkow: str = "", dojscie: int = 0, zakres: int = 0, tylko_na_zywo: bool = False,
            odwolane: bool = True) -> list[Odjazd]:
    """Odjazdy ze wszystkich przystanków po filtrach, od najbliższego.

    `dojscie`: kursy, na które już się nie zdąży dojść, znikają. `zakres`: tylko najbliższe minuty (0 – wszystkie).
    """
    tak, nie, dokad, nie_tam = (_slowa(x) for x in (linie, bez_linii, kierunki, bez_kierunkow))
    wynik = []
    for r in rozklady:
        for o in r.odjazdy:
            nr, cel, za = o.linia.lower(), o.kierunek.lower(), o.za_ile(teraz)
            if za < dojscie or (zakres and za > zakres):
                continue
            if (tak and nr not in tak) or nr in nie:
                continue
            if (dokad and not any(s in cel for s in dokad)) or any(s in cel for s in nie_tam):
                continue
            if cel and cel == r.przystanek.lower():
                continue    # kurs, który tu się kończy
            if (tylko_na_zywo and not o.na_zywo) or (o.odwolany and not odwolane):
                continue
            wynik.append(o)
    return sorted(wynik, key=lambda o: (o.czas, o.linia))
