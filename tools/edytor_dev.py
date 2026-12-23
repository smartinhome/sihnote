"""Lokalny podgląd edytora stron (bez Home Assistant).

Serwuje frontend/sih-panel-editor.js i udaje websocket HA przez HTTP POST /ws,
korzystając z tego samego kodu rysowania co integracja. Stany encji są
przykładowe (STANY niżej).

    python tools/edytor_dev.py [port]     → http://127.0.0.1:8766/
"""

from __future__ import annotations

import base64
import copy
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib
import json
import math
import mimetypes
import os
from pathlib import Path
import sys
import tempfile
import types

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "custom_components" / "sih_panel"
pkg = types.ModuleType("sp")
pkg.__path__ = [str(PKG)]
sys.modules["sp"] = pkg
render = importlib.import_module("sp.render")
pages = importlib.import_module("sp.pages")
uklad = importlib.import_module("sp.uklad")
ikony = importlib.import_module("sp.ikony")
zdjecia = importlib.import_module("sp.zdjecia")
odjazdy = importlib.import_module("sp.odjazdy")
import voluptuous as vol  # noqa: E402

S = render.StanEncji
STANY: dict[str, S] = {
    "sensor.salon_temperatura": S("21.46", "Salon temperatura", "°C", "temperature", domena="sensor", precyzja=1),
    "sensor.salon_wilgotnosc": S("48.2", "Salon wilgotność", "%", "humidity", domena="sensor", precyzja=0),
    "sensor.dwor_temperatura": S("-3.2", "Na dworze", "°C", "temperature", domena="sensor", precyzja=1),
    "sensor.moc_dom": S("1234.5", "Moc dom", "W", "power", domena="sensor", precyzja=0),
    "sensor.energia_dzis": S("7.83", "Energia dziś", "kWh", "energy", domena="sensor", precyzja=2),
    "binary_sensor.drzwi_wejsciowe": S("off", "Drzwi wejściowe", klasa="door", domena="binary_sensor"),
    "binary_sensor.okno_kuchnia": S("on", "Okno kuchnia", klasa="window", domena="binary_sensor"),
    "light.kuchnia": S("on", "Kuchnia", domena="light", atrybuty={"brightness": 180}),
    "switch.pompa": S("off", "Pompa", domena="switch"),
    "person.maciek": S("home", "Maciek", domena="person"),
    "weather.forecast_dom": S("cloudy", "Prognoza dom", domena="weather", atrybuty={"temperature": 2.4, "humidity": 87}),
    "todo.lista_zakupow": S("3", "Lista zakupów", domena="todo"),
    "sensor.magazyn_soc": S("82", "Magazyn energii SOC", "%", "battery", domena="sensor"),
    "sensor.magazyn_moc": S("1250", "Magazyn moc ładowania", "W", "power", domena="sensor"),
    "sensor.termometr_balkon_bateria": S("12", "Termometr balkon Bateria", "%", "battery", domena="sensor"),
    "sensor.termometr_salon_bateria": S("87", "Termometr salon Battery", "%", "battery", domena="sensor"),
    "sensor.czujnik_drzwi_bateria": S("45", "Czujnik drzwi bateria", "%", "battery", domena="sensor"),
    "sensor.zalanie_lazienka_bateria": S("18", "Czujnik zalania łazienka", "%", "battery", domena="sensor"),
    "calendar.wywoz_smieci": S("off", "Wywóz śmieci", domena="calendar"),
    "calendar.rodzinny": S("off", "Rodzinny", domena="calendar"),
    "binary_sensor.meteoalarm": S("on", "meteoalarm", klasa="safety", domena="binary_sensor", atrybuty={
        "event": "Yellow snow-ice warning", "severity": "Moderate", "urgency": "Expected",
        "awareness_level": "2; yellow; Moderate", "awareness_type": "2; snow-ice",
        "headline": "Yellow Freezing precipitation warning for Poland - Podkarpackie Province Mielecki County"}),
}
for _i, _s in enumerate(STANY.values()):
    _s.zmieniono = datetime.now().astimezone() - timedelta(minutes=7 + 170 * _i)


