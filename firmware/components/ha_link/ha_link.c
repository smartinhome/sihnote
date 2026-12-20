#include "ha_link.h"
#include "ekran.h"
#include "nvs_config.h"
#include "wifi_manager.h"

#include "cJSON.h"
#include "esp_app_desc.h"
#include "esp_log.h"
#include "esp_mac.h"
#include "esp_timer.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static const char *TAG = "HA";
static httpd_handle_t s_srv;
static volatile int   s_fd = -1;          // WebSocket Home Assistant (-1 = brak)
static int64_t        s_obraz_us;          // kiedy przyszedł ostatni obraz
static esp_timer_handle_t s_stan_timer;

#define STAN_CO_S 60

// Zdjęcie wgrane na stronie modułu czeka w RAM, aż HA je pobierze (GET /api/zdjecie).
// Przeglądarka zmniejsza je wcześniej do JPEG ~640 px, więc mieści się w kilkudziesięciu KB.
#define ZDJECIE_MAKS   (120 * 1024)
#define ZDJECIE_WAZNE_US (120LL * 1000000LL)  // HA nie pobrało w 2 min – zwalniamy pamięć
static uint8_t *s_zdj;
static size_t   s_zdj_len;
static int64_t  s_zdj_us;

// ── pomocnicze ─────────────────────────────────────────────────────────────

static esp_err_t json(httpd_req_t *req, const char *status, const char *body) {
    if (status) httpd_resp_set_status(req, status);
    httpd_resp_set_type(req, "application/json");
    httpd_resp_set_hdr(req, "Cache-Control", "no-store");
    return httpd_resp_sendstr(req, body);
}

static esp_err_t blad(httpd_req_t *req, const char *status, const char *msg) {
    char b[240];
    snprintf(b, sizeof(b), "{\"ok\":false,\"error\":\"%s\"}", msg);
    return json(req, status, b);
}

static cJSON *czytaj_json(httpd_req_t *req) {
    if (req->content_len <= 0 || req->content_len > 512) return NULL;
    char buf[513];
    int got = 0;
    while (got < (int)req->content_len) {
        int r = httpd_req_recv(req, buf + got, req->content_len - got);
        if (r == HTTPD_SOCK_ERR_TIMEOUT) continue;
        if (r <= 0) return NULL;
        got += r;
    }
    buf[got] = 0;
    return cJSON_Parse(buf);
}

// Klucz z nagłówka Authorization: Bearer <klucz>, porównanie w stałym czasie
static bool klucz_ok(httpd_req_t *req) {
    const char *k = nvs_config_ptr()->ha_token;
    char h[100];
    if (!k[0] || httpd_req_get_hdr_value_str(req, "Authorization", h, sizeof(h)) != ESP_OK) return false;
    if (strncmp(h, "Bearer ", 7) != 0) return false;
    const char *a = h + 7;
    size_t la = strlen(a), lk = strlen(k);
    uint8_t d = la != lk;
    for (size_t i = 0; i < la && i < lk; i++) d |= (uint8_t)(a[i] ^ k[i]);
    return d == 0;
}

static void id_modulu(char *out) {
    uint8_t m[6] = {0};
    esp_read_mac(m, ESP_MAC_WIFI_STA);
    sprintf(out, "%02x%02x%02x%02x%02x%02x", m[0], m[1], m[2], m[3], m[4], m[5]);
}

bool ha_link_sparowany(void) { return nvs_config_ptr()->ha_token[0] != 0; }

bool ha_link_polaczony(void) {
    int fd = s_fd;
    if (fd < 0 || !s_srv) return false;
    if (httpd_ws_get_fd_info(s_srv, fd) != HTTPD_WS_CLIENT_WEBSOCKET) {
        s_fd = -1;
        return false;
    }
    return true;
}

// ── wysyłanie do HA ────────────────────────────────────────────────────────

typedef struct { int fd; size_t len; char data[]; } praca_t;

static void wyslij_praca(void *arg) {
    praca_t *p = arg;
    httpd_ws_frame_t f = { .final = true, .type = HTTPD_WS_TYPE_TEXT, .payload = (uint8_t *)p->data, .len = p->len };
    if (httpd_ws_send_frame_async(s_srv, p->fd, &f) != ESP_OK) {
        ESP_LOGW(TAG, "Home Assistant nie odbiera - zamykam połączenie");
        httpd_sess_trigger_close(s_srv, p->fd);
        if (s_fd == p->fd) s_fd = -1;
    }
    free(p);
}

