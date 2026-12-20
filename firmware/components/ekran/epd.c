#include "epd.h"
#include "plotno.h"

#include "driver/gpio.h"
#include "driver/spi_master.h"
#include "esp_heap_caps.h"
#include "esp_log.h"
#include "esp_rom_sys.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include <stdlib.h>
#include <string.h>
#include <string.h>

static const char *TAG = "EPD";
static spi_device_handle_t s_spi;
static epd_piny_t s_p;
static epd_ustawienia_t s_u;            // kopia czytana przy każdym odświeżeniu

#define WIERSZY_NA_RAZ 40   // 40 wierszy = 2000 B na jedną transakcję SPI

// LUT 4 odcieni (227 bajtów) – Adafruit_EPD, ThinkInk_420_Grayscale4_MFGN (licencja MIT).
// Pozostałe bajty tego zestawu idą osobnymi komendami: 0x3F, 0x03, 0x04, 0x2C.
static const uint8_t LUT_SZARY[227] = {
    0x01, 0x0A, 0x1B, 0x0F, 0x03, 0x01, 0x01, 0x05, 0x0A, 0x01, 0x0A, 0x01,
    0x01, 0x01, 0x05, 0x08, 0x03, 0x02, 0x04, 0x01, 0x01, 0x01, 0x04, 0x04,
    0x02, 0x00, 0x01, 0x01, 0x01, 0x00, 0x00, 0x00, 0x00, 0x01, 0x01, 0x01,
    0x00, 0x00, 0x00, 0x00, 0x01, 0x01, 0x01, 0x0A, 0x1B, 0x0F, 0x03, 0x01,
    0x01, 0x05, 0x4A, 0x01, 0x8A, 0x01, 0x01, 0x01, 0x05, 0x48, 0x03, 0x82,
    0x84, 0x01, 0x01, 0x01, 0x84, 0x84, 0x82, 0x00, 0x01, 0x01, 0x01, 0x00,
    0x00, 0x00, 0x00, 0x01, 0x01, 0x01, 0x00, 0x00, 0x00, 0x00, 0x01, 0x01,
    0x01, 0x0A, 0x1B, 0x8F, 0x03, 0x01, 0x01, 0x05, 0x4A, 0x01, 0x8A, 0x01,
    0x01, 0x01, 0x05, 0x48, 0x83, 0x82, 0x04, 0x01, 0x01, 0x01, 0x04, 0x04,
    0x02, 0x00, 0x01, 0x01, 0x01, 0x00, 0x00, 0x00, 0x00, 0x01, 0x01, 0x01,
    0x00, 0x00, 0x00, 0x00, 0x01, 0x01, 0x01, 0x8A, 0x1B, 0x8F, 0x03, 0x01,
    0x01, 0x05, 0x4A, 0x01, 0x8A, 0x01, 0x01, 0x01, 0x05, 0x48, 0x83, 0x02,
    0x04, 0x01, 0x01, 0x01, 0x04, 0x04, 0x02, 0x00, 0x01, 0x01, 0x01, 0x00,
    0x00, 0x00, 0x00, 0x01, 0x01, 0x01, 0x00, 0x00, 0x00, 0x00, 0x01, 0x01,
    0x01, 0x8A, 0x9B, 0x8F, 0x03, 0x01, 0x01, 0x05, 0x4A, 0x01, 0x8A, 0x01,
    0x01, 0x01, 0x05, 0x48, 0x03, 0x42, 0x04, 0x01, 0x01, 0x01, 0x04, 0x04,
    0x42, 0x00, 0x01, 0x01, 0x01, 0x00, 0x00, 0x00, 0x00, 0x01, 0x01, 0x01,
    0x00, 0x00, 0x00, 0x00, 0x01, 0x01, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x02, 0x00, 0x00
};

