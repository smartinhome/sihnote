"""Dodawanie modułu SIH Note: wykryty w sieci (zeroconf) albo po adresie."""

from __future__ import annotations

from collections.abc import Mapping
import secrets
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.selector import (
    BooleanSelector,
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
)
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo

from .const import (
    CONF_BETA,
    CONF_LABEL,
    CONF_MODUL_ID,
    CONF_POW_MIN,
    CONF_POW_WYGLAD,
    CONF_TODO,
    CONF_TOKEN,
    CONF_WEATHER,
    DOMAIN,
    NAZWA,
)
from .klient import BladModulu, KlientNote

CONF_PRZEJMIJ = "przejmij"
NOWY = "nowy"


def _options_schema(hass: HomeAssistant) -> dict:
    """Źródła danych domyślnych. Strony układa się w edytorze (pasek boczny → SIH Note)."""
    return {
        vol.Required(CONF_WEATHER): EntitySelector(EntitySelectorConfig(domain="weather")),
        vol.Optional(CONF_TODO): EntitySelector(EntitySelectorConfig(domain="todo")),
        vol.Optional(CONF_LABEL, default=hass.config.location_name): TextSelector(),
    }


class SihPanelConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 2

    def __init__(self) -> None:
        self._host: str | None = None
        self._info: dict[str, Any] = {}

    # ── wykryty w sieci ─────────────────────────────────────────────────────
    async def async_step_zeroconf(self, discovery_info: ZeroconfServiceInfo) -> ConfigFlowResult:
        modul_id = (discovery_info.properties.get("id") or "").lower()
        if not modul_id:
            return self.async_abort(reason="nie_sih_note")
        await self.async_set_unique_id(modul_id)
        # Znany moduł mógł dostać nowy adres IP – poprawiamy go i kończymy
        self._abort_if_unique_id_configured(updates={CONF_HOST: discovery_info.host})
        self._host = discovery_info.host
        nazwa = (discovery_info.hostname or "").removesuffix(".").removesuffix(".local") or NAZWA
        self._info = {"id": modul_id, "nazwa": nazwa}
        self.context["title_placeholders"] = {"name": nazwa}
        return await self.async_step_potwierdz()

    # ── ręcznie, po adresie ─────────────────────────────────────────────────
    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip().removeprefix("http://").rstrip("/")
            try:
                info = await KlientNote(self.hass, host).info()
            except BladModulu:
                errors["base"] = "brak_polaczenia"
            else:
                if not info.get("id"):
                    errors["base"] = "nie_sih_note"
                else:
                    await self.async_set_unique_id(str(info["id"]).lower())
                    self._abort_if_unique_id_configured(updates={CONF_HOST: host})
                    self._host, self._info = host, info
                    return await self.async_step_potwierdz()
        return self.async_show_form(
            step_id="user", data_schema=vol.Schema({vol.Required(CONF_HOST): str}), errors=errors
        )

    # ── parowanie ───────────────────────────────────────────────────────────
    def _stare_panele(self) -> list[ConfigEntry]:
        """Wpisy sprzed SIH Note (panel z ESPHome) – mają strony, ale nie mają modułu."""
        return [e for e in self._async_current_entries(include_ignore=False) if not e.data.get(CONF_HOST)]

    async def async_step_potwierdz(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        stare = self._stare_panele()
        errors: dict[str, str] = {}
        if user_input is not None:
            klucz = secrets.token_urlsafe(32)
            try:
                await KlientNote(self.hass, self._host).paruj(klucz)
            except BladModulu as err:
                errors["base"] = "juz_sparowany" if err.status == 409 else "brak_polaczenia"
            else:
                dane = {CONF_HOST: self._host, CONF_MODUL_ID: self.unique_id, CONF_TOKEN: klucz}
                cel = user_input.get(CONF_PRZEJMIJ, NOWY)
                if cel != NOWY and (stary := self.hass.config_entries.async_get_entry(cel)):
                    # Strony (Store po entry_id) i ustawienia zostają w starym wpisie
                    return self.async_update_reload_and_abort(
                        stary, unique_id=self.unique_id, title=NAZWA, data=dane, reason="przeniesiono"
                    )
                opcje = {k: v for k, v in user_input.items() if k != CONF_PRZEJMIJ}
                return self.async_create_entry(title=NAZWA, data=dane, options=opcje)

        pola: dict = {}
        if stare:
            wybor = {e.entry_id: f"Przenieś strony z „{e.title}”" for e in stare}
            wybor[NOWY] = "Nowy panel (bez stron)"
            pola[vol.Required(CONF_PRZEJMIJ, default=stare[0].entry_id)] = vol.In(wybor)
        schema = vol.Schema(pola)
        # Ustawienia pogody i listy pytamy tylko dla nowego panelu bez przejmowania
        if not stare:
            schema = schema.extend(_options_schema(self.hass))
        return self.async_show_form(
            step_id="potwierdz",
            data_schema=schema,
            errors=errors,
            description_placeholders={"nazwa": self._info.get("nazwa", NAZWA), "host": self._host or ""},
        )

    # ── ponowne parowanie (moduł odrzucił klucz) ────────────────────────────
    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            klucz = secrets.token_urlsafe(32)
            try:
                await KlientNote(self.hass, entry.data[CONF_HOST]).paruj(klucz)
            except BladModulu as err:
                errors["base"] = "juz_sparowany" if err.status == 409 else "brak_polaczenia"
            else:
                return self.async_update_reload_and_abort(entry, data_updates={CONF_TOKEN: klucz})
        return self.async_show_form(
            step_id="reauth_confirm",
            errors=errors,
            description_placeholders={"host": entry.data.get(CONF_HOST, "")},
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return SihPanelOptionsFlow()


class SihPanelOptionsFlow(OptionsFlow):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        schema = self.add_suggested_values_to_schema(
            vol.Schema({
                **_options_schema(self.hass),
                vol.Optional(CONF_POW_WYGLAD, default="ekran"): SelectSelector(SelectSelectorConfig(
                    options=["ekran", "pasek"], translation_key="powiadomienie_wyglad", mode=SelectSelectorMode.DROPDOWN,
                )),
                vol.Optional(CONF_POW_MIN, default=30): NumberSelector(NumberSelectorConfig(
                    min=0, max=1440, step=1, unit_of_measurement="min", mode=NumberSelectorMode.BOX,
                )),
                vol.Optional(CONF_BETA, default=False): BooleanSelector(),
            }),
            self.config_entry.options,
        )
        return self.async_show_form(step_id="init", data_schema=schema)
