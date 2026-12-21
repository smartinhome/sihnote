"""SIH Note – panel e-ink zarządzany przez Home Assistant.

Integracja rysuje strony ułożone w edytorze (pasek boczny → SIH Note) i wysyła
je wprost do modułu SIH Note w sieci lokalnej. Firmware modułu tylko wyświetla
obraz i zgłasza dotknięcia przycisku (firmware/ w repozytorium).
"""

from __future__ import annotations

import json
from pathlib import Path
import logging
from typing import Any

import voluptuous as vol

from homeassistant.components import panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers import config_validation as cv, issue_registry as ir
from homeassistant.helpers.typing import ConfigType

from .const import (
    CONF_BETA,
    DOMAIN,
    NAZWA,
    SERVICE_DISMISS,
    SERVICE_NEXT_PAGE,
    SERVICE_NOTIFY,
    SERVICE_REFRESH,
    SERVICE_SHOW_PAGE,
    SERVICE_SHOW_PHOTO,
)
from . import websocket
from .fonts import async_ensure_fonts
from .panel import PanelManager
from .rynek import async_zgraj_marketplace

_LOGGER = logging.getLogger(__name__)

FRONTEND = Path(__file__).parent / "frontend"
URL_STATIC = f"/{DOMAIN}_static"
# Wersja z manifest.json – też w adresie edytora, żeby po aktualizacji przeglądarka nie wzięła starego JS
WERSJA: str = json.loads((Path(__file__).parent / "manifest.json").read_text(encoding="utf-8"))["version"]

PLATFORMS = [
    Platform.BUTTON, Platform.EVENT, Platform.IMAGE, Platform.NOTIFY, Platform.NUMBER, Platform.SELECT,
    Platform.SENSOR, Platform.UPDATE,
]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

type SihPanelConfigEntry = ConfigEntry[PanelManager]

ATTR_PANEL = "panel"
ATTR_PAGE = "strona"
ATTR_STEP = "krok"
ATTR_PHOTO = "zdjecie"
ATTR_DURATION = "na_ile"
ATTR_ALL = "wszystkie"


def _zrodlo_zdjecia(v: Any) -> str:
    """Pole „zdjęcie”: wybór z multimediów ({media_content_id: …}) albo tekst (media-source://… lub http…)."""
    if isinstance(v, dict):
        v = v.get("media_content_id")
    if not isinstance(v, str) or not v.strip():
        raise vol.Invalid("Wybierz zdjęcie")
    v = v.strip()
    if not v.startswith(("media-source://", "http://", "https://")):
        raise vol.Invalid("Zdjęcie: media-source://… albo adres http(s)")
    return v