// Własny przebieg szybkiego odświeżania – jak w SIHOS17, gdzie panel 2,13″ odświeża się
// częściowo własną tablicą zamiast fabrycznej (ta z OTP błyska bielą i zostawia tło szare).
// Format „black/white mode” z dokumentacji SSD1683 (rozdz. 6.7): 5 tablic po 6 grup
// × 7 bajtów (RP, faza A, B, C, D, SR AB, SR CD); w bajcie fazy bity 7-6 to napięcie
// (00 masa, 01 VSH1 – czerń, 10 VSL – biel), bity 5-0 czas w klatkach. Kolejność tablic:
// VCOM, potem piksele wg bitów (RAM 0x26, RAM 0x24) = 11, 10, 01, 00; bajt 224 – częstotliwość.
// Grupa 0: tylko zmienione piksele dostają pełne sterowanie (bez błysku całego ekranu).
// Grupa 1: krótkie dociśnięcie zmienionych pikseli i niezmienionej czerni – bez niego stary tekst
// jaśnieje i jest bledszy od świeżo narysowanego. Niezmienione białe tło ma masę przez cały
// przebieg: podtrzymywanie go co odświeżenie zostawiało z czasem szare tło.
#define LUT_BAJTY   227
#define VS_CZERN    0x40
#define VS_BIEL     0x80
static uint8_t s_lut[LUT_BAJTY];
static uint8_t s_lut_domyj[LUT_BAJTY];
static uint32_t s_czas_pelnego;         // ms wyświetlania przy ostatnim pełnym bez przerywania
static uint32_t s_czas_szybkiego;       // ms wyświetlania przy ostatnim szybkim (jeden przebieg)
static int8_t s_temp_czujnik = -128;    // ostatni wiarygodny odczyt czujnika panelu (°C), -128 = brak
static int8_t s_temp_przebieg = -128;   // temperatura, dla której wybrano ostatni przebieg
static int8_t s_temp_podstawa = -128;   // odczyt, od którego liczony jest przebieg (z histerezą)
#define TEMP_PRZESUNIECIE 15            // przy temperaturze z czujnika: przebieg jak dla +15 °C
#define TEMP_DOMYSLNA     22            // gdy czujnika nie udało się odczytać ani razu
#define TEMP_HISTEREZA    2             // zmiana czujnika o mniej niż tyle °C nie zmienia przebiegu
#define TEMP_PEWNA        50            // ten panel ma przebiegi do co najmniej 50 °C
#define BRAK_PRZEBIEGU_MS 60            // krótsze „wyświetlenie” = kontroler nie znalazł przebiegu

static void lut_szybki(uint8_t klatki) {
    static const uint8_t zmiana[5]  = { 0, 0, VS_CZERN, VS_BIEL, 0 };
    static const uint8_t podtrz[5]  = { 0, 0, VS_CZERN, VS_BIEL, VS_CZERN };
    uint8_t t1 = klatki ? klatki : 15;
    if (t1 > 63) t1 = 63;
    uint8_t t2 = t1 / 4 + 1;
    memset(s_lut, 0, sizeof(s_lut));
    for (int i = 0; i < 5; i++) {
        uint8_t *g = s_lut + i * 42;
        g[0] = 1; g[1] = zmiana[i] | t1; g[5] = 1; g[6] = 1;
        g[7] = 1; g[8] = podtrz[i] | t2; g[12] = 1; g[13] = 1;
    }
    s_lut[224] = 0x02;                      // 50 Hz
}

// Domywanie po szybkim odświeżeniu: napięcie (biel) dostają tylko piksele, które zmieniły się
// z czarnych na białe. Tło i czerń mają przez cały czas masę, więc kolejne przejście ich nie
// rusza – powtórzenie całego przebiegu z dociskiem usuwało cień, ale szarzało od niego tło.
static void lut_domyj(uint8_t klatki) {
    if (klatki > 63) klatki = 63;
    memset(s_lut_domyj, 0, sizeof(s_lut_domyj));
    for (int i = 0; i < 5; i++) {
        uint8_t *g = s_lut_domyj + i * 42;
        g[0] = 1; g[1] = (i == 3 ? VS_BIEL : 0) | klatki; g[5] = 1; g[6] = 1;
    }
    s_lut_domyj[224] = 0x02;                // 50 Hz
}

// Krótkie komendy idą w polu tx_data transakcji (bez bufora DMA), dłuższe
// bloki z pamięci RAM; dane ze stałych w pamięci flash sterownik SPI sam
// kopiuje do bufora DMA.
static void spi_wyslij(const uint8_t *d, size_t n) {
    while (n) {
        size_t k = n > 4000 ? 4000 : n;
        spi_transaction_t t = { .length = k * 8 };
        if (k <= 4) {
            t.flags = SPI_TRANS_USE_TXDATA;
            memcpy(t.tx_data, d, k);
        } else {
            t.tx_buffer = d;
        }
        spi_device_polling_transmit(s_spi, &t);
        d += k;
        n -= k;
    }
}

