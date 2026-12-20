#pragma once
#include <stdbool.h>
#include <stdint.h>

// SSD1683 (WeAct 4.2" BW, 400x300) – niskopoziomowe odświeżanie.
// Po każdym odświeżeniu sterownik wyłącza napięcia panelu i zasypia: panel
// pod napięciem powoli szarzeje (tak wyglądało tło po szybkim odświeżaniu
// w ESPHome).

typedef struct {
    int clk, mosi, cs, dc, rst, busy;
} epd_piny_t;

void epd_init(const epd_piny_t *piny);
typedef struct {
    uint8_t vcom;        // rejestr 0x2C wpisywany po załadowaniu przebiegu z OTP; 0 = fabryczny
    bool    producent;   // sekwencja startowa z dokumentacji E042A87
    bool    roznicowe;   // szybkie: steruj tylko zmienionymi pikselami (bez docisku tła)
    uint8_t temp;        // °C do wyboru przebiegu z OTP; 0 = wewnętrzny czujnik panelu
    bool    sen;         // głęboki sen po odświeżeniu (wyjścia panelu pływają)
    bool    eopt_otp;    // nie nadpisuj EOPT (0x3F) – zostaje wartość z przebiegu w OTP
    bool    przebieg_otp;// szybkie odświeżanie fabrycznym przebiegiem z OTP zamiast własnego
    uint8_t klatki;      // własny przebieg: klatki 50 Hz sterowania zmienionych pikseli (0 = 15)
    bool    pelne_gx;    // pełne odświeżenie jak GxEPD2 / waveshare: temperatura 0x1A = 0x6E
    bool    pelne_1etap; // pełne po staremu: obraz od razu przebiegiem pełnym (false = biel, potem obraz szybkim)
    uint16_t przerwij_ms;// test: przerwij pełne odświeżenie resetem kontrolera po tylu ms (0 = nie)
    uint8_t domywanie;   // po szybkim: klatki 50 Hz wybielania pikseli po starej treści (0 = wył.)
} epd_ustawienia_t;
// Działa od następnego odświeżenia.
void epd_ustaw(const epd_ustawienia_t *u);

// Pełne odświeżenie obrazem 1-bit (mignięcie, czyści ślady poprzednich obrazów)
bool epd_pelne(const uint8_t *nowy, bool obrot);
// Czas trwania wyświetlania przy ostatnim pełnym odświeżeniu bez przerywania (ms, 0 = brak pomiaru)
uint32_t epd_czas_pelnego(void);
// Jak wyżej, dla jednego przebiegu ostatniego szybkiego odświeżenia
uint32_t epd_czas_szybkiego(void);
// Ostatni odczyt czujnika panelu i temperatura, dla której wybrano przebieg (°C, -128 = brak)
int epd_temp_czujnik(void);
int epd_temp_przebieg(void);
// Szybkie odświeżenie bez mignięcia. stary = obraz na ekranie (tryb różnicowy);
// w trybie docisku każdy piksel jest sterowany do swojego koloru.
bool epd_czesciowe(const uint8_t *stary, const uint8_t *nowy, bool obrot);
// 4 odcienie: plan0 = bit 0 poziomu (RAM 0x24), plan1 = bit 1 (RAM 0x26);
// poziom 0 czarny … 3 biały. Pełne odświeżenie z własną tablicą LUT.
bool epd_szary(const uint8_t *plan0, const uint8_t *plan1, bool obrot);
