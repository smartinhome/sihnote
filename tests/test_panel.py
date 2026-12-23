"""Testy integracji SIH Note na prawdziwym rdzeniu Home Assistant (moduł udawany)."""

from __future__ import annotations

import asyncio
from datetime import timedelta
from ipaddress import ip_address
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from homeassistant import config_entries
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.sih_panel.const import (
    CONF_DEVICE_ID,
    CONF_LABEL,
    CONF_MODUL_ID,
    CONF_PAGES,
    CONF_TODO,
    CONF_TOKEN,
    CONF_WEATHER,
    DOMAIN,
    EVENT_BUTTON,
)
from custom_components.sih_panel.aktualizacje import Wydania
from custom_components.sih_panel.klient import BladModulu, KlientNote, ZlyKlucz
from custom_components.sih_panel.rynek import async_zgraj_marketplace

WEATHER = "weather.forecast_dom"
TODO = "todo.lista_zakupow"
HOST = "192.168.88.180"
MODUL = "aabbccdd1a2b"
KLUCZ = "klucz-testowy-1234567890"
BAJTY_1BIT = 15000

# Udawane wydania na GitHub (najnowsze pierwsze, jak w API)
WYDANIA = [
    {"tag_name": "v0.2.0-beta1", "prerelease": True, "html_url": "https://github.com/x/r/v0.2.0-beta1",
     "body": "Beta", "assets": [{"name": "sih-note.bin"}, {"name": "sih-note-full.bin"}]},
    {"tag_name": "v0.1.1", "prerelease": False, "html_url": "https://github.com/x/r/v0.1.1",
     "body": "## Zmiany\n- poprawki", "assets": [{"name": "sih-note.bin"}]},
    {"tag_name": "v0.1.0", "prerelease": False, "html_url": "", "body": "", "assets": [{"name": "sih-note.bin"}]},
    {"tag_name": "v9.9.9", "draft": True, "assets": [{"name": "sih-note.bin"}]},
]


class Modul:
    """Udawany moduł SIH Note: zapamiętuje obrazy, pozwala wysyłać zdarzenia."""

    def __init__(self) -> None:
        self.obrazy: list[tuple[bytes, bool, str | None]] = []
        self.wiadomosc = None
        self.polaczenie = None
        self.klucz_ok = True
        self.restarty = 0
        self.status = {"chip_temp": 46.4, "uptime": 7384, "ekran": {"temp_czujnik": 25, "pelne_co": 30}}
        self.ekran: list[dict] = []

    async def wyslij(self, dane: dict) -> None:
        await self.wiadomosc(dane)


@pytest.fixture
def modul():
    m = Modul()

    async def nasluch(klient, wiadomosc, polaczenie):
        m.wiadomosc, m.polaczenie = wiadomosc, polaczenie
        # Nasłuch działa w tle (HA na niego nie czeka) – połączenie jako zadanie, na które czeka block_till_done
        klient.hass.async_create_task(polaczenie(True))
        await asyncio.Event().wait()

    async def wyslij(klient, obraz, pelny=False):
        if not m.klucz_ok:
            raise ZlyKlucz("Zły klucz", 401)
        m.obrazy.append((obraz, pelny, klient.klucz))

    async def wydania(hass):
        return WYDANIA

    async def status(klient):
        return m.status

    async def restart(klient):
        m.restarty += 1
        return {"ok": True}

    async def ustaw_ekran(klient, **ustawienia):
        m.ekran.append(ustawienia)

    with (
        patch.object(KlientNote, "nasluch", nasluch),
        patch.object(KlientNote, "wyslij", wyslij),
        patch.object(KlientNote, "status", status),
        patch.object(KlientNote, "restart", restart),
        patch.object(KlientNote, "ustaw_ekran", ustaw_ekran),
        patch("custom_components.sih_panel.aktualizacje.pobierz_wydania", wydania),
    ):
        yield m


async def _dane_ha(hass: HomeAssistant) -> None:
    """Pogoda i lista zadań."""
    hass.states.async_set(WEATHER, "rainy", {"temperature": 4.9, "humidity": 91})
    hass.states.async_set(TODO, "2")
    now = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)

    async def get_forecasts(call: ServiceCall):
        if call.data["type"] == "daily":
            fc = [{"datetime": now.isoformat(), "condition": "rainy", "temperature": 4.9, "templow": -1.2}]
        else:
            fc = [
                {"datetime": (now + timedelta(hours=h)).isoformat(), "condition": "rainy" if h < 3 else "snowy-rainy"}
                for h in range(1, 13)
            ]
        return {WEATHER: {"forecast": fc}}

    async def get_items(call: ServiceCall):
        return {TODO: {"items": [{"summary": "Nakarmić kota"}, {"summary": "Wynieść śmieci"}]}}

    hass.services.async_register("weather", "get_forecasts", get_forecasts, supports_response=SupportsResponse.ONLY)
    hass.services.async_register("todo", "get_items", get_items, supports_response=SupportsResponse.ONLY)


def _wpis(strony: list[str] | None = None) -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        title="SIH Note",
        version=2,
        unique_id=MODUL,
        data={CONF_HOST: HOST, CONF_MODUL_ID: MODUL, CONF_TOKEN: KLUCZ},
        options={CONF_WEATHER: WEATHER, CONF_TODO: TODO, CONF_LABEL: "Mielec", CONF_PAGES: strony or ["pulpit"]},
    )


def _zeroconf(host: str = HOST) -> ZeroconfServiceInfo:
    return ZeroconfServiceInfo(
        ip_address=ip_address(host),
        ip_addresses=[ip_address(host)],
        port=80,
        hostname="sih-note-1a2b.local.",
        type="_sihnote._tcp.local.",
        name="SIH Note._sihnote._tcp.local.",
        properties={"id": MODUL, "wersja": "v0.1.0", "model": "weact-4.2-bw"},
    )


async def _uruchom(hass: HomeAssistant, entry: MockConfigEntry):
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry.runtime_data


async def _zakoncz(hass: HomeAssistant, entry) -> None:
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


# ── klient HTTP ───────────────────────────────────────────────────────────────

async def test_klient_http(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(f"http://{HOST}/api/info", json={"id": MODUL, "sparowany": False})
    aioclient_mock.post(f"http://{HOST}/api/para", json={"id": MODUL, "sparowany": True})
    aioclient_mock.post(f"http://{HOST}/api/obraz?tryb=pelny", json={"ok": True})
    k = KlientNote(hass, HOST)
    assert (await k.info())["id"] == MODUL
    await k.paruj(KLUCZ)
    assert aioclient_mock.mock_calls[-1][2] == {"token": KLUCZ}
    await k.wyslij(b"\xff" * BAJTY_1BIT, pelny=True)
    _, url, dane, naglowki = aioclient_mock.mock_calls[-1]
    assert str(url).endswith("/api/obraz?tryb=pelny") and len(dane) == BAJTY_1BIT
    assert naglowki["Authorization"] == f"Bearer {KLUCZ}"
    assert naglowki["Content-Type"] == "application/octet-stream"

    aioclient_mock.clear_requests()
    aioclient_mock.post(f"http://{HOST}/api/obraz?tryb=auto", status=401, json={"ok": False, "error": "Zły klucz"})
    with pytest.raises(ZlyKlucz):
        await k.wyslij(b"\xff" * BAJTY_1BIT)
    aioclient_mock.post(f"http://{HOST}/api/para", status=409, json={"ok": False, "error": "Moduł jest już dodany"})
    with pytest.raises(BladModulu) as err:
        await k.paruj(KLUCZ)
    assert err.value.status == 409


# ── dodawanie modułu ──────────────────────────────────────────────────────────

async def test_dodanie_wykrytego_modulu(hass: HomeAssistant, aioclient_mock, modul) -> None:
    await _dane_ha(hass)
    aioclient_mock.post(f"http://{HOST}/api/para", json={"id": MODUL, "nazwa": "sih-note-1a2b", "sparowany": True})
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_ZEROCONF}, data=_zeroconf()
    )
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "potwierdz"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_WEATHER: WEATHER, CONF_TODO: TODO, CONF_LABEL: "Mielec"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "SIH Note"
    dane = result["data"]
    assert dane[CONF_HOST] == HOST and dane[CONF_MODUL_ID] == MODUL and len(dane[CONF_TOKEN]) >= 32
    assert aioclient_mock.mock_calls[-1][2] == {"token": dane[CONF_TOKEN]}
    await hass.async_block_till_done()

    # Po dodaniu moduł od razu dostaje obraz 1-bit z kluczem z parowania
    assert len(modul.obrazy) == 1
    obraz, _, klucz = modul.obrazy[0]
    assert len(obraz) == BAJTY_1BIT and klucz == dane[CONF_TOKEN]

    # Własne urządzenie z encjami
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    dev = dr.async_get(hass).async_get(entry.runtime_data.device_id)
    assert dev.identifiers == {(DOMAIN, MODUL)}
    assert dev is not None and dev.configuration_url == f"http://{HOST}"
    ent = er.async_get(hass)
    for domena, klucz_enc in (("image", "podglad"), ("event", "przycisk"), ("sensor", "sygnal_wifi")):
        eid = ent.async_get_entity_id(domena, DOMAIN, f"{entry.entry_id}_{klucz_enc}")
        assert eid and ent.async_get(eid).device_id == dev.id, domena

    # Ten sam moduł pod nowym adresem: adres poprawiony, bez nowego wpisu
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_ZEROCONF}, data=_zeroconf("192.168.88.199")
    )
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "already_configured"
    await hass.async_block_till_done()
    assert entry.data[CONF_HOST] == "192.168.88.199"
    await _zakoncz(hass, entry)


async def test_dodanie_po_adresie_i_juz_sparowany(hass: HomeAssistant, aioclient_mock) -> None:
    await _dane_ha(hass)
    aioclient_mock.get(f"http://{HOST}/api/info", json={"id": MODUL, "nazwa": "sih-note-1a2b"})
    aioclient_mock.post(f"http://{HOST}/api/para", status=409, json={"ok": False, "error": "Moduł jest już dodany"})
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_HOST: f"http://{HOST}/"})
    assert result["step_id"] == "potwierdz"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_WEATHER: WEATHER, CONF_LABEL: "Mielec"}
    )
    assert result["type"] is FlowResultType.FORM and result["errors"] == {"base": "juz_sparowany"}

    # Zły adres
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    with patch.object(KlientNote, "info", side_effect=BladModulu("brak")):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_HOST: "10.0.0.9"})
    assert result["errors"] == {"base": "brak_polaczenia"}


async def test_przejecie_panelu_esphome(hass: HomeAssistant, aioclient_mock, modul, hass_storage) -> None:
    """Stary panel z ESPHome (wersja 1) zachowuje strony i przechodzi na moduł SIH Note."""
    await _dane_ha(hass)
    esp = MockConfigEntry(domain="esphome", title="esp3c42eink", data={"device_name": "esp3c42eink"})
    esp.add_to_hass(hass)
    stare_urz = dr.async_get(hass).async_get_or_create(
        config_entry_id=esp.entry_id, identifiers={("esphome", "aa:bb:cc:dd:1a:2b")}, name="Esp3C42Eink"
    )
    stary = MockConfigEntry(
        domain=DOMAIN, title="Esp3C42Eink", version=1, unique_id=stare_urz.id,
        data={CONF_DEVICE_ID: stare_urz.id, CONF_TOKEN: "stary-token"},
        options={CONF_WEATHER: WEATHER, CONF_LABEL: "Mielec"},
    )
    hass_storage[f"{DOMAIN}.{stary.entry_id}"] = {
        "version": 1, "key": f"{DOMAIN}.{stary.entry_id}",
        "data": {"strony": [{"id": "s8efc93", "nazwa": "Nowa strona", "elementy": [
            {"id": "e1", "typ": "tekst", "x": 10, "y": 10, "w": 200, "h": 22, "tekst": "CPU"}]}]},
    }
    manager = await _uruchom(hass, stary)
    assert stary.version == 2
    assert manager.klient is None and not modul.obrazy       # bez modułu nic nie wysyła
    assert [s["nazwa"] for s in manager.strony] == ["Nowa strona"]

    aioclient_mock.post(f"http://{HOST}/api/para", json={"id": MODUL, "sparowany": True})
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_ZEROCONF}, data=_zeroconf()
    )
    assert result["step_id"] == "potwierdz"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"przejmij": stary.entry_id})
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "przeniesiono"
    await hass.async_block_till_done()

    assert stary.unique_id == MODUL and stary.title == "SIH Note"
    assert stary.data[CONF_HOST] == HOST and CONF_DEVICE_ID not in stary.data
    assert stary.options[CONF_LABEL] == "Mielec"
    assert len(hass.config_entries.async_entries(DOMAIN)) == 1
    nowy = stary.runtime_data
    assert [s["nazwa"] for s in nowy.strony] == ["Nowa strona"]   # strony zostały
    assert modul.obrazy and modul.obrazy[-1][2] == stary.data[CONF_TOKEN]
    await _zakoncz(hass, stary)