def _odjazdy(przystanek: str, kursy: tuple) -> S:
    """Encja jak z integracji Polish Transport: (linia, kierunek, za ile minut, opóźnienie albo None = z rozkładu)."""
    t = datetime.now().astimezone().replace(second=0, microsecond=0)
    lista = [{"route": l, "headsign": k, "estimated_time": (t + timedelta(minutes=za)).isoformat(),
              "theoretical_time": (t + timedelta(minutes=za - (op or 0))).isoformat(), "delay_seconds": (op or 0) * 60,
              "realtime": op is not None, "vehicle_type": "bus", "vehicle_code": f"3:{230 + za}" if op is not None else None,
              "wheelchair_accessible": za % 2 == 0, "cancelled": za == 95} for l, k, za, op in kursy]
    return S(lista[0]["estimated_time"], f"{przystanek} Odjazdy", domena="sensor", ikona="mdi:bus-multiple", atrybuty={
        "stop_name": przystanek, "last_update": t.isoformat(), "departures": lista,
        "alerts": [{"title": "Linia 21 od 2 stycznia jeździ objazdem przez ul. Sienkiewicza", "lines": ["21"]}]})


STANY["sensor.wolnosci_rondo_odjazdy"] = _odjazdy("Wolności Rondo Dąbrówki 09", (
    ("2", "Sienkiewicza Stacja Paliw", 4, 0), ("3", "Sienkiewicza Stacja Paliw", 17, 3), ("21", "Niepodległości Wiadukt", 31, None),
    ("4", "Sienkiewicza Stacja Paliw", 38, -2), ("23", "Strefa Diesel-Gaz", 46, None), ("2", "Sienkiewicza Stacja Paliw", 64, None),
    ("13S", "Obrońców Pokoju", 95, None), ("21", "Niepodległości Wiadukt", 110, None), ("3", "Sienkiewicza Stacja Paliw", 125, None)))
STANY["sensor.dworzec_odjazdy"] = _odjazdy("Dworzec PKP", (("7", "Szpital", 9, None), ("2", "Cyranka", 22, 1), ("7", "Szpital", 69, None)))
ZADANIA = ["Mleko", "Chleb", "Wynieść śmieci"]


def _wywozy() -> list:
    from datetime import date, timedelta
    d0 = date.today()
    W = render.Wydarzenie
    wyn = []
    for przes, tytul in ((-6, "Bio"), (1, "Plastik"), (3, "Papier"), (6, "Zmieszane"), (8, "Bio"),
                         (15, "Plastik"), (17, "Szkło"), (20, "Zmieszane"), (29, "Plastik")):
        dz = d0 + timedelta(days=przes)
        wyn.append(W(tytul, dz, dz + timedelta(days=1)))
    wyn.append(W("Zebranie wspólnoty", d0 + timedelta(days=2), d0 + timedelta(days=3), "18:00"))
    return wyn


def _rodzinny() -> list:
    from datetime import date, timedelta
    d1 = date.today().replace(day=1)
    W = render.Wydarzenie
    return [W(t, d1 + timedelta(days=a), d1 + timedelta(days=a + n), g) for t, a, n, g in (
        ("Ferie", 8, 12, None), ("Urodziny Ani", 14, 1, None), ("Fryzjer", 4, 1, "10:00"), ("Dentysta", 14, 1, "8:15"),
        ("Basen", 13, 1, "18:30"), ("Kino", 25, 1, "18:00"), ("Mecz", 25, 1, "14:00"), ("Kolacja", 25, 1, "20:00"), ("Zebranie", 18, 1, "17:30"))]


KALENDARZE = {"calendar.wywoz_smieci": _wywozy(), "calendar.rodzinny": _rodzinny()}


def _historia(encja: str, godziny: int) -> list:
    import math
    teraz = datetime.now().timestamp()
    baza = float(STANY[encja].stan) if encja in STANY else 20.0
    n = 200
    return [(teraz - godziny * 3600 + k * godziny * 3600 / n,
             baza + 2.5 * math.sin(k / 18) + (8 if 150 < k < 165 else 0)) for k in range(n)]


def historie(strona: dict) -> dict:
    return {uklad.klucz_wykresu(e, g): _historia(e, g) for e, g in uklad.wykresy(strona)}
