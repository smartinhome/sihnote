#include "api_handlers.h"
#include "wifi_manager.h"
#include "nvs_config.h"
#include "ota_manager.h"
#include "ha_link.h"
#include "ekran.h"
#include "esp_ota_ops.h"
#include "esp_app_desc.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "esp_mac.h"
#include "esp_log.h"
#include "driver/temperature_sensor.h"
#include "cJSON.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include <string.h>
#include <stdlib.h>
#include <stdio.h>

static const char *TAG = "API";
static temperature_sensor_handle_t s_tsens = NULL;

// --------------------------------------------------------------------------
// Pomocnicze
// --------------------------------------------------------------------------

static void json_esc(char *out, size_t cap, const char *s) {
    size_t e = 0;
    for (size_t k = 0; s[k] && e + 2 < cap; k++) {
        unsigned char c = (unsigned char)s[k];
        if (c < 0x20) continue;
        if (c == '"' || c == '\\') out[e++] = '\\';
        out[e++] = (char)c;
    }
    out[e] = 0;
}

static esp_err_t send_json(httpd_req_t *req, const char *json) {
    httpd_resp_set_type(req, "application/json");
    httpd_resp_set_hdr(req, "Cache-Control", "no-store");
    return httpd_resp_sendstr(req, json);
}

static esp_err_t send_err(httpd_req_t *req, const char *status, const char *msg) {
    char esc[160], buf[200];
    json_esc(esc, sizeof(esc), msg);
    snprintf(buf, sizeof(buf), "{\"ok\":false,\"error\":\"%s\"}", esc);
    httpd_resp_set_status(req, status);
    return send_json(req, buf);
}

// Cialo zapytania POST jako JSON (maly limit - to tylko formularze panelu;
// najwiekszy jest konfiguracja Wi-Fi)
#define BODY_MAX 2048
static cJSON *read_json(httpd_req_t *req) {
    if (req->content_len <= 0 || req->content_len > BODY_MAX) return NULL;
    char *buf = malloc(req->content_len + 1);
    if (!buf) return NULL;
    int got = 0;
    while (got < (int)req->content_len) {
        int r = httpd_req_recv(req, buf + got, req->content_len - got);
        if (r <= 0) {
            if (r == HTTPD_SOCK_ERR_TIMEOUT) continue;
            free(buf);
            return NULL;
        }
        got += r;
    }
    buf[got] = 0;
    cJSON *j = cJSON_Parse(buf);
    free(buf);
    return j;
}

static float chip_temp(void) {
    float t = 0;
    if (s_tsens && temperature_sensor_get_celsius(s_tsens, &t) == ESP_OK) return t;
    return -127;
}

// --------------------------------------------------------------------------
// REST
// --------------------------------------------------------------------------