# ── praca z modułem ───────────────────────────────────────────────────────────

async def test_wysylka_przycisk_i_stan(hass: HomeAssistant, modul) -> None:
    import io

    from PIL import Image

    await _dane_ha(hass)
    entry = _wpis(["pulpit", "test"])
    manager = await _uruchom(hass, entry)
    assert manager.online and len(modul.obrazy) == 1

    # Ten sam obraz drugi raz nie idzie; akcja odśwież wysyła z pełnym odświeżeniem
    assert await manager.async_push() is False
    await hass.services.async_call(DOMAIN, "odswiez", {}, blocking=True)
    assert len(modul.obrazy) == 2 and modul.obrazy[-1][1] is True

    # Dane z HA i sygnał Wi-Fi z modułu
    await modul.wyslij({"typ": "witaj", "wersja": "v0.1.0", "rssi": -61, "ekran_ha": True})
    await hass.async_block_till_done()
    dane = manager._snapshot()
    assert dane.pogoda.stan == "rainy" and dane.pogoda.dzis_min == -1.2
    assert dane.zadania == ["Nakarmić kota", "Wynieść śmieci"]
    assert dane.wifi_dbm == -61
    ent = er.async_get(hass)
    sygnal = ent.async_get_entity_id("sensor", DOMAIN, f"{entry.entry_id}_sygnal_wifi")
    assert hass.states.get(sygnal).state == "-61"
    assert dr.async_get(hass).async_get(manager.device_id).sw_version == "v0.1.0"

    # Dotknięcie → zdarzenie HA, encja zdarzeń i następna strona (szara: dwa plany)
    zdarzenia = []
    hass.bus.async_listen(EVENT_BUTTON, lambda e: zdarzenia.append(e))
    await modul.wyslij({"typ": "przycisk", "akcja": "single"})
    await hass.async_block_till_done()
    assert zdarzenia and zdarzenia[0].data["typ"] == "single"
    assert manager.current_page["klucz"] == "test"
    assert len(modul.obrazy[-1][0]) == 2 * BAJTY_1BIT
    przycisk = ent.async_get_entity_id("event", DOMAIN, f"{entry.entry_id}_przycisk")
    assert hass.states.get(przycisk).attributes["event_type"] == "single"
    podglad = Image.open(io.BytesIO(manager.last_png))
    assert podglad.size == (400, 300) and {v for _, v in podglad.getcolors()} == {0, 85, 170, 255}

    # Przytrzymanie wraca na pulpit
    await modul.wyslij({"typ": "przycisk", "akcja": "long"})
    await hass.async_block_till_done()
    assert manager.current_page["nazwa"] == "Pulpit" and len(modul.obrazy[-1][0]) == BAJTY_1BIT

    # Rozłączenie: encje niedostępne, nic nie jest wysyłane; po połączeniu – aktualny obraz
    await modul.polaczenie(False)
    await hass.async_block_till_done()
    assert hass.states.get(sygnal).state == "unavailable"
    ile = len(modul.obrazy)
    await hass.services.async_call(DOMAIN, "odswiez", {}, blocking=True)
    assert len(modul.obrazy) == ile
    await modul.polaczenie(True)
    await hass.async_block_till_done()
    assert len(modul.obrazy) == ile + 1
    await _zakoncz(hass, entry)


async def test_zly_klucz_ponowne_parowanie(hass: HomeAssistant, aioclient_mock, modul) -> None:
    await _dane_ha(hass)
    modul.klucz_ok = False
    entry = _wpis()
    await _uruchom(hass, entry)
    flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert len(flows) == 1 and flows[0]["context"]["source"] == config_entries.SOURCE_REAUTH

    aioclient_mock.post(f"http://{HOST}/api/para", json={"id": MODUL, "sparowany": True})
    modul.klucz_ok = True
    result = await hass.config_entries.flow.async_configure(flows[0]["flow_id"], {})
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "reauth_successful"
    await hass.async_block_till_done()
    assert entry.data[CONF_TOKEN] != KLUCZ
    assert modul.obrazy and modul.obrazy[-1][2] == entry.data[CONF_TOKEN]
    await _zakoncz(hass, entry)


# ── edytor i zmiany encji ─────────────────────────────────────────────────────

async def test_edytor_stron(hass: HomeAssistant, hass_ws_client, hass_client, hass_storage, modul) -> None:
    """Edytor: panel w pasku bocznym, odczyt/zapis stron przez websocket, podgląd, strona z encjami."""
    import base64
    import io

    from PIL import Image

    await _dane_ha(hass)
    hass.states.async_set("sensor.salon_temperatura", "21.456",
                          {"unit_of_measurement": "°C", "device_class": "temperature", "friendly_name": "Salon"})
    entry = _wpis(["pulpit", "test"])
    manager = await _uruchom(hass, entry)

    # Panel w pasku bocznym + plik edytora
    assert "sih-panel" in hass.data["frontend_panels"]
    client = await hass_client()
    resp = await client.get("/sih_panel_static/sih-panel-editor.js")
    assert resp.status == 200
    assert "customElements.define(\"sih-panel-editor\"" in await resp.text()

    # Strony z dawnych opcji: pulpit jako układ elementów + wbudowana strona testowa
    ws = await hass_ws_client(hass)
    await ws.send_json({"id": 1, "type": "sih_panel/lista"})
    msg = await ws.receive_json()
    assert msg["success"] and msg["result"]["panele"][0]["entry_id"] == entry.entry_id

    await ws.send_json({"id": 2, "type": "sih_panel/strony", "entry_id": entry.entry_id})
    msg = await ws.receive_json()
    strony = msg["result"]["strony"]
    assert [s["typ"] for s in strony] == ["uklad", "wbudowana"]
    assert {e["typ"] for e in strony[0]["elementy"]} >= {"czas", "pogoda", "zadania", "kropki"}
    assert hass_storage[f"{DOMAIN}.{entry.entry_id}"]["data"]["strony"][0]["id"] == strony[0]["id"]

    # Nowa strona z encją – podgląd bez zapisu
    nowa = {"id": "sdom", "nazwa": "Dom", "elementy": [
        {"id": "e1", "typ": "encja", "x": 10, "y": 10, "w": 200, "h": 24, "encja": "sensor.salon_temperatura"},
        {"id": "e2", "typ": "tekst", "x": 10, "y": 40, "w": 200, "h": 22, "tekst": "Zażółć gęślą"},
    ]}
    await ws.send_json({"id": 3, "type": "sih_panel/podglad", "entry_id": entry.entry_id, "strona": nowa, "pozycja": [2, 3]})
    msg = await ws.receive_json()
    assert msg["success"]
    img = Image.open(io.BytesIO(base64.b64decode(msg["result"]["png"])))
    assert img.size == (400, 300)
    assert img.convert("L").getextrema() == (0, 255)
    assert manager.strony == strony  # podgląd niczego nie zapisuje

    from custom_components.sih_panel.elementy import wartosc_encji

    dane = manager._snapshot(nowa)
    assert wartosc_encji(dane.stany["sensor.salon_temperatura"], nowa["elementy"][0]) == ("21,46", "°C")

    # Zapis: strona testowa wyłączona, nowa strona na końcu
    strony[1]["aktywna"] = False
    await ws.send_json({"id": 4, "type": "sih_panel/zapisz", "entry_id": entry.entry_id, "strony": [*strony, nowa]})
    msg = await ws.receive_json()
    assert msg["success"], msg
    assert [s["nazwa"] for s in manager.pages] == ["Pulpit", "Dom"]
    assert hass_storage[f"{DOMAIN}.{entry.entry_id}"]["data"]["strony"][2]["nazwa"] == "Dom"

    # Pokaż na panelu → wysyłka
    przed = len(modul.obrazy)
    await ws.send_json({"id": 5, "type": "sih_panel/pokaz", "entry_id": entry.entry_id, "strona": "sdom"})
    msg = await ws.receive_json()
    assert msg["result"]["biezaca"] == "sdom"
    assert len(modul.obrazy) == przed + 1

    await hass.services.async_call(DOMAIN, "pokaz_strone", {"strona": "pulpit"}, blocking=True)
    assert manager.current_page["nazwa"] == "Pulpit"

    # Błędne dane są odrzucane i nic się nie zmienia
    await ws.send_json({"id": 6, "type": "sih_panel/zapisz", "entry_id": entry.entry_id,
                        "strony": [{"id": "x", "nazwa": "Zła", "elementy": [{"id": "e", "typ": "bomba", "x": 0, "y": 0, "w": 1, "h": 1}]}]})
    msg = await ws.receive_json()
    assert not msg["success"] and msg["error"]["code"] == "invalid_format"
    assert len(manager.strony) == 3

    await ws.send_json({"id": 7, "type": "sih_panel/ikony", "szukaj": "thermometer"})
    msg = await ws.receive_json()
    assert msg["success"]

    # Po przeładowaniu strony wczytują się z zapisu
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert [s["nazwa"] for s in entry.runtime_data.strony] == ["Pulpit", "Strona testowa", "Dom"]
    await _zakoncz(hass, entry)


async def test_zmiana_encji_od_razu_na_panelu(hass: HomeAssistant, modul) -> None:
    """Zmiana encji widocznej na stronie wysyła obraz od razu; zmiana niewidoczna – nie."""
    from pytest_homeassistant_custom_component.common import async_fire_time_changed

    await _dane_ha(hass)
    hass.states.async_set("sensor.salon_temperatura", "21.4", {"unit_of_measurement": "°C", "device_class": "temperature"})
    entry = _wpis()
    manager = await _uruchom(hass, entry)

    strona = {"id": "sdom", "nazwa": "Dom", "elementy": [
        {"id": "e1", "typ": "encja", "x": 10, "y": 10, "w": 200, "h": 24,
         "encja": "sensor.salon_temperatura", "precyzja": 1},
    ]}
    await manager.async_save_pages([strona])

    def za(s: float) -> None:
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=s))

    # Zmiana widoczna → wysyłka po chwili, bez czekania na pełną minutę
    przed = len(modul.obrazy)
    hass.states.async_set("sensor.salon_temperatura", "22.7", {"unit_of_measurement": "°C", "device_class": "temperature"})
    await hass.async_block_till_done()
    assert len(modul.obrazy) == przed
    za(1)
    await hass.async_block_till_done()
    assert len(modul.obrazy) == przed + 1

    # Zmiana niewidoczna po zaokrągleniu (22,7 → 22,71) → bez wysyłki
    hass.states.async_set("sensor.salon_temperatura", "22.71", {"unit_of_measurement": "°C", "device_class": "temperature"})
    await hass.async_block_till_done()
    za(10)
    await hass.async_block_till_done()
    assert len(modul.obrazy) == przed + 1

    # Encja spoza strony nie wywołuje niczego
    hass.states.async_set("sensor.inny", "5")
    await hass.async_block_till_done()
    assert manager._zmiana_cancel is None
    await _zakoncz(hass, entry)


# ── aktualizacje i wybór strony ───────────────────────────────────────────────

def test_porownanie_wersji() -> None:
    from custom_components.sih_panel.aktualizacje import klucz_wersji, nowsza

    kolejnosc = ["v0.1.0-beta1", "0.1.0-beta2", "v0.1.0-beta10", "v0.1.0", "0.1.1", "v1.0.0-beta1", "v1.0.0"]
    assert sorted(kolejnosc, key=klucz_wersji) == kolejnosc
    assert nowsza("v0.1.0", "v0.1.0-beta7") and not nowsza("v0.1.0-beta7", "v0.1.0")
    assert not nowsza("abc", "v0.1.0") and not nowsza("v0.1.0", None)


async def _stan(hass: HomeAssistant, domena: str, klucz: str, entry) -> tuple[str, object]:
    eid = er.async_get(hass).async_get_entity_id(domena, DOMAIN, f"{entry.entry_id}_{klucz}")
    return eid, hass.states.get(eid)