static void komenda(uint8_t c) {
    gpio_set_level(s_p.dc, 0);
    spi_wyslij(&c, 1);
}

static void dane(const uint8_t *d, size_t n) {
    gpio_set_level(s_p.dc, 1);
    spi_wyslij(d, n);
}

#define KD(c, ...) do { static const uint8_t _d[] = { __VA_ARGS__ }; komenda(c); dane(_d, sizeof(_d)); } while (0)

// Przerwa co najmniej ms. Tyknięcie systemu to 10 ms, a vTaskDelay(1) potrafi wrócić od razu
// (bieżące tyknięcie właśnie się kończy), więc zawsze jedno tyknięcie więcej.
static void pauza(uint32_t ms) { vTaskDelay(pdMS_TO_TICKS(ms) + 1); }

// Po komendzie uruchamiającej pracę kontrolera BUSY nie musi być wysoki od razu. Bez tego
// czekaj() mogłoby wrócić przed startem, a następne komendy (np. temperatura) by przepadły.
static void czekaj_na_start(void) {
    for (int i = 0; i < 200 && !gpio_get_level(s_p.busy); i++) esp_rom_delay_us(10);
}

// BUSY w stanie wysokim = sterownik pracuje
static bool czekaj(uint32_t ms) {
    int64_t t0 = esp_timer_get_time();
    while (gpio_get_level(s_p.busy)) {
        if (esp_timer_get_time() - t0 > (int64_t)ms * 1000) {
            ESP_LOGW(TAG, "BUSY nie zwolniony po %u ms", (unsigned)ms);
            return false;
        }
        vTaskDelay(1);      // pdMS_TO_TICKS(5) przy 100 Hz to 0 – pętla zajmowałaby cały procesor
    }
    return true;
}

static void spi_start(void) {
    spi_bus_config_t bus = {
        .mosi_io_num = s_p.mosi, .miso_io_num = -1, .sclk_io_num = s_p.clk,
        .quadwp_io_num = -1, .quadhd_io_num = -1, .max_transfer_sz = 4096,
    };
    ESP_ERROR_CHECK(spi_bus_initialize(SPI2_HOST, &bus, SPI_DMA_CH_AUTO));
    spi_device_interface_config_t dev = {
        .clock_speed_hz = 10 * 1000 * 1000, .mode = 0, .spics_io_num = s_p.cs, .queue_size = 1,
    };
    ESP_ERROR_CHECK(spi_bus_add_device(SPI2_HOST, &dev, &s_spi));
}

void epd_init(const epd_piny_t *piny) {
    s_p = *piny;
    esp_log_level_set("gpio", ESP_LOG_WARN);    // odczyt temperatury przełącza piny przy każdym odświeżeniu
    gpio_config_t out = { .pin_bit_mask = (1ULL << s_p.dc) | (1ULL << s_p.rst), .mode = GPIO_MODE_OUTPUT };
    gpio_config(&out);
    gpio_config_t in = { .pin_bit_mask = 1ULL << s_p.busy, .mode = GPIO_MODE_INPUT };
    gpio_config(&in);
    gpio_set_level(s_p.rst, 1);
    spi_start();
}