static esp_err_t h_status(httpd_req_t *req) {
    const esp_app_desc_t *app = esp_app_get_description();
    const sih_config_t *cfg = nvs_config_ptr();
    uint8_t mac[6] = {0};
    esp_read_mac(mac, ESP_MAC_WIFI_STA);
    char ip[16];
    wifi_manager_get_ip(ip, sizeof(ip));
    wifi_state_t st = wifi_manager_get_state();
    const char *mode = st == WIFI_STATE_CONNECTED ? "sta" :
                       st == WIFI_STATE_AP_MODE   ? "ap"  :
                       st == WIFI_STATE_CONNECTING ? "connecting" : "off";
    char ssid[72];
    json_esc(ssid, sizeof(ssid), cfg->wifi_ssid);
    char ver[72];
    json_esc(ver, sizeof(ver), app->version);
    char buf[2048];
    int n = snprintf(buf, sizeof(buf),
        "{\"fw\":\"%s\",\"build\":\"%s %s\",\"idf\":\"%s\",\"uptime\":%lld,"
        "\"heap\":%lu,\"heap_min\":%lu,\"mac\":\"%02X:%02X:%02X:%02X:%02X:%02X\",\"chip_temp\":%.1f,"
        "\"part\":\"%s\","
        "\"wifi\":{\"mode\":\"%s\",\"ssid\":\"%s\",\"ip\":\"%s\",\"rssi\":%d,\"ch\":%d,"
        "\"host\":\"%s\",\"ap_ssid\":\"%s\",\"ap_clients\":%d,\"oszczedzanie\":%s,\"moc\":%d},"
        "\"przycisk_podwojny\":%s,",
        ver, app->date, app->time, app->idf_ver,
        (long long)(esp_timer_get_time() / 1000000),
        (unsigned long)esp_get_free_heap_size(), (unsigned long)esp_get_minimum_free_heap_size(),
        mac[0], mac[1], mac[2], mac[3], mac[4], mac[5], chip_temp(),
        ota_get_partition_label(),
        mode, ssid, ip, wifi_manager_get_rssi(), wifi_manager_get_channel(),
        wifi_manager_hostname(), wifi_manager_ap_ssid(), wifi_manager_ap_clients(),
        cfg->wifi_bez_oszcz ? "false" : "true", cfg->wifi_moc ? cfg->wifi_moc : 20,
        cfg->przycisk_podwojny ? "true" : "false");
    n += ota_update_json(buf + n, sizeof(buf) - n);
    n += snprintf(buf + n, sizeof(buf) - n, ",");
    n += ha_link_json(buf + n, sizeof(buf) - n);
    n += snprintf(buf + n, sizeof(buf) - n, ",");
    n += ekran_json(buf + n, sizeof(buf) - n);
    snprintf(buf + n, sizeof(buf) - n, "}");
    return send_json(req, buf);
}

static esp_err_t h_wifi_scan(httpd_req_t *req) {
    char *buf = malloc(3072);
    if (!buf) return send_err(req, "500 Internal Server Error", "Brak pamięci");
    wifi_manager_scan(buf, 3072);
    esp_err_t r = send_json(req, buf);
    free(buf);
    return r;
}

static esp_err_t h_wifi_connect(httpd_req_t *req) {
    cJSON *j = read_json(req);
    if (!j) return send_err(req, "400 Bad Request", "Nieprawidłowe dane");
    const cJSON *s = cJSON_GetObjectItem(j, "ssid");
    const cJSON *p = cJSON_GetObjectItem(j, "password");
    const char *ssid = cJSON_IsString(s) ? s->valuestring : "";
    const char *pass = cJSON_IsString(p) ? p->valuestring : "";
    bool ap = wifi_manager_get_state() == WIFI_STATE_AP_MODE;
    const char *err = wifi_manager_connect(ssid, pass);
    cJSON_Delete(j);
    if (err) return send_err(req, "400 Bad Request", err);
    // ap=true: panel sledzi probe przez /api/wifi/test; false: modul restartuje sie
    return send_json(req, ap ? "{\"ok\":true,\"test\":true}" : "{\"ok\":true,\"test\":false}");
}

static esp_err_t h_wifi_test(httpd_req_t *req) {
    char buf[256];
    wifi_manager_test_json(buf, sizeof(buf));
    return send_json(req, buf);
}

// --------------------------------------------------------------------------
// Aktualizacje (jak w SIHOS17)
// --------------------------------------------------------------------------

// ?channel=beta&tag=v0.1.0-beta3 albo bez parametrow = kanal oficjalny
static esp_err_t h_ota_github(httpd_req_t *req) {
    if (wifi_manager_get_state() != WIFI_STATE_CONNECTED)
        return send_err(req, "409 Conflict", "Moduł nie ma dostępu do internetu - wgraj plik .bin");
    if (ota_busy()) return send_err(req, "409 Conflict", "Aktualizacja już trwa");
    bool beta = false;
    char query[128], tag[48] = {0};
    if (httpd_req_get_url_query_str(req, query, sizeof(query)) == ESP_OK) {
        char val[16];
        if (httpd_query_key_value(query, "channel", val, sizeof(val)) == ESP_OK)
            beta = (strcmp(val, "beta") == 0);
        if (httpd_query_key_value(query, "tag", tag, sizeof(tag)) != ESP_OK) tag[0] = 0;
    }
    ota_start_from_github(beta, tag);
    return send_json(req, "{\"ok\":true}");
}

