"""Strony z edytora: format JSON, walidacja, wartości domyślne i szablony.

Strona to lista elementów w pikselach ekranu 400×300 (kolejność = kolejność
rysowania). Moduł nie zależy od Home Assistant – używa go i integracja,
i lokalny podgląd edytora (tools/edytor_dev.py).

    {"id": "s1a2b3", "nazwa": "Pulpit", "typ": "uklad", "aktywna": true,
     "elementy": [{"id": "e…", "typ": "encja", "x": 10, "y": 10, "w": 180, "h": 24,
                   "encja": "sensor.temperatura", "styl": "wiersz", …}]}

Strona „wbudowana” to strona rysowana kodem (np. test 4 odcieni) – edytor
pozwala ją włączyć, nazwać i przesunąć, ale nie zmienia jej wyglądu.
"""

from __future__ import annotations

from collections.abc import Callable
import copy
from datetime import timedelta
import secrets
from typing import Any

import voluptuous as vol

from .render import HEIGHT, WIDTH

POKAZ_CO_MIN = (1, 5, 10, 15, 30, 60, 120, 180, 360, 720, 1440)
WARUNKI = ("zawsze", "rowny", "rozny", "powyzej", "ponizej")

TYPY = ("tekst", "encja", "pasek", "baterie", "czas", "pogoda", "zadania", "kalendarz", "odjazdy", "odliczanie", "imieniny",
        "podpowiedzi", "slonce", "zdjecie", "ikona", "linia", "prostokat", "wifi", "kropki")
WIDOKI_KALENDARZA = ("dni", "lista", "najblizsze", "tydzien", "miesiac", "miesiac_wyd")
KALENDARZE_DODATKOWE = ("encja2", "encja3", "encja4")
PRZYSTANKI_DODATKOWE = KALENDARZE_DODATKOWE     # te same pola: kilka przystanków na jednej tablicy
WYGLADY_POGODY = ("opis", "duzy", "kompakt", "dni", "godziny", "strona")
TLO = {"tlo": "brak", "promien": 8, "grubosc": 1}
STYLE_ENCJI = ("wartosc", "wiersz", "kafel", "przycisk", "wykres", "slupki")
STYLE_ZE_ZMIANA = ("wiersz", "kafel", "przycisk")   # pokazują, kiedy stan się zmienił
# Słupki ze statystyk długoterminowych: okres → (liczba słupków, okres statystyk HA)
OKRESY = {"24h": (24, "hour"), "7d": (7, "day"), "14d": (14, "day"), "30d": (30, "day"), "12m": (12, "month")}
AGREGACJE = ("auto", "suma", "max", "srednia", "min")
# Warunek pokazania strony (rotacja i przycisk pomijają stronę bez spełnionego warunku)
WARUNKI_STRONY = ("zawsze", "rowny", "rozny", "powyzej", "ponizej", "kalendarz")
_GODZINA = vol.All(str, vol.Match(r"^([01]?\d|2[0-4]):[0-5]\d$"))
# Klasy binary_sensor, które element „Podpowiedzi” traktuje jako otwarte okno albo drzwi
KLASY_OTWARCIA = ("window", "door", "garage_door", "opening")
GODZINY_WYKRESU = (1, 3, 6, 12, 24, 48, 72, 168)
WBUDOWANE = {"test": "Strona testowa: grafika w 4 odcieniach"}
ROZMIARY = (12, 16, 21, 28, 36, 48, 64, 80, 96, 124)
FORMATY_CZASU = (
    "{HH}:{MM}",
    "{RRRR}/{MC}/{DD}  {dzien}",
    "{dzien}, {D} {miesiaca}",
    "{D} {miesiaca} {RRRR}",
    "{DD}.{MC}.{RRRR}",
    "{dzien}",
)
MAX_STRON = 12
MAX_ELEMENTOW = 80

