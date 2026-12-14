"""Rysowanie stron z edytora: każdy element w swojej ramce (x, y, w, h).

Bez Home Assistant – stany encji przychodzą w DanePanelu (render.StanEncji),
więc ten sam kod rysuje panel, podgląd w HA i lokalny podgląd edytora.
"""

from __future__ import annotations

from collections.abc import Callable

from . import ikony
from .render import (
    BLACK,
    DNI,
    IKONA,
    IKONA_BRAK,
    MIESIACE,
    MIESIACE_M,
    WHITE,
    DanePanelu,
    Plotno,
    Pogoda,
    StanEncji,
    font_dla,
    font_ikony,
    font_tekst,
    opis_pogody,
    poziom_wifi,
    stopnie,
)
from .uklad import wartosc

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
}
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
    if atrybut:
        v = st.atrybuty.get(atrybut)
        if v is None:
            return "—", ""
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            return _liczba(float(v), precyzja), ""
        return str(v), ""
    stan = st.stan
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


def ikona_encji(st: StanEncji | None, el: dict) -> str | None:
    wybor = (wartosc(el, "ikona") or "").strip()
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
    tekst = str(wartosc(el, "tekst") or "").replace("{podpis}", d.podpis)
    margines = 4 if wartosc(el, "odwrocony") else 0
    x, a = _x({**el, "x": el["x"] + margines, "w": el["w"] - 2 * margines}, wyr)
    c.tekst((x, _srodek_y(el)), c.przytnij(tekst, f, el["w"] - 2 * margines), f, anchor=a + "m", fill=kolor)


def _encja(c: Plotno, el: dict, d: DanePanelu) -> None:
    st = d.stany.get(wartosc(el, "encja") or "")
    v, j = wartosc_encji(st, el)
    tekst_w = _z_jednostka(v, j)
    znak = ikona_encji(st, el)
    rozm, gruby, wyr, styl = wartosc(el, "rozmiar"), wartosc(el, "gruby"), wartosc(el, "wyrownanie"), wartosc(el, "styl")
    etykieta = wartosc(el, "etykieta") or (st.nazwa if st else wartosc(el, "encja") or "")
    f = font_dla(rozm, gruby)
    x0, y0, w, h = el["x"], el["y"], el["w"], el["h"]
    ym = _srodek_y(el)

    if styl == "kafel":
        f_et = font_tekst(16 if h >= 56 else 12)
        rz_et = 16 if h >= 56 else 12
        y_et = y0 + rz_et // 2 + 2
        xx = x0
        if znak:
            c.tekst((x0, y_et), znak, font_ikony(rz_et + 4), anchor="lm")
            xx += rz_et + 8
        c.tekst((xx, y_et), c.przytnij(etykieta, f_et, x0 + w - xx), f_et, anchor="lm")
        dol = {**el, "y": y0 + rz_et + 4, "h": h - rz_et - 4}
        x, a = _x(dol, wyr)
        c.tekst((x, _srodek_y(dol)), c.przytnij(tekst_w, f, w), f, anchor=a + "m")
        return

    xx = x0
    if znak:
        px = _ikona_px(rozm)
        c.tekst((x0, ym), znak, font_ikony(px), anchor="lm")
        xx += px + 4
    if styl == "wiersz":
        f_et = font_dla(rozm, False)
        szer_w = c.szer(tekst_w, f)
        c.tekst((x0 + w, ym), tekst_w, f, anchor="rm")
        miejsce = x0 + w - szer_w - 8 - xx
        if miejsce > 10:
            c.tekst((xx, ym), c.przytnij(etykieta, f_et, miejsce), f_et, anchor="lm")
        return
    # styl „wartosc”: sama wartość (z ikoną po lewej)
    x, a = _x({**el, "x": xx, "w": x0 + w - xx}, wyr)
    c.tekst((x, ym), c.przytnij(tekst_w, f, x0 + w - xx), f, anchor=a + "m")


