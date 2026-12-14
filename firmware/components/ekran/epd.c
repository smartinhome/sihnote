#include "epd.h"
#include "plotno.h"

#include "driver/gpio.h"
#include "driver/spi_master.h"
#include "esp_heap_caps.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include <stdlib.h>
#include <string.h>

static const char *TAG = "EPD";
static spi_device_handle_t s_spi;
static epd_piny_t s_p;
static volatile uint8_t s_vcom;          // 0 = VCOM z pamięci OTP panelu (po resecie programowym)
static volatile bool    s_producent;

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

// BUSY w stanie wysokim = sterownik pracuje
static bool czekaj(uint32_t ms) {
    int64_t t0 = esp_timer_get_time();
    while (gpio_get_level(s_p.busy)) {
        if (esp_timer_get_time() - t0 > (int64_t)ms * 1000) {
            ESP_LOGW(TAG, "BUSY nie zwolniony po %u ms", (unsigned)ms);
            return false;
        }
        vTaskDelay(pdMS_TO_TICKS(5));
    }
    return true;
}

void epd_init(const epd_piny_t *piny) {
    s_p = *piny;
    gpio_config_t out = { .pin_bit_mask = (1ULL << s_p.dc) | (1ULL << s_p.rst), .mode = GPIO_MODE_OUTPUT };
    gpio_config(&out);
    gpio_config_t in = { .pin_bit_mask = 1ULL << s_p.busy, .mode = GPIO_MODE_INPUT };
    gpio_config(&in);
    gpio_set_level(s_p.rst, 1);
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

void epd_ustaw(uint8_t vcom, bool producent) {
    s_vcom = vcom;
    s_producent = producent;
    ESP_LOGI(TAG, "VCOM: %s 0x%02X, sekwencja producenta: %s",
             vcom ? "ręczny" : "z OTP", vcom, producent ? "tak" : "nie");
}

// Reset sprzętowy wybudza z głębokiego snu i przywraca fabryczne rejestry
// (reset programowy ładuje też VCOM z pamięci OTP panelu)
static void start(void) {
    gpio_set_level(s_p.rst, 0);
    vTaskDelay(pdMS_TO_TICKS(10));
    gpio_set_level(s_p.rst, 1);
    vTaskDelay(pdMS_TO_TICKS(10));
    czekaj(2000);
    komenda(0x12);                  // reset programowy
    czekaj(2000);
    if (s_producent) {
        // Dokumentacja E042A87, rozdz. 14.1 „Normal Operation Flow”, wartości z tabeli komend
        KD(0x74, 0x54);             // blok analogowy
        KD(0x7E, 0x3B);             // blok cyfrowy
        KD(0x0C, 0x8E, 0x8C, 0x85, 0x3F);   // łagodny start przetwornicy
        KD(0x2B, 0x04, 0x63);       // ACVCOM
        KD(0x3A, 0x2C);             // okres linii pustych
        KD(0x3B, 0x0A);             // szerokość linii bramki
    }
    if (s_vcom) {
        uint8_t v = s_vcom;
        komenda(0x2C);
        dane(&v, 1);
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

static bool odswiez(uint8_t sekwencja, const char *opis) {
    int64_t t0 = esp_timer_get_time();
    komenda(0x22);
    dane(&sekwencja, 1);
    komenda(0x20);
    bool ok = czekaj(20000);
    KD(0x10, 0x01);                 // głęboki sen (napięcia panelu wyłączone)
    ESP_LOGI(TAG, "%s: %s w %lld ms", opis, ok ? "gotowe" : "PRZERWANE",
             (long long)((esp_timer_get_time() - t0) / 1000));
    return ok;
}

static void ustawienia_1bit(bool czesciowe) {
    start();
    KD(0x01, (EKRAN_WYS - 1) & 0xFF, (EKRAN_WYS - 1) >> 8, 0x00);
    KD(0x11, 0x03);                 // X i Y rosnąco
    KD(0x18, 0x80);                 // wewnętrzny czujnik temperatury
    if (czesciowe) {
        KD(0x3C, 0x80);             // ramka bez zmian
        // Zawartość RAM 0x26 odwrócona: kontroler widzi każdy piksel jako zmieniony
        // i dociska do koloru także niezmienione tło (bez tego białe szarzeje
        // przy każdym szybkim odświeżeniu – tak samo robi sterownik SSD1683 w ESPHome)
        KD(0x21, 0x80, 0x00);
    } else {
        KD(0x3C, 0x05);
        KD(0x21, 0x40, 0x00);
    }
    okno();
}

bool epd_pelne(const uint8_t *nowy, bool obrot) {
    ustawienia_1bit(false);
    pamiec(0x24, nowy, obrot);
    pamiec(0x26, nowy, obrot);
    // 0xF7: zegar i napięcia, temperatura, LUT trybu 1, wyświetl, wyłącz napięcia
    return odswiez(0xF7, "pełne");
}

bool epd_czesciowe(const uint8_t *nowy, bool obrot) {
    ustawienia_1bit(true);
    pamiec(0x26, nowy, obrot);      // odwracana przez 0x21 – patrz ustawienia_1bit
    pamiec(0x24, nowy, obrot);
    // 0xFF: jak 0xFC (LUT trybu 2 z pamięci OTP), ale na końcu wyłącza napięcia
    return odswiez(0xFF, "szybkie");
}

bool epd_szary(const uint8_t *plan0, const uint8_t *plan1, bool obrot) {
    start();
    KD(0x21, 0x00, 0x00);
    KD(0x3C, 0x03);
    KD(0x0C, 0x8B, 0x9C, 0xA4, 0x0F);
    KD(0x11, 0x03);
    KD(0x3F, 0x07);
    KD(0x03, 0x17);
    KD(0x04, 0x41, 0xA8, 0x32);
    KD(0x2C, 0x30);
    okno();
    komenda(0x32);
    dane(LUT_SZARY, sizeof(LUT_SZARY));
    KD(0x01, (EKRAN_WYS - 1) & 0xFF, (EKRAN_WYS - 1) >> 8, 0x00);
    pamiec(0x24, plan0, obrot);
    pamiec(0x26, plan1, obrot);
    return odswiez(0xCF, "4 odcienie");
}