# Wartości domyślne nowego elementu (także rozmiar ramki) – edytor dostaje je z serwera
DOMYSLNE: dict[str, dict[str, Any]] = {
    "tekst": {"w": 120, "h": 22, "tekst": "Tekst", "rozmiar": 16, "gruby": False, "wyrownanie": "l", "odwrocony": False},
    "encja": {
        "w": 184, "h": 24, "encja": "", "atrybut": "", "styl": "wiersz", "etykieta": "", "ikona": "",
        "jednostka": True, "precyzja": -1, "rozmiar": 16, "gruby": True, "gruba_nazwa": False, "wyrownanie": "l",
        "godziny": 24, "wypelnienie": True, "negacja_alert": True,
        "okres": "7d", "agregacja": "auto", "liczba": "dzis", "podpisy": True, "dzis_czarny": True,
        "tlo": "brak", "promien": 8, "grubosc": 1,
        # Wygląd zależny od stanu (jak przyciski w dashboardzie)
        "czarne_gdy": "nigdy", "czarne_wartosc": "", "ikona_wl": "", "tekst_wl": "", "tekst_wyl": "", "zmiana": "brak",
    },
    # Pasek postępu / poziomu: liczba z encji jako wypełnienie (też w kształcie baterii)
    "pasek": {
        "w": 184, "h": 40, "gruby": False, "encja": "", "atrybut": "", "min": 0, "max": 100, "wyglad_paska": "pasek",
        "kierunek": "poziomo", "segmenty": 0, "napis": "procent", "nazwa": True, "etykieta": "",
        "rozmiar": 16, "wypelnienie_paska": "czarne", "promien": 99, "znacznik": None,
        "alarm": "brak", "prog": 20, "ladowanie": "", "jednostka": True, "precyzja": -1,
    },
    # Baterie czujników: wszystkie encje z klasą „battery”, najsłabsze na górze
    "baterie": {
        "w": 184, "h": 110, "gruby": False, "etykieta": "Baterie", "ponizej": 100, "prog": 20, "ile": 0, "filtr": "",
        "sortuj": "poziom", "kolumny": 1, "rozmiar": 16, **TLO,
    },
    "czas": {"w": 220, "h": 76, "format": "{HH}:{MM}", "rozmiar": 64, "gruby": True, "wyrownanie": "s"},
    "pogoda": {
        "w": 184, "h": 88, "gruby": False, "encja": "", "wyglad": "opis", "ile": 4, "co_ile": 3, "rozmiar": 48,
        "pokaz_opis": True, "pokaz_zakres": True, "odczuwalna": False, "wilgotnosc": False,
        "wiatr": False, "cisnienie": False, "opady": False, **TLO,
        "porywy": False, "uv": False, "zachmurzenie": False, "zasieg": False, "rosa": False,
        # Wygląd „strona”: teraz, najbliższe godziny i kolejne dni w jednym elemencie
        "sek_teraz": True, "sek_godziny": True, "sek_dni": True, "ile_godzin": 12, "ile_dni": 7, "wiatr_dni": True,
    },
    "zadania": {"w": 170, "h": 84, "gruby": False, "encja": "", "rozmiar": 16, **TLO},
    "kalendarz": {
        "w": 184, "h": 84, "gruby": False, "encja": "", "widok": "dni", "filtr": "", "rozmiar": 16, "etykieta": "",
        "kiedy": "auto", "ile": 0, "zakres_dni": 0, "ikony": False, "wyroznij": False, "pokaz_godziny": True, **TLO,
        "encja2": "", "encja3": "", "encja4": "", "ktory_miesiac": 0, "ile_tygodni": 0, "calodniowe": "szare", "sasiednie": True,
    },
    # Odjazdy z integracji „Polish Transport” (atrybut departures) – odczyt i filtry w odjazdy.py
    "odjazdy": {
        "w": 372, "h": 160, "gruby": False, "encja": "", "encja2": "", "encja3": "", "encja4": "", "wyglad_odj": "tablica",
        "naglowek": True, "etykieta": "", "zegar": False, "czas_odj": "oba", "numer": "czarny", "czarne_min": 0,
        "kreski": True, "kolumny": 1, "ile": 0, "rozmiar": 16, "opoznienia": True, "komunikaty": True, "odswiezono": False,
        "pojazd": False, "stanowisko": False, "przystanek": False, "udogodnienia": False,
        "linie": "", "bez_linii": "", "kierunki": "", "bez_kierunkow": "", "dojscie": 0, "zakres_min": 0,
        "na_zywo": False, "odwolane": True, **TLO,
    },
    "zdjecie": {
        "w": 200, "h": 150, "zrodlo": "", "dopasowanie": "wypelnij", "dithering": "atkinson",
        "jasnosc": 0, "kontrast": 0, "autokontrast": True, "pokaz_co": 60, "losowo": False,
    },
    "odliczanie": {
        "w": 182, "h": 126, "gruby": False, "etykieta": "Wigilia", "data_z": "data", "data": "24.12", "co_roku": True,
        "encja": "", "filtr": "", "ikona": "mdi:pine-tree", "wyglad_odl": "kafel", "rozmiar": 64, "czarne_od": 3,
        "po_terminie": "ukryj", "tygodnie": False, "tlo": "ramka", "promien": 12, "grubosc": 2,
    },
    "imieniny": {
        "w": 372, "h": 100, "gruby": False, "imieniny": True, "swieta": True, "nietypowe": True, "info": False, "ile": 3,
        "jutro_od": 20, "rozmiar": 21, **TLO,
    },
    # Podpowiedzi: co dziś ważne (pogoda, okna, kalendarz, dni wolne, baterie) – reguły w podpowiedzi.py
    "podpowiedzi": {
        "w": 372, "h": 100, "gruby": False, "etykieta": "", "encja": "", "pod_pogoda": True, "pod_otwarte": True, "pod_wolne": True,
        "pod_baterie": True, "prog": 15, "ile": 0, "rozmiar": 16, **TLO,
    },
    "slonce": {"w": 372, "h": 112, "gruby": False, "pokaz_slonce": True, "pokaz_ksiezyc": True, **TLO},
    "ikona": {"w": 32, "h": 32, "ikona": "mdi:home", "wyrownanie": "s"},
    "linia": {"w": 120, "h": 1, "grubosc": 1},
    "prostokat": {"w": 100, "h": 60, "grubosc": 1, "wypelniony": False, "promien": 0},
    "wifi": {"w": 22, "h": 22},
    "kropki": {"w": 60, "h": 14},
}