async def test_bety_integracji_w_marketplace(hass: HomeAssistant, modul) -> None:
    """Na prawdziwych klasach Marketplace – udawany jest tylko GitHub."""
    pytest.importorskip("homeassistant.components.marketplace")   # Marketplace nie ma w każdej instalacji HA
    from homeassistant.components.marketplace.base import MarketplaceManager
    from homeassistant.components.marketplace.enums import RepositoryCategory
    from homeassistant.components.marketplace.repositories.integration import IntegrationRepository
    from homeassistant.components.marketplace.switch import RepositoryPreReleaseSwitchEntity
    from homeassistant.components.marketplace.update import RepositoryUpdateEntity

    await _dane_ha(hass)
    sklep = MockConfigEntry(domain="marketplace", state=config_entries.ConfigEntryState.LOADED)
    sklep.add_to_hass(hass)
    hass.data["lovelace"] = SimpleNamespace(resource_mode="storage")
    rynek = sklep.runtime_data = MarketplaceManager(hass, sklep)
    rynek.enable_category(RepositoryCategory.INTEGRATION)
    repo = IntegrationRepository(rynek, "smartinhome/sihnote")
    repo.data.id, repo.data.installed = "123", True
    repo.data.installed_version = repo.data.last_version = "v0.1.0"
    rynek.repositories.register(repo)
    bety = RepositoryPreReleaseSwitchEntity(rynek, repo)
    nowa = RepositoryUpdateEntity(rynek, repo)
    odswiezenia = []

    async def wydania_github(prerelease=False, returnlimit=5):
        return [
            SimpleNamespace(tag_name=w["tag_name"], prerelease=w["prerelease"], draft=False)
            for w in WYDANIA if not w.get("draft")
        ]

    async def odswiez(ignore_issues=False, force=False):
        odswiezenia.append(force)
        await repo._async_update_releases()

    with (
        patch.object(repo, "get_releases", wydania_github),
        patch.object(repo, "update_repository", odswiez),
        patch.object(rynek.data, "async_write", AsyncMock()) as zapis,
    ):
        # Opcja wyłączona: Marketplace dowiaduje się o nowej stabilnej, wybór bet zostaje po stronie użytkownika
        entry = _wpis()
        await _uruchom(hass, entry)
        await hass.async_block_till_done(wait_background_tasks=False)
        await asyncio.sleep(0)
        assert not bety.is_on and nowa.latest_version == "v0.1.1"
        assert odswiezenia == [True] and zapis.await_count == 1

        # „Sprawdź aktualizacje” bez nowości nie odpytuje GitHuba drugi raz
        eid, _ = await _stan(hass, "update", "firmware", entry)
        assert eid
        await async_zgraj_marketplace(hass, Wydania([]), None)
        assert len(odswiezenia) == 1

        # Opcja włączona: beta integracji w Aktualizacjach
        hass.config_entries.async_update_entry(entry, options={**entry.options, "beta": True})
        await hass.async_block_till_done()
        await asyncio.sleep(0)
        assert bety.is_on and nowa.latest_version == "v0.2.0-beta1"
        assert len(odswiezenia) == 2

        # Opcja wyłączona: wraca do stabilnych
        hass.config_entries.async_update_entry(entry, options={**entry.options, "beta": False})
        await hass.async_block_till_done()
        await asyncio.sleep(0)
        assert not bety.is_on and nowa.latest_version == "v0.1.1"

    # Inna wersja Marketplace (brak oczekiwanych pól) nie psuje integracji
    sklep.runtime_data = SimpleNamespace()
    await async_zgraj_marketplace(hass, None, True)
    sklep.mock_state(hass, config_entries.ConfigEntryState.NOT_LOADED)
    await _zakoncz(hass, entry)


async def test_aktualizacja_firmware(hass: HomeAssistant, modul) -> None:
    from custom_components.sih_panel import update as upd

    await _dane_ha(hass)
    entry = _wpis()
    entry.add_to_hass(hass)
    # Dawna encja aktualizacji integracji znika z rejestru (aktualizuje Marketplace)
    stara = er.async_get(hass).async_get_or_create("update", DOMAIN, f"{entry.entry_id}_integracja", config_entry=entry)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    manager = entry.runtime_data
    assert er.async_get(hass).async_get(stara.entity_id) is None
    await modul.wyslij({"typ": "witaj", "wersja": "v0.1.0", "rssi": -50})
    await hass.async_block_till_done()

    eid, st = await _stan(hass, "update", "firmware", entry)
    # Kanał stabilny: beta pominięta, szkic też
    assert st.state == "on"
    assert st.attributes["installed_version"] == "v0.1.0" and st.attributes["latest_version"] == "v0.1.1"
    assert st.attributes["release_url"] == "https://github.com/x/r/v0.1.1"

    zlecone = []

    async def aktualizuj(klient, tag):
        zlecone.append(tag)

    async def stan_aktualizacji(klient):
        # Moduł wgrał firmware i wraca po restarcie z nową wersją
        hass.async_create_task(modul.wyslij({"typ": "witaj", "wersja": zlecone[-1], "rssi": -50}))
        return {"state": "success", "progress": 100}

    with (
        patch.object(KlientNote, "aktualizuj", aktualizuj, create=True),
        patch.object(KlientNote, "stan_aktualizacji", stan_aktualizacji, create=True),
        patch.object(upd, "ODSTEP", 0),
    ):
        await hass.services.async_call("update", "install", {"entity_id": eid}, blocking=True)
    await hass.async_block_till_done()
    assert zlecone == ["v0.1.1"]
    st = hass.states.get(eid)
    assert st.state == "off" and st.attributes["installed_version"] == "v0.1.1"
    assert st.attributes["in_progress"] is False

    # Kanał beta: proponowana najnowsza beta
    hass.config_entries.async_update_entry(entry, options={**entry.options, "beta": True})
    await hass.async_block_till_done()
    manager = entry.runtime_data
    await modul.wyslij({"typ": "witaj", "wersja": "v0.1.1", "rssi": -50})
    await hass.async_block_till_done()
    _, st = await _stan(hass, "update", "firmware", entry)
    assert st.state == "on" and st.attributes["latest_version"] == "v0.2.0-beta1"

    # Błąd modułu przy aktualizacji
    async def stan_blad(klient):
        return {"state": "failed", "error": "Brak miejsca"}

    with (
        patch.object(KlientNote, "aktualizuj", aktualizuj, create=True),
        patch.object(KlientNote, "stan_aktualizacji", stan_blad, create=True),
        patch.object(upd, "ODSTEP", 0),
        pytest.raises(Exception, match="Brak miejsca"),
    ):
        await hass.services.async_call("update", "install", {"entity_id": eid}, blocking=True)
    assert manager.wersja == "v0.1.1"
    await _zakoncz(hass, entry)


async def test_wybor_strony(hass: HomeAssistant, modul, hass_storage) -> None:
    await _dane_ha(hass)
    entry = _wpis(["pulpit", "test"])
    manager = await _uruchom(hass, entry)
    eid, st = await _stan(hass, "select", "strona", entry)
    nazwy = st.attributes["options"]
    assert len(nazwy) == 2 and st.state == nazwy[0]

    ile = len(modul.obrazy)
    await hass.services.async_call("select", "select_option", {"entity_id": eid, "option": nazwy[1]}, blocking=True)
    await hass.async_block_till_done()
    assert manager.page_index == 1 and len(modul.obrazy) == ile + 1
    assert hass.states.get(eid).state == nazwy[1]

    # Przycisk też zmienia wybór
    await modul.wyslij({"typ": "przycisk", "akcja": "single"})
    await hass.async_block_till_done()
    assert hass.states.get(eid).state == nazwy[0]
    await modul.wyslij({"typ": "przycisk", "akcja": "single"})
    await hass.async_block_till_done()

    # Strona zostaje po ponownym uruchomieniu integracji
    await _zakoncz(hass, entry)
    assert hass_storage[f"{DOMAIN}.{entry.entry_id}"]["data"]["biezaca"] == manager.pages[1]["id"]
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data.page_index == 1
    assert hass.states.get(eid).state == nazwy[1]
    await _zakoncz(hass, entry)


def test_nazwy_stron_bez_powtorzen() -> None:
    from custom_components.sih_panel.select import nazwy_stron

    assert nazwy_stron([{"nazwa": "A"}, {"nazwa": "A"}, {"nazwa": "B"}, {"id": "x"}]) == ["A", "A (2)", "B", "x"]


async def test_zdjecie_z_multimediow_i_z_modulu(hass: HomeAssistant, modul, tmp_path) -> None:
    import io

    from PIL import Image

    from homeassistant.setup import async_setup_component

    # Folder multimediów z jednym zdjęciem (gradient – po rozproszeniu wszystkie 4 odcienie)
    hass.config.media_dirs = {"local": str(tmp_path)}
    gradient = Image.linear_gradient("L").resize((640, 480)).convert("RGB")
    (tmp_path / "las.jpg").write_bytes(_jpeg(gradient))
    assert await async_setup_component(hass, "media_source", {})
    await _dane_ha(hass)
    entry = _wpis()
    manager = await _uruchom(hass, entry)
    assert (tmp_path / "sihnote").is_dir()

    # Akcja z wyborem z multimediów: strona „Zdjęcie” na cały ekran w 4 odcieniach
    await hass.services.async_call(
        DOMAIN, "pokaz_zdjecie",
        {"zdjecie": {"media_content_id": "media-source://media_source/local/las.jpg", "media_content_type": "image/jpeg"}},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert manager.current_page["nazwa"] == "Zdjęcie"
    assert len(modul.obrazy[-1][0]) == 2 * BAJTY_1BIT
    podglad = Image.open(io.BytesIO(manager.last_png))
    assert {v for _, v in podglad.getcolors()} == {0, 85, 170, 255}

    # Zdjęcie wgrane na stronie modułu: HA je pobiera, zapisuje w sihnote/ i podmienia na tej samej stronie
    async def pobierz(klient):
        return _jpeg(Image.new("RGB", (300, 200), (40, 40, 40)))

    with patch.object(KlientNote, "pobierz_zdjecie", pobierz):
        await modul.wyslij({"typ": "zdjecie", "rozmiar": 1234})
        await hass.async_block_till_done()
    zapisane = list((tmp_path / "sihnote").glob("*.jpg"))
    assert len(zapisane) == 1
    assert [s["nazwa"] for s in manager.strony].count("Zdjęcie") == 1
    el = manager.current_page["elementy"][0]
    assert el["zrodlo"].endswith("/sihnote/" + zapisane[0].name)

    # Zły plik: zostaje poprzednie zdjęcie, bez wyjątku
    async def zly(klient):
        return b"to nie jest obraz"

    with patch.object(KlientNote, "pobierz_zdjecie", zly):
        await modul.wyslij({"typ": "zdjecie"})
        await hass.async_block_till_done()
    assert len(list((tmp_path / "sihnote").glob("*.jpg"))) == 1
    await _zakoncz(hass, entry)


def _jpeg(img) -> bytes:
    import io

    b = io.BytesIO()
    img.save(b, "JPEG", quality=90)
    return b.getvalue()


async def test_strona_domyslna_powrot_i_na_chwile(hass: HomeAssistant, modul) -> None:
    from pytest_homeassistant_custom_component.common import async_fire_time_changed

    from custom_components.sih_panel import uklad

    await _dane_ha(hass)
    entry = _wpis()
    manager = await _uruchom(hass, entry)
    a, b, c = (uklad.szablon_pusty(n) for n in ("A", "B", "C"))
    b["domyslna"], b["powrot_min"] = True, 2
    c["domyslna"] = True                       # druga zaznaczona – zostaje tylko pierwsza
    strony = await manager.async_save_pages([a, b, c])
    assert [s["domyslna"] for s in strony] == [False, True, False]

    async def czekaj(s: float) -> None:
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=s))
        await hass.async_block_till_done()

    # Przytrzymanie → strona domyślna (B), nie pierwsza
    await manager.async_show_page("C")
    await modul.wyslij({"typ": "przycisk", "akcja": "long"})
    await hass.async_block_till_done()
    assert manager.current_page["nazwa"] == "B"

    # Bez dotknięcia przez 2 min → powrót na B; dotknięcie odlicza od nowa
    await manager.async_show_page("A")
    await czekaj(90)
    assert manager.current_page["nazwa"] == "A"
    await modul.wyslij({"typ": "przycisk", "akcja": "single"})   # A → B, potem ręcznie na C
    await manager.async_show_page("C")
    await czekaj(150)
    assert manager.current_page["nazwa"] == "B"

    # Strona na chwilę: akcja z na_ile wraca na poprzednią
    await hass.services.async_call(DOMAIN, "pokaz_strone", {"strona": "A", "na_ile": {"seconds": 30}}, blocking=True)
    assert manager.current_page["nazwa"] == "A"
    await czekaj(35)
    assert manager.current_page["nazwa"] == "B"
    # …a dotknięcie przycisku w trakcie kończy „chwilę” (nie wraca)
    await hass.services.async_call(DOMAIN, "pokaz_strone", {"strona": "A", "na_ile": "00:00:30"}, blocking=True)
    await modul.wyslij({"typ": "przycisk", "akcja": "single"})   # A → B
    await manager.async_show_page("C")
    await czekaj(40)
    assert manager.current_page["nazwa"] == "C"
    await _zakoncz(hass, entry)


