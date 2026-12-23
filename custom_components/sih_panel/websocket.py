"""API websocket dla edytora stron (panel „SIH Panel” w pasku bocznym HA).

Wszystkie polecenia wymagają administratora. Podgląd rysuje ten sam kod co
panel, więc to, co widać w edytorze, trafia na e-papier piksel w piksel.
"""

from __future__ import annotations

import base64
import copy
from typing import Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback

from . import ikony, uklad
from .const import DOMAIN
from .render import HEIGHT, WIDTH


@callback
def async_register(hass: HomeAssistant) -> None:
    for handler in (_lista, _strony, _zapisz, _podglad, _pokaz, _ikony, _szablon):
        websocket_api.async_register_command(hass, handler)


def _manager(hass: HomeAssistant, connection, msg) -> Any | None:
    from .panel import PanelManager  # noqa: PLC0415 – unikamy cyklu importów

    entry = hass.config_entries.async_get_entry(msg["entry_id"])
    if entry is None or entry.domain != DOMAIN or not isinstance(getattr(entry, "runtime_data", None), PanelManager):
        connection.send_error(msg["id"], "not_found", "Nie znaleziono panelu (czy integracja jest załadowana?)")
        return None
    return entry.runtime_data


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/lista"})
@websocket_api.require_admin
@callback
def _lista(hass: HomeAssistant, connection, msg) -> None:
    panele = [
        {"entry_id": e.entry_id, "tytul": e.title}
        for e in hass.config_entries.async_loaded_entries(DOMAIN)
    ]
    connection.send_result(msg["id"], {"panele": panele})


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/strony", vol.Required("entry_id"): str})
@websocket_api.require_admin
@callback
def _strony(hass: HomeAssistant, connection, msg) -> None:
    if (m := _manager(hass, connection, msg)) is None:
        return
    connection.send_result(msg["id"], {
        "strony": copy.deepcopy(m.strony),
        "biezaca": m.current_page["id"],
        "rozmiar": [WIDTH, HEIGHT],
        "domyslne": uklad.DOMYSLNE,
        "presety": uklad.PRESETY,
        "rozmiary": list(uklad.ROZMIARY),
        "formaty_czasu": list(uklad.FORMATY_CZASU),
        "wbudowane": [{"klucz": k, "nazwa": v} for k, v in uklad.WBUDOWANE.items()],
        "pogoda": m.weather,
        "zadania": m.todo,
        "podpis": m.label,
        "zmiana_co": m.zmiana_co,
    })


@websocket_api.websocket_command({
    vol.Required("type"): f"{DOMAIN}/zapisz",
    vol.Required("entry_id"): str,
    vol.Required("strony"): list,
})
@websocket_api.require_admin
@websocket_api.async_response
async def _zapisz(hass: HomeAssistant, connection, msg) -> None:
    if (m := _manager(hass, connection, msg)) is None:
        return
    try:
        strony = await m.async_save_pages(msg["strony"])
    except vol.Invalid as err:
        connection.send_error(msg["id"], "invalid_format", f"Nieprawidłowe strony: {err}")
        return
    connection.send_result(msg["id"], {"strony": strony, "biezaca": m.current_page["id"]})


@websocket_api.websocket_command({
    vol.Required("type"): f"{DOMAIN}/podglad",
    vol.Required("entry_id"): str,
    vol.Required("strona"): dict,
    # pozycja strony wśród przełączanych w edytorze (jeszcze niezapisanych): [numer, ile]
    vol.Optional("pozycja"): vol.All([vol.All(int, vol.Range(min=0, max=50))], vol.Length(min=2, max=2)),
})
@websocket_api.require_admin
@websocket_api.async_response
async def _podglad(hass: HomeAssistant, connection, msg) -> None:
    if (m := _manager(hass, connection, msg)) is None:
        return
    try:
        png = await m.async_preview(msg["strona"], msg.get("pozycja"))
    except vol.Invalid as err:
        connection.send_error(msg["id"], "invalid_format", f"Nieprawidłowa strona: {err}")
        return
    connection.send_result(msg["id"], {"png": base64.b64encode(png).decode()})


@websocket_api.websocket_command({
    vol.Required("type"): f"{DOMAIN}/pokaz",
    vol.Required("entry_id"): str,
    vol.Required("strona"): str,
})
@websocket_api.require_admin
@websocket_api.async_response
async def _pokaz(hass: HomeAssistant, connection, msg) -> None:
    if (m := _manager(hass, connection, msg)) is None:
        return
    await m.async_show_page(msg["strona"])
    connection.send_result(msg["id"], {"biezaca": m.current_page["id"]})


@websocket_api.websocket_command({
    vol.Required("type"): f"{DOMAIN}/ikony",
    vol.Required("szukaj"): str,
    vol.Optional("limit", default=60): vol.All(int, vol.Range(min=1, max=300)),
})
@websocket_api.require_admin
@callback
def _ikony(hass: HomeAssistant, connection, msg) -> None:
    connection.send_result(msg["id"], {"ikony": ikony.szukaj(msg["szukaj"], msg["limit"])})


@websocket_api.websocket_command({
    vol.Required("type"): f"{DOMAIN}/szablon",
    vol.Required("entry_id"): str,
    vol.Required("szablon"): str,
})
@websocket_api.require_admin
@callback
def _szablon(hass: HomeAssistant, connection, msg) -> None:
    if (m := _manager(hass, connection, msg)) is None:
        return
    nazwa = msg["szablon"]
    if nazwa == "pulpit":
        strona = uklad.szablon_pulpit(m.label)
    elif nazwa in uklad.SZABLONY:
        strona = uklad.SZABLONY[nazwa]()
    elif nazwa in uklad.WBUDOWANE:
        strona = uklad.strona_wbudowana(nazwa)
    else:
        strona = uklad.szablon_pusty()
    connection.send_result(msg["id"], {"strona": strona})