static esp_err_t h_ota_url(httpd_req_t *req) {
    cJSON *j = read_json(req);
    if (!j) return send_err(req, "400 Bad Request", "Nieprawidłowe dane");
    const cJSON *u = cJSON_GetObjectItem(j, "url");
    char url[480] = {0};
    if (cJSON_IsString(u)) strlcpy(url, u->valuestring, sizeof(url));
    cJSON_Delete(j);
    if (!ota_url_allowed(url))
        return send_err(req, "400 Bad Request",
                        "Dozwolone tylko adresy https:// z github.com lub www.smartinhome.pl");
    if (wifi_manager_get_state() != WIFI_STATE_CONNECTED)
        return send_err(req, "409 Conflict", "Moduł nie ma dostępu do internetu - wgraj plik .bin");
    if (ota_busy()) return send_err(req, "409 Conflict", "Aktualizacja już trwa");
    ota_start_from_url(url);
    return send_json(req, "{\"ok\":true}");
}

static void restart_task(void *arg) {
    vTaskDelay(pdMS_TO_TICKS((uint32_t)(uintptr_t)arg));
    esp_restart();
}

// Plik .bin z przegladarki zapisywany STRUMIENIOWO wprost do partycji OTA.
// Jedyna droga aktualizacji w trybie AP, gdzie modul nie ma internetu.
static esp_err_t h_ota_upload(httpd_req_t *req) {
    const esp_partition_t *part = esp_ota_get_next_update_partition(NULL);
    size_t len = req->content_len;
    if (!part) return send_err(req, "500 Internal Server Error", "Brak partycji OTA");
    if (len < ota_image_header_len() || len > part->size)
        return send_err(req, "400 Bad Request", "Nieprawidłowy rozmiar pliku");
    if (ota_busy()) return send_err(req, "409 Conflict", "Aktualizacja już trwa");

    const int CH = 4096;
    char *buf = malloc(CH);
    if (!buf) return send_err(req, "500 Internal Server Error", "Brak pamięci");
    ota_set_upload_busy(true);

    esp_ota_handle_t h = 0;
    bool open = false;
    const char *err = NULL;
    size_t got = 0;
    int fill = 0;
    int hdr = (int)ota_image_header_len();
    while (got < len) {
        int want = CH - fill;
        if ((size_t)want > len - got) want = (int)(len - got);
        int r = httpd_req_recv(req, buf + fill, want);
        if (r == HTTPD_SOCK_ERR_TIMEOUT) continue;
        if (r <= 0) { err = "Przerwano przesyłanie pliku"; break; }
        got += r;
        fill += r;
        if (!open) {
            if (fill < hdr && got < len) continue;   // czekamy na caly naglowek
            err = ota_check_image_header((const uint8_t *)buf, fill);
            if (err) break;
            if (esp_ota_begin(part, OTA_WITH_SEQUENTIAL_WRITES, &h) != ESP_OK) {
                err = "Nie udało się rozpocząć zapisu";
                break;
            }
            open = true;
        }
        if (esp_ota_write(h, buf, fill) != ESP_OK) { err = "Błąd zapisu do pamięci flash"; break; }
        fill = 0;
    }
    free(buf);

    if (!err && open && esp_ota_end(h) != ESP_OK) { err = "Plik uszkodzony (zła suma kontrolna)"; open = false; }
    else if (err && open) esp_ota_abort(h);
    if (!err && esp_ota_set_boot_partition(part) != ESP_OK) err = "Nie można ustawić nowej partycji";
    ota_set_upload_busy(false);
    if (err) {
        ESP_LOGW(TAG, "Wgrywanie pliku: %s", err);
        return send_err(req, "400 Bad Request", err);
    }
    ESP_LOGI(TAG, "Wgrano plik %u B do %s - restart", (unsigned)got, part->label);
    send_json(req, "{\"ok\":true}");
    xTaskCreate(restart_task, "restart", 2048, (void *)(uintptr_t)1000, 5, NULL);
    return ESP_OK;
}