static void wyslij(const char *msg) {
    if (!ha_link_polaczony()) return;
    size_t n = strlen(msg);
    praca_t *p = malloc(sizeof(praca_t) + n + 1);
    if (!p) return;
    p->fd = s_fd;
    p->len = n;
    memcpy(p->data, msg, n + 1);
    if (httpd_queue_work(s_srv, wyslij_praca, p) != ESP_OK) free(p);
}

static void wyslij_stan(const char *typ) {
    char b[200];
    snprintf(b, sizeof(b), "{\"typ\":\"%s\",\"wersja\":\"%s\",\"rssi\":%d,\"czas\":%lld,\"ekran_ha\":%s}",
             typ, esp_app_get_description()->version, wifi_manager_get_rssi(),
             (long long)(esp_timer_get_time() / 1000000), ekran_jest_obraz_ha() ? "true" : "false");
    wyslij(b);
}

static void stan_timer(void *arg) { (void)arg; wyslij_stan("stan"); }

void ha_link_przycisk(const char *typ) {
    char b[80];
    snprintf(b, sizeof(b), "{\"typ\":\"przycisk\",\"akcja\":\"%s\"}", typ);
    ESP_LOGI(TAG, "Przycisk: %s%s", typ, ha_link_polaczony() ? "" : " (Home Assistant niepołączony)");
    wyslij(b);
}

// ── API ────────────────────────────────────────────────────────────────────

static esp_err_t h_info(httpd_req_t *req) {
    char id[13], b[320];
    id_modulu(id);
    snprintf(b, sizeof(b),
        "{\"id\":\"%s\",\"model\":\"weact-4.2-bw\",\"nazwa\":\"%s\",\"wersja\":\"%s\","
        "\"szer\":%d,\"wys\":%d,\"odcienie\":4,\"sparowany\":%s}",
        id, wifi_manager_hostname(), esp_app_get_description()->version, EKRAN_SZER, EKRAN_WYS,
        ha_link_sparowany() ? "true" : "false");
    return json(req, NULL, b);
}

static bool klucz_poprawny(const char *k) {
    size_t n = strlen(k);
    if (n < 16 || n > 64) return false;
    for (; *k; k++)
        if (!((*k >= 'a' && *k <= 'z') || (*k >= 'A' && *k <= 'Z') || (*k >= '0' && *k <= '9') || *k == '-' || *k == '_'))
            return false;
    return true;
}

static esp_err_t h_para(httpd_req_t *req) {
    cJSON *j = czytaj_json(req);
    const cJSON *t = j ? cJSON_GetObjectItem(j, "token") : NULL;
    char klucz[65] = {0};
    if (cJSON_IsString(t)) strlcpy(klucz, t->valuestring, sizeof(klucz));
    cJSON_Delete(j);
    if (!klucz_poprawny(klucz)) return blad(req, "400 Bad Request", "Nieprawidłowy klucz");
    sih_config_t c = nvs_config_get();
    if (c.ha_token[0] && strcmp(c.ha_token, klucz) != 0)
        return blad(req, "409 Conflict",
                    "Moduł jest już dodany do Home Assistant. Odłącz go na stronie modułu i spróbuj ponownie.");
    strlcpy(c.ha_token, klucz, sizeof(c.ha_token));
    if (!nvs_config_save(&c)) return blad(req, "500 Internal Server Error", "Nie udało się zapisać klucza");
    ESP_LOGI(TAG, "Sparowano z Home Assistant");
    return h_info(req);
}

static esp_err_t h_obraz(httpd_req_t *req) {
    if (!klucz_ok(req)) return blad(req, "401 Unauthorized", "Zły klucz Home Assistant");
    size_t len = req->content_len;
    if (len != EKRAN_BAJTY && len != 2 * EKRAN_BAJTY)
        return blad(req, "400 Bad Request", "Zły rozmiar obrazu (15000 B 1-bit albo 30000 B 4 odcienie)");
    uint8_t *buf = malloc(len);
    if (!buf) return blad(req, "503 Service Unavailable", "Brak pamięci");
    size_t got = 0;
    while (got < len) {
        int r = httpd_req_recv(req, (char *)buf + got, len - got);
        if (r == HTTPD_SOCK_ERR_TIMEOUT) continue;
        if (r <= 0) { free(buf); return ESP_FAIL; }
        got += r;
    }
    bool pelny = false;
    char q[48], v[16];
    if (httpd_req_get_url_query_str(req, q, sizeof(q)) == ESP_OK &&
        httpd_query_key_value(q, "tryb", v, sizeof(v)) == ESP_OK)
        pelny = strcmp(v, "pelny") == 0;
    ekran_obraz(buf, len, pelny);
    s_obraz_us = esp_timer_get_time();
    return json(req, NULL, "{\"ok\":true}");
}

