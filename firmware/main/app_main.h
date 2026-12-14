#pragma once

// WeAct Studio 4.2" BW (SSD1683) na ESP32-C3 - te same połączenia co w ESPHome
#define EPD_PIN_CLK    6
#define EPD_PIN_MOSI   7
#define EPD_PIN_CS     5
#define EPD_PIN_DC     4
#define EPD_PIN_RST    3
#define EPD_PIN_BUSY   0

// Moduł dotykowy TTP223 (stan wysoki = dotyk)
#define DOTYK_PIN      1
// Przycisk BOOT na płytce (stan niski = wciśnięty)
#define BOOT_PIN       9
#define BOOT_RESET_S   5