async def test_widocznosc_i_pokaz_slajdow(hass: HomeAssistant, modul, tmp_path) -> None:
    import io

    from PIL import Image

    from custom_components.sih_panel import uklad

    hass.config.media_dirs = {"local": str(tmp_path)}
    album = tmp_path / "album"
    album.mkdir()
    for i, kolor in enumerate((0, 255)):
        Image.new("RGB", (80, 60), (kolor,) * 3).save(album / f"{i}.jpg")
    await _dane_ha(hass)
    entry = _wpis()
    manager = await _uruchom(hass, entry)

    # Warunek widoczności: czarny prostokąt tylko gdy alarm „on”
    hass.states.async_set("binary_sensor.alarm", "off")
    s = uklad.szablon_pusty("W")
    s["elementy"] = [uklad.element("prostokat", 0, 0, w=400, h=300, wypelniony=True,
                                   pokaz_gdy="rowny", pokaz_encja="binary_sensor.alarm", pokaz_wartosc="on, triggered")]

    def czarnych(png: bytes) -> int:
        return dict((v, n) for n, v in Image.open(io.BytesIO(png)).convert("L").getcolors()).get(0, 0)

    assert czarnych(await manager.async_preview(s)) == 0
    hass.states.async_set("binary_sensor.alarm", "triggered")
    assert czarnych(await manager.async_preview(s)) == 400 * 300
    s["elementy"][0].update(pokaz_gdy="powyzej", pokaz_encja="sensor.t", pokaz_wartosc="20,5")
    hass.states.async_set("sensor.t", "21")
    assert czarnych(await manager.async_preview(s)) == 400 * 300
    hass.states.async_set("sensor.t", "19")
    assert czarnych(await manager.async_preview(s)) == 0
    assert uklad.zrodla(s)[0] == {"sensor.t"}   # encja warunku jest śledzona

    # Pokaz slajdów: folder → co minutę następne zdjęcie (czarne / białe na zmianę)
    s["elementy"] = [uklad.element("zdjecie", 0, 0, w=400, h=300, pokaz_co=1, dithering="brak",
                                   zrodlo="media-source://media_source/local/album")]
    wyniki = set()
    for minuta in range(2):
        with patch("custom_components.sih_panel.panel.time.time", return_value=60.0 * (1000 + minuta)):
            wyniki.add(czarnych(await manager.async_preview(s)))
    assert wyniki == {0, 400 * 300}
    # Folder poza multimediami jest odrzucany
    assert manager._folder_lokalny("media-source://media_source/local/../..") is None
    await _zakoncz(hass, entry)


async def test_pasek_i_baterie(hass: HomeAssistant, modul) -> None:
    import io

    from PIL import Image

    from custom_components.sih_panel import elementy, uklad

    await _dane_ha(hass)
    hass.states.async_set("sensor.termometr_bateria", "12", {"device_class": "battery", "unit_of_measurement": "%",
                                                            "friendly_name": "Termometr balkon Bateria"})
    hass.states.async_set("sensor.pilot_bateria", "80", {"device_class": "battery", "unit_of_measurement": "%",
                                                        "friendly_name": "Pilot Battery"})
    hass.states.async_set("sensor.magazyn_moc", "-300", {"unit_of_measurement": "W"})
    entry = _wpis()
    manager = await _uruchom(hass, entry)

    # Lista baterii: tylko słabe (≤ 30%), nazwa bez „Bateria”
    s = uklad.szablon_pusty("B")
    s["elementy"] = [uklad.element("baterie", 0, 0, ponizej=30)]
    s = uklad.waliduj([s])[0]
    dane = manager._snapshot(s)
    assert [(n, v) for n, v, _ in elementy.lista_baterii(s["elementy"][0], dane)] == [("Termometr balkon", 12.0)]
    await manager.async_preview(s)

    # Pasek z alarmem poniżej progu: cały element białym na czarnym
    def czarnych(png: bytes) -> int:
        return dict((v, n) for n, v in Image.open(io.BytesIO(png)).convert("L").getcolors()).get(0, 0)

    s["elementy"] = [uklad.element("pasek", 0, 0, w=400, h=300, encja="sensor.termometr_bateria",
                                   wyglad_paska="bateria", alarm="ponizej", prog=20, ladowanie="sensor.magazyn_moc")]
    s = uklad.waliduj([s])[0]
    assert {"sensor.termometr_bateria", "sensor.magazyn_moc"} <= uklad.zrodla(s)[0]
    assert czarnych(await manager.async_preview(s)) > 400 * 300 // 2
    s["elementy"][0]["prog"] = 10
    assert czarnych(await manager.async_preview(s)) < 400 * 300 // 2
    assert not elementy.laduje(dane.stany.get("sensor.magazyn_moc") or manager._stan("sensor.magazyn_moc"))
    await _zakoncz(hass, entry)


async def test_automatyczna_zmiana_strony(hass: HomeAssistant, modul, hass_storage) -> None:
    from pytest_homeassistant_custom_component.common import async_fire_time_changed

    from custom_components.sih_panel import uklad

    await _dane_ha(hass)
    entry = _wpis()
    manager = await _uruchom(hass, entry)
    a, b, c = (uklad.szablon_pusty(n) for n in ("A", "B", "C"))
    b["domyslna"], b["powrot_min"] = True, 1   # przy automatycznej zmianie powrót się nie włącza
    await manager.async_save_pages([a, b, c])
    await manager.async_show_page("A")

    async def czekaj(s: float) -> None:
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=s))
        await hass.async_block_till_done()

    eid, st = await _stan(hass, "number", "zmiana_co", entry)
    assert st.state == "0"
    await czekaj(400)
    assert manager.current_page["nazwa"] == "B"   # wyłączona – działa zwykły powrót na domyślną
    await manager.async_show_page("A")

    await hass.services.async_call("number", "set_value", {"entity_id": eid, "value": 5}, blocking=True)
    assert hass.states.get(eid).state == "5"
    await czekaj(200)
    assert manager.current_page["nazwa"] == "A"   # przed czasem; powrót (1 min) nie działa
    await czekaj(310)
    assert manager.current_page["nazwa"] == "B"
    await czekaj(310)
    assert manager.current_page["nazwa"] == "C"
    await czekaj(310)
    assert manager.current_page["nazwa"] == "A"   # po ostatniej znowu pierwsza

    # Strona „na chwilę” ma pierwszeństwo – zmiana dopiero po jej końcu
    await hass.services.async_call(DOMAIN, "pokaz_strone", {"strona": "C", "na_ile": {"minutes": 8}}, blocking=True)
    await czekaj(310)
    assert manager.current_page["nazwa"] == "C"
    await czekaj(490)
    assert manager.current_page["nazwa"] == "A"   # koniec chwili → poprzednia, odliczanie od nowa

    # Zapamiętane po ponownym uruchomieniu; 0 wyłącza
    await _zakoncz(hass, entry)
    assert hass_storage[f"{DOMAIN}.{entry.entry_id}"]["data"]["zmiana_co"] == 5
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(eid).state == "5"
    await hass.services.async_call("number", "set_value", {"entity_id": eid, "value": 0}, blocking=True)
    await entry.runtime_data.async_show_page("B")   # domyślna – nic jej już nie zmienia
    await czekaj(400)
    assert entry.runtime_data.current_page["nazwa"] == "B"
    await _zakoncz(hass, entry)


@pytest.mark.parametrize(
    ("sekundy", "opis"),
    [(0, "0 s"), (59, "59 s"), (60, "1 min"), (3599, "59 min"), (3600, "1 h 0 min"),
     (86399, "23 h 59 min"), (86400, "1 d 0 h 0 min"), (273600, "3 d 4 h 0 min")],
)
def test_opis_czasu_pracy(sekundy: int, opis: str) -> None:
    from custom_components.sih_panel.sensor import opis_czasu

    assert opis_czasu(sekundy) == opis


async def test_temperatury_i_restart(hass: HomeAssistant, modul) -> None:
    await _dane_ha(hass)
    entry = _wpis()
    await _uruchom(hass, entry)
    await modul.wyslij({"typ": "witaj", "wersja": "v0.1.2", "rssi": -50})
    await hass.async_block_till_done()

    _, uklad = await _stan(hass, "sensor", "temp_uklad", entry)
    _, ekran = await _stan(hass, "sensor", "temp_ekran", entry)
    assert uklad.state == "46.4" and uklad.attributes["unit_of_measurement"] == "°C"
    assert ekran.state == "25"
    _, praca = await _stan(hass, "sensor", "czas_pracy", entry)
    assert praca.state == "2 h 3 min" and "unit_of_measurement" not in praca.attributes

    # Bez odczytu czujnika przy ekranie (-128) – niedostępny; kolejny stan co minutę odświeża
    modul.status = {"chip_temp": 47.0, "uptime": 12, "ekran": {"temp_czujnik": -128}}
    await modul.wyslij({"typ": "stan", "wersja": "v0.1.2", "rssi": -51})
    await hass.async_block_till_done()
    _, uklad = await _stan(hass, "sensor", "temp_uklad", entry)
    _, ekran = await _stan(hass, "sensor", "temp_ekran", entry)
    assert uklad.state == "47.0" and ekran.state == "unavailable"
    _, praca = await _stan(hass, "sensor", "czas_pracy", entry)
    assert praca.state == "12 s"   # po restarcie modułu od zera

    eid, przycisk = await _stan(hass, "button", "restart", entry)
    assert przycisk.attributes["device_class"] == "restart"
    await hass.services.async_call("button", "press", {"entity_id": eid}, blocking=True)
    assert modul.restarty == 1
    await _zakoncz(hass, entry)


async def test_przyciski_i_pelne_odswiezenie(hass: HomeAssistant, modul) -> None:
    await _dane_ha(hass)
    entry = _wpis(["pulpit", "test"])
    manager = await _uruchom(hass, entry)
    await modul.wyslij({"typ": "witaj", "wersja": "v0.1.3", "rssi": -50})
    await hass.async_block_till_done()

    # Następna strona – jak dotknięcie przycisku na module
    eid, _ = await _stan(hass, "button", "nastepna_strona", entry)
    await hass.services.async_call("button", "press", {"entity_id": eid}, blocking=True)
    assert manager.page_index == 1

    # Pełne odświeżenie – ta sama strona jeszcze raz, z flagą pełnego
    ile = len(modul.obrazy)
    eid, _ = await _stan(hass, "button", "pelne_odswiezenie", entry)
    await hass.services.async_call("button", "press", {"entity_id": eid}, blocking=True)
    assert len(modul.obrazy) == ile + 1 and modul.obrazy[-1][1] is True

    # Co ile szybkich – odczyt z modułu i zapis do modułu
    eid, st = await _stan(hass, "number", "pelne_co", entry)
    assert st.state == "30"
    await hass.services.async_call("number", "set_value", {"entity_id": eid, "value": 10}, blocking=True)
    assert modul.ekran == [{"pelne_co": 10}] and hass.states.get(eid).state == "10"
    await _zakoncz(hass, entry)


# ── Powiadomienia ─────────────────────────────────────────────────────────────