static void zdjecie_zwolnij(void) {
    free(s_zdj);
    s_zdj = NULL;
    s_zdj_len = 0;
}

// POST /api/zdjecie (strona modułu): JPEG/PNG do przekazania Home Assistant
static esp_err_t h_zdjecie_wgraj(httpd_req_t *req) {
    if (!ha_link_polaczony())
        return blad(req, "409 Conflict", "Moduł nie jest połączony z Home Assistant - dodaj go w HA (integracja SIH Note)");
    size_t len = req->content_len;
    if (len < 100 || len > ZDJECIE_MAKS) return blad(req, "413 Payload Too Large", "Zdjęcie za duże (maks. 120 KB po zmniejszeniu)");
    zdjecie_zwolnij();
    uint8_t *buf = malloc(len);
    if (!buf) return blad(req, "503 Service Unavailable", "Brak pamięci na zdjęcie");
    size_t got = 0;
    while (got < len) {
        int r = httpd_req_recv(req, (char *)buf + got, len - got);
        if (r == HTTPD_SOCK_ERR_TIMEOUT) continue;
        if (r <= 0) { free(buf); return ESP_FAIL; }
        got += r;
    }
    s_zdj = buf;
    s_zdj_len = len;
    s_zdj_us = esp_timer_get_time();
    char b[64];
    snprintf(b, sizeof(b), "{\"typ\":\"zdjecie\",\"rozmiar\":%u}", (unsigned)len);
    wyslij(b);
    ESP_LOGI(TAG, "Zdjęcie %u B czeka na Home Assistant", (unsigned)len);
    return json(req, NULL, "{\"ok\":true}");
}

// GET /api/zdjecie (Home Assistant, z kluczem): pobranie i zwolnienie pamięci
static esp_err_t h_zdjecie_pobierz(httpd_req_t *req) {
    if (!klucz_ok(req)) return blad(req, "401 Unauthorized", "Zły klucz Home Assistant");
    if (s_zdj && esp_timer_get_time() - s_zdj_us > ZDJECIE_WAZNE_US) zdjecie_zwolnij();
    if (!s_zdj) return blad(req, "404 Not Found", "Brak zdjęcia");
    httpd_resp_set_type(req, "application/octet-stream");
    httpd_resp_set_hdr(req, "Cache-Control", "no-store");
    esp_err_t r = httpd_resp_send(req, (const char *)s_zdj, s_zdj_len);
    if (r == ESP_OK) zdjecie_zwolnij();
    return r;
}

static esp_err_t h_zdarzenia(httpd_req_t *req) {
    if (req->method == HTTP_GET) {
        if (!klucz_ok(req)) {
            ESP_LOGW(TAG, "Odrzucono połączenie ze złym kluczem");
            return ESP_FAIL;                 // zamyka gniazdo
        }
        int fd = httpd_req_to_sockfd(req);
        int stary = s_fd;
        if (stary >= 0 && stary != fd) httpd_sess_trigger_close(s_srv, stary);
        s_fd = fd;
        ESP_LOGI(TAG, "Home Assistant połączony");
        wyslij_stan("witaj");
        return ESP_OK;
    }
    // HA nic nie wysyła poza pingami (obsługuje je serwer) - opróżniamy gniazdo
    httpd_ws_frame_t f = {0};
    esp_err_t r = httpd_ws_recv_frame(req, &f, 0);
    if (r != ESP_OK || f.len == 0) return r;
    if (f.len > 256) return ESP_FAIL;
    uint8_t b[257];
    f.payload = b;
    return httpd_ws_recv_frame(req, &f, f.len);
}

int ha_link_json(char *buf, size_t cap) {
    long long temu = s_obraz_us ? (esp_timer_get_time() - s_obraz_us) / 1000000 : -1;
    return snprintf(buf, cap, "\"ha\":{\"sparowany\":%s,\"polaczony\":%s,\"obraz\":%lld}",
                    ha_link_sparowany() ? "true" : "false", ha_link_polaczony() ? "true" : "false", temu);
}