// Odczyt rejestru temperatury (0x1B). Kontroler oddaje dane tą samą linią SDA (u nas MOSI),
// a odczyt wymaga zegara do 2,5 MHz i CS niskiego przez komendę i dane – dlatego SPI na chwilę
// zwalniamy i odczyt robimy programowo, potem SPI wraca. Wynik to surowy bajt (°C ze znakiem).
static uint8_t temp_rejestr(void) {
    spi_bus_remove_device(s_spi);
    spi_bus_free(SPI2_HOST);
    gpio_config_t wy = { .pin_bit_mask = (1ULL << s_p.cs) | (1ULL << s_p.clk) | (1ULL << s_p.mosi),
                         .mode = GPIO_MODE_OUTPUT };
    gpio_config(&wy);
    gpio_set_level(s_p.clk, 0);
    gpio_set_level(s_p.cs, 1);
    esp_rom_delay_us(2);
    gpio_set_level(s_p.dc, 0);
    gpio_set_level(s_p.cs, 0);
    esp_rom_delay_us(2);
    for (int i = 7; i >= 0; i--) {                  // komenda 0x1B, tryb 0: zatrzask na zboczu rosnącym
        gpio_set_level(s_p.mosi, (0x1B >> i) & 1);
        esp_rom_delay_us(2);
        gpio_set_level(s_p.clk, 1);
        esp_rom_delay_us(2);
        gpio_set_level(s_p.clk, 0);
    }
    gpio_config_t we = { .pin_bit_mask = 1ULL << s_p.mosi, .mode = GPIO_MODE_INPUT };
    gpio_config(&we);
    gpio_set_level(s_p.dc, 1);
    esp_rom_delay_us(2);
    uint8_t v = 0;
    for (int i = 0; i < 8; i++) {                   // dane wystawiane na zboczu opadającym
        gpio_set_level(s_p.clk, 1);
        esp_rom_delay_us(2);
        v = (uint8_t)((v << 1) | (gpio_get_level(s_p.mosi) & 1));
        gpio_set_level(s_p.clk, 0);
        esp_rom_delay_us(2);
    }
    gpio_set_level(s_p.cs, 1);
    spi_start();
    return v;
}

// Temperatura z czujnika panelu: dwa kolejne zgodne odczyty. Same zera i same jedynki to
// zwykle linia bez danych, a nie 0 °C i -1 °C. Zwraca -128, gdy odczyt się nie udał.
static int8_t temp_odczyt(void) {
    int poprzedni = -128;
    uint8_t v = 0;
    for (int i = 0; i < 5; i++) {
        v = temp_rejestr();
        int t = (int8_t)v;
        if (v == 0x00 || v == 0xFF || t < -20 || t > 70) { poprzedni = -128; continue; }
        if (poprzedni != -128 && abs(t - poprzedni) <= 1) return (int8_t)t;
        poprzedni = t;
    }
    ESP_LOGW(TAG, "Czujnik panelu: niewiarygodny odczyt 0x%02X", v);
    return -128;
}

void epd_ustaw(const epd_ustawienia_t *u) {
    s_u = *u;
    ESP_LOGI(TAG, "VCOM %s 0x%02X, producent %s, szybkie %s, temperatura %s %u, sen %s",
             u->vcom ? "ręczny" : "z OTP", u->vcom, u->producent ? "tak" : "nie",
             u->roznicowe ? "różnicowe" : "z dociskiem", u->temp ? "stała" : "z czujnika", u->temp,
             u->sen ? "tak" : "nie");
    ESP_LOGI(TAG, "Koniec przebiegu (EOPT): %s", u->eopt_otp ? "z OTP" : "0x22 – rozładowanie pikseli");
    if (u->przebieg_otp) ESP_LOGI(TAG, "Szybkie odświeżanie: przebieg fabryczny z OTP");
    else ESP_LOGI(TAG, "Szybkie odświeżanie: własny przebieg, %u klatek", u->klatki ? u->klatki : 15);
    if (u->domywanie) ESP_LOGI(TAG, "Szybkie odświeżanie: domywanie cienia, %u klatek", u->domywanie);
    ESP_LOGI(TAG, "Pełne odświeżenie: %s", u->pelne_1etap ? "obraz od razu przebiegiem pełnym"
                                                         : "biel przebiegiem pełnym, potem obraz szybkim");
    if (u->pelne_gx) ESP_LOGI(TAG, "Pełne odświeżenie: temperatura 0x6E jak GxEPD2");
    if (u->przerwij_ms) ESP_LOGW(TAG, "TEST: pełne odświeżenie przerywane resetem po %u ms", u->przerwij_ms);
    lut_szybki(u->klatki);
    lut_domyj(u->domywanie);
}