async def test_powiadomienia(hass: HomeAssistant, modul) -> None:
    from pytest_homeassistant_custom_component.common import async_fire_time_changed

    from custom_components.sih_panel.powiadomienia import dobierz_ikone

    assert dobierz_ikone("Pralnia", "Pranie skończone") == "washing-machine"
    assert dobierz_ikone("Kurier", "przed deszczem") == "package-variant-closed"   # najpierw tytuł
    assert dobierz_ikone("", "Coś innego") == "bell-outline"

    await _dane_ha(hass)
    entry = _wpis(["pulpit", "test"])
    manager = await _uruchom(hass, entry)
    zdarzenia = []
    hass.bus.async_listen(EVENT_BUTTON, lambda e: zdarzenia.append(e.data["typ"]))

    # notify.send_message – encja nazywa się jak urządzenie
    eid, st = await _stan(hass, "notify", "powiadomienie", entry)
    assert eid == "notify.sih_note" and st is not None
    ile = len(modul.obrazy)
    await hass.services.async_call(
        "notify", "send_message", {"entity_id": eid, "title": "Pralnia", "message": "Pranie skończone"}, blocking=True
    )
    assert len(modul.obrazy) == ile + 1 and modul.obrazy[-1][1] is True   # pierwsze – pełne odświeżenie
    p = manager.powiadomienia[0]
    assert (p.tytul, p.tresc, p.wyglad) == ("Pralnia", "Pranie skończone", "ekran")
    assert p.znika - p.przyszlo == timedelta(minutes=30)                   # domyślny czas z opcji

    # Akcja z pełnymi polami – czeka w kolejce, bez pełnego odświeżenia
    await hass.services.async_call(DOMAIN, "powiadom", {
        "tytul": "Deszcz", "tresc": "Zamknij okno", "wyglad": "pasek", "na_ile": {"minutes": 2},
    }, blocking=True)
    assert len(manager.powiadomienia) == 2 and modul.obrazy[-1][1] is False
    assert manager.powiadomienia[1].znika is None   # czas liczy się dopiero od pokazania

    # Dotknięcie zamyka bieżące (strona się nie zmienia, zdarzenie idzie dalej)
    await modul.wyslij({"typ": "przycisk", "akcja": "single"})
    await hass.async_block_till_done()
    assert manager.page_index == 0 and zdarzenia == ["single"]
    assert [x.tytul for x in manager.powiadomienia] == ["Deszcz"]
    assert manager.powiadomienia[0].znika is not None

    # Po czasie znika samo
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=3))
    await hass.async_block_till_done()
    assert manager.powiadomienia == []

    # Akcja zamykania – wszystkie naraz
    for i in range(3):
        await manager.async_powiadom(f"Nr {i}", na_ile=timedelta(0))
    assert manager.powiadomienia[0].znika is None   # 0 – do zamknięcia przyciskiem
    await hass.services.async_call(DOMAIN, "zamknij_powiadomienie", {"wszystkie": True}, blocking=True)
    assert manager.powiadomienia == [] and modul.obrazy[-1][1] is True
    await modul.wyslij({"typ": "przycisk", "akcja": "single"})
    await hass.async_block_till_done()
    assert manager.page_index == 1   # bez powiadomienia przycisk znów zmienia stronę
    await _zakoncz(hass, entry)


# ── Warunki stron ─────────────────────────────────────────────────────────────

def test_warunek_strony_i_godziny() -> None:
    from datetime import date, datetime

    from custom_components.sih_panel import uklad
    from custom_components.sih_panel.render import StanEncji, Wydarzenie

    teraz = datetime(2026, 12, 21, 14, 32, tzinfo=dt_util.get_default_time_zone())
    assert uklad.w_godzinach({}, teraz)
    assert uklad.w_godzinach({"godz_od": "06:00", "godz_do": "22:00"}, teraz)
    assert not uklad.w_godzinach({"godz_od": "22:00", "godz_do": "06:00"}, teraz)   # przez północ
    kal = {"calendar.smieci": [Wydarzenie("Plastik i metal", date(2026, 12, 22), date(2026, 12, 23))]}
    s = {"warunek": "kalendarz", "warunek_encja": "calendar.smieci", "warunek_wartosc": "plastik, papier"}
    assert uklad.strona_dostepna(s, {}, kal, teraz)                                  # jutro – domyślnie
    assert not uklad.strona_dostepna({**s, "warunek_dzien": "dzis"}, {}, kal, teraz)
    assert not uklad.strona_dostepna({**s, "warunek_wartosc": "szkło"}, {}, kal, teraz)
    st = {"sensor.t": StanEncji(stan="3.5")}
    assert uklad.strona_dostepna({"warunek": "ponizej", "warunek_encja": "sensor.t", "warunek_wartosc": "4"}, st, {}, teraz)
    # „Pomiń pustą”: wszystkie elementy z warunkiem ukryte
    el = uklad.element("tekst", 0, 0, pokaz_gdy="powyzej", pokaz_encja="sensor.t", pokaz_wartosc="10")
    pusta = {"pomin_puste": True, "elementy": [el, uklad.element("linia", 0, 0)]}
    assert not uklad.strona_dostepna(pusta, st, {}, teraz)
    assert uklad.strona_dostepna({**pusta, "pomin_puste": False}, st, {}, teraz)
    # Walidacja pól strony
    strona = {**uklad.szablon_pusty("A"), "czas_min": 2, "godz_od": "6:00", "godz_do": "24:00", "warunek": "kalendarz",
              "warunek_encja": "calendar.smieci", "warunek_dzien": "jutro", "pomin_puste": True, "od_razu": True}
    assert uklad.waliduj([strona])[0]["godz_do"] == "24:00"
    with pytest.raises(Exception):
        uklad.waliduj([{**strona, "godz_od": "25:00"}])


async def test_strony_warunkowe_w_rotacji(hass: HomeAssistant, modul) -> None:
    from pytest_homeassistant_custom_component.common import async_fire_time_changed

    from custom_components.sih_panel import uklad

    await _dane_ha(hass)
    hass.states.async_set("input_boolean.goscie", "off")
    entry = _wpis()
    manager = await _uruchom(hass, entry)
    a, b, c = (uklad.szablon_pusty(n) for n in ("A", "B", "C"))
    b.update(warunek="rowny", warunek_encja="input_boolean.goscie", warunek_wartosc="on", od_razu=True)
    c["czas_min"] = 2
    await manager.async_save_pages([a, b, c])
    await manager.async_show_page("A")

    async def czekaj(s: float) -> None:
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=s))
        await hass.async_block_till_done()

    # B bez spełnionego warunku – przycisk i wskaźnik stron ją pomijają
    await manager.async_next_page(1)
    assert manager.current_page["nazwa"] == "C"
    assert manager._snapshot().stron == 2
    await manager.async_next_page(-1)
    assert manager.current_page["nazwa"] == "A"

    # Warunek spełniony – „pokaż od razu”, potem zwykła strona w rotacji
    hass.states.async_set("input_boolean.goscie", "on")
    await hass.async_block_till_done()
    assert manager.current_page["nazwa"] == "B"
    assert manager._snapshot().stron == 3
    # Bieżąca strona traci warunek – panel przechodzi dalej
    hass.states.async_set("input_boolean.goscie", "off")
    await hass.async_block_till_done()
    assert manager.current_page["nazwa"] == "C"

    # Własny czas strony działa także przy wyłączonej „Zmianie strony co”
    assert manager.zmiana_co == 0 and manager.czas_strony() == 2
    await czekaj(130)
    assert manager.current_page["nazwa"] == "A"
    await czekaj(400)
    assert manager.current_page["nazwa"] == "A"   # A nie ma własnego czasu
    await _zakoncz(hass, entry)


# ── Kalendarz z kartki, odliczanie, słupki ────────────────────────────────────

def test_swieta_i_imieniny() -> None:
    from datetime import date
    from zoneinfo import ZoneInfo

    from custom_components.sih_panel import swieta

    assert len(swieta.IMIENINY) == 366 and all(swieta.IMIENINY.values())
    assert swieta.wielkanoc(2026) == date(2026, 4, 5) and swieta.wielkanoc(2027) == date(2027, 3, 28)
    assert swieta.imieniny(date(2026, 12, 21)) == ["Tomasza", "Piotra", "Seweryna"]
    assert swieta.imieniny(date(2026, 12, 21), 1) == ["Tomasza"]
    waw = ZoneInfo("Europe/Warsaw")
    nazwy = lambda d: [n for n, _ in swieta.swieta(d, strefa=waw)]   # noqa: E731
    assert "Boże Ciało" in nazwy(date(2026, 6, 4))
    assert "Przesilenie zimowe – najkrótszy dzień" in nazwy(date(2026, 12, 21))
    assert "Pierwszy dzień wiosny" in nazwy(date(2026, 3, 20))
    assert ("Wigilia", "wolne") in swieta.swieta(date(2026, 12, 24))
    assert nazwy(date(2026, 9, 13)) == ["Dzień Programisty"]
    assert swieta.swieta(date(2026, 12, 21), nietypowe=False) == []
    assert (swieta.tydzien(date(2026, 12, 21)), swieta.dzien_roku(date(2026, 12, 21)),
            swieta.do_konca_roku(date(2026, 12, 21))) == (52, 355, 10)


def test_odliczanie_i_slupki() -> None:
    from datetime import date, datetime
    from zoneinfo import ZoneInfo

    from custom_components.sih_panel import elementy as E, uklad
    from custom_components.sih_panel.pages import renderuj
    from custom_components.sih_panel.render import DanePanelu, StanEncji, Wydarzenie

    strefa = ZoneInfo("Europe/Warsaw")
    teraz = datetime(2026, 12, 21, 14, 32, tzinfo=strefa)
    assert [E.opis_dni(n) for n in (0, 1, 3, -1, -5)] == ["dziś", "jutro", "za 3 dni", "wczoraj", "5 dni temu"]
    assert E.opis_dni(22, tygodnie=True) == "za 3 tygodnie" and E.opis_dni(40, tygodnie=True) == "za 6 tygodni"
    assert E.parsuj_date("27.06") == (None, 6, 27) and E.parsuj_date("2027-06-27") == (2027, 6, 27)
    assert E.parsuj_date("1.1.2027") == (2027, 1, 1) and E.parsuj_date("32.01") is None
    d = DanePanelu(
        teraz=teraz,
        stany={"input_datetime.ur": StanEncji(stan="2019-12-22"), "sensor.ts": StanEncji(stan="2027-01-05T23:30:00+00:00")},
        kalendarze={"calendar.dom": [Wydarzenie("Przegląd auta", date(2027, 1, 31), date(2027, 2, 1))]},
    )
    el = lambda **kw: uklad.element("odliczanie", 0, 0, **kw)   # noqa: E731
    assert E.termin_odliczania(el(data="24.12"), d)[0] == date(2026, 12, 24)
    assert E.termin_odliczania(el(data="20.12"), d)[0] == date(2027, 12, 20)   # co roku – już było
    assert E.termin_odliczania(el(data="20.12.2026", co_roku=False), d)[0] == date(2026, 12, 20)
    assert E.termin_odliczania(el(data_z="encja", encja="input_datetime.ur"), d)[0] == date(2026, 12, 22)
    assert E.termin_odliczania(el(data_z="encja", encja="sensor.ts", co_roku=False), d)[0] == date(2027, 1, 6)
    assert E.termin_odliczania(el(data_z="kalendarz", encja="calendar.dom", filtr="przegląd"), d) == (date(2027, 1, 31), "Przegląd auta")
    # Słupki: 7 dni, brakujące dni puste, ostatni = dziś
    poczatek = lambda dz: datetime.combine(dz, datetime.min.time(), tzinfo=strefa).timestamp()   # noqa: E731
    pkt = [(poczatek(date(2026, 12, 15)), 11.2), (poczatek(date(2026, 12, 21)), 8.4)]
    kub = E.kubelki_slupkow("7d", pkt, teraz)
    assert len(kub) == 7 and kub[0] == ("wt", 11.2) and kub[-1] == ("dziś", 8.4) and kub[3][1] is None
    assert [p for p, _ in E.kubelki_slupkow("12m", [], teraz)][-1] == "gru"
    assert len(E.kubelki_slupkow("24h", [], teraz)) == 24
    # Wszystkie nowe elementy rysują się bez błędu (wprost, bo rysuj_uklad połyka wyjątki)
    d.slupki = {uklad.klucz_slupkow("sensor.e", "7d", "auto"): pkt}
    d.stany["sensor.e"] = StanEncji(stan="5", jednostka="kWh")
    strona = {"typ": "uklad", "elementy": [
        uklad.element("odliczanie", 10, 10), uklad.element("odliczanie", 200, 10, wyglad_odl="liczba", data="1.1.2027"),
        uklad.element("odliczanie", 10, 140, w=380, h=24, wyglad_odl="wiersz", data_z="kalendarz", encja="calendar.dom"),
        uklad.element("imieniny", 10, 170, w=380, h=60, info=True),
        uklad.element("encja", 10, 230, w=380, h=60, encja="sensor.e", styl="slupki"),
    ]}
    for el in strona["elementy"]:
        E.RYSUJ[el["typ"]](E.Plotno(), el, d)
    assert len(renderuj(strona, d).urzadzenie) == BAJTY_1BIT


