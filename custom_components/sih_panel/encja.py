"""Wspólne dla encji: przypięcie do urządzenia modułu."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import DOMAIN
from .panel import PanelManager


def urzadzenie(encja: Entity, hass: HomeAssistant, m: PanelManager) -> None:
    if m.modul_id:
        encja._attr_device_info = DeviceInfo(identifiers={(DOMAIN, m.modul_id)})
    elif m.device_id:
        # Stary panel (ESPHome) przed przeniesieniem na moduł – jak helpery HA
        encja.device_entry = dr.async_get(hass).async_get(m.device_id)