static esp_err_t h_ha(httpd_req_t *req) {
    if (req->method == HTTP_POST) {
        cJSON *j = czytaj_json(req);
        const cJSON *a = j ? cJSON_GetObjectItem(j, "akcja") : NULL;
        bool odlacz = cJSON_IsString(a) && strcmp(a->valuestring, "odlacz") == 0;
        cJSON_Delete(j);
        if (!odlacz) return blad(req, "400 Bad Request", "Nieznane polecenie");
        nvs_config_forget_ha();
        int fd = s_fd;
        s_fd = -1;
        if (fd >= 0) httpd_sess_trigger_close(s_srv, fd);
        ESP_LOGI(TAG, "Odłączono od Home Assistant");   // ekran "Dodaj do HA" rysuje main.c
    }
    char j[120], b[sizeof(j) + 2];
    ha_link_json(j, sizeof(j));
    snprintf(b, sizeof(b), "{%s}", j);
    return json(req, NULL, b);
}

static esp_err_t h_ekran(httpd_req_t *req) {
    cJSON *j = czytaj_json(req);
    if (!j) return blad(req, "400 Bad Request", "Nieprawidłowe dane");
    const cJSON *o = cJSON_GetObjectItem(j, "obrot");
    const cJSON *a = cJSON_GetObjectItem(j, "akcja");
    const cJSON *v = cJSON_GetObjectItem(j, "vcom");
    const cJSON *pr = cJSON_GetObjectItem(j, "producent");
    const cJSON *rz = cJSON_GetObjectItem(j, "roznicowe");
    const cJSON *tp = cJSON_GetObjectItem(j, "temp");
    const cJSON *pc = cJSON_GetObjectItem(j, "pelne_co");
    const cJSON *sn = cJSON_GetObjectItem(j, "sen");
    const cJSON *ro = cJSON_GetObjectItem(j, "rozladowanie");
    const cJSON *po = cJSON_GetObjectItem(j, "przebieg_otp");
    const cJSON *kl = cJSON_GetObjectItem(j, "klatki");
    const cJSON *wo = cJSON_GetObjectItem(j, "wifi_oszczedzanie");
    const cJSON *wm = cJSON_GetObjectItem(j, "wifi_moc");
    const cJSON *gx = cJSON_GetObjectItem(j, "pelne_gx");
    const cJSON *pm = cJSON_GetObjectItem(j, "przerwij_ms");
    const cJSON *pb = cJSON_GetObjectItem(j, "pelne_biel");
    const cJSON *dm = cJSON_GetObjectItem(j, "domywanie");
    const cJSON *pp = cJSON_GetObjectItem(j, "przycisk_podwojny");
    esp_err_t r;
    if (cJSON_IsBool(pp)) {
        // Przycisk nie dotyczy ekranu – zapis bez odświeżania (chyba że przyszły też ustawienia ekranu)
        sih_config_t c = nvs_config_get();
        c.przycisk_podwojny = cJSON_IsTrue(pp);
        nvs_config_save(&c);
    }
    if (cJSON_IsNumber(v) || cJSON_IsBool(pr) || cJSON_IsBool(rz) || cJSON_IsNumber(tp) || cJSON_IsNumber(pc) || cJSON_IsBool(sn) || cJSON_IsBool(ro) || cJSON_IsBool(po) || cJSON_IsNumber(kl) ||
        cJSON_IsBool(wo) || cJSON_IsNumber(wm) || cJSON_IsBool(gx) || cJSON_IsNumber(pm) || cJSON_IsBool(pb) || cJSON_IsNumber(dm)) {
        sih_config_t c = nvs_config_get();
        if (cJSON_IsNumber(v)) {
            // 0 = fabryczny z OTP; tabela VCOM z dokumentacji: 0x08 (-0,2 V) … 0x78 (-3,0 V)
            // co 0,1 V = co 4; inne wartości są w dokumentacji niedozwolone
            if (v->valueint < 0 || v->valueint > 0x78 || v->valueint == 4 || v->valueint % 4) {
                cJSON_Delete(j);
                return blad(req, "400 Bad Request", "VCOM poza zakresem panelu");
            }
            c.epd_vcom = (uint8_t)v->valueint;
        }
        if ((cJSON_IsNumber(tp) && (tp->valueint < 0 || tp->valueint > 100)) ||
            (cJSON_IsNumber(pc) && (pc->valueint < 0 || pc->valueint > 200)) ||
            (cJSON_IsNumber(kl) && (kl->valueint < 0 || kl->valueint > 63)) ||
            (cJSON_IsNumber(dm) && (dm->valueint < 0 || dm->valueint > 63)) ||
            (cJSON_IsNumber(wm) && (wm->valueint < 0 || wm->valueint > 20)) ||
            (cJSON_IsNumber(pm) && (pm->valueint < 0 || pm->valueint > 20000))) {
            cJSON_Delete(j);
            return blad(req, "400 Bad Request", "Wartość poza zakresem");
        }
        if (cJSON_IsBool(pr)) c.epd_producent = cJSON_IsTrue(pr);
        if (cJSON_IsBool(rz)) c.epd_roznicowe = cJSON_IsTrue(rz);
        if (cJSON_IsNumber(tp)) c.epd_temp = (uint8_t)tp->valueint;
        if (cJSON_IsNumber(pc)) c.epd_pelne_co = (uint8_t)pc->valueint;
        if (cJSON_IsBool(sn)) c.epd_sen = cJSON_IsTrue(sn);
        if (cJSON_IsBool(ro)) c.epd_eopt_otp = !cJSON_IsTrue(ro);
        if (cJSON_IsBool(po)) c.epd_przebieg_otp = cJSON_IsTrue(po);
        if (cJSON_IsNumber(kl)) c.epd_klatki = (uint8_t)kl->valueint;
        if (cJSON_IsBool(wo)) c.wifi_bez_oszcz = !cJSON_IsTrue(wo);
        if (cJSON_IsNumber(wm)) c.wifi_moc = (uint8_t)wm->valueint;
        if (cJSON_IsBool(gx)) c.epd_pelne_gx = cJSON_IsTrue(gx);
        if (cJSON_IsNumber(pm)) c.epd_przerwij_ms = (uint16_t)pm->valueint;
        if (cJSON_IsBool(pb)) c.epd_pelne_1etap = !cJSON_IsTrue(pb);
        if (cJSON_IsNumber(dm)) c.epd_domywanie = (uint8_t)dm->valueint;
        nvs_config_save(&c);
        if (cJSON_IsBool(wo) || cJSON_IsNumber(wm)) wifi_manager_radio();
        ekran_panel(&(epd_ustawienia_t){ .vcom = c.epd_vcom, .producent = c.epd_producent,
                                         .roznicowe = c.epd_roznicowe, .temp = c.epd_temp,
                                         .sen = c.epd_sen, .eopt_otp = c.epd_eopt_otp,
                                         .przebieg_otp = c.epd_przebieg_otp, .klatki = c.epd_klatki,
                                         .pelne_gx = c.epd_pelne_gx, .przerwij_ms = c.epd_przerwij_ms,
                                         .pelne_1etap = c.epd_pelne_1etap,
                                         .domywanie = c.epd_domywanie },
                    c.epd_pelne_co, true);
        r = json(req, NULL, "{\"ok\":true}");
    } else if (cJSON_IsBool(pp)) {
        r = json(req, NULL, "{\"ok\":true}");
    } else if (cJSON_IsBool(o)) {
        sih_config_t c = nvs_config_get();
        c.obrot = cJSON_IsTrue(o);
        nvs_config_save(&c);
        ekran_obrot(c.obrot);
        r = json(req, NULL, "{\"ok\":true}");
    } else if (cJSON_IsString(a) && strcmp(a->valuestring, "odswiez") == 0) {
        ekran_odswiez();
        r = json(req, NULL, "{\"ok\":true}");
    } else {
        r = blad(req, "400 Bad Request", "Nieznane polecenie");
    }
    cJSON_Delete(j);
    return r;
}