_ID = vol.All(str, vol.Length(min=1, max=32))
_INT = vol.Coerce(int)
_LICZBA = vol.All(vol.Coerce(float), vol.Range(min=-1e9, max=1e9))


def _txt(n: int):
    return vol.All(vol.Coerce(str), vol.Length(max=n))


ELEMENT = vol.Schema(
    {
        vol.Required("id"): _ID,
        vol.Required("typ"): vol.In(TYPY),
        vol.Required("x"): vol.All(_INT, vol.Range(min=-WIDTH, max=WIDTH)),
        vol.Required("y"): vol.All(_INT, vol.Range(min=-HEIGHT, max=HEIGHT)),
        vol.Required("w"): vol.All(_INT, vol.Range(min=1, max=WIDTH * 2)),
        vol.Required("h"): vol.All(_INT, vol.Range(min=1, max=HEIGHT * 2)),
        vol.Optional("tekst"): _txt(200),
        vol.Optional("rozmiar"): vol.All(_INT, vol.Range(min=8, max=200)),
        vol.Optional("gruby"): bool,
        vol.Optional("gruba_nazwa"): bool,
        vol.Optional("wyrownanie"): vol.In(["l", "s", "p"]),
        vol.Optional("odwrocony"): bool,
        vol.Optional("encja"): _txt(255),
        vol.Optional("atrybut"): _txt(100),
        vol.Optional("styl"): vol.In(STYLE_ENCJI),
        vol.Optional("etykieta"): _txt(100),
        vol.Optional("ikona"): _txt(100),
        vol.Optional("jednostka"): bool,
        vol.Optional("precyzja"): vol.All(_INT, vol.Range(min=-1, max=6)),
        vol.Optional("format"): _txt(100),
        vol.Optional("grubosc"): vol.All(_INT, vol.Range(min=1, max=20)),
        vol.Optional("wypelniony"): bool,
        vol.Optional("promien"): vol.All(_INT, vol.Range(min=0, max=150)),
        vol.Optional("widok"): vol.In(WIDOKI_KALENDARZA),
        vol.Optional("godziny"): vol.All(_INT, vol.In(GODZINY_WYKRESU)),
        vol.Optional("wypelnienie"): bool,
        vol.Optional("negacja_alert"): bool,
        vol.Optional("czarne_gdy"): vol.In(["nigdy", "wlaczone", "wylaczone", "rowny", "powyzej", "ponizej"]),
        vol.Optional("czarne_wartosc"): _txt(200),
        vol.Optional("ikona_wl"): _txt(100),
        vol.Optional("tekst_wl"): _txt(60),
        vol.Optional("tekst_wyl"): _txt(60),
        vol.Optional("zmiana"): vol.In(["brak", "godzina", "ile"]),
        vol.Optional("kierunek"): vol.In(["poziomo", "pionowo"]),
        vol.Optional("tlo"): vol.In(["brak", "ramka", "czarne"]),
        vol.Optional("filtr"): _txt(200),
        vol.Optional("wyglad"): vol.In(WYGLADY_POGODY),
        vol.Optional("ile"): vol.All(_INT, vol.Range(min=0, max=20)),
        vol.Optional("co_ile"): vol.All(_INT, vol.In([1, 2, 3, 6])),
        vol.Optional("pokaz_opis"): bool,
        vol.Optional("pokaz_zakres"): bool,
        vol.Optional("odczuwalna"): bool,
        vol.Optional("wilgotnosc"): bool,
        vol.Optional("wiatr"): bool,
        vol.Optional("cisnienie"): bool,
        vol.Optional("opady"): bool,
        vol.Optional("kiedy"): vol.In(["auto", "za_ile", "data", "oba"]),
        vol.Optional("zakres_dni"): vol.All(_INT, vol.Range(min=0, max=400)),
        vol.Optional("ikony"): bool,
        vol.Optional("wyroznij"): bool,
        vol.Optional("pokaz_godziny"): bool,
        # Pogoda: więcej szczegółów i cała strona
        **{vol.Optional(k): bool for k in ("porywy", "uv", "zachmurzenie", "zasieg", "rosa",
                                           "sek_teraz", "sek_godziny", "sek_dni", "wiatr_dni")},
        vol.Optional("ile_godzin"): vol.All(_INT, vol.Range(min=3, max=12)),
        vol.Optional("ile_dni"): vol.All(_INT, vol.Range(min=2, max=8)),
        # Kalendarz: dodatkowe kalendarze i miesiąc z wydarzeniami
        **{vol.Optional(k): _txt(255) for k in KALENDARZE_DODATKOWE},
        vol.Optional("ktory_miesiac"): vol.All(_INT, vol.In([0, 1])),
        vol.Optional("ile_tygodni"): vol.All(_INT, vol.Range(min=0, max=6)),
        vol.Optional("calodniowe"): vol.In(["szare", "czarne", "ramka"]),
        vol.Optional("sasiednie"): bool,
        # Odjazdy
        vol.Optional("wyglad_odj"): vol.In(["tablica", "duzy", "linie"]),
        vol.Optional("czas_odj"): vol.In(["oba", "godzina", "za_ile"]),
        vol.Optional("numer"): vol.In(["czarny", "ramka", "tekst"]),
        **{vol.Optional(k): bool for k in ("naglowek", "zegar", "kreski", "opoznienia", "komunikaty", "odswiezono", "pojazd",
                                           "stanowisko", "przystanek", "udogodnienia", "na_zywo", "odwolane")},
        **{vol.Optional(k): _txt(200) for k in ("linie", "bez_linii", "kierunki", "bez_kierunkow")},
        vol.Optional("czarne_min"): vol.All(_INT, vol.Range(min=0, max=60)),
        vol.Optional("dojscie"): vol.All(_INT, vol.Range(min=0, max=60)),
        vol.Optional("zakres_min"): vol.All(_INT, vol.Range(min=0, max=1440)),
        vol.Optional("zrodlo"): _txt(500),
        vol.Optional("dopasowanie"): vol.In(["wypelnij", "zmiesc"]),
        vol.Optional("dithering"): vol.In(["atkinson", "fs", "brak"]),
        vol.Optional("jasnosc"): vol.All(_INT, vol.Range(min=-100, max=100)),
        vol.Optional("kontrast"): vol.All(_INT, vol.Range(min=-100, max=100)),
        vol.Optional("autokontrast"): bool,
        # Pokaz slajdów (źródło = folder multimediów): co ile minut następne zdjęcie
        vol.Optional("pokaz_co"): vol.All(_INT, vol.In(POKAZ_CO_MIN)),
        vol.Optional("losowo"): bool,
        # Widoczność jak karta warunkowa HA – dla każdego elementu
        # Pasek i baterie
        vol.Optional("min"): _LICZBA,
        vol.Optional("max"): _LICZBA,
        vol.Optional("wyglad_paska"): vol.In(["pasek", "bateria"]),
        vol.Optional("segmenty"): vol.All(_INT, vol.Range(min=0, max=20)),
        vol.Optional("napis"): vol.In(["procent", "wartosc", "brak"]),
        vol.Optional("nazwa"): bool,
        vol.Optional("wypelnienie_paska"): vol.In(["czarne", "szare"]),
        vol.Optional("znacznik"): vol.Any(None, _LICZBA),
        vol.Optional("alarm"): vol.In(["brak", "ponizej", "powyzej"]),
        vol.Optional("prog"): _LICZBA,
        vol.Optional("ladowanie"): _txt(255),
        vol.Optional("ponizej"): vol.All(_INT, vol.Range(min=0, max=100)),
        vol.Optional("sortuj"): vol.In(["poziom", "nazwa"]),
        vol.Optional("kolumny"): vol.All(_INT, vol.In([1, 2])),
        # Słupki (styl encji)
        vol.Optional("okres"): vol.In(list(OKRESY)),
        vol.Optional("agregacja"): vol.In(AGREGACJE),
        vol.Optional("liczba"): vol.In(["dzis", "suma", "stan", "brak"]),
        vol.Optional("podpisy"): bool,
        vol.Optional("dzis_czarny"): bool,
        # Odliczanie
        vol.Optional("data_z"): vol.In(["data", "encja", "kalendarz"]),
        vol.Optional("data"): _txt(30),
        vol.Optional("co_roku"): bool,
        vol.Optional("wyglad_odl"): vol.In(["kafel", "wiersz", "liczba"]),
        vol.Optional("czarne_od"): vol.All(_INT, vol.Range(min=-1, max=365)),
        vol.Optional("po_terminie"): vol.In(["ukryj", "pokaz"]),
        vol.Optional("tygodnie"): bool,
        # Imieniny i święta
        vol.Optional("imieniny"): bool,
        vol.Optional("swieta"): bool,
        vol.Optional("nietypowe"): bool,
        vol.Optional("info"): bool,
        vol.Optional("jutro_od"): vol.All(_INT, vol.Range(min=0, max=24)),
        # Podpowiedzi, słońce i księżyc
        vol.Optional("pod_pogoda"): bool,
        vol.Optional("pod_otwarte"): bool,
        vol.Optional("pod_wolne"): bool,
        vol.Optional("pod_baterie"): bool,
        vol.Optional("pokaz_slonce"): bool,
        vol.Optional("pokaz_ksiezyc"): bool,
        vol.Optional("pokaz_gdy"): vol.In(WARUNKI),
        vol.Optional("pokaz_encja"): _txt(255),
        vol.Optional("pokaz_wartosc"): _txt(200),
    },
    extra=vol.REMOVE_EXTRA,
)