def formatuj_czas(fmt: str, d: DanePanelu) -> str:
    t = d.teraz
    zam = {
        "{HH}": f"{t.hour:02d}", "{H}": str(t.hour), "{MM}": f"{t.minute:02d}",
        "{DD}": f"{t.day:02d}", "{D}": str(t.day), "{MC}": f"{t.month:02d}", "{RRRR}": str(t.year),
        "{dzien}": DNI[t.weekday()], "{miesiaca}": MIESIACE[t.month - 1], "{miesiac}": MIESIACE_M[t.month - 1],
    }
    for k, v in zam.items():
        fmt = fmt.replace(k, v)
    return fmt


def _czas(c: Plotno, el: dict, d: DanePanelu) -> None:
    f = font_dla(wartosc(el, "rozmiar"), wartosc(el, "gruby"))
    x, a = _x(el, wartosc(el, "wyrownanie"))
    tekst = formatuj_czas(wartosc(el, "format") or "{HH}:{MM}", d)
    c.tekst((x, _srodek_y(el)), c.przytnij(tekst, f, el["w"]), f, anchor=a + "m")


def _pogoda(c: Plotno, el: dict, d: DanePanelu) -> None:
    encja = wartosc(el, "encja") or d.domyslna_pogoda or ""
    p = d.pogody.get(encja) or (d.pogoda if not wartosc(el, "encja") else Pogoda())
    x0, y0, w, h = el["x"], el["y"], el["w"], el["h"]
    ikona_px = max(20, min(44, h - 30))
    c.tekst((x0 + 2, y0 + 2), IKONA.get(p.stan or "", IKONA_BRAK), font_ikony(ikona_px))
    f_txt = font_tekst(16)
    tx = x0 + ikona_px + 8
    max_linii = max(1, (h - 24) // 17)
    for i, linia in enumerate(c.zawin(opis_pogody(p), f_txt, x0 + w - tx, max_linii)):
        c.tekst((tx, y0 + 4 + i * 17), linia, f_txt)
    zakres = f"dziś {stopnie(p.dzis_min)}/{stopnie(p.dzis_max)}"
    if p.temp is not None:
        zakres = f"{stopnie(p.temp)} · {zakres}"
    f_z = font_tekst(16, True)
    c.tekst((x0 + w // 2, y0 + h - 20), c.przytnij(zakres, f_z, w), f_z, anchor="ma")


def _zadania(c: Plotno, el: dict, d: DanePanelu) -> None:
    encja = wartosc(el, "encja") or d.domyslne_zadania or ""
    zadania = d.listy.get(encja, d.zadania if not wartosc(el, "encja") else [])
    rozm = 12 if wartosc(el, "rozmiar") <= 12 else 16
    f = font_tekst(rozm)
    krok = rozm + 4
    ile = max(1, el["h"] // krok)
    for i, z in enumerate((zadania or ["Brak zadań"])[:ile]):
        c.tekst((el["x"], el["y"] + 4 + i * krok), c.przytnij(f"· {z}", f, el["w"]), f)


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
    if w >= h:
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


RYSUJ: dict[str, Callable[[Plotno, dict, DanePanelu], None]] = {
    "tekst": _tekst, "encja": _encja, "czas": _czas, "pogoda": _pogoda, "zadania": _zadania,
    "ikona": _ikona, "linia": _linia, "prostokat": _prostokat, "wifi": _wifi, "kropki": _kropki,
}


def rysuj_uklad(c: Plotno, strona: dict, d: DanePanelu) -> None:
    for el in strona.get("elementy", []):
        rysuj = RYSUJ.get(el.get("typ", ""))
        if rysuj is None:
            continue
        try:
            rysuj(c, el, d)
        except Exception:  # noqa: BLE001 – jeden zepsuty element nie może zablokować ekranu
            box = (el["x"], el["y"], el["x"] + el["w"] - 1, el["y"] + el["h"] - 1)
            c.d.rectangle(box, outline=BLACK)
            c.d.line(box, fill=BLACK)