void ha_link_register(httpd_handle_t server) {
    s_srv = server;
    const httpd_uri_t uris[] = {
        { .uri = "/api/info",       .method = HTTP_GET,  .handler = h_info },
        { .uri = "/api/para",       .method = HTTP_POST, .handler = h_para },
        { .uri = "/api/obraz",      .method = HTTP_POST, .handler = h_obraz },
        { .uri = "/api/ha",         .method = HTTP_GET,  .handler = h_ha },
        { .uri = "/api/ha",         .method = HTTP_POST, .handler = h_ha },
        { .uri = "/api/ekran",      .method = HTTP_POST, .handler = h_ekran },
        { .uri = "/api/zdjecie",    .method = HTTP_POST, .handler = h_zdjecie_wgraj },
        { .uri = "/api/zdjecie",    .method = HTTP_GET,  .handler = h_zdjecie_pobierz },
        { .uri = "/api/zdarzenia",  .method = HTTP_GET,  .handler = h_zdarzenia, .is_websocket = true },
    };
    for (size_t i = 0; i < sizeof(uris) / sizeof(uris[0]); i++)
        if (httpd_register_uri_handler(server, &uris[i]) != ESP_OK)
            ESP_LOGE(TAG, "Nie zarejestrowano %s", uris[i].uri);
    const esp_timer_create_args_t a = { .callback = stan_timer, .name = "ha_stan" };
    if (esp_timer_create(&a, &s_stan_timer) == ESP_OK)
        esp_timer_start_periodic(s_stan_timer, (uint64_t)STAN_CO_S * 1000000ULL);
}