def ze_zmiana(strony: list[dict]) -> set[str]:
    """Encje, przy których widać, kiedy stan się zmienił."""
    return {
        el["encja"] for s in strony for el in s.get("elementy", [])
        if el.get("typ") == "encja" and el.get("encja")
        and (el.get("zmiana") or "brak") != "brak" and wartosc(el, "styl") in STYLE_ZE_ZMIANA
    }


def widoczny(el: dict, stany: dict) -> bool:
    """Warunek widoczności elementu (stany: encja → obiekt z polem .stan)."""
    tryb = el.get("pokaz_gdy") or "zawsze"
    if tryb == "zawsze":
        return True
    st = stany.get(el.get("pokaz_encja") or "")
    wzor = str(el.get("pokaz_wartosc") or "")
    if tryb in ("rowny", "rozny"):
        lista = [x.strip().lower() for x in wzor.split(",") if x.strip()]
        trafia = st is not None and str(st.stan).lower() in lista
        return trafia if tryb == "rowny" else not trafia
    if st is None:
        return False
    try:
        a, b = float(st.stan), float(wzor.replace(",", "."))
    except ValueError:
        return False
    return a > b if tryb == "powyzej" else a < b


STRONA = vol.Schema(
    {
        vol.Required("id"): _ID,
        vol.Required("nazwa"): vol.All(str, vol.Length(min=1, max=60)),
        vol.Optional("typ", default="uklad"): vol.In(["uklad", "wbudowana"]),
        vol.Optional("klucz"): vol.In(list(WBUDOWANE)),
        vol.Optional("aktywna", default=True): bool,
        # Strona domyślna: przytrzymanie przycisku wraca na nią; po powrot_min bez dotknięcia – też
        vol.Optional("domyslna", default=False): bool,
        vol.Optional("powrot_min", default=0): vol.All(_INT, vol.Range(min=0, max=1440)),
        # Rotacja: własny czas strony (0 – encja „Zmiana strony co”) i kiedy strona jest w rotacji
        vol.Optional("czas_min"): vol.All(_INT, vol.Range(min=0, max=1440)),
        vol.Optional("godz_od"): _GODZINA,
        vol.Optional("godz_do"): _GODZINA,
        vol.Optional("warunek"): vol.In(WARUNKI_STRONY),
        vol.Optional("warunek_encja"): _txt(255),
        vol.Optional("warunek_wartosc"): _txt(200),
        vol.Optional("warunek_dzien"): vol.In(["dzis", "jutro", "dzis_jutro"]),
        vol.Optional("pomin_puste"): bool,
        vol.Optional("od_razu"): bool,
        vol.Optional("elementy", default=list): vol.All([ELEMENT], vol.Length(max=MAX_ELEMENTOW)),
    },
    extra=vol.REMOVE_EXTRA,
)