// Reset sprzętowy wybudza z głębokiego snu i przywraca fabryczne rejestry
// (reset programowy ładuje też VCOM z pamięci OTP panelu)
static void start(void) {
    gpio_set_level(s_p.rst, 0);
    pauza(10);
    gpio_set_level(s_p.rst, 1);
    pauza(10);
    czekaj(2000);
    komenda(0x12);                  // reset programowy
    pauza(10);                      // dokumentacja SSD1683, rozdz. 9.1: 10 ms po resecie
    czekaj(2000);
    if (s_u.producent) {
        // Dokumentacja E042A87, rozdz. 14.1 „Normal Operation Flow”, wartości z tabeli komend
        KD(0x74, 0x54);             // blok analogowy
        KD(0x7E, 0x3B);             // blok cyfrowy
        KD(0x0C, 0x8E, 0x8C, 0x85, 0x3F);   // łagodny start przetwornicy
        KD(0x2B, 0x04, 0x63);       // ACVCOM
        KD(0x3A, 0x2C);             // okres linii pustych
        KD(0x3B, 0x0A);             // szerokość linii bramki
    }
}

static void okno(void) {
    KD(0x44, 0x00, EKRAN_WIERSZ - 1);
    KD(0x45, 0x00, 0x00, (EKRAN_WYS - 1) & 0xFF, (EKRAN_WYS - 1) >> 8);
    KD(0x4E, 0x00);
    KD(0x4F, 0x00, 0x00);
}

static void pamiec(uint8_t ram, const uint8_t *obraz, bool obrot) {
    uint8_t *buf = heap_caps_malloc(EKRAN_WIERSZ * WIERSZY_NA_RAZ, MALLOC_CAP_DMA);
    if (!buf) { ESP_LOGE(TAG, "Brak pamięci na bufor SPI"); return; }
    KD(0x4E, 0x00);
    KD(0x4F, 0x00, 0x00);
    komenda(ram);
    for (int y = 0; y < EKRAN_WYS; y += WIERSZY_NA_RAZ) {
        int n = EKRAN_WYS - y < WIERSZY_NA_RAZ ? EKRAN_WYS - y : WIERSZY_NA_RAZ;
        for (int i = 0; i < n; i++) plotno_wiersz(obraz, y + i, obrot, buf + i * EKRAN_WIERSZ);
        dane(buf, (size_t)n * EKRAN_WIERSZ);
    }
    free(buf);
}

static void pamiec_biel(uint8_t ram) {
    uint8_t *buf = heap_caps_malloc(EKRAN_WIERSZ * WIERSZY_NA_RAZ, MALLOC_CAP_DMA);
    if (!buf) { ESP_LOGE(TAG, "Brak pamięci na bufor SPI"); return; }
    memset(buf, 0xFF, EKRAN_WIERSZ * WIERSZY_NA_RAZ);
    KD(0x4E, 0x00);
    KD(0x4F, 0x00, 0x00);
    komenda(ram);
    for (int y = 0; y < EKRAN_WYS; y += WIERSZY_NA_RAZ) {
        int n = EKRAN_WYS - y < WIERSZY_NA_RAZ ? EKRAN_WYS - y : WIERSZY_NA_RAZ;
        dane(buf, (size_t)n * EKRAN_WIERSZ);
    }
    free(buf);
}

// Po odświeżeniu. W głębokim śnie kontroler nie steruje wyjściami – elektrody panelu
// pływają i mogą łapać zakłócenia (np. od anteny Wi-Fi tuż obok), przez co obraz po
// chwili szarzeje i szumi. Bez snu kontroler zostaje w stanie bezczynności z wyłączonymi
// napięciami, jak w SIHOS17; kolejne odświeżenie i tak zaczyna się od resetu.
static void koniec(void) {
    if (s_u.sen) KD(0x10, 0x01);
}

static void sekwencja(uint8_t s) {
    komenda(0x22);
    dane(&s, 1);
    komenda(0x20);
    czekaj_na_start();
}

