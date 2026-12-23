"""Nazwy ikon Material Design (mdi:…) → znaki czcionki MDI.

Mapę nazw bierzemy z pliku _variables.scss pakietu MaterialDesign-Webfont
(ta sama wersja co czcionka), pobieranego razem z czcionkami.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
import re

PLIK = Path(__file__).parent / "fonts" / "mdi_variables.scss"
_WPIS = re.compile(r'"([a-z0-9-]+)":\s*([0-9A-Fa-f]{4,6})')


@lru_cache(maxsize=1)
def mapa() -> dict[str, str]:
    try:
        tekst = PLIK.read_text(encoding="utf-8")
    except OSError:
        return {}
    return {nazwa: chr(int(kod, 16)) for nazwa, kod in _WPIS.findall(tekst)}


def znak(nazwa: str | None) -> str | None:
    """'mdi:thermometer' albo 'thermometer' → znak w czcionce; None gdy brak."""
    if not nazwa:
        return None
    return mapa().get(nazwa.removeprefix("mdi:").strip())


def szukaj(fraza: str, limit: int = 60) -> list[str]:
    fraza = fraza.removeprefix("mdi:").strip().lower()
    nazwy = mapa()
    if not fraza:
        return []
    poczatek = [n for n in nazwy if n.startswith(fraza)]
    srodek = [n for n in nazwy if fraza in n and not n.startswith(fraza)]
    return [f"mdi:{n}" for n in (poczatek + srodek)[:limit]]


# Ikona domyślna, gdy encja nie ma własnej: (domena, klasa, stan „włączony”)
_KLASY = {
    "temperature": "thermometer",
    "humidity": "water-percent",
    "moisture": "water-percent",
    "pressure": "gauge",
    "atmospheric_pressure": "gauge",
    "power": "flash",
    "apparent_power": "flash",
    "energy": "lightning-bolt",
    "voltage": "sine-wave",
    "current": "current-ac",
    "battery": "battery",
    "illuminance": "brightness-5",
    "carbon_dioxide": "molecule-co2",
    "co2": "molecule-co2",
    "pm25": "blur",
    "pm10": "blur",
    "signal_strength": "wifi",
    "gas": "meter-gas",
    "water": "water",
    "monetary": "cash",
    "duration": "timer-outline",
    "timestamp": "clock-outline",
    "wind_speed": "weather-windy",
    "precipitation": "weather-rainy",
    "distance": "map-marker-distance",
    "speed": "speedometer",
    "volume": "cup-water",
}
_BINARNE = {  # klasa: (ikona włączony, ikona wyłączony)
    "door": ("door-open", "door-closed"),
    "garage_door": ("garage-open", "garage"),
    "window": ("window-open", "window-closed"),
    "opening": ("square-outline", "square"),
    "motion": ("motion-sensor", "motion-sensor-off"),
    "occupancy": ("home-account", "home-outline"),
    "presence": ("home-account", "home-outline"),
    "moisture": ("water-alert", "water-off"),
    "smoke": ("smoke-detector-alert", "smoke-detector"),
    "battery": ("battery-alert", "battery"),
    "connectivity": ("lan-connect", "lan-disconnect"),
    "lock": ("lock-open-variant", "lock"),
    "plug": ("power-plug", "power-plug-off"),
    "problem": ("alert-circle", "check-circle"),
    "safety": ("alert-circle", "check-circle"),
    "gas": ("alert-circle", "check-circle"),
    "carbon_monoxide": ("smoke-detector-alert", "smoke-detector"),
    "heat": ("thermometer-alert", "thermometer"),
    "cold": ("snowflake-alert", "thermometer"),
    "tamper": ("alert-circle", "check-circle"),
}
_DOMENY = {  # domena: (ikona włączony, ikona wyłączony)
    "light": ("lightbulb-on", "lightbulb-outline"),
    "switch": ("toggle-switch", "toggle-switch-off-outline"),
    "fan": ("fan", "fan-off"),
    "lock": ("lock", "lock-open-variant"),
    "cover": ("window-shutter-open", "window-shutter"),
    "climate": ("thermostat", "thermostat"),
    "media_player": ("speaker", "speaker-off"),
    "person": ("account", "account-outline"),
    "device_tracker": ("account", "account-outline"),
    "weather": ("weather-partly-cloudy", "weather-partly-cloudy"),
    "todo": ("clipboard-list", "clipboard-list"),
    "calendar": ("calendar", "calendar"),
    "input_boolean": ("toggle-switch", "toggle-switch-off-outline"),
    "automation": ("robot", "robot-off"),
    "sun": ("white-balance-sunny", "weather-night"),
    "vacuum": ("robot-vacuum", "robot-vacuum"),
}
_WLACZONE = {"on", "open", "opening", "unlocked", "home", "playing", "heat", "cool", "above_horizon", "cleaning",
             "heat_cool", "auto", "dry", "fan_only", "active", "returning", "charging", "true"}


def wlaczone(stan: str | None) -> bool | None:
    """Czy stan oznacza coś włączonego (wł., otwarte, w domu, gra…); None – nie wiadomo albo liczba."""
    s = str(stan or "").strip().lower()
    if s in ("", "unavailable", "unknown"):
        return None
    if s in _WLACZONE:
        return True
    try:
        float(s)
    except ValueError:
        return False
    return None


def ikona_domyslna(domena: str, klasa: str | None, stan: str) -> str:
    wl = stan in _WLACZONE
    if domena == "binary_sensor":
        para = _BINARNE.get(klasa or "", ("checkbox-marked-circle", "checkbox-blank-circle-outline"))
        return "mdi:" + para[0 if wl else 1]
    if domena == "lock":
        return "mdi:" + ("lock-open-variant" if stan == "unlocked" else "lock")
    if klasa in _KLASY:
        return "mdi:" + _KLASY[klasa]
    if domena in _DOMENY:
        return "mdi:" + _DOMENY[domena][0 if wl else 1]
    return "mdi:eye"


# ── Ikona po słowach w tekście ───────────────────────────────────────────────
def pasuje(tekst: str | None, slowa: tuple[str, ...]) -> bool:
    """Czy w tekście jest któreś ze słów.

    Słowo do 4 liter musi być całe („kot” nie trafia w „kotłownię”, „auto” w „automatykę”),
    dłuższe wystarczy, że zaczyna wyraz („pralk” → pralka, pralki, pralkę).
    """
    wyrazy = re.findall(r"\w+", (tekst or "").lower())
    return any(w == s if len(s) <= 4 else w.startswith(s) for w in wyrazy for s in slowa)


IKONY_WYDARZEN = (
    (("szkło", "szklo", "szkła", "szklan"), "bottle-wine-outline"),
    (("plastik", "metal", "tworzyw", "opakowa"), "recycle"),
    (("papier", "makulatur", "tektur"), "newspaper-variant-outline"),
    (("bio", "bioodpad", "biodegrad", "zielone", "trawa", "liście", "ogrod"), "leaf"),
    (("zmieszan", "niesegreg", "resztkow", "komunaln"), "trash-can-outline"),
    (("gabaryt", "wielkogabaryt", "meble"), "sofa-outline"),
    (("popiół", "popiol", "popioł", "żużel"), "fireplace"),
    (("elektro", "elektroodpad", "elektrośmiec", "rtv", "agd"), "power-plug-outline"),
    (("urodzin", "imienin", "rocznic"), "cake-variant-outline"),
    (("dentyst", "stomatolog"), "tooth-outline"),
    (("lekarz", "wizyta", "przychodn", "szczepien"), "doctor"),
    (("szkoł", "szkol", "wywiadówk"), "school-outline"),
    (("zebrani", "spotkani", "sąsiad"), "account-group-outline"),
    (("przegląd", "serwis", "autoserwis", "mechanik", "opon", "opony"), "car-wrench"),
    (("lot", "loty", "samolot", "wylot", "przylot", "urlop", "wakacj"), "airplane"),
    (("praca", "biuro", "delegacj"), "briefcase-outline"),
)
IKONY_ODPADOW = {"bottle-wine-outline", "recycle", "newspaper-variant-outline", "leaf", "trash-can-outline",
                 "sofa-outline", "fireplace", "power-plug-outline"}


def ikona_wydarzenia(tytul: str) -> str:
    """Ikona wydarzenia po słowach w tytule (pierwsze dopasowanie) – głównie wywóz śmieci."""
    return next((ikona for slowa, ikona in IKONY_WYDARZEN if pasuje(tytul, slowa)), "calendar-blank-outline")
