"""Rysowanie stron z edytora: każdy element w swojej ramce (x, y, w, h).

Bez Home Assistant – stany encji przychodzą w DanePanelu (render.StanEncji),
więc ten sam kod rysuje panel, podgląd w HA i lokalny podgląd edytora.
"""

from __future__ import annotations

from calendar import monthrange
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
import math
import re

from PIL import Image, ImageChops, ImageDraw

from . import ikony, niebo, odjazdy, podpowiedzi, swieta, zdjecia
from .ikony import ikona_wydarzenia
from .odjazdy import Odjazd
from .render import (
    BLACK,
    DNI,
    IKONA,
    IKONA_BRAK,
    JASNY,
    MIESIACE,
    MIESIACE_M,
    WHITE,
    DanePanelu,
    Plotno,
    Pogoda,
    StanEncji,
    Wydarzenie,
    font_dla,
    font_ikony,
    font_tekst,
    font_zegar,
    opis_pogody,
    poziom_wifi,
    rysuj_tekst,
    stopnie,
    szer_tekstu,
)
from .uklad import (
    KALENDARZE_DODATKOWE,
    KLASY_OTWARCIA,
    OKRESY,
    PRZYSTANKI_DODATKOWE,
    klucz_slupkow,
    klucz_wykresu,
    wartosc,
    widoczny,
)

# ── Wartości encji po polsku ─────────────────────────────────────────────────
STANY_PL = {
    "on": "wł.", "off": "wył.", "open": "otwarte", "closed": "zamknięte", "opening": "otwieranie",
    "closing": "zamykanie", "locked": "zamknięte", "unlocked": "otwarte", "locking": "zamykanie",
    "unlocking": "otwieranie", "jammed": "zacięty", "home": "w domu", "not_home": "poza domem",
    "unavailable": "—", "unknown": "?", "playing": "gra", "paused": "pauza", "idle": "bezczynny",
    "standby": "czuwanie", "heat": "grzanie", "cool": "chłodzenie", "heat_cool": "grzanie/chłodz.",
    "auto": "auto", "dry": "osuszanie", "fan_only": "wentylacja", "cleaning": "sprząta",
    "docked": "w stacji", "returning": "wraca", "above_horizon": "dzień", "below_horizon": "noc",
}
BINARNE_PL = {  # klasa: (włączony, wyłączony)
    "door": ("otwarte", "zamknięte"), "garage_door": ("otwarta", "zamknięta"),
    "window": ("otwarte", "zamknięte"), "opening": ("otwarte", "zamknięte"),
    "motion": ("ruch", "brak ruchu"), "occupancy": ("zajęte", "wolne"), "presence": ("obecny", "brak"),
    "moisture": ("mokro", "sucho"), "smoke": ("dym!", "ok"), "gas": ("gaz!", "ok"),
    "battery": ("niski", "ok"), "connectivity": ("połączony", "rozłączony"), "lock": ("otwarte", "zamknięte"),
    "plug": ("podłączony", "odłączony"), "problem": ("problem", "ok"), "power": ("zasilanie", "brak"),
    "safety": ("niebezpiecznie", "bezpiecznie"), "carbon_monoxide": ("czad!", "ok"),
    "heat": ("gorąco", "normalnie"), "cold": ("zimno", "normalnie"), "tamper": ("sabotaż", "ok"),
    "vibration": ("drgania", "spokój"), "sound": ("dźwięk", "cisza"), "light": ("jasno", "ciemno"),
    "running": ("pracuje", "stoi"), "update": ("aktualizacja", "aktualne"),
    "battery_charging": ("ładuje", "nie ładuje"),
}
# Klasy, dla których „on” to alarm – element może się wtedy odwrócić (białe na czarnym)
KLASY_ALARMOWE = {"safety", "smoke", "gas", "carbon_monoxide", "moisture", "problem", "tamper", "heat", "cold"}

# ── MeteoAlarm (IMGW) – opis z kodów, które nie zależą od języka kanału ─────
METEO_RODZAJ = {
    "1": "silny wiatr", "2": "śnieg i oblodzenie", "3": "burze", "4": "mgła", "5": "upał",
    "6": "mróz", "7": "zjawiska na wybrzeżu", "8": "zagrożenie pożarowe", "9": "lawiny",
    "10": "intensywny deszcz", "12": "powódź", "13": "deszcz i powódź",
}
METEO_POZIOM = {"yellow": "Żółte", "orange": "Pomarańczowe", "red": "Czerwone", "green": "Zielone"}
METEO_KOLOR = {"yellow": "żółty", "orange": "pomarańczowy", "red": "czerwony", "green": "zielony"}
METEO_SLOWA = {  # pozostałe atrybuty z kanału po angielsku
    "Minor": "niewielkie", "Moderate": "umiarkowane", "Severe": "groźne", "Extreme": "ekstremalne",
    "Immediate": "natychmiast", "Expected": "spodziewane", "Future": "w przyszłości", "Past": "minęło",
    "Observed": "zaobserwowane", "Likely": "prawdopodobne", "Possible": "możliwe", "Unlikely": "mało prawdopodobne",
    "Alert": "ostrzeżenie", "Update": "aktualizacja", "Cancel": "odwołanie", "Unknown": "nieznane",
}


def ostrzezenie_pl(atr: dict) -> str | None:
    """„Żółte ostrzeżenie: śnieg i oblodzenie” z awareness_level / awareness_type MeteoAlarm."""
    if "awareness_type" not in atr:
        return None
    poziom = str(atr.get("awareness_level") or "").split(";")
    rodzaj = str(atr.get("awareness_type") or "").split(";")[0].strip()
    kolor = poziom[1].strip().lower() if len(poziom) > 1 else ""
    opis = METEO_RODZAJ.get(rodzaj) or str(atr.get("event") or "")
    return f"{METEO_POZIOM.get(kolor, '')} ostrzeżenie: {opis}".strip().capitalize()


def alert_aktywny(st: StanEncji | None) -> bool:
    return bool(st and st.domena == "binary_sensor" and st.stan == "on" and st.klasa in KLASY_ALARMOWE)
BEZ_SPACJI = ("°", "%")


def _liczba(v: float, precyzja: int | None) -> str:
    if precyzja is None:
        tekst = f"{v:.2f}".rstrip("0").rstrip(".")
    else:
        tekst = f"{v:.{precyzja}f}"
    if float(tekst) == 0:
        tekst = tekst.lstrip("-")
    return tekst.replace(".", ",")


def wartosc_encji(st: StanEncji | None, el: dict) -> tuple[str, str]:
    """(wartość, jednostka) do wyświetlenia."""
    if st is None:
        return "brak encji", ""
    atrybut = wartosc(el, "atrybut")
    precyzja = wartosc(el, "precyzja")
    precyzja = None if precyzja is None or precyzja < 0 else precyzja
    meteo = ostrzezenie_pl(st.atrybuty)
    if atrybut:
        v = st.atrybuty.get(atrybut)
        if meteo and atrybut in ("event", "headline"):
            return meteo, ""
        if meteo and atrybut == "awareness_type":
            return METEO_RODZAJ.get(str(v).split(";")[0].strip(), str(v)), ""
        if meteo and atrybut == "awareness_level":
            kolor = (str(v).split(";") + ["", ""])[1].strip().lower()
            return METEO_KOLOR.get(kolor, str(v)), ""
        if v is None:
            return "—", ""
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            return _liczba(float(v), precyzja), ""
        if meteo and str(v) in METEO_SLOWA:
            return METEO_SLOWA[str(v)], ""
        return str(v), ""
    stan = st.stan
    if meteo is not None and stan in ("on", "off"):
        return (meteo if stan == "on" else "brak ostrzeżeń"), ""
    if st.domena == "binary_sensor" and stan in ("on", "off"):
        para = BINARNE_PL.get(st.klasa or "", ("wł.", "wył."))
        return para[0 if stan == "on" else 1], ""
    if stan in STANY_PL:
        return STANY_PL[stan], ""
    try:
        v = float(stan)
    except ValueError:
        return stan, (st.jednostka or "") if wartosc(el, "jednostka") else ""
    jedn = (st.jednostka or "") if wartosc(el, "jednostka") else ""
    return _liczba(v, precyzja if precyzja is not None else st.precyzja), jedn


def _z_jednostka(v: str, j: str) -> str:
    if not j:
        return v
    return f"{v}{j}" if j.startswith(BEZ_SPACJI) else f"{v} {j}"


def tekst_encji(st: StanEncji | None, el: dict) -> str:
    """Wartość z jednostką albo własny tekst dla włączonego / wyłączonego."""
    wl = ikony.wlaczone(st.stan) if st and not wartosc(el, "atrybut") else None
    wlasny = "" if wl is None else wartosc(el, "tekst_wl" if wl else "tekst_wyl")
    return wlasny or _z_jednostka(*wartosc_encji(st, el))


