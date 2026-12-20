"""Podgląd strony modułu SIH Note bez modułu.

Serwuje webui/index.html i udaje API modułu (stan, Wi-Fi, Home Assistant, ekran).

    python tools/mock_note.py [port] [--ap] [--wolny]

--ap:    moduł w trybie punktu dostępowego (pierwsze uruchomienie)
--wolny: moduł w sieci, ale jeszcze nie dodany do Home Assistant
"""
import json
import sys
import tempfile
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
T0 = time.time()
AP = "--ap" in sys.argv
STAN = {"sparowany": not AP and "--wolny" not in sys.argv, "obrot": True, "vcom": 0, "producent": False, "roznicowe": False, "temp": 0, "pelne_co": 30, "sen": False, "rozladowanie": True, "przebieg_otp": False, "klatki": 15, "wifi_oszczedzanie": True, "wifi_moc": 20, "pelne_gx": False, "przerwij_ms": 0, "pelne_ms": 3420, "pelne_biel": True, "szybkie_x2": False, "szybkie_ms": 480, "przycisk_podwojny": False, "temp_czujnik": 27, "temp_przebieg": 42, "pelnych": 3, "szybkich": 41,
        "ostatnie": time.time() - 40, "obraz": time.time() - 40, "upd_auto": True}
ZDJECIE = Path(tempfile.gettempdir()) / "sih-note-zdjecie.jpg"
NETS = [
    {"ssid": "Dom", "rssi": -48, "auth": 3, "ch": 6},
    {"ssid": "Dom_IoT", "rssi": -61, "auth": 3, "ch": 6},
    {"ssid": "Kawiarnia", "rssi": -82, "auth": 0, "ch": 1},
]


def status() -> dict:
    t = time.time()
    return {
        "fw": "v0.1.0", "build": "Dec 14 2026 10:00:00", "idf": "v5.2.1", "uptime": int(t - T0) + 7300,
        "heap": 182000, "heap_min": 151000, "mac": "AA:BB:CC:DD:1A:2B", "chip_temp": 41.5, "part": "ota_0",
        "przycisk_podwojny": STAN["przycisk_podwojny"],
        "wifi": {"mode": "ap" if AP else "sta", "ssid": "" if AP else "Dom", "ip": "192.168.4.1" if AP else "192.168.88.180",
                 "rssi": -58, "ch": 6, "host": "sih-note-1a2b", "ap_ssid": "SIH-Note-1A2B", "ap_clients": 1 if AP else 0,
                 "oszczedzanie": STAN["wifi_oszczedzanie"], "moc": STAN["wifi_moc"]},
        "upd": {"auto": STAN["upd_auto"], "busy": False, "state": "none"},
        "ha": {"sparowany": STAN["sparowany"], "polaczony": STAN["sparowany"],
               "obraz": int(t - STAN["obraz"]) if STAN["sparowany"] else -1},
        "ekran": {"pelnych": STAN["pelnych"], "szybkich": STAN["szybkich"], "ostatnie": int(t - STAN["ostatnie"]),
                  "szary": False, "ha": STAN["sparowany"], "obrot": STAN["obrot"],
                  "vcom": STAN["vcom"], "producent": STAN["producent"],
                  "roznicowe": STAN["roznicowe"], "temp": STAN["temp"], "pelne_co": STAN["pelne_co"], "sen": STAN["sen"],
                  "rozladowanie": STAN["rozladowanie"], "przebieg_otp": STAN["przebieg_otp"], "klatki": STAN["klatki"], "pelne_gx": STAN["pelne_gx"],
                  "przerwij_ms": STAN["przerwij_ms"], "pelne_biel": STAN["pelne_biel"], "szybkie_x2": STAN["szybkie_x2"], "szybkie_ms": STAN["szybkie_ms"], "temp_czujnik": STAN["temp_czujnik"], "temp_przebieg": STAN["temp_przebieg"], "pelne_ms": STAN["pelne_ms"]},
    }


class H(BaseHTTPRequestHandler):
    def _json(self, obj, code=200):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}")

    def do_GET(self):
        p = self.path.split("?")[0]
        if p == "/":
            b = (ROOT / "webui" / "index.html").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)
        elif p == "/api/status":
            self._json(status())
        elif p == "/api/wifi/scan":
            time.sleep(0.8)
            self._json(NETS)
        elif p == "/api/ota/status":
            self._json({"state": "idle", "progress": 0, "error": ""})
        else:
            self._json({"ok": False, "error": "Nie ma takiej strony"}, 404)

    def do_POST(self):
        p = self.path.split("?")[0]
        if p == "/api/zdjecie":
            # Jak firmware: bez HA 409, za duże 413; ostatnie zdjęcie zostaje w pliku obok (do podglądu)
            n = int(self.headers.get("Content-Length") or 0)
            dane = self.rfile.read(n)
            if not STAN["sparowany"]:
                self._json({"ok": False, "error": "Moduł nie jest połączony z Home Assistant - dodaj go w HA (integracja SIH Note)"}, 409)
            elif n > 120 * 1024:
                self._json({"ok": False, "error": "Zdjęcie za duże (maks. 120 KB po zmniejszeniu)"}, 413)
            else:
                ZDJECIE.write_bytes(dane)
                self._json({"ok": True})
            return
        d = self._body()
        if p == "/api/fabryczne":
            # Jak firmware: bez potwierdzenia 400; z nim tylko informacja (atrapa niczego nie kasuje)
            if d.get("potwierdz") == "fabryczne":
                print("[atrapa] ustawienia fabryczne – moduł skasowałby NVS i uruchomił się jako AP")
                self._json({"ok": True})
            else:
                self._json({"ok": False, "error": "Brak potwierdzenia"}, 400)
            return
        if p == "/api/ha" and d.get("akcja") == "odlacz":
            STAN["sparowany"] = False
            self._json({"ha": status()["ha"]})
        elif p == "/api/ekran":
            if "obrot" in d:
                STAN["obrot"] = bool(d["obrot"])
            if "vcom" in d:
                STAN["vcom"] = int(d["vcom"])
            for k in ("producent", "roznicowe", "sen", "rozladowanie", "przebieg_otp", "wifi_oszczedzanie", "pelne_gx", "pelne_biel", "szybkie_x2", "przycisk_podwojny"):
                if k in d:
                    STAN[k] = bool(d[k])
            for k in ("temp", "pelne_co", "klatki", "wifi_moc", "przerwij_ms"):
                if k in d:
                    STAN[k] = int(d[k])
            STAN["pelnych"] += 1
            STAN["ostatnie"] = time.time()
            self._json({"ok": True})
        elif p == "/api/update":
            if "auto" in d:
                STAN["upd_auto"] = bool(d["auto"])
            self._json({"ok": True})
        elif p == "/api/wifi/connect":
            self._json({"ok": True, "test": False})
        else:
            self._json({"ok": True})

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    port = int(next((a for a in sys.argv[1:] if a.isdigit()), "8720"))
    print(f"SIH Note (udawany) na http://127.0.0.1:{port}/")
    ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