def waliduj(strony: Any) -> list[dict]:
    """Sprawdza i porządkuje listę stron; rzuca vol.Invalid z opisem po polsku."""
    wynik = vol.Schema(vol.All([STRONA], vol.Length(min=1, max=MAX_STRON)))(strony)
    ids = [s["id"] for s in wynik]
    if len(set(ids)) != len(ids):
        raise vol.Invalid("Powtórzony identyfikator strony")
    # Tylko jedna strona domyślna (pierwsza zaznaczona)
    domyslna = next((s for s in wynik if s["domyslna"]), None)
    for s in wynik:
        s["domyslna"] = s is domyslna
    for s in wynik:
        if s["typ"] == "wbudowana" and "klucz" not in s:
            raise vol.Invalid(f"Strona wbudowana „{s['nazwa']}” bez klucza")
        if s["typ"] == "uklad":
            s.pop("klucz", None)
        e_ids = [e["id"] for e in s["elementy"]]
        if len(set(e_ids)) != len(e_ids):
            raise vol.Invalid(f"Powtórzony identyfikator elementu na stronie „{s['nazwa']}”")
    return wynik


def nowe_id(prefiks: str = "e") -> str:
    return prefiks + secrets.token_hex(3)


# Wygląd na całą stronę: po wyborze w edytorze element dostaje ten rozmiar i ustawienia (pole → wartość → pola)
PRESETY: dict[str, dict[str, dict[str, dict[str, Any]]]] = {
    "pogoda": {"wyglad": {"strona": {
        "x": 8, "y": 6, "w": 384, "h": 288, "co_ile": 1, "odczuwalna": True, "wilgotnosc": True, "wiatr": True, "porywy": True,
        "cisnienie": True, "uv": True, "zachmurzenie": True, "zasieg": True, "rosa": True, "opady": True,
    }}},
    "kalendarz": {"widok": {"miesiac_wyd": {"x": 4, "y": 4, "w": 392, "h": 292, "rozmiar": 12}}},
}