static esp_err_t h_ota_status(httpd_req_t *req) {
    static const char *states[] = { "idle", "downloading", "writing", "success", "failed", "uptodate" };
    ota_status_t st = ota_get_status();
    char esc[96], buf[200];
    json_esc(esc, sizeof(esc), st.error);
    snprintf(buf, sizeof(buf), "{\"state\":\"%s\",\"progress\":%d,\"error\":\"%s\"}",
             states[st.state], st.progress_pct, esc);
    return send_json(req, buf);
}

// {"auto":true|false} - przelacznik sprawdzania, {"action":"check"} - sprawdz teraz
static esp_err_t h_update(httpd_req_t *req) {
    cJSON *j = read_json(req);
    if (!j) return send_err(req, "400 Bad Request", "Nieprawidłowe dane");
    const cJSON *a = cJSON_GetObjectItem(j, "action");
    const cJSON *au = cJSON_GetObjectItem(j, "auto");
    esp_err_t r;
    if (cJSON_IsString(a) && strcmp(a->valuestring, "check") == 0) {
        ota_update_check_now();
        r = send_json(req, "{\"ok\":true}");
    } else if (cJSON_IsBool(au)) {
        sih_config_t cfg = nvs_config_get();
        cfg.upd_check = cJSON_IsTrue(au);
        nvs_config_save(&cfg);
        ota_update_set_auto(cfg.upd_check);
        r = send_json(req, "{\"ok\":true}");
    } else {
        r = send_err(req, "400 Bad Request", "Nieznane polecenie");
    }
    cJSON_Delete(j);
    return r;
}

static void reboot_task(void *arg) {
    (void)arg;
    vTaskDelay(pdMS_TO_TICKS(500));
    esp_restart();
}

static esp_err_t h_reboot(httpd_req_t *req) {
    send_json(req, "{\"ok\":true}");
    ESP_LOGI(TAG, "Restart z panelu");
    xTaskCreate(reboot_task, "reboot", 2048, NULL, 5, NULL);
    return ESP_OK;
}

// Ustawienia fabryczne: cała pamięć NVS (Wi-Fi, parowanie z HA, ustawienia ekranu
// i modułu) – firmware zostaje. Najpierw komunikat na ekranie, potem kasowanie i restart.
static void fabryczne_task(void *arg) {
    (void)arg;
    char t[140];
    snprintf(t, sizeof(t), "Moduł uruchomi się ponownie jako punkt dostępowy %s. Połącz się z nim, żeby ustawić Wi-Fi.",
             wifi_manager_ap_ssid());
    ekran_stan_tekst("Przywracam ustawienia fabryczne", t);
    vTaskDelay(pdMS_TO_TICKS(6000));     // czas na pełne odświeżenie ekranu
    // Kasowanie po restarcie, zanim Wi-Fi otworzy swoje uchwyty NVS
    nvs_config_fabryczne_po_restarcie();
    esp_restart();
}

static esp_err_t h_fabryczne(httpd_req_t *req) {
    // Potwierdzenie w treści zapytania – przypadkowe wywołanie adresu nic nie kasuje
    cJSON *j = read_json(req);
    const cJSON *p = j ? cJSON_GetObjectItem(j, "potwierdz") : NULL;
    bool ok = cJSON_IsString(p) && strcmp(p->valuestring, "fabryczne") == 0;
    cJSON_Delete(j);
    if (!ok) return send_err(req, "400 Bad Request", "Brak potwierdzenia");
    send_json(req, "{\"ok\":true}");
    ESP_LOGW(TAG, "Ustawienia fabryczne z panelu");
    xTaskCreate(fabryczne_task, "fabryczne", 3072, NULL, 5, NULL);
    return ESP_OK;
}

