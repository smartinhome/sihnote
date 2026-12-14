#pragma once
#include <stdbool.h>
#include "esp_http_server.h"

// Połączenie z integracją Home Assistant:
//   GET  /api/info        – kim jest moduł (HA sprawdza przy dodawaniu)
//   POST /api/para        – {"token":"…"}: HA zapisuje swój klucz (tylko gdy moduł wolny)
//   POST /api/obraz       – obraz do wyświetlenia (Authorization: Bearer <klucz>)
//   WS   /api/zdarzenia   – zdarzenia dla HA: przycisk, stan modułu
//   GET/POST /api/ha      – stan i odłączenie (strona modułu)
//   POST /api/ekran       – obrót i pełne odświeżenie (strona modułu)

void ha_link_register(httpd_handle_t server);
bool ha_link_sparowany(void);
bool ha_link_polaczony(void);
// Dotknięcie przycisku: "single", "double", "long"
void ha_link_przycisk(const char *typ);
int  ha_link_json(char *buf, size_t cap);   // "ha":{...} do /api/status
