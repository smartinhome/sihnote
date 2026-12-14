"""Siła sygnału Wi-Fi modułu."""

from __future__ import annotations

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import SIGNAL_STRENGTH_DECIBELS_MILLIWATT, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import SihPanelConfigEntry
from .encja import urzadzenie
from .panel import PanelManager


async def async_setup_entry(
    hass: HomeAssistant, entry: SihPanelConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    if entry.runtime_data.klient:
        async_add_entities([SygnalWifi(hass, entry.runtime_data)])


class SygnalWifi(SensorEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "sygnal_wifi"
    _attr_device_class = SensorDeviceClass.SIGNAL_STRENGTH
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = SIGNAL_STRENGTH_DECIBELS_MILLIWATT
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, hass: HomeAssistant, manager: PanelManager) -> None:
        self._m = manager
        self._attr_unique_id = f"{manager.entry.entry_id}_sygnal_wifi"
        urzadzenie(self, hass, manager)

    @property
    def available(self) -> bool:
        return self._m.online and self._m.rssi is not None

    @property
    def native_value(self) -> int | None:
        return self._m.rssi

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._m.add_stan_listener(self.async_write_ha_state))