async def test_slupki_ze_statystyk(hass: HomeAssistant, modul) -> None:
    from datetime import datetime

    from custom_components.sih_panel import uklad

    await _dane_ha(hass)
    hass.states.async_set("sensor.energia", "1234", {"state_class": "total_increasing", "unit_of_measurement": "kWh"})
    hass.states.async_set("sensor.temp", "1.5", {"state_class": "measurement"})
    entry = _wpis()
    manager = await _uruchom(hass, entry)
    zapytania = []
    dzis = dt_util.start_of_local_day()

    def statystyki(_hass, start, koniec, ids, okres, jednostki, typy):
        zapytania.append((next(iter(ids)), start, okres, typy))
        pole = next(iter(typy))
        if okres == "5minute":   # trwająca godzina
            return {next(iter(ids)): [{"start": start.timestamp(), pole: 0.5}, {"start": start.timestamp() + 300, pole: 0.25}]}
        return {next(iter(ids)): [{"start": (dzis - timedelta(days=1)).timestamp(), pole: 11.5},
                                  {"start": datetime.fromtimestamp(dzis.timestamp(), dt_util.UTC), pole: 3.0}]}

    instancja = SimpleNamespace(async_add_executor_job=lambda fn, *a: hass.async_add_executor_job(fn, *a))
    strona = uklad.szablon_pusty("Energia")
    strona["elementy"] += [uklad.element("encja", 10, 10, w=380, h=150, encja="sensor.energia", styl="slupki"),
                           uklad.element("encja", 10, 170, w=380, h=90, encja="sensor.temp", styl="slupki", okres="24h")]
    with (
        patch("homeassistant.components.recorder.get_instance", return_value=instancja),
        patch("homeassistant.components.recorder.statistics.statistics_during_period", statystyki),
    ):
        await manager.async_save_pages([strona])
    assert {(z[0], z[2], frozenset(z[3])) for z in zapytania} == {
        ("sensor.energia", "day", frozenset({"change"})), ("sensor.temp", "hour", frozenset({"mean"})),
        ("sensor.energia", "5minute", frozenset({"change"})), ("sensor.temp", "5minute", frozenset({"mean"}))}
    start_dni = next(z[1] for z in zapytania if z[0] == "sensor.energia")
    assert dt_util.as_local(start_dni) == dzis - timedelta(days=6)
    dane = manager._snapshot()
    assert dane.slupki[uklad.klucz_slupkow("sensor.energia", "7d", "auto")][-1] == (dzis.timestamp(), 3.75)
    # Słupek trwającej godziny nie jest pusty
    assert dane.slupki[uklad.klucz_slupkow("sensor.temp", "24h", "auto")][-1][1] == pytest.approx(0.375)
    await _zakoncz(hass, entry)


# ── Podpowiedzi, słońce i księżyc ─────────────────────────────────────────────

def test_ikony_po_slowach() -> None:
    from custom_components.sih_panel.elementy import ikona_wydarzenia
    from custom_components.sih_panel.powiadomienia import dobierz_ikone

    assert dobierz_ikone("Window open") == "window-open-variant"        # nie „wind”
    assert dobierz_ikone("Elektryk będzie jutro") == "bell-outline"     # nie „lek”
    assert dobierz_ikone("Automatyka") == "bell-outline"                # nie „auto”
    assert dobierz_ikone("Zaczyna padać") == "weather-pouring"
    assert ikona_wydarzenia("Bio") == ikona_wydarzenia("Bioodpady") == "leaf"
    assert ikona_wydarzenia("Plastik i metal") == "recycle"
    assert ikona_wydarzenia("Pilot do bramy") == "calendar-blank-outline"   # nie „lot ”


def test_niebo() -> None:
    from datetime import UTC, date, datetime
    from zoneinfo import ZoneInfo

    from custom_components.sih_panel import niebo

    waw = ZoneInfo("Europe/Warsaw")
    for dzien, wsch, zach in ((date(2026, 12, 21), "07:43", "15:25"), (date(2026, 6, 21), "04:14", "21:01")):
        a, b, dl = niebo.dzien_slonca(dzien, 52.23, 21.01, waw)
        for t, wzor in ((a, wsch), (b, zach)):
            g, m = map(int, wzor.split(":"))
            assert abs((t - datetime(dzien.year, dzien.month, dzien.day, g, m, tzinfo=waw)).total_seconds()) < 120
        assert dl == (b - a).total_seconds()
    assert niebo.dzien_slonca(date(2026, 12, 21), 69.65, 18.96, waw) == (None, None, 0.0)       # noc polarna
    assert niebo.dzien_slonca(date(2026, 6, 21), 69.65, 18.96, waw) == (None, None, 86400.0)
    for od, kat, wzor in ((datetime(2026, 12, 20, tzinfo=UTC), 180, datetime(2026, 12, 24, 1, 28, tzinfo=UTC)),
                          (datetime(2026, 8, 1, tzinfo=UTC), 0, datetime(2026, 8, 12, 17, 37, tzinfo=UTC))):
        assert abs((niebo.nastepna_faza(od, kat) - wzor).total_seconds()) < 2700
    assert niebo.ksiezyc(date(2026, 12, 23), waw) == ("przybywa", "pełnia", date(2026, 12, 24))
    assert niebo.ksiezyc(date(2026, 12, 24), waw) == ("pełnia", "nów", date(2027, 1, 7))


def test_podpowiedzi() -> None:
    from datetime import date, datetime
    from zoneinfo import ZoneInfo

    from custom_components.sih_panel import elementy as E, uklad
    from custom_components.sih_panel.render import DanePanelu, Pogoda, Prognoza, StanEncji, Wydarzenie

    teraz = datetime(2026, 12, 23, 14, 32, tzinfo=ZoneInfo("Europe/Warsaw"))
    godziny = [Prognoza(czas=teraz.replace(minute=0) + timedelta(hours=h), stan="rainy" if h >= 3 else "cloudy", temp=5.0)
               for h in range(14)]
    d = DanePanelu(
        teraz=teraz, pogoda=Pogoda(stan="cloudy", temp=5.0, godziny=godziny), miejsce=(50.29, 21.42),
        stany={"binary_sensor.o": StanEncji("on", "Okno sypialnia", klasa="window", domena="binary_sensor"),
               "binary_sensor.d": StanEncji("off", "Drzwi", klasa="door", domena="binary_sensor"),
               "sensor.b": StanEncji("8", "Termometr Bateria", "%", "battery", domena="sensor")},
        kalendarze={"calendar.a": [Wydarzenie("Plastik", date(2026, 12, 24), date(2026, 12, 25)),
                                   Wydarzenie("Dentysta", date(2026, 12, 23), date(2026, 12, 24), "09:00")]},
    )
    el = uklad.element("podpowiedzi", 0, 0, encja="calendar.a")
    assert [p.tekst for p in E.lista_podpowiedzi(el, d)] == [   # wizyta z 9:00 już minęła
        "Zamknij, deszcz ok. 17:00: Okno sypialnia", "Weź parasol: deszcz ok. 17:00", "Wystaw na jutro: Plastik",
        "Jutro wolne: Wigilia", "Słaba bateria: Termometr (8%)"]
    wyl = {**el, "encja": "", "pod_pogoda": False, "pod_wolne": False, "pod_baterie": False}
    assert [p.tekst for p in E.lista_podpowiedzi(wyl, d)] == ["Otwarte: Okno sypialnia"]
    assert E.lista_podpowiedzi({**wyl, "pod_otwarte": False}, d) == []
    # Rysowanie bez wyjątku: także pusta lista, czarne tło, tryb szary i mały element
    elementy = [el, {**wyl, "pod_otwarte": False}, uklad.element("slonce", 0, 0), uklad.element("slonce", 0, 0, tlo="czarne"),
                uklad.element("slonce", 0, 0, w=60, h=30), uklad.element("slonce", 0, 0, w=150, h=200)]
    for e in elementy:
        for szary in (False, True):
            for godz in (3, 14, 22):
                d.teraz = teraz.replace(hour=godz)
                E.RYSUJ[e["typ"]](E.Plotno(szary), e, d)
    strona = {**uklad.szablon_pusty("Dziś"), "elementy": [{**e, "id": f"e{i}"} for i, e in enumerate(elementy)]}
    assert uklad.waliduj([strona])[0]["elementy"][0]["pod_pogoda"] is True


async def test_podpowiedzi_z_ha(hass: HomeAssistant, modul) -> None:
    """Element sam znajduje czujniki otwarcia i baterii; wydarzenie do północy nie zajmuje następnego dnia."""
    from custom_components.sih_panel import uklad

    await _dane_ha(hass)
    hass.states.async_set("binary_sensor.okno", "off", {"device_class": "window", "friendly_name": "Okno"})
    hass.states.async_set("sensor.bat", "5", {"device_class": "battery", "friendly_name": "Pilot Bateria"})
    hass.states.async_set("calendar.dom", "off")
    dzis = dt_util.start_of_local_day()

    async def get_events(call: ServiceCall):
        return {"calendar.dom": {"events": [{"summary": "Kino", "start": (dzis + timedelta(hours=20)).isoformat(),
                                             "end": (dzis + timedelta(days=1)).isoformat()}]}}

    hass.services.async_register("calendar", "get_events", get_events, supports_response=SupportsResponse.ONLY)
    entry = _wpis()
    manager = await _uruchom(hass, entry)
    strona = uklad.szablon_pusty("Dziś")
    strona["elementy"].append(uklad.element("podpowiedzi", 10, 10, encja="calendar.dom"))
    await manager.async_save_pages([strona])
    dane = manager._snapshot()
    assert {"binary_sensor.okno", "sensor.bat"} <= dane.stany.keys()
    assert dane.miejsce == (hass.config.latitude, hass.config.longitude)
    w = dane.kalendarze["calendar.dom"][0]
    assert (w.start, w.koniec) == (dzis.date(), dzis.date() + timedelta(days=1))
    # Otwarcie okna od razu planuje odświeżenie panelu
    hass.states.async_set("binary_sensor.okno", "on", {"device_class": "window", "friendly_name": "Okno"})
    await hass.async_block_till_done()
    assert manager._zmiana_cancel is not None
    await _zakoncz(hass, entry)


def test_brakujace_znaki() -> None:
    """Jednostki i symbole spoza czcionki pikselowej mają zastępstwo – żaden tekst nie zostawia prostokąta."""
    from custom_components.sih_panel import render as R

    if not (R.FONTS / "TRMNL16-Bold.ttf").is_file():
        pytest.skip("czcionki pobiera dopiero uruchomiona integracja")
    teksty = ["0,04 m³", "12 m²", "415 ppm CO₂", "8 μg/m³", "8 µg/m³", "21 ℃", "Ω ± ½ °", "→ ↑ ↓ ✓ ★", "Київ", "m⁻³", "Żółć – „ok”…"]
    for rozmiar in (12, 16, 21, 36):
        for gruby in (False, True):
            f = R.font_dla(rozmiar, gruby)
            for tekst in teksty:
                czesci = R.segmenty(tekst, f)
                assert all(R._ma_znak(fc, z) for t, fc in czesci for z in t), (rozmiar, tekst, czesci)
                c = R.Plotno()
                x0, _, x1, _ = c.ramka((0, 0), tekst, f)
                assert abs((x1 - x0) - c.szer(tekst, f)) <= 4
                c.tekst((200, 150), tekst, f, anchor="mm")
    f = R.font_dla(16)
    assert "".join(t for t, _ in R.segmenty("m³", f)) == "m³"               # znak zostaje, zmienia się czcionka
    assert R.segmenty("🎂 Urodziny 🎉", f) == (("Urodziny ", f),)            # emoji pominięte
    assert R.segmenty("Zwykły tekst", f) == (("Zwykły tekst", f),)