// Przebieg z pamięci OTP panelu w dwóch krokach (jak w przykładach producenta):
// 1) wczytanie temperatury i przebiegu – razem z przebiegiem wczytują się fabryczne
//    napięcia, w tym VCOM, więc własny VCOM można wpisać dopiero po tym kroku;
// 2) samo wyświetlenie bez ponownego wczytywania.
// tryb2 = przebieg szybki (tryb 2), inaczej pełny (tryb 1). lut = własna tablica wpisywana
// w miejsce wczytanej (napięcia zostają fabryczne), NULL = przebieg z OTP.
// Nie usypia kontrolera – po ostatnim przebiegu trzeba zawołać koniec().
static bool odswiez_otp(bool tryb2, const uint8_t *lut, const char *opis) {
    int64_t t0 = esp_timer_get_time();
    sekwencja(tryb2 ? 0xB9 : 0xB1);         // zegar, temperatura z czujnika, przebieg, wyłącz zegar
    bool ok = czekaj(2000);
    // Pełne jak GxEPD2 i sterownik waveshare w ESPHome: 0x1A 0x6E wybiera z OTP przebieg,
    // który w nowszych panelach GDEY042T81 daje czystą biel (forum Arduino, ZinggJM, 2024)
    uint8_t temp = (!tryb2 && s_u.pelne_gx) ? 0x6E : s_u.temp;
    int8_t czujnik = temp_odczyt();         // także przy stałej temperaturze – do podglądu
    if (czujnik != -128) s_temp_czujnik = czujnik;
    if (!temp) {
        // Temperatura z czujnika: przebieg jak dla temperatury wyższej o TEMP_PRZESUNIECIE –
        // krótszy i łagodniejszy, mniej szumów na bieli, a nadal podąża za otoczeniem.
        // Nieudany odczyt: ostatni dobry wynik. Bez tego zostałby przebieg dla temperatury
        // bez przesunięcia – dłuższy, po którym tło szarzeje. Histereza: wahania o 1 °C na
        // granicy zakresów w OTP nie przełączają przebiegu co odświeżenie.
        if (s_temp_czujnik != -128 &&
            (s_temp_podstawa == -128 || abs(s_temp_czujnik - s_temp_podstawa) >= TEMP_HISTEREZA))
            s_temp_podstawa = s_temp_czujnik;
        int t = (s_temp_podstawa != -128 ? s_temp_podstawa : TEMP_DOMYSLNA) + TEMP_PRZESUNIECIE;
        if (t < 1) t = 1;
        if (t > 60) t = 60;
        temp = (uint8_t)t;
    }
    uint32_t ms = 0;
    for (int proba = 0; ; proba++) {
        s_temp_przebieg = (int8_t)(temp > 127 ? 127 : temp);
        // Temperatura idzie do kontrolera przy każdym odświeżeniu (reset ją kasuje), a potem
        // wczytywany jest przebieg dla niej. Odczyt zwrotny sprawdza, czy zapis się przyjął.
        for (int zapis = 0; zapis < 2; zapis++) {
            komenda(0x1A);
            dane(&temp, 1);
            sekwencja(tryb2 ? 0x99 : 0x91);     // przebieg bez odczytu czujnika
            ok = czekaj(2000) && ok;
            uint8_t v = temp_rejestr();
            if (v == temp) break;
            ESP_LOGW(TAG, "Temperatura przebiegu: zapisano %u, odczytano %u", temp, v);
        }
        if (s_u.vcom) {
            uint8_t v = s_u.vcom;
            komenda(0x2C);
            dane(&v, 1);
        }
        // EOPT – zakończenie przebiegu. Dokumentacja SSD1683 (komenda 0x3F): „Set this byte to 22h”:
        // 2 ramki rozładowują piksele, potem VCOM i wysokie napięcia. 0x07 (bywa w przebiegach
        // szybkich) zostawia napięcie na pikselach i pływający VCOM – obraz po chwili szarzeje.
        if (!s_u.eopt_otp) KD(0x3F, 0x22);
        if (lut) {
            komenda(0x32);
            dane(lut, LUT_BAJTY);
        }
        int64_t t_wysw = esp_timer_get_time();
        sekwencja(tryb2 ? 0xCF : 0xC7);         // napięcia, wyświetl, wyłącz napięcia i zegar
        if (!tryb2 && s_u.przerwij_ms) {
            // TEST: to samo co wyjęcie wtyczki w trakcie odświeżenia. Reset kontrolera zatrzymuje
            // przetwornicę i przebieg, piksele zostają takie, jakie są w tej chwili. RST zostaje
            // w stanie niskim aż do następnego odświeżenia (start() i tak robi reset).
            while (gpio_get_level(s_p.busy) &&
                   esp_timer_get_time() - t_wysw < (int64_t)s_u.przerwij_ms * 1000)
                vTaskDelay(1);
            if (gpio_get_level(s_p.busy)) {
                gpio_set_level(s_p.rst, 0);
                ESP_LOGW(TAG, "%s: przerwane resetem po %u ms", opis, s_u.przerwij_ms);
                return ok;
            }
            ESP_LOGW(TAG, "%s: skończyło się przed %u ms – nie było czego przerywać", opis, s_u.przerwij_ms);
            break;
        }
        ok = czekaj(20000) && ok;
        ms = (uint32_t)((esp_timer_get_time() - t_wysw) / 1000);
        // Dokumentacja SSD1683, rozdz. 6.9: gdy żaden zakres temperatur w OTP nie pasuje,
        // ekran się nie odświeża. Bardzo wysoka temperatura może nie mieć przebiegu –
        // wtedy jeszcze raz z przebiegiem dla 50 °C, który ten panel na pewno ma.
        if (ok && !lut && ms < BRAK_PRZEBIEGU_MS && temp > TEMP_PEWNA && proba == 0) {
            ESP_LOGW(TAG, "%s: panel nie ma przebiegu dla %u °C (%lu ms) – odświeżam przebiegiem dla %u °C",
                     opis, temp, (unsigned long)ms, TEMP_PEWNA);
            temp = TEMP_PEWNA;
            continue;
        }
        if (ok && tryb2) s_czas_szybkiego = ms;
        if (ok && !tryb2) s_czas_pelnego = ms;
        break;
    }
    // Czas przebiegu zależy od zakresu temperatur wybranego w OTP – inny czas = inny przebieg
    ESP_LOGI(TAG, "%s: %s w %lld ms (czujnik %d °C, przebieg dla %u °C: %lu ms)", opis,
             ok ? "gotowe" : "PRZERWANE",
             (long long)((esp_timer_get_time() - t0) / 1000), s_temp_czujnik, temp,
             (unsigned long)(tryb2 ? s_czas_szybkiego : s_czas_pelnego));
    return ok;
}