static esp_err_t h_favicon(httpd_req_t *req) {
    httpd_resp_set_status(req, "204 No Content");
    return httpd_resp_send(req, NULL, 0);
}

// Wszystko inne. W trybie AP przekierowanie na panel: telefon sprawdza
// lacznosc pod wlasnymi adresami (/generate_204, /hotspot-detect.html...),
// a 302 zamiast oczekiwanej odpowiedzi otwiera okno "Zaloguj sie do sieci".
static esp_err_t h_any(httpd_req_t *req) {
    if (wifi_manager_get_state() == WIFI_STATE_AP_MODE && strncmp(req->uri, "/api/", 5) != 0) {
        char ip[16], loc[40];
        wifi_manager_get_ip(ip, sizeof(ip));
        snprintf(loc, sizeof(loc), "http://%s/", ip);
        httpd_resp_set_status(req, "302 Found");
        httpd_resp_set_hdr(req, "Location", loc);
        httpd_resp_set_hdr(req, "Cache-Control", "no-store");
        return httpd_resp_send(req, NULL, 0);
    }
    return send_err(req, "404 Not Found", "Nie ma takiej strony");
}

// --------------------------------------------------------------------------

void api_register_handlers(httpd_handle_t server) {
    // Czujnik w krzemie ESP32-C3 (nie powietrza): zakres -10…80 °C ma najmniejszy błąd (< 1 °C).
    // Przy włączonym Wi-Fi układ jest zwykle o 20–35 °C cieplejszy niż otoczenie.
    temperature_sensor_config_t tc = TEMPERATURE_SENSOR_CONFIG_DEFAULT(-10, 80);
    if (temperature_sensor_install(&tc, &s_tsens) == ESP_OK) temperature_sensor_enable(s_tsens);
    else s_tsens = NULL;

    const httpd_uri_t uris[] = {
        { .uri = "/api/status",       .method = HTTP_GET,  .handler = h_status },
        { .uri = "/api/wifi/scan",    .method = HTTP_GET,  .handler = h_wifi_scan },
        { .uri = "/api/wifi/connect", .method = HTTP_POST, .handler = h_wifi_connect },
        { .uri = "/api/wifi/test",    .method = HTTP_GET,  .handler = h_wifi_test },
        { .uri = "/api/reboot",       .method = HTTP_POST, .handler = h_reboot },
        { .uri = "/api/fabryczne",    .method = HTTP_POST, .handler = h_fabryczne },
        { .uri = "/api/ota/github",   .method = HTTP_POST, .handler = h_ota_github },
        { .uri = "/api/ota/url",      .method = HTTP_POST, .handler = h_ota_url },
        { .uri = "/api/ota/upload",   .method = HTTP_POST, .handler = h_ota_upload },
        { .uri = "/api/ota/status",   .method = HTTP_GET,  .handler = h_ota_status },
        { .uri = "/api/update",       .method = HTTP_POST, .handler = h_update },
        { .uri = "/favicon.ico",      .method = HTTP_GET,  .handler = h_favicon },
    };
    for (size_t i = 0; i < sizeof(uris) / sizeof(uris[0]); i++) {
        if (httpd_register_uri_handler(server, &uris[i]) != ESP_OK)
            ESP_LOGE(TAG, "Nie zarejestrowano %s", uris[i].uri);
    }
    // Home Assistant przed adresem "/*" - serwer bierze pierwsze dopasowanie
    ha_link_register(server);
    const httpd_uri_t any = { .uri = "/*", .method = HTTP_GET, .handler = h_any };
    httpd_register_uri_handler(server, &any);
}