def test_pogrubienie() -> None:
    """„Pogrubienie” działa w każdym elemencie z tekstem i nie przechodzi na następny."""
    from datetime import date, datetime
    from zoneinfo import ZoneInfo

    from custom_components.sih_panel import elementy as E, uklad
    from custom_components.sih_panel.render import DanePanelu, Pogoda, StanEncji, Wydarzenie

    teraz = datetime(2026, 12, 23, 14, 32, tzinfo=ZoneInfo("Europe/Warsaw"))
    d = DanePanelu(
        teraz=teraz, miejsce=(50.29, 21.42), pogoda=Pogoda(stan="rainy", temp=6.0, dzis_min=4.0, dzis_max=6.0), zadania=["Mleko"],
        stany={"sensor.b": StanEncji("8", "Pilot Bateria", "%", "battery", domena="sensor")},
        kalendarze={"calendar.a": [Wydarzenie("Papier", date(2026, 12, 29), date(2026, 12, 30))]},
        slupki={uklad.klucz_slupkow("sensor.b", "7d", "auto"): [(teraz.timestamp(), 3.0)]},
    )

    def rysuj(el: dict) -> bytes:
        c = E.Plotno()
        E.RYSUJ[el["typ"]](c, el, d)
        assert c.gruby is False
        return c.img.tobytes()

    pola = {"pasek": {"encja": "sensor.b"}, "kalendarz": {"encja": "calendar.a"}, "odliczanie": {"czarne_od": -1}}
    for typ in ("pasek", "baterie", "pogoda", "zadania", "kalendarz", "odliczanie", "imieniny", "podpowiedzi", "slonce"):
        el = uklad.element(typ, 0, 0, **pola.get(typ, {}))
        zwykly = rysuj(el)
        assert zwykly != rysuj({**el, "gruby": True}), typ
        el.pop("gruby")
        assert rysuj(el) == zwykly, typ   # strona zapisana przed tą opcją – bez zmian
    for styl in ("wiersz", "kafel", "slupki"):
        el = uklad.element("encja", 0, 0, w=300, h=140, encja="sensor.b", styl=styl)
        assert rysuj(el) != rysuj({**el, "gruba_nazwa": True}), styl


def test_przycisk_i_kolor_od_stanu() -> None:
    """Styl „Przycisk”: czarny, gdy włączone; własne teksty, ikona i czas zmiany; stare elementy bez zmian."""
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from custom_components.sih_panel import elementy as E, uklad
    from custom_components.sih_panel.render import DanePanelu, StanEncji

    teraz = datetime(2026, 12, 23, 14, 32, tzinfo=ZoneInfo("Europe/Warsaw"))

    def st(stan: str, minut: float = 41, domena: str = "light", **k) -> StanEncji:
        return StanEncji(stan, "Hol", domena=domena, zmieniono=teraz - timedelta(minutes=minut), **k)

    def rysuj(stan: StanEncji, **pola) -> E.Plotno:
        c = E.Plotno()
        el = uklad.element("encja", 0, 0, encja="light.h", **{"w": 180, "h": 50, "styl": "przycisk", "tlo": "ramka", **pola})
        E.RYSUJ["encja"](c, el, DanePanelu(teraz=teraz, stany={"light.h": stan}))
        return c

    def czarny(c: E.Plotno) -> bool:
        return c.img.getpixel((90, 1)) == 0 and c.img.getpixel((90, 3)) == 0

    # Kolor kafelka według stanu
    for tryb, wartosc, stan, wynik in (
        ("nigdy", "", "on", False), ("wlaczone", "", "on", True), ("wlaczone", "", "off", False),
        ("wlaczone", "", "unavailable", False), ("wylaczone", "", "unavailable", False), ("wylaczone", "", "off", True),
        ("rowny", "off, idle", "off", True), ("rowny", "idle", "off", False),
        ("powyzej", "20,5", "21", True), ("ponizej", "20", "21", False), ("powyzej", "20", "on", False),
    ):
        assert czarny(rysuj(st(stan), czarne_gdy=tryb, czarne_wartosc=wartosc)) is wynik, (tryb, wartosc, stan)
    for styl in ("wiersz", "kafel", "wartosc", "wykres"):
        assert czarny(rysuj(st("on"), styl=styl, tlo="brak", czarne_gdy="wlaczone")), styl
    # Alert w kafelku, który już jest czarny, nie odwraca go drugi raz
    dym = st("on", domena="binary_sensor", klasa="smoke")
    assert czarny(rysuj(dym)) and czarny(rysuj(dym, czarne_gdy="wlaczone"))

    # Własne teksty i ikona
    el = uklad.element("encja", 0, 0, tekst_wl="Świeci", tekst_wyl="Zgaszone", ikona_wl="mdi:ceiling-light")
    assert E.tekst_encji(st("on"), el) == "Świeci"
    assert E.tekst_encji(st("off"), el) == "Zgaszone"
    assert E.tekst_encji(st("unavailable"), el) == "—"
    assert E.tekst_encji(st("21", domena="sensor", jednostka="°C"), el) == "21°C"
    assert E.ikona_encji(st("on"), el) != E.ikona_encji(st("on"), {**el, "ikona_wl": ""})
    assert E.ikona_encji(st("off"), el) == E.ikona_encji(st("off"), {**el, "ikona_wl": ""})

    # Kiedy stan się zmienił
    def zm(minut: float, tryb: str) -> str:
        return E.tekst_zmiany(st("on", minut), tryb, teraz)

    assert [zm(m, "godzina") for m in (12, 24 * 60, 5 * 24 * 60)] == ["od 14:20", "od wczoraj 14:32", "od 18.12"]
    assert [zm(m, "ile") for m in (-1, 4, 5, 9, 59, 60, 1439, 1440, 4400)] == [
        "przed chwilą", "przed chwilą", "5 min temu", "5 min temu", "55 min temu", "1 h temu", "23 h temu",
        "1 dzień temu", "3 dni temu"]
    assert zm(5, "brak") == "" and E.tekst_zmiany(StanEncji("on"), "ile", teraz) == ""
    for styl, h in (("przycisk", 50), ("przycisk", 24), ("kafel", 60), ("wiersz", 40), ("wiersz", 24)):
        bez = rysuj(st("on"), styl=styl, h=h, w=240, tlo="brak")
        assert bez.img.tobytes() != rysuj(st("on"), styl=styl, h=h, w=240, tlo="brak", zmiana="ile").img.tobytes(), (styl, h)
    # „Ile temu” zmienia się skokami – ekran nie odświeża się co minutę
    assert rysuj(st("on", 41), zmiana="ile").img.tobytes() == rysuj(st("on", 44), zmiana="ile").img.tobytes()

    # Zapis z edytora
    strona = {"id": "a1", "nazwa": "Dom", "elementy": [{**el, "styl": "przycisk", "czarne_gdy": "wlaczone", "zmiana": "ile", "encja": "light.h"},
                                                       {**el, "id": "b2", "styl": "wykres", "zmiana": "ile", "encja": "sensor.x"}]}
    zapis = uklad.waliduj([strona])
    assert zapis[0]["elementy"][0]["czarne_gdy"] == "wlaczone"
    assert uklad.ze_zmiana(zapis) == {"light.h"}


async def test_czas_zmiany_po_restarcie(hass: HomeAssistant, modul, hass_storage) -> None:
    """Od kiedy trwa stan: chwilowa niedostępność i restart HA nie zerują czasu."""
    entry = _wpis()
    manager = await _uruchom(hass, entry)
    hass.states.async_set("light.hol", "on")
    strony = [{"id": "s1", "nazwa": "Dom", "elementy": [
        {"id": "e1", "typ": "encja", "x": 0, "y": 0, "w": 180, "h": 50, "encja": "light.hol", "styl": "przycisk", "zmiana": "godzina"}]}]
    await manager.async_save_pages(strony)
    od = hass.states.get("light.hol").last_changed
    assert manager._stan("light.hol").zmieniono == od

    # Zniknięcie z sieci i powrót z tym samym stanem
    hass.states.async_set("light.hol", "unavailable")
    hass.states.async_set("light.hol", "on")
    await hass.async_block_till_done()
    assert hass.states.get("light.hol").last_changed > od
    assert manager._stan("light.hol").zmieniono == od

    # Restart: stan znika, a po starcie pojawia się od nowa
    await _zakoncz(hass, entry)
    assert hass_storage[f"{DOMAIN}.{entry.entry_id}.zmiany"]["data"] == {"light.hol": ["on", od.isoformat()]}
    hass.states.async_remove("light.hol")
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    manager = entry.runtime_data
    hass.states.async_set("light.hol", "on")
    await hass.async_block_till_done()
    assert manager._stan("light.hol").zmieniono == od

    # Prawdziwa zmiana
    hass.states.async_set("light.hol", "off")
    await hass.async_block_till_done()
    assert manager._stan("light.hol").zmieniono == hass.states.get("light.hol").last_changed > od
    await _zakoncz(hass, entry)


def test_strona_pogody() -> None:
    """Pogoda na całą stronę: sekcje, szczegóły, dopasowanie do ramki i braki danych."""
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from custom_components.sih_panel import elementy as E, uklad
    from custom_components.sih_panel.render import DanePanelu, Pogoda, Prognoza

    teraz = datetime(2026, 12, 14, 14, 20, tzinfo=ZoneInfo("Europe/Warsaw"))
    pogoda = Pogoda(
        stan="cloudy", temp=-10.5, wilgotnosc=60, wiatr=21, wiatr_kierunek=315, cisnienie=1016, porywy=43, uv=2, zachmurzenie=75,
        dni=[Prognoza(teraz + timedelta(days=i), "rainy", 11, -7, 80, ilosc=3.5, wiatr=32) for i in range(8)],
        godziny=[Prognoza(teraz + timedelta(hours=i), "rainy", 9, opady=60, ilosc=0.4) for i in range(24)],
    )
    baza = uklad.SZABLONY["pogoda"]()["elementy"][0]

    def rysuj(p: Pogoda = pogoda, szary: bool = False, **pola) -> E.Plotno:
        c = E.Plotno(szary)
        E.RYSUJ["pogoda"](c, {**baza, **pola}, DanePanelu(teraz=teraz, pogoda=p))
        return c

    pelna = rysuj().img.tobytes()
    for pole in ("sek_teraz", "sek_godziny", "sek_dni", "wiatr_dni", "opady", "wilgotnosc", "porywy", "uv", "zachmurzenie", "pokaz_opis"):
        assert rysuj(**{pole: False}).img.tobytes() != pelna, pole
    assert rysuj(ile_godzin=6).img.tobytes() != pelna and rysuj(ile_dni=4).img.tobytes() != pelna
    # Pola bez danych z encji nic nie zmieniają (np. Met.no nie podaje widoczności)
    assert rysuj(zasieg=False, odczuwalna=False, rosa=False).img.tobytes() == pelna
    assert [n for n, _ in E._tabela_pogody(baza, pogoda)] == ["Wilgotność", "Wiatr", "Porywy", "Ciśnienie", "Indeks UV", "Chmury"]
    assert dict(E._tabela_pogody(baza, pogoda))["Wiatr"] == "21 km/h NW"
    # Każda wysokość, też bez prognozy i bez stanu: nic nie wychodzi poza ramkę ani nie zgłasza błędu
    for p in (pogoda, Pogoda(stan="sunny", temp=20), Pogoda()):
        for h in (30, 60, 90, 120, 170, 230, 288):
            for sekcje in ((True, True, True), (False, True, True), (False, False, True), (False, True, False), (False, False, False)):
                c = rysuj(p, x=0, y=0, w=400, h=h, **dict(zip(("sek_teraz", "sek_godziny", "sek_dni"), sekcje)))
                if h >= 90:
                    assert c.img.crop((0, h, 400, 300)).getextrema()[0] > 0, (h, sekcje)   # poniżej ramki sama biel
    rysuj(szary=True)