def element(typ: str, x: int, y: int, **pola: Any) -> dict:
    el = {"id": nowe_id(), "typ": typ, "x": x, "y": y, **copy.deepcopy(DOMYSLNE[typ])}
    el.update(pola)
    return el


def wartosc(el: dict, pole: str) -> Any:
    """Pole elementu albo jego wartość domyślna."""
    if pole in el:
        return el[pole]
    return DOMYSLNE.get(el.get("typ", ""), {}).get(pole)


# ── Szablony ─────────────────────────────────────────────────────────────────
def szablon_pusty(nazwa: str = "Nowa strona") -> dict:
    return {"id": nowe_id("s"), "nazwa": nazwa, "typ": "uklad", "aktywna": True, "elementy": [
        element("linia", 14, 270, w=372, h=1),
        element("kropki", 14, 278, w=60, h=14),
    ]}


def szablon_pulpit(podpis: str = "", nazwa: str = "Pulpit") -> dict:
    """Dawny pulpit (zegar, pogoda, zadania) zbudowany z elementów – do edycji."""
    el = [
        element("czas", 60, 10, w=280, h=22, format="{RRRR}/{MC}/{DD}  {dzien}", rozmiar=16, gruby=False),
        element("wifi", 368, 6, w=22, h=22),
        element("czas", 0, 44, w=400, h=120, format="{HH}:{MM}", rozmiar=124, gruby=True),
        element("pogoda", 14, 176, w=184, h=88),
        element("linia", 206, 180, w=1, h=80),
        element("zadania", 218, 178, w=168, h=84, rozmiar=16),
        element("linia", 14, 270, w=372, h=1),
        element("kropki", 14, 278, w=60, h=14),
    ]
    if podpis:
        el.append(element("tekst", 200, 274, w=186, h=22, tekst=podpis, wyrownanie="p"))
    return {"id": nowe_id("s"), "nazwa": nazwa, "typ": "uklad", "aktywna": True, "elementy": el}


def _szablon_calosc(nazwa: str, typ: str, pole: str, wybor: str) -> dict:
    """Strona z jednym elementem na cały ekran."""
    el = {**element(typ, 0, 0), pole: wybor, **PRESETY[typ][pole][wybor]}
    return {"id": nowe_id("s"), "nazwa": nazwa, "typ": "uklad", "aktywna": True, "elementy": [el]}


SZABLONY: dict[str, Callable[[], dict]] = {
    "pogoda": lambda: _szablon_calosc("Pogoda", "pogoda", "wyglad", "strona"),
    "kalendarz": lambda: _szablon_calosc("Kalendarz", "kalendarz", "widok", "miesiac_wyd"),
    "odjazdy": lambda: {**szablon_pusty("Odjazdy"), "elementy": [
        element("odjazdy", 8, 6, w=384, h=288, zegar=True, czarne_min=5)]},
}


def strona_wbudowana(klucz: str) -> dict:
    return {"id": nowe_id("s"), "nazwa": WBUDOWANE[klucz].split(":")[0], "typ": "wbudowana",
            "klucz": klucz, "aktywna": True, "elementy": []}


