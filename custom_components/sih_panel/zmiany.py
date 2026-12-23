"""Od kiedy encja ma obecny stan – także po restarcie HA.

`last_changed` w HA zaczyna się od nowa po każdym restarcie i po chwilowej
niedostępności urządzenia, więc „wł. od 14:20” pokazywałoby godzinę restartu.
Dla encji, których czas zmiany widać na stronach, pamiętamy prawdziwą zmianę.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import CALLBACK_TYPE, Event, EventStateChangedData, HomeAssistant, State, callback
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

BEZ_STANU = (STATE_UNAVAILABLE, STATE_UNKNOWN)
ZAPIS_S = 30


class PamiecZmian:
    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, klucz: str) -> None:
        self.hass = hass
        self.entry = entry
        self._store: Store[dict[str, Any]] = Store(hass, 1, klucz)
        self._dane: dict[str, tuple[str, datetime]] = {}   # encja → (stan, od kiedy)
        self._niezapisane = False
        self._unsub: CALLBACK_TYPE | None = None

    async def async_load(self) -> None:
        for encja, wpis in ((await self._store.async_load()) or {}).items():
            try:
                if (czas := dt_util.parse_datetime(wpis[1])) is not None and czas.tzinfo is not None:
                    self._dane[encja] = (str(wpis[0]), czas)
            except (TypeError, IndexError, KeyError, ValueError):
                continue   # uszkodzony wpis – czas policzy się od następnej zmiany

    @callback
    def sledz(self, encje: set[str]) -> None:
        """Pilnuje tych encji (wszystkie strony, nie tylko bieżąca)."""
        self._odepnij()
        for encja in self._dane.keys() - encje:
            del self._dane[encja]      # nieśledzona mogła się zmienić bez naszej wiedzy
            self._zapisz()
        for encja in encje:
            st = self.hass.states.get(encja)
            if st is not None and st.state not in BEZ_STANU and self._dane.get(encja, ("",))[0] != st.state:
                self._ustaw(st)
        if encje:
            self._unsub = async_track_state_change_event(self.hass, sorted(encje), self._zmiana)

    @callback
    def _zmiana(self, event: Event[EventStateChangedData]) -> None:
        stary, nowy = event.data["old_state"], event.data["new_state"]
        if nowy is None or nowy.state in BEZ_STANU or (stary is not None and stary.state == nowy.state):
            return
        # Powrót po niedostępności albo restarcie z tym samym stanem to nie jest zmiana
        powrot = stary is None or stary.state in BEZ_STANU
        if not powrot or self._dane.get(nowy.entity_id, ("",))[0] != nowy.state:
            self._ustaw(nowy)

    def _ustaw(self, st: State) -> None:
        self._dane[st.entity_id] = (st.state, st.last_changed)
        self._zapisz()

    def _zapisz(self) -> None:
        self._niezapisane = True
        self._store.async_delay_save(self._do_zapisu, ZAPIS_S)

    def _do_zapisu(self) -> dict[str, list[str]]:
        self._niezapisane = False
        return {e: [stan, czas.isoformat()] for e, (stan, czas) in self._dane.items()}

    def od_kiedy(self, st: State) -> datetime:
        stan, czas = self._dane.get(st.entity_id, ("", st.last_changed))
        return czas if stan == st.state else st.last_changed

    def _odepnij(self) -> None:
        if self._unsub:
            self._unsub()
            self._unsub = None

    @callback
    def stop(self) -> None:
        self._odepnij()
        if self._niezapisane:
            # Zadanie wpisu: przeładowanie czeka na zapis, zanim nowy menedżer wczyta plik
            self.entry.async_create_task(self.hass, self._store.async_save(self._do_zapisu()))