def tekst_zmiany(st: StanEncji | None, tryb: str | None, teraz: datetime) -> str:
    """Kiedy stan się zmienił: „od 14:20” albo „5 min temu” (skokami, żeby nie odświeżać co minutę)."""
    if st is None or st.zmieniono is None or tryb not in ("godzina", "ile"):
        return ""
    z = st.zmieniono.astimezone(teraz.tzinfo)
    teraz = teraz.astimezone(z.tzinfo)
    if tryb == "godzina":
        dni = (teraz.date() - z.date()).days
        return f"od {z:%H:%M}" if dni <= 0 else f"od wczoraj {z:%H:%M}" if dni == 1 else f"od {z:%d.%m}"
    minut = int((teraz - z).total_seconds() // 60)
    if minut < 5:
        return "przed chwilą"
    if minut < 60:
        return f"{minut // 5 * 5} min temu"
    if minut < 24 * 60:
        return f"{minut // 60} h temu"
    dni = minut // (24 * 60)
    return "1 dzień temu" if dni == 1 else f"{dni} dni temu"


def czarne_tlo(st: StanEncji | None, el: dict) -> bool:
    """Czy stan encji spełnia warunek „Czarne tło”."""
    tryb = wartosc(el, "czarne_gdy") or "nigdy"
    if st is None or tryb == "nigdy":
        return False
    if tryb in ("wlaczone", "wylaczone"):
        return ikony.wlaczone(st.stan) is (tryb == "wlaczone")
    return widoczny({"pokaz_gdy": tryb, "pokaz_encja": "x", "pokaz_wartosc": wartosc(el, "czarne_wartosc")}, {"x": st})


def ikona_encji(st: StanEncji | None, el: dict) -> str | None:
    wybor = (wartosc(el, "ikona") or "").strip()
    if st and (wl := (wartosc(el, "ikona_wl") or "").strip()) and ikony.wlaczone(st.stan):
        wybor = wl
    if wybor == "brak":
        return None
    if wybor:
        return ikony.znak(wybor)
    if st is None:
        return ikony.znak("mdi:help-circle-outline")
    return ikony.znak(st.ikona) or ikony.znak(ikony.ikona_domyslna(st.domena, st.klasa, st.stan))


# ── Pomocnicze ───────────────────────────────────────────────────────────────
def _x(el: dict, wyr: str) -> tuple[int, str]:
    if wyr == "s":
        return el["x"] + el["w"] // 2, "m"
    if wyr == "p":
        return el["x"] + el["w"], "r"
    return el["x"], "l"


def _srodek_y(el: dict) -> int:
    return el["y"] + el["h"] // 2


def _ikona_px(rozmiar: int) -> int:
    return rozmiar + 4 if rozmiar <= 21 else int(rozmiar * 0.9)


# ── Elementy ─────────────────────────────────────────────────────────────────
def _tekst(c: Plotno, el: dict, d: DanePanelu) -> None:
    rozm, gruby, wyr = wartosc(el, "rozmiar"), wartosc(el, "gruby"), wartosc(el, "wyrownanie")
    kolor = BLACK
    if wartosc(el, "odwrocony"):
        c.d.rectangle((el["x"], el["y"], el["x"] + el["w"] - 1, el["y"] + el["h"] - 1), fill=BLACK)
        kolor = WHITE
    f = font_dla(rozm, gruby)
    tekst = pola_kartki(d.teksty.get(el.get("id", ""), str(wartosc(el, "tekst") or "")).replace("{podpis}", d.podpis), d)
    margines = 4 if wartosc(el, "odwrocony") else 0
    x, a = _x({**el, "x": el["x"] + margines, "w": el["w"] - 2 * margines}, wyr)
    c.tekst((x, _srodek_y(el)), c.przytnij(tekst, f, el["w"] - 2 * margines), f, anchor=a + "m", fill=kolor)


def _odwroc(c: Plotno, el: dict, promien: int) -> None:
    """Odwraca kolory w ramce elementu (z zaokrąglonymi rogami – narożniki zostają)."""
    box = (el["x"], el["y"], el["x"] + el["w"], el["y"] + el["h"])
    kawalek = c.img.crop(box)
    odwr = ImageChops.invert(kawalek.convert("L")).convert(c.img.mode)
    maska = Image.new("1", kawalek.size, 0)
    ImageDraw.Draw(maska).rounded_rectangle((0, 0, el["w"] - 1, el["h"] - 1), radius=promien, fill=1)
    c.img.paste(Image.composite(odwr, kawalek, maska), box[:2])


def _z_tlem(c: Plotno, el: dict, d: DanePanelu, rysuj: Callable[[Plotno, dict, DanePanelu], None],
            czarne: bool = False) -> int:
    """Rysuje element jako kafelek (ramka albo czarne tło, zaokrąglone rogi); zwraca promień rogów.

    `czarne`: kafelek chwilowo czarny (włączone światło) – treść stoi w tym samym miejscu co w ramce.
    """
    tlo = wartosc(el, "tlo") or "brak"
    if tlo == "brak" and not czarne:
        rysuj(c, el, d)
        return 0
    promien = min(wartosc(el, "promien") or 0, el["w"] // 2, el["h"] // 2)
    # Kafelek zakrywa to, co pod nim (np. zdjęcie w tle)
    c.d.rounded_rectangle((el["x"], el["y"], el["x"] + el["w"] - 1, el["y"] + el["h"] - 1), radius=promien, fill=WHITE)
    # Treść z marginesem wewnątrz ramki albo czarnego tła
    g = wartosc(el, "grubosc") if tlo == "ramka" else 0
    m = max(5, promien // 2 + 2) + g
    my = max(3, m - 2)
    wnetrze = {**el, "x": el["x"] + m, "y": el["y"] + my, "w": el["w"] - 2 * m, "h": el["h"] - 2 * my}
    if wnetrze["w"] > 8 and wnetrze["h"] > 8:
        rysuj(c, wnetrze, d)
    if tlo == "czarne" or czarne:
        _odwroc(c, el, promien)
    else:
        c.d.rounded_rectangle((el["x"], el["y"], el["x"] + el["w"] - 1, el["y"] + el["h"] - 1),
                              radius=promien, outline=BLACK, width=g)
    return promien


def _encja(c: Plotno, el: dict, d: DanePanelu) -> None:
    st = d.stany.get(wartosc(el, "encja") or "")
    if wartosc(el, "tlo") != "czarne" and czarne_tlo(st, el):
        _z_tlem(c, el, d, _encja_rysuj, czarne=True)
        return
    promien = _z_tlem(c, el, d, _encja_rysuj)
    if wartosc(el, "negacja_alert") and (alert_aktywny(st) or (st and ostrzezenie_pl(st.atrybuty) and st.stan == "on")):
        # Alert: cały element odwrócony, żeby był widoczny z daleka
        _odwroc(c, el, promien)


def _encja_rysuj(c: Plotno, el: dict, d: DanePanelu) -> None:
    st = d.stany.get(wartosc(el, "encja") or "")
    tekst_w = tekst_encji(st, el)
    znak = ikona_encji(st, el)
    zmiana = tekst_zmiany(st, wartosc(el, "zmiana"), d.teraz)
    f_zm = font_tekst(12)
    rozm, gruby, wyr, styl = wartosc(el, "rozmiar"), wartosc(el, "gruby"), wartosc(el, "wyrownanie"), wartosc(el, "styl")
    etykieta = wartosc(el, "etykieta") or (st.nazwa if st else wartosc(el, "encja") or "")
    f = font_dla(rozm, gruby)
    x0, y0, w, h = el["x"], el["y"], el["w"], el["h"]
    ym = _srodek_y(el)

    if styl == "wykres":
        _encja_wykres(c, el, d, st, tekst_w, znak, etykieta, f)
        return
    if styl == "slupki":
        c.gruby = bool(wartosc(el, "gruba_nazwa"))
        _encja_slupki(c, el, d, st, znak, etykieta)
        return

    # Za niski na dwa wiersze przycisk wygląda jak zwykły wiersz
    if styl == "przycisk" and h < rozm + _drugi_wiersz(rozm) + 2:
        styl = "wiersz"
    if styl == "przycisk":
        _encja_przycisk(c, el, tekst_w, znak, etykieta, zmiana)
        return

    if styl == "kafel":
        f_et = font_tekst(16 if h >= 56 else 12, bool(wartosc(el, "gruba_nazwa")))
        rz_et = 16 if h >= 56 else 12
        y_et = y0 + rz_et // 2 + 2
        xx = x0
        if znak:
            c.tekst((x0, y_et), znak, font_ikony(rz_et + 4), anchor="lm")
            xx += rz_et + 8
        c.tekst((xx, y_et), c.przytnij(etykieta, f_et, x0 + w - xx), f_et, anchor="lm")
        dol = {**el, "y": y0 + rz_et + 4, "h": h - rz_et - 4}
        x, a = _x(dol, wyr)
        if zmiana and dol["h"] >= rozm + 13:
            dol["h"] -= 13        # czas zmiany pod wartością
            c.tekst((x, y0 + h), c.przytnij(zmiana, f_zm, w), f_zm, anchor=a + "d")
        elif zmiana and wyr == "l" and c.szer(tekst_w, f) + 8 + c.szer(zmiana, f_zm) <= w:
            c.tekst((x0 + w, _srodek_y(dol)), zmiana, f_zm, anchor="rm")
        c.tekst((x, _srodek_y(dol)), c.przytnij(tekst_w, f, w), f, anchor=a + "m")
        return

    xx = x0
    if znak:
        px = _ikona_px(rozm)
        c.tekst((x0, ym), znak, font_ikony(px), anchor="lm")
        xx += px + 4
    if styl == "wiersz":
        f_et = font_dla(rozm, bool(wartosc(el, "gruba_nazwa")))
        tekst_w = c.przytnij(tekst_w, f, x0 + w - xx)     # długa wartość nie wchodzi na sąsiadów
        szer_w = c.szer(tekst_w, f)
        c.tekst((x0 + w, ym), tekst_w, f, anchor="rm")
        miejsce = x0 + w - szer_w - 8 - xx
        if zmiana and miejsce > 40 and h >= rozm + 14:
            # Wysoki wiersz: czas zmiany pod nazwą
            c.tekst((xx, ym + rozm // 2 + 1), c.przytnij(zmiana, f_zm, miejsce), f_zm, anchor="lm")
            ym -= 7
        elif zmiana and (szer_z := c.szer(zmiana, f_zm)) + 40 < miejsce:
            c.tekst((x0 + w - szer_w - 6, ym), zmiana, f_zm, anchor="rm")
            miejsce -= szer_z + 6
        if miejsce > 10:
            c.tekst((xx, ym), c.przytnij(etykieta, f_et, miejsce), f_et, anchor="lm")
        return
    # styl „wartosc”: sama wartość (z ikoną po lewej)
    x, a = _x({**el, "x": xx, "w": x0 + w - xx}, wyr)
    c.tekst((x, ym), c.przytnij(tekst_w, f, x0 + w - xx), f, anchor=a + "m")


def _drugi_wiersz(rozm: int) -> int:
    return 12 if rozm <= 16 else 16 if rozm <= 28 else 21


def _encja_przycisk(c: Plotno, el: dict, stan: str, znak: str | None, nazwa: str, zmiana: str) -> None:
    """Jak przycisk w dashboardzie: ikona z lewej, obok nazwa, a pod nią stan i czas zmiany."""
    x0, w, h, ym = el["x"], el["w"], el["h"], _srodek_y(el)
    rozm = wartosc(el, "rozmiar")
    rozm_s = _drugi_wiersz(rozm)
    f_n, f_s = font_dla(rozm, bool(wartosc(el, "gruba_nazwa"))), font_dla(rozm_s, bool(wartosc(el, "gruby")))
    if znak:
        px = min(h, w // 3, int(rozm * 1.5))
        c.tekst((x0, ym), znak, font_ikony(px), anchor="lm")
        x0, w = x0 + px + 6, w - px - 6
    # Długa nazwa w dwóch wierszach, jeśli przycisk jest dość wysoki
    wiersze = c.zawin(nazwa, f_n, w, 2) if h >= 2 * rozm + rozm_s + 4 else [c.przytnij(nazwa, f_n, w)]
    opisy = [stan]
    if zmiana:
        # Obok stanu, krócej, a gdy brakuje szerokości – w osobnym wierszu, jeśli jest na niego miejsce
        krotko = zmiana.removeprefix("od ").removesuffix(" temu").replace("przed chwilą", "teraz")
        warianty = [f"{stan} · {z}" for z in (zmiana, krotko, krotko.split()[0] if "wczoraj" in krotko else krotko)]
        if obok := next((o for o in warianty if c.szer(o, f_s) <= w), None):
            opisy = [obok]
        elif len(wiersze) * (rozm + 1) + 2 * (rozm_s + 1) <= h:
            opisy = [stan, zmiana]
    y = ym - (len(wiersze) * (rozm + 1) + len(opisy) * (rozm_s + 1)) // 2
    for t in wiersze:
        c.tekst((x0, y + rozm // 2), t, f_n, anchor="lm")
        y += rozm + 1
    for t in opisy:
        c.tekst((x0, y + 1 + rozm_s // 2), c.przytnij(t, f_s, w), f_s, anchor="lm")
        y += rozm_s + 1


def _encja_wykres(c: Plotno, el: dict, d: DanePanelu, st: StanEncji | None, tekst_w: str,
                  znak: str | None, etykieta: str, f) -> None:
    """Jak kafelek HA z wykresem: ikona i nazwa, pod nimi wartość, na dole wykres historii."""
    x0, y0, w, h = el["x"], el["y"], el["w"], el["h"]
    rz_et = 16 if h >= 64 else 12
    f_et = font_tekst(rz_et, True)
    y_et = y0 + rz_et // 2 + 1
    xx = x0
    if znak:
        c.tekst((x0, y_et), znak, font_ikony(rz_et + 6), anchor="lm")
        xx += rz_et + 10
    c.tekst((xx, y_et), c.przytnij(etykieta, f_et, x0 + w - xx), f_et, anchor="lm")
    yv = y0 + rz_et + 4
    box = c.ramka((xx, yv), tekst_w, f)
    c.tekst((xx, yv), c.przytnij(tekst_w, f, x0 + w - xx), f, anchor="la")
    _wykres(c, el, d, st, x0, box[3] + 5, x0 + w - 1, y0 + h - 1)


def _wykres(c: Plotno, el: dict, d: DanePanelu, st: StanEncji | None, xa: int, ya: int, xb: int, yb: int) -> None:
    if yb - ya < 10 or xb - xa < 10:
        return
    godziny = int(wartosc(el, "godziny"))
    teraz = d.teraz.timestamp()
    t0 = teraz - godziny * 3600
    punkty = [p for p in d.historie.get(klucz_wykresu(wartosc(el, "encja") or "", godziny), []) if p[0] <= teraz]
    try:
        if st is not None:
            punkty.append((teraz, float(st.stan)))
    except (TypeError, ValueError):
        pass
    if not punkty:
        c.tekst(((xa + xb) // 2, (ya + yb) // 2), "brak historii", font_tekst(12), anchor="mm")
        return
    # Wartość w każdej kolumnie pikseli: średnia punktów z jej przedziału czasu, a bez punktów –
    # ostatnia znana (stan trwa do następnej zmiany)
    szer = xb - xa + 1
    kolumny: list[float | None] = []
    i, ostatnia = 0, None
    while i < len(punkty) and punkty[i][0] < t0:
        ostatnia = punkty[i][1]
        i += 1
    for k in range(szer):
        koniec = t0 + (k + 1) * (teraz - t0) / szer
        suma, n = 0.0, 0
        while i < len(punkty) and punkty[i][0] <= koniec:
            suma += punkty[i][1]
            n += 1
            ostatnia = punkty[i][1]
            i += 1
        kolumny.append(suma / n if n else ostatnia)
    wart = [v for v in kolumny if v is not None]
    if not wart:
        return
    # Lekkie wygładzenie jak w HA (średnia z 5 kolumn)
    gladkie: list[float | None] = []
    for k, v in enumerate(kolumny):
        okno = [x for x in kolumny[max(0, k - 2):k + 3] if x is not None]
        gladkie.append(sum(okno) / len(okno) if v is not None and okno else None)
    lo, hi = min(wart), max(wart)
    if hi - lo < 1e-9:
        lo, hi = lo - 1, hi + 1
    zapas = (hi - lo) * 0.1
    lo, hi = lo - zapas, hi + zapas
    wys = yb - ya - 2

    def y_od(v: float) -> int:
        return int(round(yb - 1 - (v - lo) / (hi - lo) * wys))

    linia = [(xa + k, y_od(v)) for k, v in enumerate(gladkie) if v is not None]
    if wartosc(el, "wypelnienie"):
        # Jasnoszare wypełnienie pod linią: rzadkie kropki (1 z 4 pikseli) – zostaje
        # czarno-białe, więc działa z szybkim odświeżaniem
        px = c.img.load()
        for x, y in linia:
            for yy in range(y + 3, yb + 1):
                if x % 2 == 0 and yy % 2 == 0:
                    px[x, yy] = BLACK
    if len(linia) > 1:
        c.d.line(linia, fill=BLACK, width=2, joint="curve")
    else:
        c.d.point(linia, fill=BLACK)


# ── Pasek postępu i baterie ──────────────────────────────────────────────────
STANY_LADOWANIA = {"on", "true", "charging", "ładowanie", "laduje", "ładuje"}
NAZWA_BATERII = re.compile(r"[\s:–-]*(battery( level)?|poziom baterii|stan baterii|bateria|akumulator)\s*$", re.I)


def liczba_encji(st: StanEncji | None, el: dict) -> float | None:
    """Stan (albo atrybut) jako liczba; None gdy nie jest liczbą."""
    if st is None:
        return None
    atrybut = wartosc(el, "atrybut")
    v = st.atrybuty.get(atrybut) if atrybut else st.stan
    if isinstance(v, bool):
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def laduje(st: StanEncji | None) -> bool:
    """Ładowanie z encji: stan on/charging albo dodatnia moc (prąd płynie do magazynu)."""
    if st is None:
        return False
    s = str(st.stan).strip().lower()
    if s in STANY_LADOWANIA:
        return True
    try:
        return float(s) > 0
    except ValueError:
        return False


def _w_alarmie(el: dict, v: float | None) -> bool:
    tryb, prog = wartosc(el, "alarm"), wartosc(el, "prog")
    if v is None or tryb == "brak" or prog is None:
        return False
    return v < prog if tryb == "ponizej" else v > prog


def _kolor_bialy(c: Plotno) -> int:
    return 255 if c.szary else WHITE


def _napis_na_wypelnieniu(c: Plotno, xy: tuple[int, int], czesci: list[tuple[str, object]], wyp: tuple | None) -> None:
    """Napis (ikona + tekst) wyśrodkowany w xy: czarny na tle, biały na czarnym wypełnieniu."""
    maska = Image.new("1", c.img.size, 0)
    md = ImageDraw.Draw(maska)
    md.fontmode = "1"
    szer = sum(szer_tekstu(md, t, f) for t, f in czesci) + 2 * (len(czesci) - 1)
    x = xy[0] - szer // 2
    for t, f in czesci:
        rysuj_tekst(md, (x, xy[1]), t, f, "lm", 1)
        x += szer_tekstu(md, t, f) + 2
    na_wyp = Image.new("1", c.img.size, 0)
    if wyp:
        ImageDraw.Draw(na_wyp).rectangle(wyp, fill=1)
    poza = ImageChops.logical_and(maska, ImageChops.invert(na_wyp.convert("L")).convert("1"))
    c.img.paste(BLACK, mask=poza)
    c.img.paste(_kolor_bialy(c), mask=ImageChops.logical_and(maska, na_wyp))


def _wypelnij(c: Plotno, box: tuple[int, int, int, int], promien: int, szare: bool) -> None:
    x0, y0, x1, y1 = box
    if x1 < x0 or y1 < y0:
        return
    promien = max(0, min(promien, (x1 - x0) // 2, (y1 - y0) // 2))
    if not szare:
        c.d.rounded_rectangle(box, radius=promien, fill=BLACK)
    elif c.szary:
        c.d.rounded_rectangle(box, radius=promien, fill=JASNY)
    else:
        # Jasnoszare jak w wykresie: co drugi piksel w co drugim wierszu (zostaje 1-bit, szybkie odświeżanie)
        px = c.img.load()
        for yy in range(y0, y1 + 1, 2):
            for xx in range(x0 + (yy // 2) % 2, x1 + 1, 2):
                px[xx, yy] = BLACK


def rysuj_pasek(c: Plotno, box: tuple[int, int, int, int], p: float | None, *, pionowo: bool = False,
                bateria: bool = False, segmenty: int = 0, promien: int = 99, szare: bool = False,
                znacznik: float | None = None, grubosc: int = 2) -> tuple[int, int, int, int] | None:
    """Obrys z wypełnieniem p (0…1); zwraca prostokąt czarnego wypełnienia (do napisu) albo None."""
    x0, y0, x1, y1 = box
    if bateria:
        # Korpus i biegun baterii (z prawej, a pionowo – u góry)
        if pionowo:
            bw = max(4, (x1 - x0) // 2)
            bh = max(2, (y1 - y0) // 14)
            bx = (x0 + x1) // 2
            c.d.rectangle((bx - bw // 2, y0, bx + bw // 2, y0 + bh), fill=BLACK)
            y0 += bh + 1
        else:
            bw = max(2, (x1 - x0) // 16)
            bh = max(4, (y1 - y0) // 2)
            by = (y0 + y1) // 2
            c.d.rectangle((x1 - bw, by - bh // 2, x1, by + bh // 2), fill=BLACK)
            x1 -= bw + 1
        promien = min(promien, max(2, min(x1 - x0, y1 - y0) // 5))
    promien = max(0, min(promien, (x1 - x0) // 2, (y1 - y0) // 2))
    c.d.rounded_rectangle((x0, y0, x1, y1), radius=promien, fill=WHITE, outline=BLACK, width=grubosc)
    m = grubosc + 1
    ix0, iy0, ix1, iy1 = x0 + m, y0 + m, x1 - m, y1 - m
    if ix1 <= ix0 or iy1 <= iy0 or p is None:
        return None
    p = max(0.0, min(1.0, p))
    dl = (iy1 - iy0) if pionowo else (ix1 - ix0)
    wyp: tuple[int, int, int, int] | None = None
    if segmenty > 0:
        przerwa = 2
        ile = max(0, min(segmenty, round(p * segmenty)))
        for k in range(ile):
            a = k * (dl + przerwa) // segmenty
            b = (k + 1) * (dl + przerwa) // segmenty - przerwa
            seg = (ix0, iy1 - b, ix1, iy1 - a) if pionowo else (ix0 + a, iy0, ix0 + b, iy1)
            _wypelnij(c, seg, 1, szare)
        if ile and not szare:
            b = ile * (dl + przerwa) // segmenty - przerwa
            wyp = (ix0, iy1 - b, ix1, iy1) if pionowo else (ix0, iy0, ix0 + b, iy1)
    else:
        n = int(round(dl * p))
        if n > 0:
            wyp = (ix0, iy1 - n, ix1, iy1) if pionowo else (ix0, iy0, ix0 + n, iy1)
            _wypelnij(c, wyp, promien - m, szare)
            if szare:
                wyp = None
    if znacznik is not None:
        z = max(0.0, min(1.0, znacznik))
        if pionowo:
            yz = iy1 - int(round((iy1 - iy0) * z))
            c.d.polygon([(x1 + 2, yz), (x1 + 7, yz - 4), (x1 + 7, yz + 4)], fill=BLACK)
            kolor = _kolor_bialy(c) if wyp and wyp[1] <= yz else BLACK
            c.d.line((ix0, yz, ix1, yz), fill=kolor, width=2)
        else:
            xz = ix0 + int(round((ix1 - ix0) * z))
            c.d.polygon([(xz - 4, y0 - 7), (xz + 4, y0 - 7), (xz, y0 - 2)], fill=BLACK)
            kolor = _kolor_bialy(c) if wyp and wyp[2] >= xz else BLACK
            c.d.line((xz, iy0, xz, iy1), fill=kolor, width=2)
    return wyp


def _pasek(c: Plotno, el: dict, d: DanePanelu) -> None:
    encja = wartosc(el, "encja") or ""
    st = d.stany.get(encja)
    v = liczba_encji(st, el)
    mn, mx = float(wartosc(el, "min") or 0), float(wartosc(el, "max") if wartosc(el, "max") is not None else 100)
    if mx == mn:
        mx = mn + 1
    p = None if v is None else (v - mn) / (mx - mn)
    zn = wartosc(el, "znacznik")
    znacznik = None if zn is None else (float(zn) - mn) / (mx - mn)
    bateria = wartosc(el, "wyglad_paska") == "bateria"
    pionowo = (wartosc(el, "kierunek") or "poziomo") == "pionowo"
    napis = wartosc(el, "napis")
    if v is None:
        tekst = "brak encji" if st is None else "—"
    elif napis == "procent":
        tekst = f"{round(max(0.0, min(1.0, p)) * 100)}%"
    elif napis == "wartosc":
        tekst = _z_jednostka(*wartosc_encji(st, el))
    else:
        tekst = ""
    ikona = ikony.znak("mdi:lightning-bolt") if wartosc(el, "ladowanie") and laduje(d.stany.get(wartosc(el, "ladowanie"))) else None
    nazwa = (wartosc(el, "etykieta") or (st.nazwa if st else encja)) if wartosc(el, "nazwa") else ""
    rozm = wartosc(el, "rozmiar")
    opcje = {
        "pionowo": pionowo, "bateria": bateria, "segmenty": int(wartosc(el, "segmenty") or 0),
        "promien": int(wartosc(el, "promien")), "szare": wartosc(el, "wypelnienie_paska") == "szare",
        "znacznik": znacznik,
    }
    x0, y0, w, h = el["x"], el["y"], el["w"], el["h"]
    f_n = font_tekst(16 if rozm >= 16 else 12)
    f_w = font_dla(rozm, True)
    if not pionowo:
        y_pas = y0
        if nazwa or (tekst and h >= 34):
            # Wiersz nad paskiem: nazwa po lewej, wartość po prawej
            wys = max(f_n.size, f_w.size) + 4
            ym = y0 + wys // 2
            xx = x0 + w
            if tekst:
                c.tekst((xx, ym), tekst, f_w, anchor="rm")
                xx -= c.szer(tekst, f_w) + 4
            if ikona:
                c.tekst((xx, ym), ikona, font_ikony(f_w.size + 2), anchor="rm")
                xx -= f_w.size + 4
            if nazwa and xx - x0 > 10:
                c.tekst((x0, ym), c.przytnij(nazwa, f_n, xx - x0 - 6), f_n, anchor="lm")
            y_pas = y0 + wys + (6 if znacznik is not None else 2)
            tekst, ikona = "", None
        box = (x0, y_pas, x0 + w - 1, y0 + h - 1)
        wyp = rysuj_pasek(c, box, p, **opcje)
        if tekst or ikona:
            # Napis w pasku (wyśrodkowany w korpusie baterii)
            wn = box[3] - box[1] - 4
            f = font_dla(21 if wn >= 24 and rozm >= 21 else 16 if wn >= 17 and rozm >= 16 else 12, True)
            czesci = ([(ikona, font_ikony(f.size))] if ikona else []) + ([(tekst, f)] if tekst else [])
            xs = (box[0] + box[2] - (max(2, w // 16) if bateria else 0)) // 2
            _napis_na_wypelnieniu(c, (xs, (box[1] + box[3]) // 2), czesci, wyp)
    else:
        # Pionowo: „rurka”, obok nazwa i duża wartość; wąski element – wartość pod spodem
        bw = min(w, max(18, min(36, w // 3))) if w >= 70 else w
        dol = 0 if bw < w or not (tekst or nazwa) else f_w.size + 4
        box = (x0, y0 + (0 if znacznik is None else 0), x0 + bw - 1, y0 + h - 1 - dol)
        wyp = rysuj_pasek(c, box, p, **opcje)
        if bw < w:
            xx = x0 + bw + (12 if znacznik is not None else 8)
            szer = x0 + w - xx
            y = y0 + 2
            if nazwa:
                for linia in c.zawin(nazwa, f_n, szer, 2):
                    c.tekst((xx, y), linia, f_n, anchor="la")
                    y += f_n.size + 2
                y += 4
            if ikona:
                c.tekst((xx, y), ikona, font_ikony(f_w.size), anchor="la")
                xx += f_w.size + 2
            if tekst:
                c.tekst((xx, y), c.przytnij(tekst, f_w, x0 + w - xx), f_w, anchor="la")
        elif tekst or ikona:
            czesci = ([(ikona, font_ikony(f_w.size))] if ikona else []) + ([(tekst, f_w)] if tekst else [])
            _napis_na_wypelnieniu(c, (x0 + w // 2, y0 + h - dol // 2), czesci, None)
    if _w_alarmie(el, v):
        _odwroc(c, el, 4)


def nazwa_baterii(st: StanEncji) -> str:
    """„Termometr salon Bateria” → „Termometr salon”."""
    return NAZWA_BATERII.sub("", st.nazwa).strip() or st.nazwa


def lista_baterii(el: dict, d: DanePanelu) -> list[tuple[str, float, StanEncji]]:
    slowa = [s.strip().lower() for s in str(wartosc(el, "filtr") or "").split(",") if s.strip()]
    ponizej = wartosc(el, "ponizej")
    wynik = []
    for encja, st in d.stany.items():
        if st.domena != "sensor" or st.klasa != "battery":
            continue
        try:
            v = float(st.stan)
        except ValueError:
            continue
        nazwa = nazwa_baterii(st)
        if v > ponizej:
            continue
        if slowa and not any(s in nazwa.lower() or s in encja.lower() for s in slowa):
            continue
        wynik.append((nazwa, v, st))
    if wartosc(el, "sortuj") == "nazwa":
        wynik.sort(key=lambda t: t[0].lower())
    else:
        wynik.sort(key=lambda t: (t[1], t[0].lower()))
    return wynik


def _baterie(c: Plotno, el: dict, d: DanePanelu) -> None:
    rozm = 12 if wartosc(el, "rozmiar") <= 12 else 16
    f, fb = font_tekst(rozm), font_tekst(rozm, True)
    x0, y0, w, h = el["x"], el["y"], el["w"], el["h"]
    y = y0
    if naglowek := wartosc(el, "etykieta"):
        c.tekst((x0, y), c.przytnij(naglowek, fb, w), fb, anchor="la")
        y += rozm + 6
    baterie = lista_baterii(el, d)
    if not baterie:
        tekst = "Baterie w porządku" if wartosc(el, "ponizej") < 100 else "Brak czujników baterii"
        c.tekst((x0 + w // 2, (y + y0 + h) // 2), c.przytnij(tekst, f, w), f, anchor="mm")
        return
    krok = rozm + 6
    kolumny = int(wartosc(el, "kolumny"))
    wiersze = max(1, (y0 + h - y) // krok)
    miejsc = wiersze * kolumny
    ile = wartosc(el, "ile") or miejsc
    ile = min(ile, miejsc)
    reszta = len(baterie) - ile
    if reszta > 0:
        ile -= 1            # ostatnie miejsce na „+N więcej”
        reszta += 1
    prog = wartosc(el, "prog")
    szer_k = (w - (kolumny - 1) * 10) // kolumny
    bw = rozm + 8
    for i, (nazwa, v, _st) in enumerate(baterie[:ile]):
        k, r = divmod(i, wiersze)
        x = x0 + k * (szer_k + 10)
        yy = y + r * krok
        ym = yy + krok // 2 - 1
        rysuj_pasek(c, (x, ym - rozm // 3, x + bw, ym + rozm // 3), v / 100, bateria=True, grubosc=1)
        tekst = f"{round(v)}%"
        c.tekst((x + szer_k, ym), tekst, fb, anchor="rm")
        miejsce = szer_k - bw - 6 - c.szer(tekst, fb) - 6
        if miejsce > 10:
            c.tekst((x + bw + 6, ym), c.przytnij(nazwa, f, miejsce), f, anchor="lm")
        if prog is not None and v <= prog:
            # Słaba bateria: wiersz białym na czarnym
            _odwroc(c, {"x": x - 2, "y": yy, "w": szer_k + 4, "h": krok - 2}, 3)
    if reszta > 0:
        k, r = divmod(ile, wiersze)
        c.tekst((x0 + k * (szer_k + 10), y + r * krok + krok // 2 - 1), f"+{reszta} więcej", f, anchor="lm")


def formatuj_czas(fmt: str, d: DanePanelu) -> str:
    t = d.teraz
    zam = {
        "{HH}": f"{t.hour:02d}", "{H}": str(t.hour), "{MM}": f"{t.minute:02d}",
        "{DD}": f"{t.day:02d}", "{D}": str(t.day), "{MC}": f"{t.month:02d}", "{RRRR}": str(t.year),
        "{dzien}": DNI[t.weekday()], "{miesiaca}": MIESIACE[t.month - 1], "{miesiac}": MIESIACE_M[t.month - 1],
    }
    for k, v in zam.items():
        fmt = fmt.replace(k, v)
    return pola_kartki(fmt, d)


def pola_kartki(tekst: str, d: DanePanelu) -> str:
    """Pola z kalendarza z kartki w tekście: {imieniny}, {swieto}, {tydzien}, {dzien_roku}, {do_konca_roku}."""
    if "{" not in tekst:
        return tekst
    dzis = d.teraz.date()
    pola = {
        "{imieniny}": lambda: ", ".join(swieta.imieniny(dzis)),
        "{imieniny_jutro}": lambda: ", ".join(swieta.imieniny(dzis + timedelta(days=1))),
        "{swieto}": lambda: " · ".join(n for n, _ in swieta.swieta(dzis, strefa=d.teraz.tzinfo)),
        "{tydzien}": lambda: str(swieta.tydzien(dzis)),
        "{dzien_roku}": lambda: str(swieta.dzien_roku(dzis)),
        "{do_konca_roku}": lambda: str(swieta.do_konca_roku(dzis)),
    }
    for k, v in pola.items():
        if k in tekst:
            tekst = tekst.replace(k, v())
    return tekst


def _czas(c: Plotno, el: dict, d: DanePanelu) -> None:
    f = font_dla(wartosc(el, "rozmiar"), wartosc(el, "gruby"))
    x, a = _x(el, wartosc(el, "wyrownanie"))
    tekst = formatuj_czas(wartosc(el, "format") or "{HH}:{MM}", d)
    c.tekst((x, _srodek_y(el)), c.przytnij(tekst, f, el["w"]), f, anchor=a + "m")


# ── Pogoda ───────────────────────────────────────────────────────────────────
KIERUNKI_WIATRU = ["pn", "pn-wsch", "wsch", "pd-wsch", "pd", "pd-zach", "zach", "pn-zach"]


def _dane_pogody(el: dict, d: DanePanelu) -> Pogoda:
    encja = wartosc(el, "encja") or d.domyslna_pogoda or ""
    return d.pogody.get(encja) or (d.pogoda if not wartosc(el, "encja") else Pogoda())


def _szczegoly_pogody(el: dict, p: Pogoda) -> list[tuple[str, str]]:
    """Wybrane szczegóły: (ikona mdi, tekst)."""
    wynik = []
    if wartosc(el, "odczuwalna") and p.odczuwalna is not None:
        wynik.append(("thermometer", f"odcz. {stopnie(p.odczuwalna)}"))
    if wartosc(el, "wilgotnosc") and p.wilgotnosc is not None:
        wynik.append(("water-percent", f"{round(p.wilgotnosc)}%"))
    if wartosc(el, "wiatr") and p.wiatr is not None:
        t = f"{round(p.wiatr)} {p.wiatr_jedn}"
        if p.wiatr_kierunek is not None:
            t += " " + KIERUNKI_WIATRU[round(p.wiatr_kierunek / 45) % 8]
        wynik.append(("weather-windy", t))
    if wartosc(el, "cisnienie") and p.cisnienie is not None:
        wynik.append(("gauge", f"{round(p.cisnienie)} {p.cisnienie_jedn}"))
    if wartosc(el, "opady") and p.opady is not None:
        wynik.append(("umbrella-outline", f"{round(p.opady)}%"))
    if wartosc(el, "porywy") and p.porywy is not None:
        wynik.append(("weather-windy-variant", f"{round(p.porywy)} {p.wiatr_jedn}"))
    if wartosc(el, "uv") and p.uv is not None:
        wynik.append(("sun-wireless-outline", f"UV {round(p.uv)}"))
    if wartosc(el, "zachmurzenie") and p.zachmurzenie is not None:
        wynik.append(("cloud-outline", f"{round(p.zachmurzenie)}%"))
    if wartosc(el, "zasieg") and p.zasieg is not None:
        wynik.append(("eye-outline", f"{round(p.zasieg)} {p.zasieg_jedn}"))
    if wartosc(el, "rosa") and p.rosa is not None:
        wynik.append(("water-thermometer-outline", stopnie(p.rosa)))
    return wynik


STRONY_SWIATA = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]


def _tabela_pogody(el: dict, p: Pogoda) -> list[tuple[str, str]]:
    """Szczegóły z nazwami: tylko włączone i te, które podaje encja pogody."""
    kier = "" if p.wiatr_kierunek is None else " " + STRONY_SWIATA[round(p.wiatr_kierunek / 45) % 8]
    pola = [
        ("odczuwalna", "Odczuwalna", p.odczuwalna, stopnie),
        ("wilgotnosc", "Wilgotność", p.wilgotnosc, lambda v: f"{round(v)}%"),
        ("wiatr", "Wiatr", p.wiatr, lambda v: f"{round(v)} {p.wiatr_jedn}{kier}"),
        ("porywy", "Porywy", p.porywy, lambda v: f"{round(v)} {p.wiatr_jedn}"),
        ("cisnienie", "Ciśnienie", p.cisnienie, lambda v: f"{round(v)} {p.cisnienie_jedn}"),
        ("uv", "Indeks UV", p.uv, lambda v: str(round(v))),
        ("zachmurzenie", "Chmury", p.zachmurzenie, lambda v: f"{round(v)}%"),
        ("zasieg", "Widoczność", p.zasieg, lambda v: f"{round(v)} {p.zasieg_jedn}"),
        ("opady", "Opady dziś", p.opady, lambda v: f"{round(v)}%"),
        ("rosa", "Punkt rosy", p.rosa, stopnie),
    ]
    return [(nazwa, fmt(v)) for pole, nazwa, v, fmt in pola if wartosc(el, pole) and v is not None]


SZEROKIE_SZCZEGOLY = ("Wiatr", "Porywy", "Ciśnienie", "Widoczność")
KROTKIE_SZCZEGOLY = {"Odczuwalna": "Odczuw.", "Wilgotność": "Wilgotn.", "Indeks UV": "UV", "Opady dziś": "Opady", "Punkt rosy": "Rosa"}


def _wiersze_szczegolow(c: Plotno, w: int, pozycje: list[tuple[str, str]], rozm: int) -> list[list[tuple[str, str]]]:
    """Szczegóły rozłożone w wiersze według rzeczywistej szerokości tekstu."""
    f = font_tekst(rozm)
    wiersze: list[list[tuple[str, str]]] = []
    x = w + 1
    for ik, tekst in pozycje:
        sz = rozm + 4 + c.szer(tekst, f)
        if x + sz > w:
            wiersze.append([])
            x = 0
        wiersze[-1].append((ik, tekst))
        x += sz + 12
    return wiersze


def _rysuj_szczegoly(c: Plotno, x0: int, y0: int, w: int, wiersze: list[list[tuple[str, str]]], rozm: int) -> None:
    f, fi = font_tekst(rozm), font_ikony(rozm + 2)
    for r, wiersz in enumerate(wiersze):
        szer = [rozm + 4 + c.szer(t, f) for _, t in wiersz]
        odstep = (w - sum(szer)) / (len(wiersz) - 1) if len(wiersz) > 1 else 0
        x = float(x0)
        ym = y0 + r * (rozm + 4) + (rozm + 4) // 2
        for (ik, tekst), sz in zip(wiersz, szer):
            c.tekst((int(x), ym), ikony.znak(ik) or "", fi, anchor="lm")
            c.tekst((int(x) + rozm + 4, ym), c.przytnij(tekst, f, w - rozm - 4), f, anchor="lm")
            x += sz + odstep


def _zakres_dzis(p: Pogoda) -> str:
    return f"dziś {stopnie(p.dzis_min)}/{stopnie(p.dzis_max)}"


def _pogoda(c: Plotno, el: dict, d: DanePanelu) -> None:
    p = _dane_pogody(el, d)
    wyglad = wartosc(el, "wyglad")
    if wyglad in ("dni", "godziny"):
        _pogoda_kolumny(c, el, d, p, wyglad == "godziny")
    elif wyglad == "strona":
        _pogoda_strona(c, el, d, p)
    elif wyglad == "duzy":
        _pogoda_duza(c, el, p)
    elif wyglad == "kompakt":
        _pogoda_kompakt(c, el, p)
    else:
        _pogoda_opis(c, el, p)


def _pogoda_opis(c: Plotno, el: dict, p: Pogoda) -> None:
    x0, y0, w, h = el["x"], el["y"], el["w"], el["h"]
    rozm_s = 12 if h < 110 else 16
    szcz = _wiersze_szczegolow(c, w, _szczegoly_pogody(el, p), rozm_s)
    h_szcz = len(szcz) * (rozm_s + 4)
    h_zak = 20 if wartosc(el, "pokaz_zakres") else 0
    gora = h - h_szcz - h_zak
    ikona_px = max(20, min(44, gora - 6 if (h_szcz or not h_zak) else h - 30))
    c.tekst((x0 + 2, y0 + 2), IKONA.get(p.stan or "", IKONA_BRAK), font_ikony(ikona_px))
    tx = x0 + ikona_px + 8
    if wartosc(el, "pokaz_opis"):
        f_txt = font_tekst(16)
        max_linii = max(1, (gora - 6) // 17)
        for i, linia in enumerate(c.zawin(opis_pogody(p), f_txt, x0 + w - tx, max_linii)):
            c.tekst((tx, y0 + 4 + i * 17), linia, f_txt)
    else:
        f_t = font_tekst(21, True)
        c.tekst((tx, y0 + 4), c.przytnij(stopnie(p.temp), f_t, x0 + w - tx), f_t)
    if h_zak:
        zakres = _zakres_dzis(p)
        if p.temp is not None and wartosc(el, "pokaz_opis"):
            zakres = f"{stopnie(p.temp)} · {zakres}"
        f_z = font_tekst(16, True)
        c.tekst((x0 + w // 2, y0 + h - h_szcz - 20), c.przytnij(zakres, f_z, w), f_z, anchor="ma")
    if szcz:
        _rysuj_szczegoly(c, x0, y0 + h - h_szcz, w, szcz, rozm_s)


def _pogoda_duza(c: Plotno, el: dict, p: Pogoda) -> None:
    """Duża temperatura obok ikony, pod nią opis i zakres dnia."""
    x0, y0, w, h = el["x"], el["y"], el["w"], el["h"]
    rozm_s = 12 if h < 110 else 16
    szcz = _wiersze_szczegolow(c, w, _szczegoly_pogody(el, p), rozm_s)
    h_szcz = len(szcz) * (rozm_s + 4)
    gora = h - h_szcz - (4 if h_szcz else 0)
    ikona_px = max(20, min(gora - 4, w // 3, 110))
    c.tekst((x0, y0 + gora // 2), IKONA.get(p.stan or "", IKONA_BRAK), font_ikony(ikona_px), anchor="lm")
    tx = x0 + ikona_px + 8
    szer = x0 + w - tx
    f_t = font_dla(wartosc(el, "rozmiar"), True)
    temp = stopnie(p.temp)
    bb = c.ramka((0, 0), temp, f_t, "lt")
    wys_t = bb[3] - bb[1]
    fs = 16 if gora - wys_t >= 40 else 12
    f = font_tekst(fs)
    linie = []
    if wartosc(el, "pokaz_opis"):
        linie.append(c.przytnij(opis_pogody(p), f, szer))
    if wartosc(el, "pokaz_zakres"):
        linie.append(_zakres_dzis(p))
    while linie and wys_t + 4 + len(linie) * (fs + 3) > gora:
        linie.pop()
    blok = wys_t + (4 + len(linie) * (fs + 3) if linie else 0)
    y = y0 + max(0, (gora - blok) // 2)
    c.tekst((tx, y - bb[1]), temp, f_t, anchor="lt")
    for i, linia in enumerate(linie):
        c.tekst((tx, y + wys_t + 4 + i * (fs + 3)), linia, f)
    if szcz:
        _rysuj_szczegoly(c, x0, y0 + h - h_szcz, w, szcz, rozm_s)


def _pogoda_kompakt(c: Plotno, el: dict, p: Pogoda) -> None:
    """Jeden wiersz: ikona, temperatura, opis … zakres dnia po prawej."""
    x0, w, h = el["x"], el["w"], el["h"]
    ym = _srodek_y(el)
    px = max(16, min(40, h - 2))
    c.tekst((x0, ym), IKONA.get(p.stan or "", IKONA_BRAK), font_ikony(px), anchor="lm")
    x = x0 + px + 6
    fb = font_tekst(21 if h >= 26 else 16, True)
    f = font_tekst(16)
    temp = stopnie(p.temp)
    c.tekst((x, ym), temp, fb, anchor="lm")
    x += c.szer(temp, fb) + 8
    prawa = x0 + w
    if wartosc(el, "pokaz_zakres"):
        zakres = f"{stopnie(p.dzis_min)}/{stopnie(p.dzis_max)}"
        if c.szer(zakres, f) < prawa - x - 20:
            c.tekst((prawa, ym), zakres, f, anchor="rm")
            prawa -= c.szer(zakres, f) + 8
    if wartosc(el, "pokaz_opis") and prawa - x > 20:
        c.tekst((x, ym), c.przytnij(opis_pogody(p), f, prawa - x), f, anchor="lm")


def _teraz_strona(c: Plotno, el: dict, p: Pogoda, y0: int, h: int) -> None:
    """Góra strony pogody: ikona, duża temperatura i opis, po prawej tabela szczegółów."""
    x0, w = el["x"], el["w"]
    f, fb = font_tekst(12), font_tekst(12, True)
    tabela = _tabela_pogody(el, p)
    na_kol = max(1, h // 15)
    # Szczegóły w dwóch kolumnach, a gdy jest ich mało – w jednej; lewa część potrzebuje min. 44% szerokości
    kolumn = 1 if len(tabela) <= min(6, na_kol) else 2
    prawa = 0
    while kolumn:
        wys = min(na_kol, math.ceil(len(tabela) / kolumn))
        # Najważniejsze, które się zmieszczą; długie wartości razem w prawej kolumnie, żeby obie były wąskie
        wybrane = tabela[: wys * kolumn]
        if kolumn == 2:
            wybrane = [(KROTKIE_SZCZEGOLY.get(n, n), v) for n, v in sorted(wybrane, key=lambda r: r[0] in SZEROKIE_SZCZEGOLY)]
        czesci = [wybrane[k * wys:(k + 1) * wys] for k in range(kolumn)]
        szer = [max((c.szer(a, f) + 8 + c.szer(b, fb) for a, b in cz), default=0) for cz in czesci]
        prawa = sum(szer) + 14 * (kolumn - 1)
        if prawa <= w * 0.6:
            break
        kolumn -= 1
        prawa = 0
    if kolumn and tabela:
        krok = min(20, h // max(1, wys))
        x = x0 + w - prawa
        for cz, sz in zip(czesci, szer):
            for i, (nazwa, tekst) in enumerate(cz):
                ym = y0 + (h - krok * wys) // 2 + i * krok + krok // 2
                c.tekst((x, ym), nazwa, f, anchor="lm")
                c.tekst((x + sz, ym), tekst, fb, anchor="rm")
            x += sz + 14
    szer_l = w - (prawa + 14 if prawa else 0)
    # Opis pod temperaturą i ikoną, na całą szerokość lewej części
    opis = ""
    fo = font_tekst(16)
    if wartosc(el, "pokaz_opis"):
        opis = opis_pogody(p)
        for proba, fo in ((opis, font_tekst(16)), (opis.split(",")[0], font_tekst(16)), (opis, f), (opis.split(",")[0], f)):
            if c.szer(proba, fo) <= szer_l:
                opis = proba
                break
    h_op = 19 if opis else 0
    px = max(24, min(h - h_op, 72, int(szer_l * 0.42)))
    ym = y0 + (h - h_op) // 2
    c.tekst((x0, ym), IKONA.get(p.stan or "", IKONA_BRAK), font_ikony(px), anchor="lm")
    t = p.temp
    temp = stopnie(t) if t is None or abs(t - round(t)) < 0.05 else f"{t:.1f}°".replace(".", ",")
    ft = next((ff for r in (64, 56, 48, 42, 36, 32, 28) if r <= h - h_op + 4
               and c.szer(temp, ff := font_dla(r, True)) <= szer_l - px - 8), font_dla(21, True))
    c.tekst((x0 + px + 8, ym), temp, ft, anchor="lm")
    if opis:
        c.tekst((x0 + 2, y0 + h - 18), c.przytnij(opis, fo, szer_l), fo)


def _pogoda_strona(c: Plotno, el: dict, d: DanePanelu, p: Pogoda) -> None:
    """Cała strona pogody: teraz ze szczegółami, najbliższe godziny i kolejne dni."""
    x0, y0, w, h = el["x"], el["y"], el["w"], el["h"]
    f, fb = font_tekst(12), font_tekst(12, True)
    opady_on, mm = wartosc(el, "opady"), p.opady_jedn
    godziny = p.godziny[:: max(1, wartosc(el, "co_ile"))][: wartosc(el, "ile_godzin")] if wartosc(el, "sek_godziny") else []
    dni = p.dni[: wartosc(el, "ile_dni")] if wartosc(el, "sek_dni") else []
    teraz = wartosc(el, "sek_teraz") or not (godziny or dni)

    def sekcja(lista: list, godzinowa: bool) -> tuple[list[list[str]], list[str] | None, bool]:
        """(wiersze pod temperaturą, od najważniejszego; wiersz opadów z jednostką w nagłówku; minimum obok maksimum)."""
        kol = w / max(1, len(lista)) - 3
        wiersze, skrot = [], None
        obok = not godzinowa and all(c.szer(stopnie(x.temp), fb) + 4 + c.szer(stopnie(x.temp_min), f) <= kol for x in lista)
        if not godzinowa and not obok:
            wiersze.append([stopnie(x.temp_min) if x.temp_min is not None else "" for x in lista])
        if opady_on:
            proc = [f"{round(x.opady)}%" if x.opady else "" for x in lista]
            suma = [_liczba(x.ilosc, 1) if x.ilosc and x.ilosc >= 0.05 else "" for x in lista]
            z_jedn = [f"{s} {mm}" if s else "" for s in suma]
            if any(suma) and max(c.szer(s, f) for s in z_jedn) <= kol:
                suma = z_jedn
            else:
                skrot = suma if any(suma) else None
            wiersze += [r for r in (proc, suma) if any(r)]
        if not godzinowa and wartosc(el, "wiatr_dni") and any(x.wiatr for x in lista):
            wiersze.append([f"{round(x.wiatr)} {p.wiatr_jedn}" if x.wiatr is not None else "" for x in lista])
        return wiersze, skrot, obok

    czesci = [(l, g, *sekcja(l, g)) for l, g in ((godziny, True), (dni, False)) if l]
    LINIA, NAGL, ODST = 13, 16, 9
    min_gora = 62 if teraz else 0

    def wysokosc(ikona: int) -> int:
        return sum(NAGL + 2 * LINIA + ikona + 3 + LINIA * len(cz[2]) for cz in czesci)

    # Dopasowanie do ramki: najpierw mniejsze ikony, potem mniej wierszy, na końcu mniej sekcji
    while True:
        przerwy = ODST * (len(czesci) - (0 if teraz else 1))
        ikona = next((i for i in range(34, 15, -2) if wysokosc(i) + przerwy + min_gora <= h), 0)
        if ikona or not czesci:
            break
        if max(len(cz[2]) for cz in czesci):
            max(reversed(czesci), key=lambda cz: len(cz[2]) - (not cz[1] and not cz[4]))[2].pop()   # minimum dnia na końcu
        elif len(czesci) > 1 or teraz:
            czesci.pop()
        else:
            ikona = 14
            break
    y = y0
    if teraz:
        gora = h if not czesci else min(96, h - wysokosc(ikona) - przerwy)
        _teraz_strona(c, el, p, y, gora)
        y += gora
    zapas = max(0, y0 + h - y - wysokosc(ikona) - przerwy) // max(1, len(czesci)) if czesci else 0
    dzis = d.teraz.date()
    for nr, (lista, godzinowa, wiersze, skrot, obok) in enumerate(czesci):
        if nr or teraz:
            c.linia(x0, y + ODST // 2, x0 + w - 1, y + ODST // 2)
            y += ODST
        c.tekst((x0, y), "Najbliższe godziny" if godzinowa else "Kolejne dni", fb)
        if skrot and any(r is skrot for r in wiersze):
            c.tekst((x0 + w, y), f"opady w {mm}", f, anchor="ra")
        yk, kol = y + NAGL + zapas // 2, w / len(lista)
        pelna = c.szer("00:00", fb) <= kol - 2
        for i, pr in enumerate(lista):
            cx = int(x0 + kol * (i + 0.5))
            if godzinowa:
                nazwa = f"{pr.czas.hour:02d}:00" if pelna else str(pr.czas.hour)
            else:
                nazwa = "dziś" if pr.czas.date() == dzis else DNI_KR[pr.czas.weekday()]
            c.tekst((cx, yk), nazwa, fb, anchor="ma")
            yy = yk + LINIA
            c.tekst((cx, yy + ikona // 2 + 1), IKONA.get(pr.stan or "", IKONA_BRAK), font_ikony(ikona), anchor="mm")
            yy += ikona + 3
            tmax, tmin = stopnie(pr.temp), stopnie(pr.temp_min) if pr.temp_min is not None and obok else ""
            xt = cx - (c.szer(tmax, fb) + (c.szer(tmin, f) + 4 if tmin else 0)) // 2
            c.tekst((xt, yy), tmax, fb)
            if tmin:
                c.tekst((xt + c.szer(tmax, fb) + 4, yy), tmin, f)
            for r in wiersze:
                yy += LINIA
                c.tekst((cx, yy), c.przytnij(r[i], f, int(kol)), f, anchor="ma")
        y += NAGL + 2 * LINIA + ikona + 3 + LINIA * len(wiersze) + zapas


def _pogoda_kolumny(c: Plotno, el: dict, d: DanePanelu, p: Pogoda, godzinowa: bool) -> None:
    """Prognoza w kolumnach: dni (nazwa, ikona, max, min) albo godziny (godzina, ikona, temp.)."""
    x0, y0, w, h = el["x"], el["y"], el["w"], el["h"]
    ile = max(1, wartosc(el, "ile") or 4)
    lista = p.godziny[:: max(1, wartosc(el, "co_ile"))][:ile] if godzinowa else p.dni[:ile]
    f16 = font_tekst(16)
    if not lista:
        c.tekst((x0, y0 + 2), c.przytnij("brak prognozy", f16, w), f16)
        return
    fs = 16 if h >= 96 else 12
    f, fb = font_tekst(fs), font_tekst(fs, True)
    opady = wartosc(el, "opady")
    wiersz = fs + 3
    tekstow = (3 if godzinowa else 4) + (1 if opady else 0) - 1   # bez wiersza ikony
    kol = w / len(lista)
    ikona_px = max(14, min(int(h - tekstow * wiersz - 4), int(kol) - 6, 56))
    dzis = d.teraz.date()
    for i, pr in enumerate(lista):
        cx = int(x0 + kol * i + kol / 2)
        if godzinowa:
            nazwa = f"{pr.czas.hour:02d}:00" if c.szer("00:00", fb) <= kol - 4 else f"{pr.czas.hour}"
        else:
            dni = (pr.czas.date() - dzis).days
            nazwa = "dziś" if dni == 0 else DNI_KR[pr.czas.weekday()]
        y = y0
        c.tekst((cx, y), nazwa, fb, anchor="ma")
        y += wiersz
        c.tekst((cx, y + ikona_px // 2), IKONA.get(pr.stan or "", IKONA_BRAK), font_ikony(ikona_px), anchor="mm")
        y += ikona_px + 2
        c.tekst((cx, y), stopnie(pr.temp), fb, anchor="ma")
        y += wiersz
        if not godzinowa:
            c.tekst((cx, y), stopnie(pr.temp_min), f, anchor="ma")
            y += wiersz
        if opady and pr.opady is not None:
            c.tekst((cx, y), f"{round(pr.opady)}%", f, anchor="ma")
        if i:
            # Kropkowany podział kolumn (na e-papierze wygląda jak jasnoszara linia)
            xs = int(x0 + kol * i)
            for yy in range(y0 + 2, y0 + h - 2, 2):
                c.d.point((xs, yy), fill=BLACK)


def _zadania(c: Plotno, el: dict, d: DanePanelu) -> None:
    encja = wartosc(el, "encja") or d.domyslne_zadania or ""
    zadania = d.listy.get(encja, d.zadania if not wartosc(el, "encja") else [])
    rozm = 12 if wartosc(el, "rozmiar") <= 12 else 16
    f = font_tekst(rozm)
    krok = rozm + 4
    ile = max(1, el["h"] // krok)
    for i, z in enumerate((zadania or ["Brak zadań"])[:ile]):
        c.tekst((el["x"], el["y"] + 4 + i * krok), c.przytnij(f"· {z}", f, el["w"]), f)


# ── Odjazdy ──────────────────────────────────────────────────────────────────
IKONY_POJAZDOW = {"tram": "tram", "train": "train", "trolleybus": "bus-electric", "ferry": "ferry", "metro": "subway-variant"}


@dataclass
class _WierszOdjazdu:
    odjazd: Odjazd
    glowny: str             # duża kolumna po prawej: godzina albo „28 min”
    obok: str               # drobniej, przed nią: „za 28 min”, „jutro”, „odwołany” albo kolejne godziny
    spoznienie: str
    drugi: str              # drugi wiersz pod kierunkiem
    ikony: str
    czarny: bool


def _hm(t: datetime) -> str:
    return f"{t.hour}:{t.minute:02d}"


def _minut(n: int, przedrostek: str = "") -> str:
    return "teraz" if n <= 0 else f"{przedrostek}{n} min"


def _wiersz_odjazdu(el: dict, o: Odjazd, t: datetime, kolejne: list[Odjazd] | None = None) -> _WierszOdjazdu:
    tryb, za = wartosc(el, "czas_odj"), o.za_ile(t)
    glowny = _minut(za) if tryb == "za_ile" and za <= 60 and not o.odwolany else _hm(o.planowy if o.odwolany else o.czas)
    if kolejne is not None:
        obok = "  ".join(_hm(x.czas) for x in kolejne)
    elif o.odwolany:
        obok = "odwołany"
    elif za > 60 and o.czas.date() != t.date():
        obok = "jutro"
    else:
        # Dalekie odjazdy bez odliczania: ekran nie odświeża się co minutę bez potrzeby
        obok = _minut(za, "za ") if tryb == "oba" and za <= 60 else ""
    spoznienie = f"{o.opoznienie:+d}".replace("-", "−") if wartosc(el, "opoznienia") and o.opoznienie and not o.odwolany else ""
    drugi = [
        ("peron " if o.rodzaj == "train" else "stan. ") + o.stanowisko if wartosc(el, "stanowisko") and o.stanowisko else "",
        f"nr {o.pojazd}" if wartosc(el, "pojazd") and o.pojazd else "",
        o.przystanek if wartosc(el, "przystanek") else "",
    ]
    znaki = ""
    if wartosc(el, "udogodnienia"):
        znaki = "".join(ikony.znak(n) or "" for n, jest in (
            ("wheelchair-accessibility", o.niskopodlogowy), ("bike", o.rower), ("snowflake", o.klimatyzacja)) if jest)
    prog = wartosc(el, "czarne_min")
    return _WierszOdjazdu(o, glowny, obok, spoznienie, " · ".join(x for x in drugi if x), znaki,
                          bool(prog) and za <= prog and not o.odwolany)


def _numer_linii(c: Plotno, box: tuple[int, int, int, int], linia: str, f, wyglad: str) -> None:
    xa, ya, xb, yb = box
    if wyglad == "czarny":
        c.d.rounded_rectangle(box, radius=4, fill=BLACK)
    elif wyglad == "ramka":
        c.d.rounded_rectangle(box, radius=4, outline=BLACK)
    c.tekst(((xa + xb + 1) // 2, (ya + yb + 1) // 2), c.przytnij(linia, f, xb - xa - 2), f, anchor="mm",
            fill=WHITE if wyglad == "czarny" else BLACK)


def _rysuj_odjazdy(c: Plotno, el: dict, wiersze: list[_WierszOdjazdu], box: tuple[int, int, int, int], rozm: int, krok: int) -> None:
    """Kolumna wierszy: numer linii, kierunek, „za 28 min”, opóźnienie i godzina – wyrównane między wierszami."""
    x0, y0, w, _ = box
    if not wiersze:
        return
    f, fg, fm = font_tekst(rozm), font_tekst(rozm, True), font_tekst(16 if rozm == 21 else 12)
    numer = wartosc(el, "numer")
    wciecie = 4 if wartosc(el, "czarne_min") else 0
    xa, xb = x0 + wciecie, x0 + w - wciecie
    if numer == "tekst":
        sz_nr = min(max(c.szer(q.odjazd.linia, fg) for q in wiersze) + 4, w // 3)
    else:
        sz_nr = min(max(rozm + 12, *(c.szer(q.odjazd.linia, fg) + 9 for q in wiersze)), w // 3)
    xt = xa + sz_nr + 7
    sz_gl = max(c.szer(q.glowny, fg) for q in wiersze)
    sz_sp = max(c.szer(q.spoznienie, font_tekst(12, True)) for q in wiersze)
    zywo = 9 if any(q.odjazd.na_zywo for q in wiersze) else 0
    obok = [q.obok for q in wiersze]
    # Na wąskim elemencie kierunek jest ważniejszy niż dodatki
    na_cel = xb - sz_gl - zywo - 6 - xt
    if sz_sp and na_cel - sz_sp - 4 < 60:
        sz_sp = 0
    na_cel -= sz_sp + 4 if sz_sp else 0
    if any(o and c.szer(q.odjazd.kierunek, f) > na_cel - c.szer(o, fm) - 6 for q, o in zip(wiersze, obok)):
        obok = [o.removeprefix("za ") for o in obok]      # krócej, żeby zmieścił się kierunek
    if na_cel - max(c.szer(o, fm) for o in obok) - 6 < 4 * rozm + 10:
        obok = [""] * len(wiersze)
    dwa = any(q.drugi or q.ikony for q in wiersze)
    for i, q in enumerate(wiersze):
        y = y0 + i * krok
        ym = y + krok // 2
        yk = ym - 6 if dwa and (q.drugi or q.ikony) else ym
        wys_nr = rozm + 6
        _numer_linii(c, (xa, ym - wys_nr // 2, xa + sz_nr - 1, ym - wys_nr // 2 + wys_nr - 1), q.odjazd.linia, fg, numer)
        na_cel = (xb - sz_gl - zywo - (sz_sp + 4 if sz_sp else 0) - 6 - c.szer(obok[i], fm) - (6 if obok[i] else 0) if obok[i]
                  else xb - sz_gl - zywo - (sz_sp + 4 if sz_sp and q.spoznienie else 0) - 6) - xt
        c.tekst((xt, yk), c.przytnij(q.odjazd.kierunek or "—", f, na_cel), f, anchor="lm")
        if q.drugi or q.ikony:
            yd, xd = yk + rozm // 2 + 7, xt
            for znak in q.ikony:
                c.tekst((xd, yd), znak, font_ikony(12), anchor="lm")
                xd += 14
            c.tekst((xd + (2 if q.ikony else 0), yd), c.przytnij(q.drugi, font_tekst(12), max(0, xt + na_cel - xd - 2)), font_tekst(12), anchor="lm")
        c.tekst((xb, ym), q.glowny, fg, anchor="rm")
        if q.odjazd.odwolany:
            c.linia(xb - c.szer(q.glowny, fg) - 1, ym, xb, ym, 2)
        x = xb - sz_gl
        if zywo:
            if q.odjazd.na_zywo:
                c.d.ellipse((x - 8, ym - 2, x - 4, ym + 2), fill=BLACK)     # kropka: dane na żywo, nie z rozkładu
            x -= zywo
        if sz_sp:
            c.tekst((x - 4, ym), q.spoznienie, font_tekst(12, True), anchor="rm")
            x -= sz_sp + 4
        if obok[i]:
            c.tekst((x - 6, ym), obok[i], fm, anchor="rm")
        if q.czarny:
            _odwroc(c, {"x": x0, "y": y + 1, "w": w, "h": krok - 1}, 5)
        elif wartosc(el, "kreski") and i + 1 < len(wiersze) and not wiersze[i + 1].czarny:
            for xk in range(x0, x0 + w, 3):
                c.d.point((xk, y + krok), fill=BLACK)


def _najblizszy_odjazd(c: Plotno, el: dict, o: Odjazd, t: datetime, box: tuple[int, int, int, int]) -> None:
    """Najbliższy odjazd duży: numer linii i kierunek, pod nimi minuty do odjazdu i godzina."""
    x0, y0, w, h = box
    za = o.za_ile(t)
    maly = h < 78 or w < 200
    rn = 21 if maly else 28
    fn, wn = font_dla(rn, True), rn + 8
    sz = min(max(wn + 10, c.szer(o.linia, fn) + 14), w // 2)
    _numer_linii(c, (x0, y0, x0 + sz - 1, y0 + wn - 1), o.linia, fn, wartosc(el, "numer"))
    fk = font_tekst(16 if maly else 21, True)
    xk = x0 + sz + 10
    if c.szer(o.kierunek, fk) > x0 + w - xk:
        fk = font_tekst(16, True)
    c.tekst((xk, y0 + wn // 2), c.przytnij(o.kierunek or "—", fk, x0 + w - xk), fk, anchor="lm")
    yd, hd = y0 + wn + 4, h - wn - 4
    minuty = wartosc(el, "czas_odj") != "godzina" and za <= 60 and not o.odwolany
    duzy, dopisek = (_hm(o.planowy if o.odwolany else o.czas), "") if not minuty else ("teraz", "") if za <= 0 else (str(za), "min")
    fd = font_zegar(max(21, min(64, int(hd * 1.05))), 800)
    fj = font_tekst(21 if hd >= 36 else 16)
    ym = yd + hd // 2
    c.tekst((x0, ym), duzy, fd, anchor="lm")
    x = x0 + c.szer(duzy, fd)
    if o.odwolany:
        c.linia(x0, ym, x, ym, 3)
    if dopisek:
        dol = c.ramka((x0, ym), duzy, fd, anchor="lm")[3]
        c.tekst((x + 6, dol), dopisek, fj, anchor="ls")
        x += 6 + c.szer(dopisek, fj)
    # Po prawej godzina i skąd ją znamy
    opis = "odwołany" if o.odwolany else ""
    if not opis and o.na_zywo:
        sp = o.opoznienie if wartosc(el, "opoznienia") else 0
        opis = f"{sp} min opóźnienia" if sp > 0 else f"{-sp} min przed czasem" if sp < 0 else "na żywo"
    elif not opis:
        opis = "jutro" if za > 60 and o.czas.date() != t.date() else "według rozkładu"
    godz = _hm(o.czas) if minuty and wartosc(el, "czas_odj") == "oba" else ""
    fg, fm = font_tekst(21, True), font_tekst(12)
    miejsce = x0 + w - x - 12
    if godz and miejsce >= c.szer(godz, fg):
        dwa = hd >= 34 and miejsce >= c.szer(opis, fm)
        c.tekst((x0 + w, ym - (8 if dwa else 0)), godz, fg, anchor="rm")
        if dwa:
            c.tekst((x0 + w, ym + 12), opis, fm, anchor="rm")
    elif miejsce >= c.szer(opis, fm):
        c.tekst((x0 + w, ym), opis, fm, anchor="rm")


def _odjazdy(c: Plotno, el: dict, d: DanePanelu) -> None:
    x0, y0, w, h = el["x"], el["y"], el["w"], el["h"]
    t = d.teraz if d.teraz.tzinfo else d.teraz.astimezone()
    rozm = wartosc(el, "rozmiar")
    rozm = 12 if rozm <= 12 else 16 if rozm <= 16 else 21
    wybrane = [e for k in ("encja", *PRZYSTANKI_DODATKOWE) if (e := wartosc(el, k))]
    rozklady = [d.odjazdy[e] for e in dict.fromkeys(wybrane) if e in d.odjazdy]
    filtry = dict(linie=wartosc(el, "linie"), bez_linii=wartosc(el, "bez_linii"), kierunki=wartosc(el, "kierunki"),
                  bez_kierunkow=wartosc(el, "bez_kierunkow"), dojscie=wartosc(el, "dojscie"),
                  tylko_na_zywo=wartosc(el, "na_zywo"), odwolane=wartosc(el, "odwolane"))
    lista = odjazdy.wybierz(rozklady, t, zakres=wartosc(el, "zakres_min"), **filtry)
    y, dol = y0, y0 + h

    if wartosc(el, "naglowek"):
        rn = 21 if h >= 180 and w >= 240 else 16 if h >= 70 else 12
        nazwa = (wartosc(el, "etykieta") or "").strip() or " · ".join(dict.fromkeys(r.przystanek for r in rozklady if r.przystanek)) or "Odjazdy"
        zegar = _hm(t) if wartosc(el, "zegar") else ""
        # Długa nazwa przystanku mniejszą czcionką, żeby nie zgubić numeru na końcu
        if rn == 21 and c.szer(nazwa, font_tekst(21, True)) > w - 30 - (c.szer(zegar, font_tekst(21, True)) + 10 if zegar else 0):
            rn = 16
        fn, xp = font_tekst(rn, True), x0 + w
        if zegar:
            c.tekst((xp, y + rn // 2 + 1), zegar, fn, anchor="rm")
            xp -= c.szer(zegar, fn) + 10
        rodzaje = {o.rodzaj for r in rozklady for o in r.odjazdy}
        znak = ikony.znak(IKONY_POJAZDOW.get(rodzaje.pop(), "bus") if len(rodzaje) == 1 else "bus-stop") or ""
        c.tekst((x0, y + rn // 2 + 1), znak, font_ikony(rn + 3), anchor="lm")
        c.tekst((x0 + rn + 9, y + rn // 2 + 1), c.przytnij(nazwa, fn, xp - x0 - rn - 9), fn, anchor="lm")
        y += rn + 5
        c.linia(x0, y, x0 + w - 1, y)
        y += 3

    # Dół: komunikat przewoźnika i świeżość danych
    f12 = font_tekst(12)
    stare = [r for r in rozklady if r.nieaktualny]
    czasy = [r.odswiezono for r in stare or rozklady if r.odswiezono]
    if h >= 60 and czasy and (stare or wartosc(el, "odswiezono")):
        napis = f"brak nowych danych, stan z {_hm(min(czasy))}" if stare else f"odświeżono {_hm(min(czasy))}"
        if c.szer(napis, f12) > w:
            napis = f"stan z {_hm(min(czasy))}"
        c.tekst((x0 + w, dol), c.przytnij(napis, f12, w), f12, anchor="rd")
        dol -= 15
    komunikaty = list(dict.fromkeys(k for r in rozklady for k in r.komunikaty)) if wartosc(el, "komunikaty") else []
    if komunikaty and h >= 110:
        reszta = f"  (+{len(komunikaty) - 1})" if len(komunikaty) > 1 else ""
        linie = c.zawin(komunikaty[0], f12, w - 20 - c.szer(reszta, f12), 2 if h >= 180 else 1)
        dol -= 14 * len(linie) + 4
        c.linia(x0, dol, x0 + w - 1, dol)
        c.tekst((x0, dol + 4 + 7 * len(linie)), ikony.znak("alert-outline") or "", font_ikony(16), anchor="lm")
        for i, l in enumerate(linie):
            c.tekst((x0 + 20, dol + 4 + 14 * i), l + (reszta if i == len(linie) - 1 else ""), f12)
        dol -= 1

    if not lista:
        if not wybrane:
            napis = "wybierz encję z odjazdami"
        elif not rozklady:
            napis = "brak danych o odjazdach"
        elif not any(r.poprawny for r in rozklady):
            napis = "ta encja nie ma listy odjazdów"
        else:
            napis = "brak odjazdów"
        f = font_tekst(rozm)
        linie = c.zawin(napis, f, w, max(1, min(2, (dol - y) // (rozm + 4))))
        # Poza wybranym zakresem minut coś jeszcze jedzie – warto wiedzieć, kiedy
        if wartosc(el, "zakres_min") and (dalej := odjazdy.wybierz(rozklady, t, **filtry)) and dol - y >= 2 * (rozm + 4):
            o = dalej[0]
            linie = [linie[0], c.przytnij(f"następny {'jutro ' if o.czas.date() != t.date() else ''}o {_hm(o.czas)}, linia {o.linia}", f, w)]
        for i, l in enumerate(linie):
            c.tekst((x0 + w // 2, (y + dol) // 2 + int((i - (len(linie) - 1) / 2) * (rozm + 4))), l, f, anchor="mm")
        return

    widok = wartosc(el, "wyglad_odj")
    ile = wartosc(el, "ile")
    if widok == "duzy" and dol - y >= 56:       # w niższej ramce zostaje zwykły wiersz
        hb = dol - y if dol - y < 100 or ile == 1 else min(112, max(64, int((dol - y) * 0.42)))
        _najblizszy_odjazd(c, el, lista[0], t, (x0, y + 2, w, min(hb, 120) - 4))
        y += hb
        lista = lista[1:]
        if ile == 1 or dol - y < rozm + 7 or not lista:
            return
        c.linia(x0, y, x0 + w - 1, y)
        y += 2
        ile = max(0, ile - 1)
    if widok == "linie":
        grupy: dict[tuple[str, str], list[Odjazd]] = {}
        for o in lista:
            grupy.setdefault((o.linia, o.kierunek), []).append(o)
        wszystkie = [_wiersz_odjazdu(el, g[0], t, [o for o in g[1:] if not o.odwolany][:2]) for g in grupy.values()]
    else:
        wszystkie = [_wiersz_odjazdu(el, o, t) for o in lista[:40]]

    kolumny = 2 if wartosc(el, "kolumny") == 2 and w >= 260 else 1
    krok = rozm + 9 + (11 if any(wartosc(el, k) for k in ("pojazd", "stanowisko", "przystanek", "udogodnienia"))
                       and any(q.drugi or q.ikony for q in wszystkie) else 0)
    miejsc = max(1, (dol - y) // krok)
    if ile:
        miejsc = min(miejsc, -(-ile // kolumny))
        wszystkie = wszystkie[:ile]
    krok = min((dol - y) // miejsc, int(krok * 1.6)) if dol - y >= krok else krok
    odstep = 14
    szer = (w - odstep * (kolumny - 1)) // kolumny
    for k in range(kolumny):
        _rysuj_odjazdy(c, el, wszystkie[k * miejsc:(k + 1) * miejsc], (x0 + k * (szer + odstep), y, szer, dol - y), rozm, krok)
    if kolumny == 2:
        c.linia(x0 + szer + odstep // 2, y + 3, x0 + szer + odstep // 2, dol - 3)


# ── Kalendarz ────────────────────────────────────────────────────────────────
DNI_KR = ["pn", "wt", "śr", "cz", "pt", "sb", "nd"]
DNI_SIATKA = ["Pn", "Wt", "Śr", "Cz", "Pt", "So", "Nd"]

def za_ile(dni: int) -> str:
    if dni <= 0:
        return "dziś"
    if dni == 1:
        return "jutro"
    return f"za {dni} dni"


def _data_kr(dzien: date, dzis: date) -> str:
    dni = (dzien - dzis).days
    if dni <= 0:
        return "dziś"
    if dni == 1:
        return "jutro"
    return f"{DNI_KR[dzien.weekday()]} {dzien.day}.{dzien.month:02d}"


def _kiedy(z: Wydarzenie, dzis: date, tryb: str) -> str:
    dni = (z.start - dzis).days
    if tryb == "za_ile" or dni <= 1:
        return za_ile(dni)
    if tryb == "data":
        return _data_kr(z.start, dzis)
    return f"{_data_kr(z.start, dzis)}, {za_ile(dni)}"


def _wszystkie_wydarzenia(el: dict, d: DanePanelu) -> list[Wydarzenie]:
    """Wydarzenia ze wszystkich kalendarzy elementu (też minione), po filtrze słów."""
    slowa = [s.strip().lower() for s in (wartosc(el, "filtr") or "").split(",") if s.strip()]
    encje = list(dict.fromkeys(e for k in ("encja", *KALENDARZE_DODATKOWE) if (e := wartosc(el, k))))
    wynik: list[Wydarzenie] = []
    for encja in encje:
        # To samo wydarzenie w dwóch kalendarzach pokazujemy raz
        wynik += [w for w in d.kalendarze.get(encja, []) if encja == encje[0] or w not in wynik]
    return [w for w in wynik if not slowa or any(s in w.tytul.lower() for s in slowa)]


def _wydarzenia(el: dict, d: DanePanelu) -> list[Wydarzenie]:
    """Wydarzenia kalendarza od dziś (trwające też), po filtrze słów i zakresie dni, w kolejności dat."""
    dzis = d.teraz.date()
    zakres = wartosc(el, "zakres_dni") or 0
    wynik = []
    for w in _wszystkie_wydarzenia(el, d):
        if w.koniec <= dzis and not (w.godzina and w.start == dzis):
            continue
        if zakres and (w.start - dzis).days > zakres:
            continue
        wynik.append(w)
    return sorted(wynik, key=lambda w: (w.start, w.godzina or ""))


def _tytul(z: Wydarzenie, el: dict) -> str:
    return f"{z.godzina} {z.tytul}" if z.godzina and wartosc(el, "pokaz_godziny") else z.tytul


def _kalendarz(c: Plotno, el: dict, d: DanePanelu) -> None:
    naglowek = (wartosc(el, "etykieta") or "").strip()
    if naglowek:
        fn = font_tekst(16 if el["h"] >= 60 else 12, True)
        c.tekst((el["x"], el["y"]), c.przytnij(naglowek, fn, el["w"]), fn)
        dy = (16 if el["h"] >= 60 else 12) + 6
        el = {**el, "y": el["y"] + dy, "h": el["h"] - dy}
    widok = wartosc(el, "widok")
    if widok == "miesiac":
        _kalendarz_miesiac(c, el, d)
        return
    if widok == "miesiac_wyd":
        _kalendarz_wydarzenia(c, el, d)
        return
    rozm = wartosc(el, "rozmiar")
    rozm = 12 if rozm <= 12 else 16 if rozm <= 16 else 21
    f, fg = font_tekst(rozm), font_tekst(rozm, True)
    x0, y0, w = el["x"], el["y"], el["w"]
    if not wartosc(el, "encja"):
        c.tekst((x0, y0 + 2), c.przytnij("wybierz kalendarz", f, w), f)
        return
    wydarzenia = _wydarzenia(el, d)
    if widok == "tydzien":
        _kalendarz_tydzien(c, el, d, wydarzenia)
        return
    if not wydarzenia:
        c.tekst((x0, y0 + 2), c.przytnij("brak terminów", f, w), f)
        return
    if widok == "najblizsze":
        _kalendarz_najblizsze(c, el, d, wydarzenia, rozm)
        return
    dzis = d.teraz.date()
    if widok == "dni":
        # Najbliższy termin każdego rodzaju (np. „Plastik … za 3 dni”)
        pierwsze: dict[str, Wydarzenie] = {}
        for z in wydarzenia:
            pierwsze.setdefault(z.tytul.strip().lower(), z)
        wydarzenia = list(pierwsze.values())
    tryb = wartosc(el, "kiedy")
    if tryb == "auto":
        tryb = "za_ile" if widok == "dni" else "data"
    krok = rozm + 4
    ile = max(1, el["h"] // krok)
    if wartosc(el, "ile"):
        ile = min(ile, wartosc(el, "ile"))
    ikony_on = wartosc(el, "ikony")
    wyroznij = wartosc(el, "wyroznij")
    fi = font_ikony(rozm + 2)
    if widok == "lista" and tryb == "oba":
        # Lista: data z lewej, „za N dni” z prawej
        wiersze = [(z, _tytul(z, el), _kiedy(z, dzis, "data"), za_ile((z.start - dzis).days) if (z.start - dzis).days > 1 else "")
                   for z in wydarzenia[:ile]]
    else:
        wiersze = [(z, _tytul(z, el), _kiedy(z, dzis, tryb), "") for z in wydarzenia[:ile]]
    kol = min(w // 2, max(c.szer(k, fg) for _, _, k, _ in wiersze) + 8)
    for i, (z, tytul, kiedy, dopisek) in enumerate(wiersze):
        y = y0 + 2 + i * krok
        kolor = BLACK
        if wyroznij and (z.start - dzis).days <= 1:
            # 2 px przerwy, żeby sąsiednie wyróżnione wiersze się nie zlewały
            c.d.rounded_rectangle((x0, y - 1, x0 + w - 1, y + krok - 4), radius=3, fill=BLACK)
            kolor = WHITE
        xl, xp = x0 + (2 if kolor == WHITE else 0), x0 + w - (2 if kolor == WHITE else 0)
        if ikony_on:
            c.tekst((xl, y + rozm // 2), ikony.znak(ikona_wydarzenia(z.tytul)) or "", fi, anchor="lm", fill=kolor)
            xl += rozm + 6
        if widok == "dni":
            prawa = c.szer(kiedy, fg)
            c.tekst((xp, y), kiedy, fg, anchor="ra", fill=kolor)
            c.tekst((xl, y), c.przytnij(tytul, f, xp - xl - prawa - 8), f, fill=kolor)
        else:
            if dopisek:
                c.tekst((xp, y), dopisek, f, anchor="ra", fill=kolor)
                xp -= c.szer(dopisek, f) + 8
            c.tekst((xl, y), c.przytnij(kiedy, fg, kol - 4), fg, fill=kolor)
            c.tekst((xl + kol, y), c.przytnij(tytul, f, xp - xl - kol), f, fill=kolor)


def _kalendarz_najblizsze(c: Plotno, el: dict, d: DanePanelu, wydarzenia: list[Wydarzenie], rozm: int) -> None:
    """Najbliższe wydarzenie duże, pod nim kolejne drobnym drukiem."""
    x0, y0, w, h = el["x"], el["y"], el["w"], el["h"]
    dzis = d.teraz.date()
    z = wydarzenia[0]
    tryb = wartosc(el, "kiedy")
    kiedy = _kiedy(z, dzis, "oba" if tryb == "auto" else tryb)
    if z.godzina:
        kiedy += f", {z.godzina}"
    duzy = 21 if rozm >= 16 and h >= 44 else 16
    fb, f = font_tekst(duzy, True), font_tekst(16 if duzy == 21 else 12)
    x = x0
    if wartosc(el, "ikony"):
        px = max(20, min(h, duzy + 22, 56))
        c.tekst((x0, y0 + px // 2), ikony.znak(ikona_wydarzenia(z.tytul)) or "", font_ikony(px), anchor="lm")
        x += px + 8
    c.tekst((x, y0), c.przytnij(z.tytul, fb, x0 + w - x), fb)
    c.tekst((x, y0 + duzy + 4), c.przytnij(kiedy, f, x0 + w - x), f)
    y = y0 + duzy + 4 + (16 if duzy == 21 else 12) + 8
    fm = font_tekst(12)
    reszta = wydarzenia[1:]
    if wartosc(el, "ile"):
        reszta = reszta[: max(0, wartosc(el, "ile") - 1)]
    for nast in reszta:
        if y + 12 > y0 + h:
            break
        tekst = f"{_tytul(nast, el)} – {_kiedy(nast, dzis, 'za_ile' if tryb == 'auto' else tryb)}"
        c.tekst((x0, y), c.przytnij(tekst, fm, w), fm)
        y += 15


def _kalendarz_tydzien(c: Plotno, el: dict, d: DanePanelu, wydarzenia: list[Wydarzenie]) -> None:
    """7 kolumn od dziś: dzień tygodnia z datą, pod spodem wydarzenia tego dnia."""
    x0, y0, w, h = el["x"], el["y"], el["w"], el["h"]
    dzis = d.teraz.date()
    kol = w / 7
    fb, f = font_tekst(12, True), font_tekst(12)
    ikony_on = wartosc(el, "ikony")
    fi = font_ikony(14)
    for i in range(7):
        dzien = dzis + timedelta(days=i)
        xl = int(x0 + kol * i)
        xp = int(x0 + kol * (i + 1)) - 1
        cx = (xl + xp) // 2
        etykieta = f"{DNI_KR[dzien.weekday()]} {dzien.day}"
        if i == 0:
            c.d.rounded_rectangle((xl + 1, y0, xp - 1, y0 + 14), radius=3, fill=BLACK)
            c.tekst((cx, y0 + 1), etykieta, fb, anchor="ma", fill=WHITE)
        else:
            c.tekst((cx, y0 + 1), etykieta, fb, anchor="ma")
        if i:
            for yy in range(y0, y0 + h, 2):
                c.d.point((xl, yy), fill=BLACK)
        y = y0 + 18
        tego = [z for z in wydarzenia if z.start <= dzien < max(z.koniec, z.start + timedelta(days=1))]
        for z in tego:
            if y + 14 > y0 + h:
                break
            x = xl + 3
            if ikony_on:
                c.tekst((x, y + 6), ikony.znak(ikona_wydarzenia(z.tytul)) or "", fi, anchor="lm")
                x += 16
            c.tekst((x, y), c.przytnij(_tytul(z, el), f, xp - x - 1), f)
            y += 15


def _kalendarz_miesiac(c: Plotno, el: dict, d: DanePanelu) -> None:
    x0, y0, w, h = el["x"], el["y"], el["w"], el["h"]
    dzis = d.teraz.date()
    pierwszy = dzis.replace(day=1)
    nastepny = (pierwszy + timedelta(days=32)).replace(day=1)
    przes = pierwszy.weekday()
    tygodni = (przes + (nastepny - pierwszy).days + 6) // 7
    rozm = 12 if wartosc(el, "rozmiar") <= 12 else 16
    f, fg = font_tekst(rozm), font_tekst(rozm, True)
    naglowek = rozm + 6
    kol = w // 7
    wiersz = max(rozm + 2, (h - 2 * naglowek) // tygodni)
    c.tekst((x0 + w // 2, y0), f"{MIESIACE_M[dzis.month - 1]} {dzis.year}", fg, anchor="ma")
    for i, n in enumerate(DNI_SIATKA):
        c.tekst((x0 + i * kol + kol // 2, y0 + naglowek), n, f, anchor="ma")
    dni_z = set()
    for z in _wydarzenia(el, d) + [w for w in _wszystkie_wydarzenia(el, d) if w.start < dzis]:
        dz = z.start
        while dz < max(z.koniec, z.start + timedelta(days=1)):
            dni_z.add(dz)
            dz += timedelta(days=1)
    yy = y0 + 2 * naglowek
    for n in range((nastepny - pierwszy).days):
        dzien = pierwszy + timedelta(days=n)
        poz = przes + n
        cx = x0 + (poz % 7) * kol + kol // 2
        cy = yy + (poz // 7) * wiersz
        if dzien == dzis:
            c.d.rectangle((cx - kol // 2 + 1, cy - 1, cx + kol // 2 - 2, cy + wiersz - 3), fill=BLACK)
            c.tekst((cx, cy), str(dzien.day), fg, anchor="ma", fill=WHITE)
        else:
            c.tekst((cx, cy), str(dzien.day), fg if dzien in dni_z else f, anchor="ma")
        if dzien in dni_z:
            # Dzień z wydarzeniem: kreska pod numerem (na dziś – biała)
            ky = cy + rozm + 1
            if ky < cy + wiersz - 2:
                c.d.line((cx - 5, ky, cx + 5, ky), fill=WHITE if dzien == dzis else BLACK, width=2)


def _utnij(c: Plotno, tekst: str, f, szer: int) -> str:
    """Jak przytnij, ale bez wielokropka: w wąskiej kolumnie mieszczą się za niego jeszcze dwie litery."""
    while tekst and c.szer(tekst, f) > szer:
        tekst = tekst[:-1]
    return tekst.rstrip()


def _pasek_calodniowy(c: Plotno, box: tuple[int, int, int, int], tekst: str, f, wyglad: str) -> None:
    """Wydarzenie całodniowe: pasek przez wszystkie swoje dni, z tytułem na początku."""
    xa, ya, xb, yb = box
    kolor = BLACK
    if wyglad == "czarne":
        c.d.rounded_rectangle(box, radius=2, fill=BLACK)
        kolor = WHITE
    elif wyglad == "ramka":
        c.d.rounded_rectangle(box, radius=2, outline=BLACK)
    else:
        # Szary z rzadkich kropek zostaje czarno-biały, więc ekran nadal odświeża się szybko
        for y in range(ya, yb + 1):
            for x in range(xa, xb + 1):
                if x % 2 == 0 and y % 2 == 0:
                    c.d.point((x, y), fill=BLACK)
    tekst, xy = _utnij(c, tekst, f, xb - xa - 3), (xa + 3, (ya + yb + 1) // 2)
    if wyglad == "szare":
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                c.tekst((xy[0] + dx, xy[1] + dy), tekst, f, anchor="lm", fill=_kolor_bialy(c))
    c.tekst(xy, tekst, f, anchor="lm", fill=kolor if kolor == BLACK else _kolor_bialy(c))


def _kalendarz_wydarzenia(c: Plotno, el: dict, d: DanePanelu) -> None:
    """Siatka miesiąca (albo kilku tygodni) z tytułami wydarzeń w dniach."""
    x0, y0, w, h = el["x"], el["y"], el["w"], el["h"]
    dzis = d.teraz.date()
    ile_tyg = wartosc(el, "ile_tygodni") or 0
    pierwszy = dzis.replace(day=1)
    if not ile_tyg and wartosc(el, "ktory_miesiac"):
        pierwszy = (pierwszy + timedelta(days=32)).replace(day=1)
    nastepny = (pierwszy + timedelta(days=32)).replace(day=1)
    if ile_tyg:
        start = dzis - timedelta(days=dzis.weekday())
        tygodni = ile_tyg
        koniec = start + timedelta(days=7 * tygodni - 1)
        a, b = MIESIACE_M[start.month - 1], MIESIACE_M[koniec.month - 1]
        tytul = f"{a} {start.year}" if a == b else f"{a} – {b} {koniec.year}"
    else:
        start = pierwszy - timedelta(days=pierwszy.weekday())
        tygodni = ((nastepny - start).days + 6) // 7
        tytul = f"{MIESIACE_M[pierwszy.month - 1]} {pierwszy.year}"
    rozm = 12 if wartosc(el, "rozmiar") <= 12 else 16
    f, fg = font_tekst(rozm), font_tekst(rozm, True)
    f12, ft = font_tekst(12), font_tekst(16, True)
    c.tekst((x0 + w // 2, y0), c.przytnij(tytul.capitalize(), ft, w), ft, anchor="ma")
    xs = [x0 + round(i * (w - 1) / 7) for i in range(8)]
    for i, n in enumerate(DNI_SIATKA):
        c.tekst(((xs[i] + xs[i + 1]) // 2, y0 + 20), n, f12, anchor="ma")
    gora = y0 + 35
    ys = [gora + round(i * (y0 + h - 1 - gora) / tygodni) for i in range(tygodni + 1)]
    krok, h_nr = rozm + (0 if rozm == 12 else 1), rozm + 2
    sasiednie, wyglad = wartosc(el, "sasiednie"), wartosc(el, "calodniowe")

    def w_siatce(dzien: date) -> bool:
        return bool(sasiednie or ile_tyg or pierwszy <= dzien < nastepny)

    def napis(z: Wydarzenie) -> str:
        return _tytul(z, el).removeprefix("0")      # „8:15 …” – w wąskiej kolumnie liczy się każdy znak


    # Linie: pełne między tygodniami, kropkowane między dniami
    for y in ys:
        c.linia(x0, y, x0 + w - 1, y)
    for x in xs[1:-1]:
        for y in range(gora + 2, ys[-1], 3):
            c.d.point((x, y), fill=BLACK)

    wydarzenia = [(z, z.start, max(z.koniec, z.start + timedelta(days=1)) - timedelta(days=1)) for z in _wszystkie_wydarzenia(el, d)]
    # Najpierw paski (całodniowe i kilkudniowe, dłuższe wyżej), potem godziny po kolei
    wydarzenia.sort(key=lambda t: (t[0].godzina is not None and t[1] == t[2],
                                   *((t[1], -(t[2] - t[1]).days, "") if t[0].godzina is None or t[1] != t[2]
                                     else (t[1], 0, t[0].godzina.zfill(5))), t[0].tytul))
    for t in range(tygodni):
        pon = start + timedelta(days=7 * t)
        y = ys[t]
        miejsc = max(0, (ys[t + 1] - y - h_nr) // krok)
        zajete: list[set[int]] = [set() for _ in range(7)]
        ukryte = [0] * 7
        z_godzina: list[list[Wydarzenie]] = [[] for _ in range(7)]
        for z, od, do in wydarzenia:
            dni = [i for i in range(7) if od <= pon + timedelta(days=i) <= do and w_siatce(pon + timedelta(days=i))]
            if not dni:
                continue
            if z.godzina is not None and od == do:
                z_godzina[dni[0]].append(z)
                continue
            slot = next(s for s in range(99) if all(s not in zajete[i] for i in dni))
            for i in dni:
                zajete[i].add(slot)
                ukryte[i] += slot >= miejsc
            if slot < miejsc:
                ye = y + h_nr + slot * krok
                box = (xs[dni[0]] + 2, ye, xs[dni[-1] + 1] - 2, ye + krok - 2)
                _pasek_calodniowy(c, box, napis(z) if od >= pon else z.tytul, fg if wyglad == "szare" else f, wyglad)
        for i, lista in enumerate(z_godzina):
            wolne = [s for s in range(miejsc) if s not in zajete[i]]
            zapas = len(wolne) - len(lista)
            xt = xs[i] + 3
            szer = xs[i + 1] - xt - 1
            for z in lista:
                if not wolne:
                    ukryte[i] += 1
                    continue
                teksty = [napis(z)]
                if zapas > 0 and c.szer(teksty[0], f) > szer:
                    # Jest wolny wiersz: godzina osobno, tytuł pod nią (długi tytuł bez godziny – w dwóch)
                    teksty = teksty[0].split(" ", 1) if wartosc(el, "pokaz_godziny") else c.zawin(z.tytul, f, szer, 2)
                    zapas -= len(teksty) - 1
                for tekst in teksty:
                    c.tekst((xt, y + h_nr + wolne.pop(0) * krok), _utnij(c, tekst, f, szer), f)
        for i in range(7):
            dzien = pon + timedelta(days=i)
            if not w_siatce(dzien):
                continue
            nr = str(dzien.day)
            if dzien == dzis:
                c.d.rounded_rectangle((xs[i] + 1, y + 1, xs[i] + 6 + c.szer(nr, fg), y + rozm + 2), radius=2, fill=BLACK)
                c.tekst((xs[i] + 4, y + 2), nr, fg, fill=_kolor_bialy(c))
            else:
                # Dni sąsiednich miesięcy cieńszą czcionką
                c.tekst((xs[i] + 4, y + 2), nr, fg if ile_tyg or pierwszy <= dzien < nastepny else f)
            if ukryte[i] and c.szer(nr, fg) + c.szer(f"+{ukryte[i]}", f) + 12 > xs[i + 1] - xs[i]:
                c.d.rectangle((xs[i + 1] - 6, y + 6, xs[i + 1] - 4, y + 8), fill=BLACK)   # wąsko: sama kropka
            elif ukryte[i]:
                c.tekst((xs[i + 1] - 3, y + 2), f"+{ukryte[i]}", f, anchor="ra")


def _zdjecie(c: Plotno, el: dict, d: DanePanelu) -> None:
    x0, y0, w, h = el["x"], el["y"], el["w"], el["h"]
    zrodlo = wartosc(el, "zrodlo") or ""
    img = d.zdjecia.get(zrodlo)
    if img is None:
        # Brak zdjęcia: ramka z ikoną i podpowiedzią
        c.d.rectangle((x0, y0, x0 + w - 1, y0 + h - 1), outline=BLACK)
        px = max(16, min(64, h // 3, w // 3))
        c.tekst((x0 + w // 2, y0 + h // 2 - 4), ikony.znak("mdi:image-outline") or "", font_ikony(px), anchor="mb")
        f = font_tekst(16 if w >= 140 else 12)
        napis = "wybierz zdjęcie" if not zrodlo else "nie można wczytać zdjęcia"
        c.tekst((x0 + w // 2, y0 + h // 2 + 2), c.przytnij(napis, f, w - 8), f, anchor="ma")
        return
    ramka = zdjecia.przetworz_pamiec(
        img, w, h, dopasowanie=wartosc(el, "dopasowanie"), dithering=wartosc(el, "dithering"),
        jasnosc=wartosc(el, "jasnosc") or 0, kontrast=wartosc(el, "kontrast") or 0,
        autokontrast=bool(wartosc(el, "autokontrast")),
    )
    if not c.szary:
        ramka = ramka.convert("1", dither=Image.Dither.FLOYDSTEINBERG)
    c.img.paste(ramka, (x0, y0))


def _ikona(c: Plotno, el: dict, d: DanePanelu) -> None:
    znak = ikony.znak(wartosc(el, "ikona")) or ikony.znak("mdi:help-circle-outline")
    if not znak:
        return
    px = min(el["w"], el["h"])
    x, a = _x(el, wartosc(el, "wyrownanie"))
    c.tekst((x, _srodek_y(el)), znak, font_ikony(px), anchor=a + "m")


def _linia(c: Plotno, el: dict, d: DanePanelu) -> None:
    g = wartosc(el, "grubosc")
    x0, y0, w, h = el["x"], el["y"], el["w"], el["h"]
    kierunek = el.get("kierunek") or ("poziomo" if w >= h else "pionowo")
    if kierunek == "poziomo":
        y = y0 + h // 2
        c.d.line((x0, y, x0 + w - 1, y), fill=BLACK, width=g)
    else:
        x = x0 + w // 2
        c.d.line((x, y0, x, y0 + h - 1), fill=BLACK, width=g)


def _prostokat(c: Plotno, el: dict, d: DanePanelu) -> None:
    box = (el["x"], el["y"], el["x"] + el["w"] - 1, el["y"] + el["h"] - 1)
    promien = wartosc(el, "promien")
    if wartosc(el, "wypelniony"):
        c.d.rounded_rectangle(box, radius=promien, fill=BLACK)
    else:
        c.d.rounded_rectangle(box, radius=promien, outline=BLACK, width=wartosc(el, "grubosc"))


def _wifi(c: Plotno, el: dict, d: DanePanelu) -> None:
    px = max(8, min(el["w"], el["h"]) - 4)
    c.tekst((el["x"] + el["w"] // 2, _srodek_y(el)), poziom_wifi(d.wifi_dbm), font_ikony(px), anchor="mm")


def _kropki(c: Plotno, el: dict, d: DanePanelu) -> None:
    if d.stron > 1:
        c.kropki(el["x"] + 6, _srodek_y(el), d.stron, d.strona)



# ── Słupki ze statystyk długoterminowych ─────────────────────────────────────
MIESIACE_KR = ["sty", "lut", "mar", "kwi", "maj", "cze", "lip", "sie", "wrz", "paź", "lis", "gru"]
OPIS_OKRESU = {"24h": "ostatnie 24 godziny", "7d": "ostatnie 7 dni", "14d": "ostatnie 14 dni",
               "30d": "ostatnie 30 dni", "12m": "ostatnie 12 miesięcy"}


def liczba_pl(v: float, precyzja: int | None = None) -> str:
    p = precyzja if precyzja is not None and precyzja >= 0 else (1 if abs(v) < 100 else 0)
    return f"{v:.{p}f}".replace(".", ",").replace("-", "−")


def jasne(c: Plotno, x0: int, y0: int, x1: int, y1: int) -> None:
    """Jasnoszary w 1 bicie: co drugi piksel w co drugim wierszu (obraz zostaje czarno-biały)."""
    px = c.img.load()
    for y in range(max(0, y0), min(c.img.height - 1, y1) + 1):
        if y % 2:
            continue
        for x in range(max(0, x0 + (x0 % 2)), min(c.img.width - 1, x1) + 1, 2):
            px[x, y] = BLACK


def kubelki_slupkow(okres: str, punkty: list[tuple[float, float]], teraz: datetime) -> list[tuple[str, float | None]]:
    """Słupki okresu od najstarszego do bieżącego: (podpis, wartość albo None)."""
    ile, _ = OKRESY.get(okres, OKRESY["7d"])
    strefa = teraz.tzinfo
    wartosci: dict[tuple, float] = {}
    for ts, v in punkty:
        t = datetime.fromtimestamp(ts, tz=strefa)
        klucz = (t.year, t.month) if okres == "12m" else (t.date(), t.hour) if okres == "24h" else (t.date(),)
        wartosci[klucz] = v
    wynik: list[tuple[str, float | None]] = []
    for i in range(ile - 1, -1, -1):
        if okres == "24h":
            t = teraz - timedelta(hours=i)
            wynik.append((str(t.hour), wartosci.get((t.date(), t.hour))))
        elif okres == "12m":
            r, m = divmod(teraz.year * 12 + teraz.month - 1 - i, 12)
            wynik.append((MIESIACE_KR[m], wartosci.get((r, m + 1))))
        else:
            dz = teraz.date() - timedelta(days=i)
            podpis = "dziś" if i == 0 else DNI_KR[dz.weekday()] if okres == "7d" else str(dz.day)
            wynik.append((podpis, wartosci.get((dz,))))
    return wynik


def rysuj_slupki(c: Plotno, x0: int, y0: int, x1: int, y1: int, slupki: list[tuple[str, float | None]], *,
                 podpisy: bool = True, dzis_czarny: bool = True, precyzja: int | None = None) -> None:
    """Słupki z podpisami pod spodem; ostatni (bieżący okres) czarny, poprzednie jasnoszare z kropek."""
    n = len(slupki)
    if not n or x1 - x0 < n * 3 or y1 - y0 < 30:
        return
    f = font_tekst(12)
    fb = font_tekst(12, True)
    slot = (x1 - x0 + 1) / n
    przerwa = 1 if slot < 6 else 2 if slot < 12 else 4 if slot < 30 else 8
    dol = y1 - 15
    wart = [v for _, v in slupki if v is not None]
    if not wart:
        c.tekst(((x0 + x1) // 2, (y0 + dol) // 2), "brak statystyk", f, anchor="mm")
        c.linia(x0, dol, x1, dol)
        return
    teksty = [liczba_pl(v, precyzja) if v is not None else "" for _, v in slupki]
    wszystkie = podpisy and max(c.szer(t, f) for t in teksty) <= slot + 1
    gora = y0 + (15 if podpisy else 0)
    lo, hi = min(0.0, min(wart)), max(0.0, max(wart))
    if hi - lo < 1e-9:
        hi = lo + 1
    skala = (dol - gora) / (hi - lo)
    y_zero = dol - round((0 - lo) * skala)
    # Podpisy pod słupkami: co k-ty, licząc od ostatniego, żeby się nie nachodziły
    szer_podp = max(c.szer(p, fb) for p, _ in slupki) + 4
    co_ile = max(1, math.ceil(szer_podp / slot))
    for i, (podpis, v) in enumerate(slupki):
        xa = round(x0 + i * slot + przerwa / 2)
        xb = round(x0 + (i + 1) * slot - przerwa / 2) - 1
        ostatni = i == n - 1
        if v is not None:
            yv = dol - round((v - lo) * skala)
            ya, yb = sorted((yv, y_zero))
            if yb - ya >= 1:
                if ostatni and dzis_czarny:
                    c.d.rectangle((xa, ya, xb, yb), fill=BLACK)
                else:
                    if xb - xa >= 3:
                        c.d.rectangle((xa, ya, xb, yb), outline=BLACK)
                    jasne(c, xa + 1, ya + 1, xb - 1, yb)
            if wszystkie or (podpisy and ostatni):
                fp = fb if ostatni else f
                pol = c.szer(teksty[i], fp) // 2
                xs = min(max((xa + xb) // 2, x0 + pol), x1 - pol)   # podpis nie wychodzi poza element
                c.tekst((xs, ya - 15), teksty[i], fp, anchor="ma")
        if (n - 1 - i) % co_ile == 0:
            c.tekst(((xa + xb) // 2, dol + 3), podpis, fb if ostatni else f, anchor="ma")
    c.linia(x0, y_zero, x1, y_zero)


def _encja_slupki(c: Plotno, el: dict, d: DanePanelu, st: StanEncji | None, znak: str | None, etykieta: str) -> None:
    """Nagłówek (ikona, nazwa, okres i liczba) nad słupkami dziennymi, godzinowymi albo miesięcznymi."""
    x0, y0, w, h = el["x"], el["y"], el["w"], el["h"]
    okres, agr = str(wartosc(el, "okres")), str(wartosc(el, "agregacja"))
    slupki = kubelki_slupkow(okres, d.slupki.get(klucz_slupkow(wartosc(el, "encja") or "", okres, agr), []), d.teraz)
    prec = wartosc(el, "precyzja")
    prec = prec if isinstance(prec, int) and prec >= 0 else (st.precyzja if st else None)
    jedn = st.jednostka if st and wartosc(el, "jednostka") else ""
    tryb = wartosc(el, "liczba")
    # „auto” sumuje tylko liczniki – średnie temperatur z 7 dni dodane do siebie nie mają sensu
    licznik = agr == "suma" or (agr == "auto" and st is not None
                                and st.atrybuty.get("state_class") in ("total", "total_increasing"))
    liczba, podpis = None, ""
    if tryb == "dzis":
        liczba = slupki[-1][1] if slupki else None
        podpis = {"24h": "ta godzina", "12m": "ten miesiąc"}.get(okres, "dziś")
    elif tryb == "suma":
        wart = [v for _, v in slupki if v is not None]
        if wart:
            liczba = sum(wart) if licznik else {"max": max, "min": min}.get(agr, lambda w: sum(w) / len(w))(wart)
        podpis = "razem" if licznik else {"max": "najwięcej", "min": "najmniej"}.get(agr, "średnio")
    elif tryb == "stan" and st:
        try:
            liczba = float(st.stan)
        except (TypeError, ValueError):
            liczba = None
        podpis = "teraz"
    tekst_l = "" if tryb == "brak" else _z_jednostka(liczba_pl(liczba, prec) if liczba is not None else "—", jedn or "")
    duzy = h >= 130 and w >= 200 and tryb != "brak"
    fn = font_tekst(16, True)
    xx = x0
    if duzy:
        fl = font_dla(wartosc(el, "rozmiar") if wartosc(el, "rozmiar") >= 21 else 32, True)
        if znak:
            c.tekst((x0, y0 + 13), znak, font_ikony(28), anchor="lm")
            xx += 34
        box = c.ramka((0, 0), tekst_l, fl)
        szer_l = box[2] - box[0]
        c.tekst((x0 + w, y0 - box[1]), tekst_l, fl, anchor="ra")
        miejsce = x0 + w - szer_l - 8 - xx
        c.tekst((xx, y0 + 4), c.przytnij(etykieta, fn, miejsce), fn)
        c.tekst((xx, y0 + 22), c.przytnij(OPIS_OKRESU.get(okres, ""), font_tekst(12), miejsce), font_tekst(12))
        y_liczby = y0 + (box[3] - box[1]) + 2
        if podpis:
            c.tekst((x0 + w, y_liczby), podpis, font_tekst(12), anchor="ra")
        gora = max(y0 + 40, y_liczby + 16)
    else:
        if znak:
            c.tekst((x0, y0 + 9), znak, font_ikony(20), anchor="lm")
            xx += 26
        szer_l = c.szer(tekst_l, fn)
        if tekst_l:
            c.tekst((x0 + w, y0 + 1), tekst_l, fn, anchor="ra")
        c.tekst((xx, y0 + 1), c.przytnij(etykieta, fn, x0 + w - xx - szer_l - 8), fn)
        gora = y0 + 22
    rysuj_slupki(c, x0, gora + 2, x0 + w - 1, y0 + h - 1, slupki,
                 podpisy=bool(wartosc(el, "podpisy")), dzis_czarny=bool(wartosc(el, "dzis_czarny")), precyzja=prec)


# ── Odliczanie ───────────────────────────────────────────────────────────────
def odmiana(n: int, jeden: str, kilka: str, wiele: str) -> str:
    """Polska liczba mnoga: 1 dzień, 2 dni / 1 tydzień, 3 tygodnie, 5 tygodni."""
    n = abs(n)
    if n == 1:
        return jeden
    if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14):
        return kilka
    return wiele


def opis_dni(dni: int, tygodnie: bool = False) -> str:
    if dni == 0:
        return "dziś"
    if dni == 1:
        return "jutro"
    if dni == -1:
        return "wczoraj"
    if dni < 0:
        return f"{-dni} {odmiana(dni, 'dzień', 'dni', 'dni')} temu"
    if tygodnie and dni >= 14:
        t = round(dni / 7)
        return f"za {t} {odmiana(t, 'tydzień', 'tygodnie', 'tygodni')}"
    return f"za {dni} dni"


def _rocznica(miesiac: int, dzien: int, dzis: date) -> date:
    """Najbliższy dzień miesiac/dzien od dziś (29 lutego w zwykłym roku – 28 lutego)."""
    for rok in (dzis.year, dzis.year + 1):
        kiedy = date(rok, miesiac, min(dzien, monthrange(rok, miesiac)[1]))
        if kiedy >= dzis:
            return kiedy
    return kiedy


def parsuj_date(tekst: str) -> tuple[int | None, int, int] | None:
    """(rok albo None, miesiąc, dzień) z „27.06”, „27.06.2027”, „2027-06-27” albo „06-27”."""
    t = (tekst or "").strip()
    m = re.fullmatch(r"(\d{1,2})\.(\d{1,2})\.?(\d{4})?", t)
    if m:
        dz, mc, rok = int(m[1]), int(m[2]), int(m[3]) if m[3] else None
    elif (m := re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", t)):
        rok, mc, dz = int(m[1]), int(m[2]), int(m[3])
    elif (m := re.fullmatch(r"(\d{1,2})-(\d{1,2})", t)):
        rok, mc, dz = None, int(m[1]), int(m[2])
    else:
        return None
    if not (1 <= mc <= 12 and 1 <= dz <= 31):
        return None
    return rok, mc, dz


def _data_ze_stanu(stan: str, strefa) -> date | None:
    try:
        t = datetime.fromisoformat(str(stan).strip().replace(" ", "T"))
    except ValueError:
        return None
    return (t.astimezone(strefa) if t.tzinfo and strefa else t).date()


def termin_odliczania(el: dict, d: DanePanelu) -> tuple[date | None, str]:
    """(dzień terminu, nazwa z wydarzenia kalendarza albo '')."""
    dzis = d.teraz.date()
    zrodlo = wartosc(el, "data_z")
    co_roku = bool(wartosc(el, "co_roku"))
    kiedy: date | None = None
    if zrodlo == "kalendarz":
        slowa = [s.strip().lower() for s in (wartosc(el, "filtr") or "").split(",") if s.strip()]
        for w in sorted(d.kalendarze.get(wartosc(el, "encja") or "", []), key=lambda w: w.start):
            if w.koniec > dzis and (not slowa or any(s in w.tytul.lower() for s in slowa)):
                return max(w.start, dzis), w.tytul
        return None, ""
    if zrodlo == "encja":
        st = d.stany.get(wartosc(el, "encja") or "")
        kiedy = _data_ze_stanu(st.stan, d.teraz.tzinfo) if st else None
        if kiedy and co_roku:
            kiedy = _rocznica(kiedy.month, kiedy.day, dzis)
        return kiedy, ""
    p = parsuj_date(wartosc(el, "data") or "")
    if p is None:
        return None, ""
    rok, mc, dz = p
    if co_roku or rok is None:
        return _rocznica(mc, dz, dzis), ""
    try:
        return date(rok, mc, dz), ""
    except ValueError:
        return None, ""


def _dni_odliczania(el: dict, d: DanePanelu) -> tuple[int | None, date | None, str]:
    kiedy, nazwa = termin_odliczania(el, d)
    if kiedy is None:
        return None, None, nazwa
    return (kiedy - d.teraz.date()).days, kiedy, nazwa


def _odliczanie(c: Plotno, el: dict, d: DanePanelu) -> None:
    dni, _, _ = _dni_odliczania(el, d)
    if dni is not None and dni < 0 and wartosc(el, "po_terminie") == "ukryj":
        return
    promien = _z_tlem(c, el, d, _odliczanie_rysuj)
    prog = wartosc(el, "czarne_od")
    if dni is not None and prog is not None and 0 <= dni <= prog and wartosc(el, "tlo") != "czarne":
        _odwroc(c, el, promien)   # blisko terminu: biel na czerni


def _duza_liczba(c: Plotno, tekst: str, rozm: int, max_w: int, max_h: int):
    """Największy font Nunito (do rozm), w którym tekst mieści się w ramce."""
    for px in sorted({rozm, 96, 80, 64, 56, 48, 40, 36, 32, 28, 24}, reverse=True):
        if px > rozm:
            continue
        f = font_zegar(px, 800)
        box = c.ramka((0, 0), tekst, f)
        if box[2] - box[0] <= max_w and box[3] - box[1] <= max_h:
            return f
    return font_zegar(20, 800)


def _odliczanie_rysuj(c: Plotno, el: dict, d: DanePanelu) -> None:
    x0, y0, w, h = el["x"], el["y"], el["w"], el["h"]
    dni, kiedy, nazwa_kal = _dni_odliczania(el, d)
    nazwa = (wartosc(el, "etykieta") or "").strip() or nazwa_kal
    znak = ikony.znak(wartosc(el, "ikona")) if wartosc(el, "ikona") and wartosc(el, "ikona") != "brak" else None
    if znak is None and wartosc(el, "data_z") == "kalendarz" and nazwa_kal and wartosc(el, "ikona") != "brak":
        znak = ikony.znak(ikona_wydarzenia(nazwa_kal))
    wyglad = wartosc(el, "wyglad_odl")
    tygodnie = bool(wartosc(el, "tygodnie"))
    if dni is None:
        f = font_tekst(16 if w >= 120 else 12)
        brak = "wybierz kalendarz" if wartosc(el, "data_z") == "kalendarz" and not wartosc(el, "encja") else \
            "brak terminu" if wartosc(el, "data_z") == "kalendarz" else "podaj datę"
        c.tekst((x0 + w // 2, y0 + h // 2), c.przytnij(brak, f, w), f, anchor="mm")
        return
    if wyglad == "wiersz":
        rozm = wartosc(el, "rozmiar")
        rozm = rozm if rozm in (12, 16, 21) else (16 if h < 30 else 21)
        f, fb = font_tekst(rozm), font_tekst(rozm, True)
        ym = y0 + h // 2
        xx = x0
        if znak:
            c.tekst((x0, ym), znak, font_ikony(rozm + 4), anchor="lm")
            xx += rozm + 10
        prawa = opis_dni(dni, tygodnie)
        sz = c.szer(prawa, fb)
        c.tekst((x0 + w, ym), prawa, fb, anchor="rm")
        c.tekst((xx, ym), c.przytnij(nazwa, fb, x0 + w - xx - sz - 8), fb, anchor="lm")
        return
    # Liczba: dni albo tygodnie; dziś/jutro słowem
    if dni == 0:
        duza, jedn = "dziś", ""
    elif tygodnie and dni >= 14:
        t = round(dni / 7)
        duza, jedn = str(t), odmiana(t, "tydzień", "tygodnie", "tygodni")
    else:
        duza, jedn = str(abs(dni)), odmiana(dni, "dzień", "dni", "dni") + (" temu" if dni < 0 else "")
    if wyglad == "liczba":
        f = _duza_liczba(c, duza, wartosc(el, "rozmiar"), w, h)
        c.tekst((x0 + w // 2, y0 + h // 2), duza, f, anchor="mm")
        return
    # Kafel: ikona i nazwa, duża liczba, pod nią „dni · czwartek”
    fg, fm = font_tekst(16, True), font_tekst(16)
    gora = y0
    if nazwa or znak:
        xx = x0
        if znak:
            c.tekst((x0, y0 + 10), znak, font_ikony(24), anchor="lm")
            xx += 30
        c.tekst((xx, y0 + 10), c.przytnij(nazwa, fg, x0 + w - xx), fg, anchor="lm")
        gora = y0 + 24
    data_txt = DNI[kiedy.weekday()] if 0 < dni <= 7 else f"{kiedy.day} {MIESIACE[kiedy.month - 1]}"
    dol_txt = " · ".join(t for t in (jedn, data_txt) if t)
    dol = y0 + h
    if h - (gora - y0) >= 60:
        c.tekst((x0 + w // 2, dol), c.przytnij(dol_txt, fm, w), fm, anchor="md")
        dol -= 20
    f = _duza_liczba(c, duza, wartosc(el, "rozmiar"), w, dol - gora)
    c.tekst((x0 + w // 2, (gora + dol) // 2), duza, f, anchor="mm")


# ── Imieniny i święta ────────────────────────────────────────────────────────
def _dzien_kartki(el: dict, d: DanePanelu) -> tuple[date, bool]:
    """Dzień do pokazania; wieczorem (od godziny jutro_od) – jutro."""
    od = wartosc(el, "jutro_od")
    jutro = od is not None and od < 24 and d.teraz.hour >= od
    return d.teraz.date() + timedelta(days=1 if jutro else 0), jutro


def _imieniny(c: Plotno, el: dict, d: DanePanelu) -> None:
    x0, y0, w, h = el["x"], el["y"], el["w"], el["h"]
    dzien, jutro = _dzien_kartki(el, d)
    rozm = wartosc(el, "rozmiar")
    rozm = rozm if rozm in (12, 16, 21) else 21
    sekcje: list[tuple[str, str, str]] = []
    if wartosc(el, "imieniny"):
        imiona = swieta.imieniny(dzien, max(1, wartosc(el, "ile") or 3))
        if imiona:
            sekcje.append(("account-heart-outline", "Jutro imieniny" if jutro else "Imieniny", ", ".join(imiona)))
    sw = swieta.swieta(dzien, wolne=bool(wartosc(el, "swieta")), inne=bool(wartosc(el, "swieta")),
                       nietypowe=bool(wartosc(el, "nietypowe")), strefa=d.teraz.tzinfo)
    if sw:
        rodzaje = {r for _, r in sw}
        ikona = "calendar-star" if "wolne" in rodzaje else "weather-sunset" if sw[0][1] == "pora" else "party-popper"
        naglowek = ("Jutro" if jutro else "Dziś") + (" – dzień wolny" if "wolne" in rodzaje else "")
        sekcje.append((ikona, naglowek, " · ".join(n for n, _ in sw)))
    y = y0
    if wartosc(el, "info"):
        dzis = d.teraz.date()
        reszta = swieta.do_konca_roku(dzis)
        info = (f"tydzień {swieta.tydzien(dzis)} · dzień {swieta.dzien_roku(dzis)} · "
                f"do końca roku {reszta} {odmiana(reszta, 'dzień', 'dni', 'dni')}")
        fi = font_tekst(16 if h >= 60 else 12)
        c.tekst((x0 + w // 2, y), c.przytnij(info, fi, w), fi, anchor="ma")
        y += (16 if h >= 60 else 12) + 8
    pelna = 16 + 4 + rozm + 8
    if (y0 + h - y) >= pelna * len(sekcje):
        # Pełny układ: ikona, nagłówek, pod nim tekst (zawinięty, gdy jest miejsce)
        fn, ft = font_tekst(16, True), font_tekst(rozm)
        for i, (ik, nag, tekst) in enumerate(sekcje):
            c.tekst((x0, y + 2), ikony.znak(ik) or "", font_ikony(28), anchor="la")
            c.tekst((x0 + 36, y + 2), c.przytnij(nag, fn, w - 36), fn)
            zostalo = sekcje[i + 1:]
            wolne = (y0 + h) - (y + 22) - pelna * len(zostalo)
            linie = c.zawin(tekst, ft, w - 36, max(1, wolne // (rozm + 4)))
            for j, l in enumerate(linie):
                c.tekst((x0 + 36, y + 22 + j * (rozm + 4)), l, ft)
            y += 22 + len(linie) * (rozm + 4) + 6
        return
    # Mało miejsca: po jednym wierszu
    rz = 16 if rozm > 16 and (y0 + h - y) < (rozm + 6) * len(sekcje) else rozm
    f = font_tekst(rz)
    for ik, nag, tekst in sekcje:
        if y + rz > y0 + h:
            break
        c.tekst((x0, y + rz // 2), ikony.znak(ik) or "", font_ikony(rz + 4), anchor="lm")
        c.tekst((x0 + rz + 10, y), c.przytnij(f"{nag}: {tekst}", f, w - rz - 10), f)
        y += rz + 6


# ── Podpowiedzi ──────────────────────────────────────────────────────────────
def lista_podpowiedzi(el: dict, d: DanePanelu) -> list[podpowiedzi.Podpowiedz]:
    pogoda = d.pogody.get(d.domyslna_pogoda or "") or d.pogoda
    otwarte = sorted(st.nazwa for st in d.stany.values()
                     if st.domena == "binary_sensor" and st.klasa in KLASY_OTWARCIA and st.stan == "on")
    return podpowiedzi.zbierz(
        d,
        pogoda=pogoda if wartosc(el, "pod_pogoda") else None,
        otwarte=otwarte if wartosc(el, "pod_otwarte") else None,
        wydarzenia=d.kalendarze.get(wartosc(el, "encja") or "", []),
        wolne=bool(wartosc(el, "pod_wolne")),
        slabe=lista_baterii({"typ": "baterie", "ponizej": wartosc(el, "prog")}, d) if wartosc(el, "pod_baterie") else [],
    )


def _podpowiedzi(c: Plotno, el: dict, d: DanePanelu) -> None:
    x0, y0, w, h = el["x"], el["y"], el["w"], el["h"]
    rozm = wartosc(el, "rozmiar")
    rozm = 12 if rozm <= 12 else 16 if rozm <= 16 else 21
    f, y = font_tekst(rozm), y0
    if naglowek := (wartosc(el, "etykieta") or "").strip():
        fn = font_tekst(rozm, True)
        c.tekst((x0, y), c.przytnij(naglowek, fn, w), fn)
        y += rozm + 7
    lista = lista_podpowiedzi(el, d)
    if not lista:
        # Spokojny dzień – to też jest informacja
        tekst, znak = "Wszystko w porządku", ikony.znak("check-circle-outline") or ""
        xs = x0 + max(0, (w - c.szer(tekst, f) - rozm - 12) // 2)
        c.tekst((xs, (y + y0 + h) // 2), znak, font_ikony(rozm + 6), anchor="lm")
        c.tekst((xs + rozm + 12, (y + y0 + h) // 2), c.przytnij(tekst, f, w - rozm - 12), f, anchor="lm")
        return
    linia, odstep = rozm + 3, 5
    miejsc = max(1, (y0 + h - y + odstep) // (linia + odstep))
    lista = lista[: min(miejsc, wartosc(el, "ile") or miejsc)]
    wolne = (y0 + h - y + odstep) - len(lista) * (linia + odstep)
    for p in lista:
        # Długa podpowiedź dostaje drugi wiersz, jeśli po wypisaniu wszystkich zostaje miejsce
        linie = c.zawin(p.tekst, f, w - rozm - 12, 2 if wolne >= linia else 1)
        wolne -= (len(linie) - 1) * linia
        c.tekst((x0 + (rozm + 6) // 2, y + rozm // 2 + 1), ikony.znak(p.ikona) or "", font_ikony(rozm + 6), anchor="mm")
        for l in linie:
            c.tekst((x0 + rozm + 12, y), l, f)
            y += linia
        y += odstep


# ── Słońce i księżyc ─────────────────────────────────────────────────────────
def _roznica_dnia(s: float) -> str:
    znak = "+" if s >= 0 else "−"
    s = abs(round(s))
    return f"{znak}{s} s" if s < 60 else f"{znak}{round(s / 60)} min"


def _luk_slonca(c: Plotno, box: tuple[int, int, int, int], t: datetime, miejsce: tuple[float, float]) -> None:
    """Droga Słońca nad horyzontem: przebyta część ciągła, reszta kropkowana; po zachodzie – jutro."""
    x0, y0, w, h = box
    dzien = t.date()
    wschod, zachod, dl = niebo.dzien_slonca(dzien, *miejsce, t.tzinfo)
    jutro = zachod is not None and t > zachod
    if jutro:
        dzien += timedelta(days=1)
        wschod, zachod, dl = niebo.dzien_slonca(dzien, *miejsce, t.tzinfo)
    f12, f16 = font_tekst(12), font_tekst(16, True)
    if wschod is None or zachod is None:
        c.tekst((x0 + w // 2, y0 + h // 2), "dzień polarny" if dl else "noc polarna", f16, anchor="mm")
        return
    yh = y0 + h - 22                                   # horyzont; pod nim godziny
    rx, ry = max(10, (w - 24) // 2), max(8, yh - y0 - 10)
    cx = x0 + w // 2

    def punkt(p: float) -> tuple[int, int]:
        a = math.pi * (1 - p)
        return round(cx + rx * math.cos(a)), round(yh - ry * math.sin(a))

    postep = (t - wschod) / (zachod - wschod)
    if postep > 0:
        c.d.line([punkt(postep * i / 60) for i in range(61)], fill=BLACK, width=3)
    n = max(12, (rx + ry) // 5)
    for i in range(n + 1):
        if i / n > postep:
            x, y = punkt(i / n)
            c.d.rectangle((x, y, x + 1, y + 1), fill=BLACK)
    c.linia(x0, yh, x0 + w - 1, yh)
    if postep >= 0:
        x, y = punkt(postep)
        c.d.ellipse((x - 9, y - 9, x + 9, y + 9), fill=WHITE)
        c.d.ellipse((x - 6, y - 6, x + 6, y + 6), fill=BLACK)
        c.linia(x0, yh, x0 + w - 1, yh)
    # Środek łuku: długość dnia i zmiana od wczoraj
    minuty = round(dl / 60)
    _, _, wczoraj = niebo.dzien_slonca(dzien - timedelta(days=1), *miejsce, t.tzinfo)
    tekst = f"{minuty // 60} h {minuty % 60:02d} min"
    if ry >= 44:
        c.tekst((cx, yh - 38), c.przytnij(("jutro " if jutro else "") + tekst, f16, w - 40), f16, anchor="ma")
        c.tekst((cx, yh - 18), c.przytnij(f"{_roznica_dnia(dl - wczoraj)} od {'dziś' if jutro else 'wczoraj'}", f12, w - 40),
                f12, anchor="ma")
    elif ry >= 24:
        c.tekst((cx, yh - 16), c.przytnij(tekst, f12, w - 40), f12, anchor="ma")
    # Godziny pod końcami łuku
    fi, ym = font_ikony(18), yh + 12
    c.tekst((x0, ym), ikony.znak("weather-sunset-up") or "", fi, anchor="lm")
    c.tekst((x0 + 22, ym), f"{wschod:%H:%M}", f16, anchor="lm")
    c.tekst((x0 + w, ym), f"{zachod:%H:%M}", f16, anchor="rm")
    c.tekst((x0 + w - c.szer("00:00", f16) - 4, ym), ikony.znak("weather-sunset-down") or "", fi, anchor="rm")


def _tarcza_ksiezyca(c: Plotno, cx: int, cy: int, r: int, kat: float, poludnie: bool, negatyw: bool) -> None:
    """Tarcza z terminatorem: cień czarny, oświetlona część biała z „morzami” z kropek."""
    px = c.img.load()
    # Kafelek z czarnym tłem jest na końcu odwracany – tarcza musi być wtedy narysowana odwrotnie
    cien, swiatlo = (_kolor_bialy(c), BLACK) if negatyw else (BLACK, _kolor_bialy(c))
    morza = ((-0.30, -0.35, 0.30), (0.28, -0.38, 0.20), (0.42, -0.05, 0.18), (-0.45, 0.12, 0.24), (0.05, 0.42, 0.14))
    for dy in range(-r, r + 1):
        pol = math.sqrt(r * r - dy * dy)
        granica = pol * math.cos(math.radians(kat))
        for dx in range(-int(pol), int(pol) + 1):
            x, y = cx + dx, cy + dy
            if not (0 <= x < c.img.width and 0 <= y < c.img.height):
                continue
            u = -dx if poludnie else dx                # na półkuli południowej obraz jest odwrócony
            jasno = u > granica if kat <= 180 else u < -granica
            v = -dy if poludnie else dy
            morze = any((u / r - a) ** 2 + (v / r - b) ** 2 < q * q for a, b, q in morza)
            px[x, y] = cien if not jasno or (morze and x % 2 == 0 and y % 2 == 0) else swiatlo
    c.d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=BLACK)


def _ksiezyc(c: Plotno, box: tuple[int, int, int, int], t: datetime, miejsce: tuple[float, float] | None,
             negatyw: bool) -> None:
    x0, y0, w, h = box
    faza, nastepna, kiedy = niebo.ksiezyc(t.date(), t.tzinfo)
    f12, f16 = font_tekst(12), font_tekst(16, True)
    cx = x0 + w // 2
    podpisy = 0 if h < 60 else 38
    r = max(8, min(w // 2 - 2, (h - podpisy - 2) // 2, 60))
    _tarcza_ksiezyca(c, cx, y0 + r + 1, r, niebo.elongacja(t), bool(miejsce and miejsce[0] < 0), negatyw)
    if podpisy:
        y = y0 + 2 * r + 6
        opis = f"{faza} {round(niebo.oswietlenie(t) * 100)}%" if faza in ("przybywa", "ubywa") else faza
        f = f16 if c.szer(opis, f16) <= w else font_tekst(12, True)
        c.tekst((cx, y), c.przytnij(opis, f, w), f, anchor="ma")
        c.tekst((cx, y + 19), c.przytnij(f"{nastepna} {opis_dni((kiedy - t.date()).days)}", f12, w), f12, anchor="ma")


def _niebo(c: Plotno, el: dict, d: DanePanelu) -> None:
    x0, y0, w, h = el["x"], el["y"], el["w"], el["h"]
    t = d.teraz if d.teraz.tzinfo else d.teraz.astimezone()
    slonce, ksiezyc = bool(wartosc(el, "pokaz_slonce")), bool(wartosc(el, "pokaz_ksiezyc"))
    negatyw = wartosc(el, "tlo") == "czarne"
    if slonce and d.miejsce is None:
        c.tekst((x0 + w // 2, y0 + h // 2), "brak położenia domu w HA", font_tekst(12), anchor="mm")
        return
    if slonce and ksiezyc and w >= 220:
        kol = min(130, w // 3)
        _luk_slonca(c, (x0, y0, w - kol - 14, h), t, d.miejsce)
        _ksiezyc(c, (x0 + w - kol, y0, kol, h), t, d.miejsce, negatyw)
    elif slonce and ksiezyc and h >= 170:
        _luk_slonca(c, (x0, y0, w, h // 2 - 4), t, d.miejsce)
        _ksiezyc(c, (x0, y0 + h // 2 + 4, w, h - h // 2 - 4), t, d.miejsce, negatyw)
    elif slonce:
        _luk_slonca(c, (x0, y0, w, h), t, d.miejsce)
    elif ksiezyc:
        _ksiezyc(c, (x0, y0, w, h), t, d.miejsce, negatyw)


RYSUJ: dict[str, Callable[[Plotno, dict, DanePanelu], None]] = {
    "tekst": _tekst, "encja": _encja, "pasek": _pasek, "baterie": lambda c, el, d: _z_tlem(c, el, d, _baterie),
    "czas": _czas, "pogoda": lambda c, el, d: _z_tlem(c, el, d, _pogoda),
    "zadania": lambda c, el, d: _z_tlem(c, el, d, _zadania),
    "kalendarz": lambda c, el, d: _z_tlem(c, el, d, _kalendarz),
    "odjazdy": lambda c, el, d: _z_tlem(c, el, d, _odjazdy),
    "odliczanie": _odliczanie, "imieniny": lambda c, el, d: _z_tlem(c, el, d, _imieniny),
    "podpowiedzi": lambda c, el, d: _z_tlem(c, el, d, _podpowiedzi),
    "slonce": lambda c, el, d: _z_tlem(c, el, d, _niebo),
    "zdjecie": _zdjecie, "ikona": _ikona, "linia": _linia, "prostokat": _prostokat, "wifi": _wifi, "kropki": _kropki,
}


def _z_pogrubieniem(rysuj: Callable[[Plotno, dict, DanePanelu], None]) -> Callable[[Plotno, dict, DanePanelu], None]:
    def rysuj_grubo(c: Plotno, el: dict, d: DanePanelu) -> None:
        c.gruby = el.get("typ") != "encja" and bool(wartosc(el, "gruby"))
        try:
            rysuj(c, el, d)
        finally:
            c.gruby = False

    return rysuj_grubo


# Tekst i zegar same wybierają grubość; encja ma osobno grubość wartości i nazwy
for _typ in ("encja", "pasek", "baterie", "pogoda", "zadania", "kalendarz", "odjazdy", "odliczanie", "imieniny",
             "podpowiedzi", "slonce"):
    RYSUJ[_typ] = _z_pogrubieniem(RYSUJ[_typ])


def rysuj_uklad(c: Plotno, strona: dict, d: DanePanelu) -> None:
    for el in strona.get("elementy", []):
        rysuj = RYSUJ.get(el.get("typ", ""))
        if rysuj is None or not widoczny(el, d.stany):
            continue
        try:
            rysuj(c, el, d)
        except Exception:  # noqa: BLE001 – jeden zepsuty element nie może zablokować ekranu
            box = (el["x"], el["y"], el["x"] + el["w"] - 1, el["y"] + el["h"] - 1)
            c.d.rectangle(box, outline=BLACK)
            c.d.line(box, fill=BLACK)