static void ustawienia_1bit(bool czesciowe, bool roznicowe) {
    start();
    KD(0x01, (EKRAN_WYS - 1) & 0xFF, (EKRAN_WYS - 1) >> 8, 0x00);
    KD(0x11, 0x03);                 // X i Y rosnąco
    KD(0x18, 0x80);                 // wewnętrzny czujnik temperatury
    if (czesciowe) {
        KD(0x3C, 0x80);             // ramka bez zmian
        // Docisk: zawartość RAM 0x26 odwrócona, kontroler widzi każdy piksel jako
        // zmieniony i steruje także niezmienionym tłem (jak sterownik SSD1683 w ESPHome)
        if (roznicowe) KD(0x21, 0x00, 0x00);
        else               KD(0x21, 0x80, 0x00);
    } else {
        KD(0x3C, 0x05);
        KD(0x21, 0x40, 0x00);
    }
    okno();
}

uint32_t epd_czas_pelnego(void) { return s_czas_pelnego; }
uint32_t epd_czas_szybkiego(void) { return s_czas_szybkiego; }
int epd_temp_czujnik(void) { return s_temp_czujnik; }
int epd_temp_przebieg(void) { return s_temp_przebieg; }

bool epd_pelne(const uint8_t *nowy, bool obrot) {
    if (s_u.pelne_1etap) {
        ustawienia_1bit(false, false);
        pamiec(0x24, nowy, obrot);
        pamiec(0x26, nowy, obrot);
        bool ok = odswiez_otp(false, NULL, "pełne");
        if (!s_u.przerwij_ms) koniec();
        return ok;
    }
    // Dwa etapy (jak oxymesh, PR #8, i MeshCore): fabryczny przebieg pełny na części
    // egzemplarzy rysuje obraz szaro i zostawia ziarno na bieli, a przejścia przebiegu
    // szybkiego są głębokie. 1) pełny przebieg czyści cały ekran do bieli (usuwa ślady),
    // 2) obraz rysowany tak samo jak przy zwykłym szybkim odświeżaniu (z dociskiem albo
    // różnicowo od bieli – wg ustawienia). Różnicowo z przebiegiem fabrycznym ten panel
    // nie rysował w etapie 2 nic, a z dociskiem szybkie odświeżanie działa na co dzień.
    ustawienia_1bit(false, false);
    pamiec_biel(0x24);
    pamiec_biel(0x26);
    bool ok = odswiez_otp(false, NULL, "pełne – biel");
    if (s_u.przerwij_ms) return ok;         // test przerywania dotyczy samego pełnego przebiegu
    vTaskDelay(pdMS_TO_TICKS(100));
    ustawienia_1bit(true, s_u.roznicowe);
    if (s_u.roznicowe) pamiec_biel(0x26);
    else               pamiec(0x26, nowy, obrot);   // odwracana przez 0x21 0x80
    pamiec(0x24, nowy, obrot);
    if (s_u.przebieg_otp) ok = odswiez_otp(true, NULL, "pełne – obraz (OTP)") && ok;
    else                  ok = odswiez_otp(true, s_lut, "pełne – obraz") && ok;
    koniec();
    return ok;
}