def _managers(hass: HomeAssistant, call: ServiceCall) -> list[PanelManager]:
    wanted = call.data.get(ATTR_PANEL)
    out = []
    for entry in hass.config_entries.async_loaded_entries(DOMAIN):
        if wanted and entry.entry_id not in wanted:
            continue
        out.append(entry.runtime_data)
    return out


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    # Komunikat o restarcie z dawnej, własnej aktualizacji integracji (do 0.12.0)
    ir.async_delete_issue(hass, DOMAIN, "restart_po_aktualizacji")
    websocket.async_register(hass)

    # Edytor stron w pasku bocznym (tylko administrator)
    await hass.http.async_register_static_paths([StaticPathConfig(URL_STATIC, str(FRONTEND), cache_headers=False)])
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path="sih-panel",
        webcomponent_name="sih-panel-editor",
        module_url=f"{URL_STATIC}/sih-panel-editor.js?v={WERSJA}",
        sidebar_title=NAZWA,
        sidebar_icon="mdi:tablet-dashboard",
        require_admin=True,
    )

    panel_field = vol.Optional(ATTR_PANEL)

    async def _refresh(call: ServiceCall) -> None:
        for m in _managers(hass, call):
            await m.async_push(pelny=True)

    async def _show(call: ServiceCall) -> None:
        for m in _managers(hass, call):
            await m.async_show_page(call.data[ATTR_PAGE], call.data.get(ATTR_DURATION))

    async def _next(call: ServiceCall) -> None:
        for m in _managers(hass, call):
            await m.async_next_page(call.data.get(ATTR_STEP, 1))

    hass.services.async_register(
        DOMAIN, SERVICE_REFRESH, _refresh, vol.Schema({panel_field: vol.All(cv.ensure_list, [cv.string])})
    )
    hass.services.async_register(
        DOMAIN, SERVICE_SHOW_PAGE, _show,
        vol.Schema({
            panel_field: vol.All(cv.ensure_list, [cv.string]), vol.Required(ATTR_PAGE): cv.string,
            vol.Optional(ATTR_DURATION): cv.positive_time_period,
        }),
    )
    async def _photo(call: ServiceCall) -> None:
        for m in _managers(hass, call):
            await m.async_pokaz_zdjecie(call.data[ATTR_PHOTO], call.data.get(ATTR_DURATION))

    hass.services.async_register(
        DOMAIN, SERVICE_SHOW_PHOTO, _photo,
        vol.Schema({
            panel_field: vol.All(cv.ensure_list, [cv.string]), vol.Required(ATTR_PHOTO): _zrodlo_zdjecia,
            vol.Optional(ATTR_DURATION): cv.positive_time_period,
        }),
    )
    async def _notify(call: ServiceCall) -> None:
        for m in _managers(hass, call):
            await m.async_powiadom(
                call.data["tresc"], call.data.get("tytul", ""), dopisek=call.data.get("dopisek", ""),
                ikona=call.data.get("ikona", ""), wyglad=call.data.get("wyglad"), na_ile=call.data.get(ATTR_DURATION),
            )

    async def _dismiss(call: ServiceCall) -> None:
        for m in _managers(hass, call):
            await m.async_zamknij_powiadomienie(call.data.get(ATTR_ALL, False))

    hass.services.async_register(
        DOMAIN, SERVICE_NOTIFY, _notify,
        vol.Schema({
            panel_field: vol.All(cv.ensure_list, [cv.string]),
            vol.Required("tresc"): vol.All(cv.string, vol.Length(min=1, max=500)),
            vol.Optional("tytul"): vol.All(cv.string, vol.Length(max=100)),
            vol.Optional("dopisek"): vol.All(cv.string, vol.Length(max=200)),
            vol.Optional("ikona"): cv.string,
            vol.Optional("wyglad"): vol.In(["ekran", "pasek"]),
            vol.Optional(ATTR_DURATION): cv.time_period,
        }),
    )
    hass.services.async_register(
        DOMAIN, SERVICE_DISMISS, _dismiss,
        vol.Schema({panel_field: vol.All(cv.ensure_list, [cv.string]), vol.Optional(ATTR_ALL, default=False): cv.boolean}),
    )
    hass.services.async_register(
        DOMAIN, SERVICE_NEXT_PAGE, _next,
        vol.Schema({panel_field: vol.All(cv.ensure_list, [cv.string]), vol.Optional(ATTR_STEP, default=1): vol.Coerce(int)}),
    )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: SihPanelConfigEntry) -> bool:
    await async_ensure_fonts(hass)
    manager = PanelManager(hass, entry)
    entry.runtime_data = manager
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    await manager.async_start()
    entry.async_on_unload(manager.async_stop)
    manager.beta = bool(entry.options.get(CONF_BETA))
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def _async_reload(hass: HomeAssistant, entry: SihPanelConfigEntry) -> None:
    # Wyłączenie bet w opcjach wyłącza je też w Marketplace (włączenie robi platforma update)
    if entry.runtime_data.beta and not any(
        e.options.get(CONF_BETA) for e in hass.config_entries.async_loaded_entries(DOMAIN)
    ):
        await async_zgraj_marketplace(hass, beta=False)
    await hass.config_entries.async_reload(entry.entry_id)


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Wersja 1 = panel z ESPHome. Zostaje jak jest (strony, ustawienia) i czeka,
    aż kreator wykrytego modułu SIH Note przeniesie go na moduł."""
    if entry.version == 1:
        hass.config_entries.async_update_entry(entry, version=2)
        _LOGGER.info("Panel „%s” z ESPHome czeka na przeniesienie na moduł SIH Note", entry.title)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: SihPanelConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
