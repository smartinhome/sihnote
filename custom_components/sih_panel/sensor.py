"""Czujniki modułu: sygnał Wi-Fi, temperatura układu i przy ekranie, czas pracy."""

from __future__ import annotations

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import SIGNAL_STRENGTH_DECIBELS_MILLIWATT, EntityCategory, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import SihPanelConfigEntry
from .encja import urzadzenie
from .panel import PanelManager


async def async_setup_entry(
    hass: HomeAssistant, entry: SihPanelConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    if entry.runtime_data.klient:
        m = entry.runtime_data
        async_add_entities(
            [SygnalWifi(hass, m), TemperaturaUkladu(hass, m), TemperaturaEkranu(hass, m), CzasPracy(hass, m)]
        )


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


class _Temperatura(SensorEntity):
    _attr_has_entity_name = True
    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _klucz = ""

    def __init__(self, hass: HomeAssistant, manager: PanelManager) -> None:
        self._m = manager
        self._attr_translation_key = self._klucz
        self._attr_unique_id = f"{manager.entry.entry_id}_{self._klucz}"
        urzadzenie(self, hass, manager)

    @property
    def available(self) -> bool:
        return self._m.online and self.native_value is not None

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._m.add_stan_listener(self.async_write_ha_state))


class TemperaturaUkladu(_Temperatura):
    """Czujnik w krzemie ESP32-C3 – przy pracy Wi-Fi zwykle 20–35 °C powyżej otoczenia."""

    _klucz = "temp_uklad"
    _attr_suggested_display_precision = 1

    @property
    def native_value(self) -> float | None:
        return self._m.temp_uklad


class TemperaturaEkranu(_Temperatura):
    """Czujnik sterownika e-papieru – bliski temperaturze otoczenia; odczyt przy odświeżeniu ekranu."""

    _klucz = "temp_ekran"
    _attr_suggested_display_precision = 0

    @property
    def native_value(self) -> int | None:
        return self._m.temp_ekran


def opis_czasu(sekundy: int) -> str:
    """45 → „45 s”, 7384 → „2 h 3 min”, 273600 → „3 d 4 h 0 min” (jak na stronie modułu)."""
    if sekundy < 60:
        return f"{sekundy} s"
    d, h, m = sekundy // 86400, sekundy % 86400 // 3600, sekundy % 3600 // 60
    return (f"{d} d " if d else "") + (f"{h} h " if d or h else "") + f"{m} min"


class CzasPracy(SensorEntity):
    """Czas od ostatniego startu modułu; odczyt co minutę, po restarcie liczy się od zera.

    Tekst, bo czujnik liczbowy ma stałą jednostkę i nie przechodzi sam z sekund na minuty i dni."""

    _attr_has_entity_name = True
    _attr_translation_key = "czas_pracy"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, hass: HomeAssistant, manager: PanelManager) -> None:
        self._m = manager
        self._attr_unique_id = f"{manager.entry.entry_id}_czas_pracy"
        urzadzenie(self, hass, manager)

    @property
    def available(self) -> bool:
        return self._m.online and self._m.czas_pracy is not None

    @property
    def native_value(self) -> str | None:
        return None if self._m.czas_pracy is None else opis_czasu(self._m.czas_pracy)

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._m.add_stan_listener(self.async_write_ha_state))