def _prognoza() -> tuple[list, list]:
    teraz = datetime.now().replace(minute=0, second=0, microsecond=0)
    stany = ["cloudy", "rainy", "snowy", "partlycloudy", "sunny", "snowy-rainy", "fog", "lightning-rainy"]
    dni = [render.Prognoza(czas=teraz + timedelta(days=i), stan=stany[i % 8], temp=3 - i % 4 * 2,
                           temp_min=-1 - i % 3 * 3, opady=(i * 23) % 90, ilosc=(i * 7 % 5) * 0.7, wiatr=8 + i * 4) for i in range(8)]
    godz = [render.Prognoza(czas=teraz + timedelta(hours=i), stan=stany[(i // 4) % 8], temp=2.4 + math.sin(i / 4) * 3,
                            opady=(i * 7) % 60, ilosc=max(0, (i % 9) - 5) * 0.4, wiatr=12) for i in range(48)]
    return dni, godz


POGODA = render.Pogoda(stan="cloudy", potem="rainy", temp=2.4, dzis_max=3, dzis_min=-1, wilgotnosc=87, wiatr=14.4,
                       wiatr_kierunek=230, cisnienie=1013, odczuwalna=-1.6, opady=40,
                       porywy=31, uv=1, zachmurzenie=92, zasieg=10, rosa=0.4,
                       dni=_prognoza()[0], godziny=_prognoza()[1])

stan = {"strony": uklad.waliduj([uklad.szablon_pulpit("Mielec"), uklad.strona_wbudowana("test")]), "biezaca": 0}


def aktywne() -> list[dict]:
    return [s for s in stan["strony"] if s.get("aktywna", True)] or stan["strony"][:1]


# Udawane multimedia HA (Local Media): folder z podfolderem sihnote
MEDIA = Path(os.environ.get("SIH_MEDIA") or Path(tempfile.gettempdir()) / "sih-media")
(MEDIA / "sihnote").mkdir(parents=True, exist_ok=True)
LOKALNE = "media-source://media_source/local"


def _sciezka_mediow(uri: str) -> Path:
    rel = uri.removeprefix(LOKALNE).strip("/")
    p = (MEDIA / rel).resolve()
    if MEDIA.resolve() not in (p, *p.parents):
        raise ValueError("poza folderem multimediów")
    return p


def _plik_zdjecia(uri: str) -> Path | None:
    """Plik albo (pokaz slajdów) pierwsze zdjęcie z folderu."""
    p = _sciezka_mediow(uri)
    if p.is_dir():
        pliki = sorted(c for c in p.iterdir() if c.suffix.lower() in zdjecia.ROZSZERZENIA)
        return pliki[0] if pliki else None
    return p if p.is_file() else None


def przegladaj(uri: str) -> dict:
    if not uri:
        return {"title": "Multimedia", "media_content_id": "", "can_expand": True, "children": [
            {"title": "My media", "media_class": "directory", "media_content_id": LOKALNE + "/.", "can_expand": True, "thumbnail": None}]}
    p = _sciezka_mediow(uri)
    if not p.is_dir():
        raise ValueError("Nie ma takiego folderu")
    dzieci = []
    for c in sorted(p.iterdir()):
        typ = mimetypes.guess_type(c.name)[0] or ""
        if c.is_dir() or typ.startswith("image/"):
            rel = c.relative_to(MEDIA).as_posix()
            dzieci.append({"title": c.name, "media_class": "directory" if c.is_dir() else "image", "media_content_type": typ,
                           "media_content_id": f"{LOKALNE}/{rel}", "can_expand": c.is_dir(), "thumbnail": None})
    return {"title": p.name if p != MEDIA.resolve() else "My media", "media_content_id": uri, "can_expand": True, "children": dzieci}


def dane(strona: dict) -> render.DanePanelu:
    akt = [s["id"] for s in aktywne()]
    return render.DanePanelu(
        teraz=datetime.now(), pogoda=POGODA, zadania=ZADANIA, podpis="Mielec", wifi_dbm=-61,
        strona=akt.index(strona["id"]) if strona["id"] in akt else 0, stron=len(akt),
        stany=STANY, pogody={"weather.forecast_dom": POGODA}, listy={"todo.lista_zakupow": ZADANIA},
        domyslna_pogoda="weather.forecast_dom", domyslne_zadania="todo.lista_zakupow",
        miejsce=(50.29, 21.42),
        odjazdy={e: odjazdy.z_atrybutow(STANY[e].atrybuty, datetime.now().astimezone()) for e in uklad.odjazdy(strona) if e in STANY},
        kalendarze=KALENDARZE, historie=historie(strona),
        zdjecia={z: zdjecia.wczytaj_plik(p) for z in uklad.zdjecia(strona)
                 if z.startswith(LOKALNE) and (p := _plik_zdjecia(z)) is not None},
    )


def obsluz(msg: dict) -> dict:
    if msg["type"] == "media_source/browse_media":
        return przegladaj(msg.get("media_content_id", ""))
    if msg["type"] == "media_source/resolve_media":
        return {"url": "/media/" + _sciezka_mediow(msg["media_content_id"]).relative_to(MEDIA.resolve()).as_posix(), "mime_type": "image/jpeg"}
    typ = msg["type"].removeprefix("sih_panel/")
    if typ == "lista":
        return {"panele": [{"entry_id": "dev", "tytul": "esp3c42eink (lokalnie)"}]}
    if typ == "strony":
        return {
            "strony": copy.deepcopy(stan["strony"]), "biezaca": aktywne()[stan["biezaca"] % len(aktywne())]["id"],
            "rozmiar": [render.WIDTH, render.HEIGHT], "domyslne": uklad.DOMYSLNE, "presety": uklad.PRESETY, "rozmiary": list(uklad.ROZMIARY),
            "formaty_czasu": list(uklad.FORMATY_CZASU),
            "wbudowane": [{"klucz": k, "nazwa": v} for k, v in uklad.WBUDOWANE.items()],
            "pogoda": "weather.forecast_dom", "zadania": "todo.lista_zakupow", "podpis": "Mielec",
        }
    if typ == "zapisz":
        stan["strony"] = uklad.waliduj(msg["strony"])
        stan["biezaca"] %= len(aktywne())
        return {"strony": stan["strony"], "biezaca": aktywne()[stan["biezaca"]]["id"]}
    if typ == "podglad":
        strona = uklad.waliduj([msg["strona"]])[0]
        d = dane(strona)
        if msg.get("pozycja"):
            d.strona, d.stron = msg["pozycja"][0], max(1, msg["pozycja"][1])
        return {"png": base64.b64encode(pages.renderuj(strona, d).podglad).decode()}
    if typ == "pokaz":
        akt = [s["id"] for s in aktywne()]
        stan["biezaca"] = akt.index(msg["strona"]) if msg["strona"] in akt else 0
        return {"biezaca": akt[stan["biezaca"]]}
    if typ == "ikony":
        return {"ikony": ikony.szukaj(msg["szukaj"], msg.get("limit", 60))}
    if typ == "szablon":
        n = msg["szablon"]
        s = uklad.szablon_pulpit("Mielec") if n == "pulpit" else uklad.SZABLONY[n]() if n in uklad.SZABLONY else uklad.strona_wbudowana(n) if n in uklad.WBUDOWANE else uklad.szablon_pusty()
        return {"strona": s}
    raise ValueError(f"nieznane polecenie {msg['type']}")


def stany_js() -> dict:
    wynik = {}
    for eid, s in STANY.items():
        atr = {"friendly_name": s.nazwa, **s.atrybuty}
        if s.ikona:
            atr["icon"] = s.ikona
        if s.jednostka:
            atr["unit_of_measurement"] = s.jednostka
        if s.klasa:
            atr["device_class"] = s.klasa
        wynik[eid] = {"entity_id": eid, "state": s.stan, "attributes": atr}
    return wynik


STRONA = """<!DOCTYPE html><html lang="pl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>SIH Panel – edytor (lokalnie)</title>
<style>html,body{margin:0;height:100%%;background:#fafafa}
:root{--primary-color:#03a9f4;--primary-text-color:#212121;--secondary-text-color:#727272;--divider-color:#e0e0e0;
--card-background-color:#fff;--primary-background-color:#fafafa;--secondary-background-color:#eee;--error-color:#db4437}
:root.ciemny{color-scheme:dark;--primary-text-color:#e1e1e1;--secondary-text-color:#9b9b9b;--divider-color:rgba(225,225,225,.12);
--card-background-color:#1c1c1c;--primary-background-color:#111;--secondary-background-color:#282828}
@font-face{font-family:MDI;src:url(/mdi.ttf)}</style>
<script>
// ?ciemny – ciemny motyw HA; ikony z tej samej czcionki MDI, której używa integracja
document.documentElement.classList.toggle("ciemny", location.search.includes("ciemny"));
const MDI = %s;
customElements.define("ha-icon", class extends HTMLElement {
  static observedAttributes = ["icon"];
  set icon(v) { this.setAttribute("icon", v || ""); }
  attributeChangedCallback() { this._rysuj(); }
  connectedCallback() { this._rysuj(); }
  _rysuj() {
    if (!this._s) { this._s = document.createElement("span"); this._s.style.cssText = "font:var(--mdc-icon-size,24px)/1 MDI;width:1em;height:1em"; this.attachShadow({ mode: "open" }).append(this._s); }
    const n = (this.getAttribute("icon") || "").replace("mdi:", "");
    if (n && !MDI[n]) console.error("nie ma ikony", n);
    this._s.textContent = MDI[n] || "";
  }
});
</script>
<script type="module" src="/sih-panel-editor.js"></script></head>
<body><sih-panel-editor style="height:100vh"></sih-panel-editor>
<script type="module">
const el = document.querySelector("sih-panel-editor");
await customElements.whenDefined("sih-panel-editor");
el.hass = {
  states: %s,
  areas: { salon: { name: "Salon" }, kuchnia: { name: "Kuchnia" } },
  entities: { "sensor.salon_temperatura": { area_id: "salon" }, "sensor.salon_wilgotnosc": { area_id: "salon" }, "light.kuchnia": { area_id: "kuchnia" } },
  fetchWithAuth: (u, o) => fetch(u, o),
  async callWS(msg) {
    const r = await fetch("/ws", { method: "POST", body: JSON.stringify(msg) });
    const j = await r.json();
    if (!r.ok) throw { code: "blad", message: j.blad };
    return j;
  },
};
window.edytor = el;
</script></body></html>"""


class Obsluga(BaseHTTPRequestHandler):
    def _wyslij(self, kod: int, typ: str, tresc: bytes) -> None:
        self.send_response(kod)
        self.send_header("Content-Type", typ)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(tresc)

    def do_GET(self) -> None:  # noqa: N802
        if self.path.split("?")[0] in ("/", "/index.html"):
            self._wyslij(200, "text/html; charset=utf-8", (STRONA % (json.dumps(ikony.mapa()), json.dumps(stany_js(), ensure_ascii=False))).encode())
        elif self.path == "/mdi.ttf":
            self._wyslij(200, "font/ttf", (render.FONTS / "materialdesignicons-webfont.ttf").read_bytes())
        elif self.path.startswith("/media/"):
            from urllib.parse import unquote
            p = _sciezka_mediow(LOKALNE + "/" + unquote(self.path.split("?")[0][7:]))
            if p.is_file():
                self._wyslij(200, mimetypes.guess_type(p.name)[0] or "application/octet-stream", p.read_bytes())
            else:
                self._wyslij(404, "text/plain", b"brak")
        elif self.path.split("?")[0] == "/sih-panel-editor.js":
            self._wyslij(200, "text/javascript; charset=utf-8", (PKG / "frontend" / "sih-panel-editor.js").read_bytes())
        else:
            self._wyslij(404, "text/plain", b"brak")

    def _wgraj(self) -> None:
        """Jak /api/media_source/local_source/upload w HA: multipart media_content_id + file."""
        from email.parser import BytesParser
        from email.policy import default

        tresc = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        m = BytesParser(policy=default).parsebytes(
            b"Content-Type: " + self.headers["Content-Type"].encode() + b"\r\n\r\n" + tresc)
        pola = {c.get_param("name", header="content-disposition"): c for c in m.iter_parts()}
        folder = pola["media_content_id"].get_content().strip()
        plik = pola["file"]
        if not (plik.get_content_type() or "").startswith("image/"):
            self._wyslij(400, "application/json", b'{"message":"Only images"}')
            return
        nazwa = Path(plik.get_filename()).name
        (_sciezka_mediow(folder) / nazwa).write_bytes(plik.get_payload(decode=True))
        self._wyslij(200, "application/json", json.dumps({"media_content_id": f"{folder}/{nazwa}"}).encode())

    def do_POST(self) -> None:  # noqa: N802
        if self.path == "/api/media_source/local_source/upload":
            self._wgraj()
            return
        msg = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
        try:
            wynik = obsluz(msg)
            self._wyslij(200, "application/json", json.dumps(wynik, ensure_ascii=False).encode())
        except (vol.Invalid, ValueError) as err:
            self._wyslij(400, "application/json", json.dumps({"blad": str(err)}, ensure_ascii=False).encode())

    def log_message(self, fmt, *args) -> None:
        if "/ws" not in (args[0] if args else ""):
            sys.stderr.write("%s\n" % (fmt % args))


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8766
    print(f"Edytor: http://127.0.0.1:{port}/", flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), Obsluga).serve_forever()
