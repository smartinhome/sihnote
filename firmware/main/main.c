#include "app_main.h"
#include "nvs_config.h"
#include "wifi_manager.h"
#include "webserver.h"
#include "ota_manager.h"
#include "ekran.h"
#include "ha_link.h"
#include "klik.h"

#include "nvs_flash.h"
#include "esp_log.h"
#include "esp_event.h"
#include "esp_netif.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "esp_app_desc.h"
#include "driver/gpio.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

static const char *TAG = "MAIN";

static void kasuj_siec(void) {
    ESP_LOGW(TAG, "Kasuję sieć Wi-Fi i uruchamiam ponownie");
    char t[120];
    snprintf(t, sizeof(t), "Moduł uruchomi się ponownie jako punkt dostępowy %s.", wifi_manager_ap_ssid());
    ekran_stan_tekst("Kasuję ustawienia sieci Wi-Fi", t);
    nvs_config_forget_wifi();
    vTaskDelay(pdMS_TO_TICKS(6000));     // czas na odświeżenie ekranu
    esp_restart();
}

// Dotyk: zdarzenia dla Home Assistant, 10 s trzymania kasuje sieć.
// BOOT na płytce: 5 s trzymania kasuje sieć (jak w SIH Radar).
static void przycisk_task(void *arg) {
    (void)arg;
    gpio_config_t dotyk = { .pin_bit_mask = 1ULL << DOTYK_PIN, .mode = GPIO_MODE_INPUT,
                            .pull_down_en = GPIO_PULLDOWN_ENABLE };
    gpio_config(&dotyk);
    gpio_config_t boot = { .pin_bit_mask = 1ULL << BOOT_PIN, .mode = GPIO_MODE_INPUT,
                           .pull_up_en = GPIO_PULLUP_ENABLE };
    gpio_config(&boot);
    klik_stan_t k;
    klik_init(&k);
    int boot_ms = 0;
    while (1) {
        uint32_t teraz = (uint32_t)(esp_timer_get_time() / 1000);
        klik_szybki(&k, !nvs_config_ptr()->przycisk_podwojny);
        klik_t z = klik_krok(&k, gpio_get_level(DOTYK_PIN) == 1, teraz);
        if (z == KLIK_RESET) kasuj_siec();
        else if (z != KLIK_BRAK) ha_link_przycisk(klik_nazwa(z));

        if (gpio_get_level(BOOT_PIN) == 0) {
            boot_ms += 10;
            if (boot_ms == BOOT_RESET_S * 1000) kasuj_siec();
        } else {
            boot_ms = 0;
        }
        vTaskDelay(pdMS_TO_TICKS(10));
    }
}

// Ekrany stanu: punkt dostępowy (konfiguracja Wi-Fi) i "Dodaj do Home Assistant".
// Gdy moduł jest sparowany, ekranem rządzi wyłącznie Home Assistant.
static void stan_task(void *arg) {
    (void)arg;
    char pokazany[48] = "";
    while (1) {
        char ip[16], klucz[48] = "";
        wifi_manager_get_ip(ip, sizeof(ip));
        wifi_state_t w = wifi_manager_get_state();
        if (w == WIFI_STATE_AP_MODE) snprintf(klucz, sizeof(klucz), "ap");
        else if (w == WIFI_STATE_CONNECTED && !ha_link_sparowany()) snprintf(klucz, sizeof(klucz), "dodaj %s", ip);
        if (klucz[0] && strcmp(klucz, pokazany) != 0) {
            if (w == WIFI_STATE_AP_MODE)
                ekran_stan_ap(wifi_manager_ap_ssid(), nvs_config_ptr()->ap_pass, ip);
            else
                ekran_stan_dodaj(wifi_manager_hostname(), ip);
        }
        strlcpy(pokazany, klucz, sizeof(pokazany));
        vTaskDelay(pdMS_TO_TICKS(1000));
    }
}

void app_main(void) {
    setenv("TZ", "CET-1CEST,M3.5.0,M10.5.0/3", 1);
    tzset();
    ESP_LOGI(TAG, "SIH Note v%s - start", esp_app_get_description()->version);

    nvs_config_wykonaj_fabryczne();      // zlecone z panelu przed restartem
    esp_err_t ret = nvs_flash_init();
    if (ret == ESP_ERR_NVS_NO_FREE_PAGES || ret == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_ERROR_CHECK(nvs_flash_erase());
        ret = nvs_flash_init();
    }
    ESP_ERROR_CHECK(ret);
    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());

    nvs_config_init();
    ota_manager_init();
    const epd_piny_t piny = { .clk = EPD_PIN_CLK, .mosi = EPD_PIN_MOSI, .cs = EPD_PIN_CS,
                              .dc = EPD_PIN_DC, .rst = EPD_PIN_RST, .busy = EPD_PIN_BUSY };
    const sih_config_t *k = nvs_config_ptr();
    ekran_panel(&(epd_ustawienia_t){ .vcom = k->epd_vcom, .producent = k->epd_producent,
                                     .roznicowe = k->epd_roznicowe, .temp = k->epd_temp,
                                     .sen = k->epd_sen, .eopt_otp = k->epd_eopt_otp,
                                     .przebieg_otp = k->epd_przebieg_otp, .klatki = k->epd_klatki,
                                     .pelne_gx = k->epd_pelne_gx, .przerwij_ms = k->epd_przerwij_ms,
                                     .pelne_1etap = k->epd_pelne_1etap,
                                     .szybkie_x2 = k->epd_szybkie_x2 },
                k->epd_pelne_co, false);
    ekran_init(&piny, nvs_config_ptr()->obrot);
    xTaskCreate(przycisk_task, "przycisk", 3072, NULL, 5, NULL);

    wifi_manager_init();        // czeka do 15 s na sieć domową, potem punkt dostępowy
    webserver_init();
    xTaskCreate(stan_task, "stan", 3072, NULL, 3, NULL);

    // Doszliśmy tu bez awarii: nowy firmware po aktualizacji jest sprawny
    ota_manager_mark_valid();
    ESP_LOGI(TAG, "Gotowy, wolna pamięć %u B", (unsigned)esp_get_free_heap_size());
}
