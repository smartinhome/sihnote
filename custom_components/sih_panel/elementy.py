"""Rysowanie stron z edytora: każdy element w swojej ramce (x, y, w, h).

Bez Home Assistant – stany encji przychodzą w DanePanelu (render.StanEncji),
więc ten sam kod rysuje panel, podgląd w HA i lokalny podgląd edytora.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, timedelta

from PIL import Image, ImageChops, ImageDraw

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
    Wydarzenie,
    font_dla,
    font_ikony,
    font_tekst,
    opis_pogody,
    poziom_wifi,
    stopnie,
)
from .uklad import klucz_wykresu, wartosc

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
    tekst = d.teksty.get(el.get("id", ""), str(wartosc(el, "tekst") or "")).replace("{podpis}", d.podpis)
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


def _encja(c: Plotno, el: dict, d: DanePanelu) -> None:
    tlo = wartosc(el, "tlo") or "brak"
    promien = min(wartosc(el, "promien") or 0, el["w"] // 2, el["h"] // 2) if tlo != "brak" else 0
    if tlo == "brak":
        _encja_rysuj(c, el, d)
    else:
        # Kafelek: treść z marginesem wewnątrz ramki albo czarnego tła
        g = wartosc(el, "grubosc") if tlo == "ramka" else 0
        m = max(5, promien // 2 + 2) + g
        wnetrze = {**el, "x": el["x"] + m, "y": el["y"] + max(3, m - 2), "w": el["w"] - 2 * m, "h": el["h"] - 2 * max(3, m - 2)}
        if wnetrze["w"] > 8 and wnetrze["h"] > 8:
            _encja_rysuj(c, wnetrze, d)
        if tlo == "czarne":
            _odwroc(c, el, promien)
        else:
            c.d.rounded_rectangle((el["x"], el["y"], el["x"] + el["w"] - 1, el["y"] + el["h"] - 1),
                                  radius=promien, outline=BLACK, width=g)
    st = d.stany.get(wartosc(el, "encja") or "")
    if wartosc(el, "negacja_alert") and (alert_aktywny(st) or (st and ostrzezenie_pl(st.atrybuty) and st.stan == "on")):
        # Alert: cały element odwrócony, żeby był widoczny z daleka
        _odwroc(c, el, promien)


def _encja_rysuj(c: Plotno, el: dict, d: DanePanelu) -> None:
    st = d.stany.get(wartosc(el, "encja") or "")
    v, j = wartosc_encji(st, el)
    tekst_w = _z_jednostka(v, j)
    znak = ikona_encji(st, el)
    rozm, gruby, wyr, styl = wartosc(el, "rozmiar"), wartosc(el, "gruby"), wartosc(el, "wyrownanie"), wartosc(el, "styl")
    etykieta = wartosc(el, "etykieta") or (st.nazwa if st else wartosc(el, "encja") or "")
    f = font_dla(rozm, gruby)
    x0, y0, w, h = el["x"], el["y"], el["w"], el["h"]
    ym = _srodek_y(el)

    if styl == "wykres":
        _encja_wykres(c, el, d, st, tekst_w, znak, etykieta, f)
        return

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
        tekst_w = c.przytnij(tekst_w, f, x0 + w - xx)     # długa wartość nie wchodzi na sąsiadów
        szer_w = c.szer(tekst_w, f)
        c.tekst((x0 + w, ym), tekst_w, f, anchor="rm")
        miejsce = x0 + w - szer_w - 8 - xx
        if miejsce > 10:
            c.tekst((xx, ym), c.przytnij(etykieta, f_et, miejsce), f_et, anchor="lm")
        return
    # styl „wartosc”: sama wartość (z ikoną po lewej)
    x, a = _x({**el, "x": xx, "w": x0 + w - xx}, wyr)
    c.tekst((x, ym), c.przytnij(tekst_w, f, x0 + w - xx), f, anchor=a + "m")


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
    box = c.d.textbbox((xx, yv), tekst_w, font=f, anchor="la")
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


# ── Kalendarz ────────────────────────────────────────────────────────────────
DNI_KR = ["pn", "wt", "śr", "cz", "pt", "sb", "nd"]
DNI_SIATKA = ["Pn", "Wt", "Śr", "Cz", "Pt", "So", "Nd"]


def za_ile(dni: int) -> str:
    if dni <= 0:
        return "dziś"
    if dni == 1:
        return "jutro"
    return f"za {dni} dni"


def _wydarzenia(el: dict, d: DanePanelu) -> list[Wydarzenie]:
    """Wydarzenia kalendarza od dziś (trwające też), po filtrze słów, w kolejności dat."""
    dzis = d.teraz.date()
    slowa = [s.strip().lower() for s in (wartosc(el, "filtr") or "").split(",") if s.strip()]
    wynik = []
    for w in d.kalendarze.get(wartosc(el, "encja") or "", []):
        if w.koniec <= dzis and not (w.godzina and w.start == dzis):
            continue
        if slowa and not any(s in w.tytul.lower() for s in slowa):
            continue
        wynik.append(w)
    return sorted(wynik, key=lambda w: (w.start, w.godzina or ""))


def _kalendarz(c: Plotno, el: dict, d: DanePanelu) -> None:
    widok = wartosc(el, "widok")
    if widok == "miesiac":
        _kalendarz_miesiac(c, el, d)
        return
    rozm = wartosc(el, "rozmiar")
    rozm = 12 if rozm <= 12 else 16 if rozm <= 16 else 21
    f, fg = font_tekst(rozm), font_tekst(rozm, True)
    krok = rozm + 4
    ile = max(1, el["h"] // krok)
    x0, y0, w = el["x"], el["y"], el["w"]
    if not wartosc(el, "encja"):
        c.tekst((x0, y0 + 2), c.przytnij("wybierz kalendarz", f, w), f)
        return
    dzis = d.teraz.date()
    wydarzenia = _wydarzenia(el, d)
    if widok == "dni":
        # Najbliższy termin każdego rodzaju (np. „Plastik … za 3 dni”)
        pierwsze: dict[str, Wydarzenie] = {}
        for z in wydarzenia:
            pierwsze.setdefault(z.tytul.strip().lower(), z)
        wiersze = [(z.tytul, za_ile((z.start - dzis).days)) for z in pierwsze.values()]
    else:
        wiersze = []
        for z in wydarzenia:
            dni = (z.start - dzis).days
            kiedy = "dziś" if dni <= 0 else "jutro" if dni == 1 else f"{DNI_KR[z.start.weekday()]} {z.start.day}.{z.start.month:02d}"
            wiersze.append((z.tytul if not z.godzina else f"{z.godzina} {z.tytul}", kiedy))
    if not wiersze:
        c.tekst((x0, y0 + 2), c.przytnij("brak terminów", f, w), f)
        return
    for i, (tytul, kiedy) in enumerate(wiersze[:ile]):
        y = y0 + 2 + i * krok
        if widok == "dni":
            prawa = c.szer(kiedy, fg)
            c.tekst((x0 + w, y), kiedy, fg, anchor="ra")
            c.tekst((x0, y), c.przytnij(tytul, f, w - prawa - 8), f)
        else:
            kol = c.szer("śr 30.12", fg) + 8
            c.tekst((x0, y), kiedy, fg)
            c.tekst((x0 + kol, y), c.przytnij(tytul, f, w - kol), f)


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
    for z in _wydarzenia(el, d) + [
        w for w in d.kalendarze.get(wartosc(el, "encja") or "", []) if w.start < dzis
    ]:
        slowa = [s.strip().lower() for s in (wartosc(el, "filtr") or "").split(",") if s.strip()]
        if slowa and not any(s in z.tytul.lower() for s in slowa):
            continue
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


RYSUJ: dict[str, Callable[[Plotno, dict, DanePanelu], None]] = {
    "tekst": _tekst, "encja": _encja, "czas": _czas, "pogoda": _pogoda, "zadania": _zadania, "kalendarz": _kalendarz,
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