def poczatkowe(stare: list[str] | None, podpis: str) -> list[dict]:
    """Pierwsze uruchomienie edytora: strony z dawnych opcji integracji."""
    wynik = []
    for klucz in stare or ["pulpit"]:
        if klucz == "pulpit":
            wynik.append(szablon_pulpit(podpis))
        elif klucz in WBUDOWANE:
            wynik.append(strona_wbudowana(klucz))
    return wynik or [szablon_pulpit(podpis)]


def przystanki(el: dict) -> set[str]:
    """Encje z odjazdami, które pokazuje element."""
    return {el[k] for k in ("encja", *PRZYSTANKI_DODATKOWE) if el.get(k)}


def odjazdy(strona: dict) -> set[str]:
    wynik: set[str] = set()
    for el in strona.get("elementy", []):
        if el.get("typ") == "odjazdy":
            wynik |= przystanki(el)
    return wynik


def zrodla(strona: dict) -> tuple[set[str], set[str], set[str]]:
    """Encje, prognozy i listy zadań, których strona potrzebuje ('' = domyślna z opcji)."""
    encje: set[str] = set()
    pogody: set[str] = set()
    listy: set[str] = set()
    for el in strona.get("elementy", []):
        typ = el.get("typ")
        if (el.get("pokaz_gdy") or "zawsze") != "zawsze" and el.get("pokaz_encja"):
            encje.add(el["pokaz_encja"])   # warunek widoczności – zmiana stanu od razu odświeża panel
        if typ in ("encja", "pasek") and el.get("encja"):
            encje.add(el["encja"])
        if typ == "pasek" and el.get("ladowanie"):
            encje.add(el["ladowanie"])
        if typ == "odjazdy":
            encje |= przystanki(el)
        if typ == "odliczanie" and wartosc(el, "data_z") == "encja" and el.get("encja"):
            encje.add(el["encja"])
        elif typ == "pogoda":
            pogody.add(el.get("encja") or "")
        elif typ == "podpowiedzi" and wartosc(el, "pod_pogoda"):
            pogody.add("")
        elif typ == "zadania":
            listy.add(el.get("encja") or "")
    return encje, pogody, listy


def wykresy(strona: dict) -> set[tuple[str, int]]:
    """(encja, godziny) dla encji w stylu „wykres” – historia do pobrania z HA."""
    return {
        (el["encja"], int(wartosc(el, "godziny")))
        for el in strona.get("elementy", [])
        if el.get("typ") == "encja" and el.get("styl") == "wykres" and el.get("encja")
    }


def klucz_wykresu(encja: str, godziny: int) -> str:
    return f"{encja}|{godziny}"


def zdjecia(strona: dict) -> set[str]:
    """Źródła zdjęć (media-source://… albo adres http) potrzebne stronie."""
    return {el["zrodlo"] for el in strona.get("elementy", []) if el.get("typ") == "zdjecie" and el.get("zrodlo")}


def pokazy(strona: dict) -> dict[str, tuple[int, bool]]:
    """Źródło zdjęcia → (co ile minut, losowo) – używane, gdy źródło jest folderem (pokaz slajdów)."""
    wynik: dict[str, tuple[int, bool]] = {}
    for el in strona.get("elementy", []):
        if el.get("typ") == "zdjecie" and el.get("zrodlo"):
            wynik.setdefault(el["zrodlo"], (int(wartosc(el, "pokaz_co")), bool(wartosc(el, "losowo"))))
    return wynik


def ma_baterie(strona: dict) -> bool:
    """Strona z listą baterii (albo podpowiedzią o słabych) potrzebuje stanów wszystkich czujników baterii."""
    return any(el.get("typ") == "baterie" or (el.get("typ") == "podpowiedzi" and wartosc(el, "pod_baterie"))
               for el in strona.get("elementy", []))


def ma_otwarte(strona: dict) -> bool:
    """Podpowiedzi o otwartych oknach i drzwiach potrzebują stanów wszystkich takich czujników."""
    return any(el.get("typ") == "podpowiedzi" and wartosc(el, "pod_otwarte") for el in strona.get("elementy", []))


def ma_zdjecie(strona: dict) -> bool:
    """Strona ze zdjęciem rysuje się w 4 odcieniach szarości."""
    return any(el.get("typ") == "zdjecie" for el in strona.get("elementy", []))


ID_STRONY_ZDJECIA = "zdjecie"


def strona_zdjecia(zrodlo: str) -> dict:
    """Strona „Zdjęcie” na cały ekran – tworzona przez akcję pokaż zdjęcie i wgranie z modułu."""
    return {
        "id": ID_STRONY_ZDJECIA, "nazwa": "Zdjęcie", "typ": "uklad", "aktywna": True,
        "elementy": [{"id": "zdjecie1", "typ": "zdjecie", "x": 0, "y": 0, "w": WIDTH, "h": HEIGHT, "zrodlo": zrodlo}],
    }