// Jeden krótki przebieg nie domywa czerni do bieli – po zmianie minuty widać cień starej cyfry.
// Napięcia (VSL, VCOM) i EOPT zostają w kontrolerze z właśnie zakończonego odświeżenia.
static bool domyj(const uint8_t *stary, const uint8_t *nowy, bool obrot) {
    int pikseli = 0;
    for (int i = 0; i < EKRAN_BAJTY; i++) pikseli += __builtin_popcount((uint8_t)(~stary[i] & nowy[i]));
    if (!pikseli) return true;
    int64_t t0 = esp_timer_get_time();
    KD(0x21, 0x00, 0x00);           // 0x26 = poprzedni obraz, bez odwracania
    pamiec(0x26, stary, obrot);
    pamiec(0x24, nowy, obrot);
    komenda(0x32);
    dane(s_lut_domyj, LUT_BAJTY);
    sekwencja(0xCF);
    bool ok = czekaj(20000);
    ESP_LOGI(TAG, "domywanie cienia: %s, %d pikseli, %u klatek w %lld ms", ok ? "gotowe" : "PRZERWANE",
             pikseli, s_u.domywanie, (long long)((esp_timer_get_time() - t0) / 1000));
    return ok;
}

bool epd_czesciowe(const uint8_t *stary, const uint8_t *nowy, bool obrot) {
    ustawienia_1bit(true, s_u.roznicowe);
    // Różnicowo: RAM 0x26 = obraz na ekranie, sterowane są tylko zmienione piksele.
    // Z dociskiem: 0x26 = nowy obraz odwracany przez 0x21 – patrz ustawienia_1bit.
    pamiec(0x26, s_u.roznicowe ? stary : nowy, obrot);
    pamiec(0x24, nowy, obrot);
    bool ok;
    if (s_u.przebieg_otp)
        ok = odswiez_otp(true, NULL, s_u.roznicowe ? "szybkie różnicowe (OTP)" : "szybkie z dociskiem (OTP)");
    else
        ok = odswiez_otp(true, s_lut, s_u.roznicowe ? "szybkie różnicowe" : "szybkie z dociskiem");
    if (ok && s_u.domywanie) ok = domyj(stary, nowy, obrot);
    koniec();
    return ok;
}

bool epd_szary(const uint8_t *plan0, const uint8_t *plan1, bool obrot) {
    start();
    KD(0x21, 0x00, 0x00);
    KD(0x3C, 0x03);
    KD(0x0C, 0x8B, 0x9C, 0xA4, 0x0F);
    KD(0x11, 0x03);
    if (s_u.eopt_otp) KD(0x3F, 0x07);   // wartość z tablicy Adafruit
    else              KD(0x3F, 0x22);   // zalecana w dokumentacji SSD1683
    KD(0x03, 0x17);
    KD(0x04, 0x41, 0xA8, 0x32);
    KD(0x2C, 0x30);
    okno();
    komenda(0x32);
    dane(LUT_SZARY, sizeof(LUT_SZARY));
    KD(0x01, (EKRAN_WYS - 1) & 0xFF, (EKRAN_WYS - 1) >> 8, 0x00);
    pamiec(0x24, plan0, obrot);
    pamiec(0x26, plan1, obrot);
    sekwencja(0xCF);                // własna tablica LUT, bez wczytywania z OTP
    bool ok = czekaj(20000);
    koniec();
    ESP_LOGI(TAG, "4 odcienie: %s", ok ? "gotowe" : "PRZERWANE");
    return ok;
}
