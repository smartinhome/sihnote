"""Stałe integracji SIH Note (domena sih_panel – bez zmian, żeby zostały strony i akcje)."""

DOMAIN = "sih_panel"
NAZWA = "SIH Note"

CONF_DEVICE_ID = "device_id"   # tylko stare wpisy (panel z ESPHome) – do przejęcia przez moduł
CONF_MODUL_ID = "modul_id"     # adres MAC modułu (bez dwukropków)
CONF_WEATHER = "weather_entity"
CONF_TODO = "todo_entity"
CONF_LABEL = "label"
CONF_PAGES = "pages"
CONF_TOKEN = "token"           # klucz zapisany w module przy parowaniu
CONF_BETA = "beta"             # aktualizacje: także wersje beta
CONF_POW_WYGLAD = "powiadomienie_wyglad"   # domyślny wygląd powiadomienia: ekran | pasek
CONF_POW_MIN = "powiadomienie_min"         # domyślnie znika po tylu minutach (0 – po dotknięciu)

GH_REPO = "smartinhome/sihnote"

DEFAULT_PAGES = ["pulpit"]

# Zdarzenie HA wysyłane przy każdym dotknięciu przycisku (do automatyzacji).
EVENT_BUTTON = f"{DOMAIN}_przycisk"
TYPY_DOTKNIEC = ["single", "double", "long"]

SERVICE_REFRESH = "odswiez"
SERVICE_SHOW_PAGE = "pokaz_strone"
SERVICE_NEXT_PAGE = "nastepna_strona"
SERVICE_SHOW_PHOTO = "pokaz_zdjecie"
SERVICE_NOTIFY = "powiadom"
SERVICE_DISMISS = "zamknij_powiadomienie"