def szablony(strona: dict) -> dict[str, str]:
    """Teksty elementów z szablonem HA ({{ … }} albo {% … %}): id → szablon."""
    return {
        el["id"]: el["tekst"]
        for el in strona.get("elementy", [])
        if el.get("typ") == "tekst" and ("{{" in str(el.get("tekst", "")) or "{%" in str(el.get("tekst", "")))
    }


def kalendarze(strona: dict) -> set[str]:
    """Kalendarze, których strona potrzebuje (elementy, odliczanie do wydarzenia, warunek strony)."""
    wynik = {
        el["encja"] for el in strona.get("elementy", [])
        if el.get("encja") and (el.get("typ") in ("kalendarz", "podpowiedzi")
                                or (el.get("typ") == "odliczanie" and wartosc(el, "data_z") == "kalendarz"))
    }
    for el in strona.get("elementy", []):
        if el.get("typ") == "kalendarz":
            wynik |= {el[k] for k in KALENDARZE_DODATKOWE if el.get(k)}
    if strona.get("warunek") == "kalendarz" and strona.get("warunek_encja"):
        wynik.add(strona["warunek_encja"])
    return wynik


def klucz_slupkow(encja: str, okres: str, agregacja: str) -> str:
    return f"{encja}|{okres}|{agregacja}"


def slupki(strona: dict) -> set[tuple[str, str, str]]:
    """(encja, okres, agregacja) dla encji w stylu „słupki” – statystyki do pobrania z HA."""
    return {
        (el["encja"], str(wartosc(el, "okres")), str(wartosc(el, "agregacja")))
        for el in strona.get("elementy", [])
        if el.get("typ") == "encja" and el.get("styl") == "slupki" and el.get("encja")
    }


# ── Warunek pokazania strony ─────────────────────────────────────────────────
def _minuty(tekst: str | None) -> int | None:
    if not tekst or ":" not in tekst:
        return None
    g, m = tekst.split(":", 1)
    try:
        return int(g) * 60 + int(m)
    except ValueError:
        return None


def w_godzinach(strona: dict, teraz) -> bool:
    """Godziny pokazywania „od–do” (przez północ też, np. 22:00–6:00); bez ustawienia – zawsze."""
    od, do = _minuty(strona.get("godz_od")), _minuty(strona.get("godz_do"))
    if od is None or do is None or od == do or (od == 0 and do == 1440):
        return True
    t = teraz.hour * 60 + teraz.minute
    return od <= t < do if od < do else (t >= od or t < do)


def encja_warunku(strona: dict) -> str | None:
    """Encja, od której zależy warunek strony (bez kalendarza – ten ma własne odświeżanie)."""
    if (strona.get("warunek") or "zawsze") in ("zawsze", "kalendarz"):
        return None
    return strona.get("warunek_encja") or None


def warunek_strony(strona: dict, stany: dict, kalendarze: dict, teraz) -> bool:
    tryb = strona.get("warunek") or "zawsze"
    if tryb == "zawsze":
        return True
    if tryb == "kalendarz":
        dzis = teraz.date()
        dni = {"dzis": [0], "jutro": [1], "dzis_jutro": [0, 1]}[strona.get("warunek_dzien") or "jutro"]
        slowa = [s.strip().lower() for s in str(strona.get("warunek_wartosc") or "").split(",") if s.strip()]
        for w in kalendarze.get(strona.get("warunek_encja") or "", []):
            if slowa and not any(s in w.tytul.lower() for s in slowa):
                continue
            if any(w.start <= dzis + timedelta(days=n) < w.koniec for n in dni):
                return True
        return False
    return widoczny({"pokaz_gdy": tryb, "pokaz_encja": strona.get("warunek_encja"),
                     "pokaz_wartosc": strona.get("warunek_wartosc")}, stany)


def pusta(strona: dict, stany: dict) -> bool:
    """Strona, na której wszystkie elementy z warunkiem widoczności są ukryte."""
    warunkowe = [el for el in strona.get("elementy", []) if (el.get("pokaz_gdy") or "zawsze") != "zawsze"]
    return bool(warunkowe) and not any(widoczny(el, stany) for el in warunkowe)


def strona_dostepna(strona: dict, stany: dict, kalendarze: dict, teraz) -> bool:
    """Czy strona bierze udział w rotacji i przełączaniu przyciskiem."""
    if not w_godzinach(strona, teraz) or not warunek_strony(strona, stany, kalendarze, teraz):
        return False
    return not (strona.get("pomin_puste") and pusta(strona, stany))