def test_miesiac_z_wydarzeniami() -> None:
    """Siatka miesiąca z tytułami: kilka kalendarzy, paski całodniowe, zakres tygodni, następny miesiąc."""
    from datetime import date, datetime
    from zoneinfo import ZoneInfo

    from custom_components.sih_panel import elementy as E, uklad
    from custom_components.sih_panel.render import DanePanelu, Wydarzenie as W

    kal = {
        "calendar.a": [W("Ferie", date(2026, 12, 12), date(2026, 12, 21)), W("Kino", date(2026, 12, 15), date(2026, 12, 16), "08:15"),
                       W("Dawno", date(2026, 12, 1), date(2026, 12, 2)), W("Nowy Rok", date(2027, 1, 1), date(2027, 1, 2))],
        "calendar.b": [W("Urodziny", date(2026, 12, 15), date(2026, 12, 16)), W("Ferie", date(2026, 12, 12), date(2026, 12, 21))],
    }
    baza = {**uklad.SZABLONY["kalendarz"]()["elementy"][0], "encja": "calendar.a"}

    def rysuj(dzien: int = 14, szary: bool = False, **pola) -> bytes:
        c = E.Plotno(szary)
        d = DanePanelu(teraz=datetime(2026, 12, dzien, 14, 20, tzinfo=ZoneInfo("Europe/Warsaw")), kalendarze=kal)
        E.RYSUJ["kalendarz"](c, {**baza, **pola}, d)
        return c.img.tobytes()

    zwykly = rysuj()
    for pola in ({"encja2": "calendar.b"}, {"ile_tygodni": 2}, {"ktory_miesiac": 1}, {"calodniowe": "czarne"}, {"calodniowe": "ramka"},
                 {"sasiednie": False}, {"pokaz_godziny": False}, {"filtr": "kino"}, {"rozmiar": 16}, {"encja": ""}):
        assert rysuj(**pola) != zwykly, pola
    assert rysuj(dzien=20) != zwykly                      # dziś zaznaczone
    for dzien in (1, 31):
        for pola in ({}, {"h": 60, "w": 100}, {"ile_tygodni": 6}, {"ktory_miesiac": 1, "szary": True}):
            rysuj(dzien=dzien, **pola)
    # To samo wydarzenie z dwóch kalendarzy tylko raz; stare widoki też łączą kalendarze
    d = DanePanelu(teraz=datetime(2026, 12, 14, 14, 20, tzinfo=ZoneInfo("Europe/Warsaw")), kalendarze=kal)
    oba = {**baza, "encja2": "calendar.b"}
    assert [w.tytul for w in E._wydarzenia(oba, d)] == ["Ferie", "Urodziny", "Kino", "Nowy Rok"]
    assert "Dawno" in [w.tytul for w in E._wszystkie_wydarzenia(oba, d)]
    assert uklad.kalendarze({"elementy": [oba]}) == {"calendar.a", "calendar.b"}


async def test_gotowe_strony_z_ha(hass: HomeAssistant, modul) -> None:
    """Szablony przechodzą zapis z edytora, a szczegóły pogody i opady trafiają z HA do rysowania."""
    from custom_components.sih_panel import uklad

    await _dane_ha(hass)
    hass.states.async_set(WEATHER, "rainy", {"temperature": 4.9, "wind_gust_speed": 43, "uv_index": 2, "cloud_coverage": 75,
                                             "visibility": 10, "dew_point": 3.1, "precipitation_unit": "mm"})
    dzis = dt_util.now().replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)

    async def get_forecasts(call: ServiceCall):
        return {WEATHER: {"forecast": [{"datetime": dzis.isoformat(), "condition": "rainy", "temperature": 5, "templow": 1,
                                        "precipitation": 3.5, "wind_speed": 32}]}}

    zapytania: list[ServiceCall] = []

    async def get_events(call: ServiceCall):
        zapytania.append(call)
        return {call.data["entity_id"][0] if isinstance(call.data["entity_id"], list) else call.data["entity_id"]: {"events": []}}

    hass.services.async_register("weather", "get_forecasts", get_forecasts, supports_response=SupportsResponse.ONLY)
    hass.services.async_register("calendar", "get_events", get_events, supports_response=SupportsResponse.ONLY)
    entry = _wpis()
    manager = await _uruchom(hass, entry)
    pogoda, kalendarz = uklad.SZABLONY["pogoda"](), uklad.SZABLONY["kalendarz"]()
    kalendarz["elementy"][0].update(encja="calendar.a", encja2="calendar.b")
    zapis = await manager.async_save_pages([pogoda, kalendarz])
    assert zapis[0]["elementy"][0]["wyglad"] == "strona" and zapis[1]["elementy"][0]["encja2"] == "calendar.b"
    p = manager._pogoda(WEATHER, dt_util.now())
    assert (p.porywy, p.uv, p.zachmurzenie, p.zasieg, p.rosa, p.opady_jedn) == (43, 2, 75, 10, 3.1, "mm")
    assert (p.dni[0].ilosc, p.dni[0].wiatr, p.godziny[0].ilosc) == (3.5, 32, 3.5)
    assert manager._kalendarze.keys() == {"calendar.a", "calendar.b"}
    # Siatka miesiąca pokazuje też koniec poprzedniego
    od = dt_util.parse_datetime(str(zapytania[0].data["start_date_time"]))
    assert dt_util.as_local(od).date() == dt_util.now().date().replace(day=1) - timedelta(days=6)
    await _zakoncz(hass, entry)


def _kursy(teraz, *kursy) -> dict:
    """Atrybuty encji jak z integracji Polish Transport: (linia, kierunek, za ile minut, opóźnienie albo None, dodatki)."""
    lista = [{
        "route": linia, "headsign": cel, "estimated_time": (teraz + timedelta(minutes=za)).isoformat(),
        "theoretical_time": (teraz + timedelta(minutes=za - (op or 0))).isoformat(), "realtime": op is not None, "vehicle_type": "bus",
        "vehicle_code": "3:232" if op is not None else None, **(dodatki[0] if dodatki else {}),
    } for linia, cel, za, op, *dodatki in kursy]
    return {"stop_name": "Rondo", "provider": "gtfs_mielec", "last_update": teraz.isoformat(), "departures": lista}


def test_odjazdy() -> None:
    """Odjazdy: odczyt atrybutów, filtry, wyglądy i rozmiary."""
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from custom_components.sih_panel import elementy as E, odjazdy as O, uklad
    from custom_components.sih_panel.render import DanePanelu

    teraz = datetime(2026, 12, 23, 13, 26, 37, tzinfo=ZoneInfo("Europe/Warsaw"))
    atr = _kursy(
        teraz, ("2", "Stacja Paliw", 28, 0), ("3", "Stacja Paliw", 40, 3, {"wheelchair_accessible": True, "platform": "1"}), ("21", "Wiadukt", 55, None),
        ("4", "Stacja Paliw", 3, -2), ("13S", "Szkoła", 130, None, {"cancelled": True}), ("2", "Rondo", 10, 0), ("21", "Wiadukt", -4, 0),
        ("3", "Stacja Paliw Orlen", 37, None),    # ten sam kurs co „3 za 40 min (+3)”, tylko z rozkładu
    )
    atr["alerts"] = [{"title": "Objazd", "lines": ["21"]}, {"title": "", "content": "Remont", "lines": ["mielec_7"]}, "zły wpis"]
    r = O.z_atrybutow(atr, teraz)
    assert r.przystanek == "Rondo" and r.komunikaty == ["21: Objazd", "Remont"] and len(r.odjazdy) == 7

    def linie(**filtry) -> list[str]:
        return [o.linia for o in O.wybierz([r], teraz, **filtry)]

    # Bez kursu, który już odjechał, i bez kończącego się na tym przystanku
    assert linie() == ["4", "2", "3", "21", "13S"]
    assert linie(linie="2, 21") == ["2", "21"] and linie(bez_linii="13s,4") == ["2", "3", "21"]
    assert linie(kierunki="paliw") == ["4", "2", "3"] and linie(bez_kierunkow="paliw") == ["21", "13S"]
    assert linie(dojscie=5, zakres=60) == ["2", "3", "21"] and linie(tylko_na_zywo=True) == ["4", "2", "3"]
    assert "13S" not in linie(odwolane=False)
    trojka = next(o for o in r.odjazdy if o.linia == "3")
    assert (trojka.na_zywo, trojka.opoznienie, trojka.za_ile(teraz)) == (True, 3, 40)
    # Inne zapisy czasu: sama godzina (też po północy), bez strefy, bzdura; encja bez listy odjazdów
    assert O.czytaj_czas("13:54", teraz).hour == 13 and O.czytaj_czas("0:10", teraz).day == 24
    assert O.czytaj_czas("2026-12-23T14:00:00", teraz).tzinfo and O.czytaj_czas("brak", teraz) is None and O.czytaj_czas("25:00", teraz) is None
    assert not O.z_atrybutow({}, teraz).poprawny and O.z_atrybutow({"departures": [{"route": "1"}, None]}, teraz).odjazdy == []
    stary = O.ostatni_znany(r)
    assert stary.nieaktualny and not any(o.na_zywo for o in stary.odjazdy) and any(o.na_zywo for o in r.odjazdy)

    baza = {**uklad.SZABLONY["odjazdy"]()["elementy"][0], "encja": "sensor.a"}
    assert uklad.zrodla({"elementy": [{**baza, "encja3": "sensor.c"}]})[0] == {"sensor.a", "sensor.c"}
    druga = O.z_atrybutow({**_kursy(teraz, ("IC", "Kraków", 5, None, {"vehicle_type": "train", "platform": "2"})), "stop_name": "Dworzec"}, teraz)

    def rysuj(rozklad=r, szary: bool = False, **pola) -> E.Plotno:
        c = E.Plotno(szary)
        E.RYSUJ["odjazdy"](c, {**baza, **pola}, DanePanelu(teraz=teraz, odjazdy={"sensor.a": rozklad, "sensor.b": druga}))
        return c

    zwykla = rysuj().img.tobytes()
    for pola in ({"encja2": "sensor.b"}, {"encja": ""}, {"wyglad_odj": "duzy"}, {"wyglad_odj": "linie"}, {"naglowek": False}, {"zegar": False},
                 {"etykieta": "Dom"}, {"czas_odj": "godzina"}, {"czas_odj": "za_ile"}, {"opoznienia": False}, {"ile": 2}, {"komunikaty": False},
                 {"stanowisko": True}, {"przystanek": True}, {"pojazd": True}, {"udogodnienia": True}, {"odswiezono": True}, {"numer": "ramka"},
                 {"numer": "tekst"}, {"czarne_min": 0}, {"kreski": False}, {"kolumny": 2}, {"rozmiar": 21}, {"gruby": True}, {"tlo": "czarne"},
                 {"linie": "2"}, {"dojscie": 5}, {"zakres_min": 1}):
        assert rysuj(**pola).img.tobytes() != zwykla, pola
    assert rysuj(stary).img.tobytes() != zwykla
    # Każdy rozmiar i wygląd bez błędu i bez wychodzenia pod ramkę
    for rozklad in (r, stary, druga, O.Rozklad(), O.Rozklad(poprawny=False)):
        for w, h in ((384, 288), (184, 120), (184, 60), (90, 40), (30, 16)):
            for wyglad in ("tablica", "duzy", "linie"):
                for rozmiar in (12, 21):
                    c = rysuj(rozklad, x=0, y=0, w=w, h=h, wyglad_odj=wyglad, rozmiar=rozmiar, kolumny=2, pojazd=True, przystanek=True)
                    if h >= 60:
                        assert c.img.crop((0, h + 2, 400, 300)).getextrema()[0] > 0, (w, h, wyglad, rozmiar)
    rysuj(szary=True)


async def test_odjazdy_z_ha(hass: HomeAssistant, modul) -> None:
    """Lista odjazdów trafia z atrybutów encji na stronę i zostaje, gdy encja chwilowo zniknie."""
    from custom_components.sih_panel import uklad

    await _dane_ha(hass)
    encja = "sensor.rondo_odjazdy"
    teraz = dt_util.now()
    hass.states.async_set(encja, teraz.isoformat(), _kursy(teraz, ("2", "Stacja", 28, 0), ("21", "Wiadukt", 55, None)))
    entry = _wpis()
    manager = await _uruchom(hass, entry)
    strona = uklad.SZABLONY["odjazdy"]()
    strona["elementy"][0].update(encja=encja, linie="2, 21", wyglad_odj="duzy", dojscie=5)
    zapis = await manager.async_save_pages([strona])
    assert {k: zapis[0]["elementy"][0][k] for k in ("encja", "linie", "wyglad_odj", "dojscie")} == {
        "encja": encja, "linie": "2, 21", "wyglad_odj": "duzy", "dojscie": 5}
    r = manager._snapshot().odjazdy[encja]
    assert [o.linia for o in r.odjazdy] == ["2", "21"] and r.przystanek == "Rondo" and not r.nieaktualny
    hass.states.async_set(encja, "unavailable", {})
    r = manager._snapshot().odjazdy[encja]
    assert r.nieaktualny and len(r.odjazdy) == 2
    assert await manager.async_preview(strona)
    await _zakoncz(hass, entry)
