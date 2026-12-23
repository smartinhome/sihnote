"""Słońce i księżyc liczone na miejscu – bez internetu i bez Home Assistant.

Wschód i zachód: położenie Słońca z dokładnością ok. 0,01° (Meeus, rozdz. 25), wynik do ok. minuty.
Fazy: elongacja Księżyca z głównymi poprawkami (Meeus, rozdz. 48), moment fazy do ok. pół godziny.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
import math

_J2000 = datetime(2000, 1, 1, 12, tzinfo=timezone.utc)
HORYZONT = -0.833   # środek tarczy przy wschodzie: refrakcja i promień Słońca
MIESIAC_SYNODYCZNY = 29.530589


def _dni(t: datetime) -> float:
    return (t - _J2000).total_seconds() / 86400


def _slonce(t: datetime) -> tuple[float, float]:
    """(deklinacja w stopniach, równanie czasu w minutach)."""
    T = _dni(t) / 36525
    L = (280.46646 + 36000.76983 * T) % 360
    M = math.radians(357.52911 + 35999.05029 * T)
    C = (1.914602 - 0.004817 * T) * math.sin(M) + 0.019993 * math.sin(2 * M) + 0.000289 * math.sin(3 * M)
    omega = math.radians(125.04 - 1934.136 * T)
    lam = math.radians(L + C - 0.00569 - 0.00478 * math.sin(omega))
    eps = math.radians(23.439291 - 0.0130042 * T + 0.00256 * math.cos(omega))
    dek = math.degrees(math.asin(math.sin(eps) * math.sin(lam)))
    ra = math.degrees(math.atan2(math.cos(eps) * math.sin(lam), math.cos(lam)))
    rownanie = (L - 0.0057183 - ra + 180) % 360 - 180
    return dek, rownanie * 4


@lru_cache(maxsize=64)
def dzien_slonca(dzien: date, lat: float, lon: float, strefa) -> tuple[datetime | None, datetime | None, float]:
    """(wschód, zachód, długość dnia w sekundach); dzień i noc polarna – bez godzin, 86400 albo 0 s."""
    poludnie = datetime(dzien.year, dzien.month, dzien.day, 12, tzinfo=timezone.utc) - timedelta(hours=lon / 15)
    wynik: list[datetime] = []
    for znak in (-1, 1):
        t = poludnie
        for _ in range(4):
            dek, rownanie = _slonce(t)
            f, d = math.radians(lat), math.radians(dek)
            c = (math.sin(math.radians(HORYZONT)) - math.sin(f) * math.sin(d)) / (math.cos(f) * math.cos(d))
            if abs(c) > 1:
                return None, None, 0.0 if c > 1 else 86400.0
            t = poludnie + timedelta(minutes=-rownanie + znak * math.degrees(math.acos(c)) * 4)
        wynik.append(t)
    return wynik[0].astimezone(strefa), wynik[1].astimezone(strefa), (wynik[1] - wynik[0]).total_seconds()


def elongacja(t: datetime) -> float:
    """Kąt Księżyca od Słońca, 0–360°: 0 nów, 90 pierwsza kwadra, 180 pełnia, 270 ostatnia kwadra."""
    T = _dni(t) / 36525
    D = 297.8501921 + 445267.1114034 * T
    M = math.radians(357.5291092 + 35999.0502909 * T)
    Mk = math.radians(134.9633964 + 477198.8675055 * T)
    r = math.radians(D)
    return (D + 6.289 * math.sin(Mk) - 2.100 * math.sin(M) + 1.274 * math.sin(2 * r - Mk)
            + 0.658 * math.sin(2 * r) + 0.214 * math.sin(2 * Mk) + 0.110 * math.sin(r)) % 360


def oswietlenie(t: datetime) -> float:
    """Oświetlona część tarczy, 0…1."""
    return (1 - math.cos(math.radians(elongacja(t)))) / 2


def nastepna_faza(t: datetime, kat: float) -> datetime:
    """Najbliższa chwila po t, gdy elongacja wynosi kat."""
    wynik = t + timedelta(days=(kat - elongacja(t)) % 360 / 360 * MIESIAC_SYNODYCZNY)
    for _ in range(6):
        wynik += timedelta(days=((kat - elongacja(wynik) + 180) % 360 - 180) / 360 * MIESIAC_SYNODYCZNY)
    # Tuż po fazie przybliżenie potrafi cofnąć się przed t – wtedy chodzi o następną
    return wynik if wynik > t else nastepna_faza(t + timedelta(days=2), kat)


FAZY = ((0, "nów"), (90, "pierwsza kwadra"), (180, "pełnia"), (270, "ostatnia kwadra"))


@lru_cache(maxsize=16)
def ksiezyc(dzien: date, strefa) -> tuple[str, str, date]:
    """(nazwa fazy w tym dniu, następna główna faza: „pełnia” albo „nów”, jej dzień)."""
    polnoc = datetime(dzien.year, dzien.month, dzien.day, tzinfo=strefa)
    nazwa = ""
    for kat, n in FAZY:
        if nastepna_faza(polnoc, kat).astimezone(strefa).date() == dzien:
            nazwa = n
    if not nazwa:
        nazwa = "przybywa" if elongacja(polnoc + timedelta(hours=12)) < 180 else "ubywa"
    jutro = polnoc + timedelta(days=1)
    kiedy, nast = min((nastepna_faza(jutro, kat), n) for kat, n in ((0, "nów"), (180, "pełnia")))
    return nazwa, nast, kiedy.astimezone(strefa).date()
