"""Wydania integracji SIH Note w Marketplace (dawniej HACS, wbudowany w HA od 2026.11).

Integrację aktualizuje Marketplace, ale bety pokazuje dopiero po włączeniu przełącznika
„Pre-release” repozytorium, a repozytoria dodane z linku sprawdza co 48 h. SIH Note i tak pobiera
listę wydań co 6 h (i przy „Sprawdź aktualizacje”), więc:
- opcja „także wersje beta” ustawia ten przełącznik także dla integracji;
- gdy na GitHub jest nowsze wydanie, niż zna Marketplace, prosimy go o odświeżenie repozytorium.

Niczego nie instalujemy – robi to użytkownik w Ustawienia → Aktualizacje. Marketplace nie ma na to
publicznego API, więc robimy to samo co jego polecenie `marketplace/repository/beta`. Gdy w innej
wersji HA coś się nie zgodzi, zostaje zwykłe zachowanie Marketplace.
"""

from __future__ import annotations

import logging

from homeassistant.core import HomeAssistant

from .aktualizacje import Wydania, nowsza
from .const import GH_REPO

_LOGGER = logging.getLogger(__name__)


async def async_zgraj_marketplace(
    hass: HomeAssistant, wydania: Wydania | None = None, beta: bool | None = None
) -> None:
    """beta: True/False ustawia bety integracji, None zostawia wybór użytkownika w Marketplace."""
    for entry in hass.config_entries.async_loaded_entries("marketplace"):
        try:
            await _zgraj(entry.runtime_data, wydania, beta)
        except Exception as err:  # noqa: BLE001 – obcy kod bez publicznego API; aktualizacje to nie powód do awarii
            _LOGGER.debug("Marketplace: nie udało się odświeżyć SIH Note: %r", err)


async def _zgraj(rynek, wydania: Wydania | None, beta: bool | None) -> None:
    repo = rynek.repositories.get_by_full_name(GH_REPO)
    if repo is None or not repo.data.installed or rynek.system.disabled:
        return   # integracja wgrana ręcznie albo Marketplace wyłączony
    przedtem = bool(repo.data.show_beta)
    docelowo = przedtem if beta is None else beta
    w = wydania.najnowsze(docelowo) if wydania else None
    if docelowo == przedtem and not (w and nowsza(w.tag, repo.display_available_version)):
        return
    repo.data.show_beta = docelowo
    try:
        await repo.update_repository(ignore_issues=True, force=True)
    except BaseException:
        repo.data.show_beta = przedtem
        raise
    rynek.coordinators[repo.data.category].async_update_listeners()
    await rynek.data.async_write()
