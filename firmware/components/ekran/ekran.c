#include "ekran.h"
#include "czcionki.h"

#include "esp_log.h"
#include "qrcode.h"   // komponent espressif/qrcode
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "freertos/task.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static const char *TAG = "EKRAN";

// Co tyle szybkich odświeżeń jedno pełne – czyści narastające ślady (domyślnie)
#define PELNE_CO 30

typedef enum { Z_OBRAZ, Z_SZARY, Z_PONOWNIE } zadanie_typ_t;
typedef struct {
    zadanie_typ_t typ;
    uint8_t      *buf;
    bool          pelny;
    bool          z_ha;
} zadanie_t;

static SemaphoreHandle_t s_mux;
static TaskHandle_t      s_task;
static zadanie_t         s_czeka;        // buf == NULL i typ != Z_PONOWNIE = brak
static bool              s_jest_zadanie;
static bool              s_obrot;

// Stan ekranu (tylko zadanie ekranu zmienia)
static uint8_t *s_na_ekranie;            // obraz 1-bit widoczny na ekranie
static bool     s_znany;                 // false po starcie i po obrazie szarym
static bool     s_szary;
static bool     s_obraz_ha;              // na ekranie jest obraz z Home Assistant
static int      s_szybkich, s_od_pelnego, s_pelnych;
static int64_t  s_ostatnie_us;
static epd_ustawienia_t s_u;
static volatile int     s_pelne_co = PELNE_CO;

static void wstaw(zadanie_t z) {
    xSemaphoreTake(s_mux, portMAX_DELAY);
    if (s_jest_zadanie && s_czeka.buf) free(s_czeka.buf);
    // Wymuszenie pełnego odświeżenia nie może przepaść przy podmianie obrazu
    if (s_jest_zadanie && s_czeka.pelny && z.typ == Z_OBRAZ) z.pelny = true;
    s_czeka = z;
    s_jest_zadanie = true;
    xSemaphoreGive(s_mux);
    xTaskNotifyGive(s_task);
}

static void wykonaj(zadanie_t *z) {
    if (z->typ == Z_SZARY) {
        epd_szary(z->buf, z->buf + EKRAN_BAJTY, s_obrot);
        s_znany = false;            // po LUT szarości kolejny obraz 1-bit tylko pełnym
        s_szary = true;
        s_obraz_ha = true;
        s_pelnych++;
        s_od_pelnego = 0;
        free(z->buf);
        return;
    }
    if (z->typ == Z_PONOWNIE) {
        if (s_szary) return;        // obraz szary zna tylko HA – odświeży go przy następnej wysyłce
        epd_pelne(s_na_ekranie, s_obrot);
        s_znany = true;
        s_pelnych++;
        s_od_pelnego = 0;
        return;
    }
    if (s_znany && !z->pelny && memcmp(z->buf, s_na_ekranie, EKRAN_BAJTY) == 0) {
        ESP_LOGD(TAG, "Obraz bez zmian - bez odświeżania");
        free(z->buf);
        return;
    }
    if (!s_znany || z->pelny || s_od_pelnego >= s_pelne_co) {
        epd_pelne(z->buf, s_obrot);
        s_pelnych++;
        s_od_pelnego = 0;
    } else {
        epd_czesciowe(s_na_ekranie, z->buf, s_obrot);
        s_szybkich++;
        s_od_pelnego++;
    }
    memcpy(s_na_ekranie, z->buf, EKRAN_BAJTY);
    s_znany = true;
    s_szary = false;
    s_obraz_ha = z->z_ha;
    free(z->buf);
}

static void ekran_task(void *arg) {
    (void)arg;
    while (1) {
        ulTaskNotifyTake(pdTRUE, portMAX_DELAY);
        while (1) {
            xSemaphoreTake(s_mux, portMAX_DELAY);
            bool jest = s_jest_zadanie;
            zadanie_t z = s_czeka;
            s_jest_zadanie = false;
            memset(&s_czeka, 0, sizeof(s_czeka));
            xSemaphoreGive(s_mux);
            if (!jest) break;
            wykonaj(&z);
            s_ostatnie_us = esp_timer_get_time();
        }
    }
}

void ekran_init(const epd_piny_t *piny, bool obrot) {
    s_obrot = obrot;
    s_mux = xSemaphoreCreateMutex();
    s_na_ekranie = malloc(EKRAN_BAJTY);
    plotno_czysc(s_na_ekranie);
    epd_init(piny);
    xTaskCreate(ekran_task, "ekran", 4096, NULL, 4, &s_task);
}

bool ekran_obraz(uint8_t *buf, size_t len, bool pelny) {
    if (len != EKRAN_BAJTY && len != 2 * EKRAN_BAJTY) {
        free(buf);
        return false;
    }
    wstaw((zadanie_t){ .typ = len == EKRAN_BAJTY ? Z_OBRAZ : Z_SZARY, .buf = buf, .pelny = pelny, .z_ha = true });
    return true;
}

void ekran_odswiez(void) { wstaw((zadanie_t){ .typ = Z_PONOWNIE }); }

void ekran_panel(const epd_ustawienia_t *u, uint8_t pelne_co, bool odswiez) {
    s_u = *u;
    s_pelne_co = pelne_co ? pelne_co : PELNE_CO;
    epd_ustaw(u);
    if (odswiez) ekran_odswiez();
}

void ekran_obrot(bool obrot) {
    if (obrot == s_obrot) return;
    s_obrot = obrot;
    ekran_odswiez();
}

bool ekran_jest_obraz_ha(void) { return s_obraz_ha; }

// ── Ekrany stanu ───────────────────────────────────────────────────────────

// esp_qrcode woła funkcję rysującą bez kontekstu – cel rysowania w zmiennych
static uint8_t *s_qr_p;
static int      s_qr_x, s_qr_y, s_qr_max;

static void qr_rysuj(esp_qrcode_handle_t qr) {
    int n = esp_qrcode_get_size(qr);
    int m = s_qr_max / (n + 2);            // moduł w pikselach, z marginesem 1 modułu
    if (m < 1) m = 1;
    int x0 = s_qr_x + (s_qr_max - n * m) / 2, y0 = s_qr_y + (s_qr_max - n * m) / 2;
    for (int y = 0; y < n; y++)
        for (int x = 0; x < n; x++)
            if (esp_qrcode_get_module(qr, x, y)) plotno_prost(s_qr_p, x0 + x * m, y0 + y * m, m, m, true);
}

static void qr(uint8_t *p, int x, int y, int rozmiar, const char *tekst) {
    s_qr_p = p; s_qr_x = x; s_qr_y = y; s_qr_max = rozmiar;
    esp_qrcode_config_t cfg = ESP_QRCODE_CONFIG_DEFAULT();
    cfg.display_func = qr_rysuj;
    cfg.max_qrcode_version = 10;
    cfg.qrcode_ecc_level = ESP_QRCODE_ECC_LOW;
    if (esp_qrcode_generate(&cfg, tekst) != ESP_OK) ESP_LOGW(TAG, "Nie udało się utworzyć kodu QR");
}

static uint8_t *naglowek(void) {
    uint8_t *p = malloc(EKRAN_BAJTY);
    if (!p) return NULL;
    plotno_czysc(p);
    plotno_tekst(p, 20, 50, &CZ_TYTUL, "SIH Note", 2, DO_LEWEJ);
    plotno_prost(p, 20, 64, 360, 3, true);
    return p;
}

static void pokaz_stan(uint8_t *p) {
    if (p) wstaw((zadanie_t){ .typ = Z_OBRAZ, .buf = p, .pelny = true, .z_ha = false });
}

// Znaki specjalne w kodzie QR sieci Wi-Fi poprzedza się ukośnikiem
static void qr_esc(char *out, size_t cap, const char *s) {
    size_t n = 0;
    for (; *s && n + 2 < cap; s++) {
        if (strchr("\\;,:\"", *s)) out[n++] = '\\';
        out[n++] = *s;
    }
    out[n] = 0;
}

void ekran_stan_ap(const char *ssid, const char *haslo, const char *ip) {
    uint8_t *p = naglowek();
    if (!p) return;
    char t[96], e1[72], e2[72], wifi[24 + sizeof(e1) + sizeof(e2)];
    plotno_tekst(p, 20, 96, &CZ_TEKST_GRUBY, "Konfiguracja sieci Wi-Fi", 1, DO_LEWEJ);
    plotno_tekst(p, 20, 126, &CZ_TEKST, "1. Połącz telefon z siecią:", 1, DO_LEWEJ);
    plotno_tekst(p, 36, 148, &CZ_TEKST_GRUBY, ssid, 1, DO_LEWEJ);
    snprintf(t, sizeof(t), "hasło: %s", haslo);
    plotno_tekst(p, 36, 170, &CZ_TEKST, t, 1, DO_LEWEJ);
    plotno_tekst(p, 20, 200, &CZ_TEKST, "2. Strona modułu otworzy się", 1, DO_LEWEJ);
    plotno_tekst(p, 36, 222, &CZ_TEKST, "sama, a jeśli nie – wpisz:", 1, DO_LEWEJ);
    snprintf(t, sizeof(t), "http://%s", ip);
    plotno_tekst(p, 36, 244, &CZ_TEKST_GRUBY, t, 1, DO_LEWEJ);
    qr_esc(e1, sizeof(e1), ssid);
    qr_esc(e2, sizeof(e2), haslo);
    snprintf(wifi, sizeof(wifi), "WIFI:T:WPA;S:%s;P:%s;;", e1, e2);
    qr(p, 262, 80, 124, wifi);
    plotno_tekst(p, 324, 222, &CZ_TEKST, "zeskanuj", 1, DO_SRODKA);
    plotno_tekst(p, 324, 244, &CZ_TEKST, "telefonem", 1, DO_SRODKA);
    pokaz_stan(p);
}

void ekran_stan_dodaj(const char *host, const char *ip) {
    uint8_t *p = naglowek();
    if (!p) return;
    char t[96];
    plotno_tekst(p, 20, 96, &CZ_TEKST_GRUBY, "Moduł jest w sieci Wi-Fi", 1, DO_LEWEJ);
    int y = plotno_akapit(p, 20, 126, 230, 22, &CZ_TEKST,
        "Dodaj go w Home Assistant: Ustawienia → Urządzenia i usługi. SIH Note pojawi się jako wykryte urządzenie.",
        DO_LEWEJ);
    plotno_tekst(p, 20, y + 10, &CZ_TEKST, "Strona modułu:", 1, DO_LEWEJ);
    snprintf(t, sizeof(t), "%s.local", host);
    plotno_tekst(p, 20, y + 32, &CZ_TEKST_GRUBY, t, 1, DO_LEWEJ);
    plotno_tekst(p, 20, y + 54, &CZ_TEKST, ip, 1, DO_LEWEJ);
    snprintf(t, sizeof(t), "http://%s/", ip);
    qr(p, 262, 80, 124, t);
    plotno_tekst(p, 324, 222, &CZ_TEKST, "strona", 1, DO_SRODKA);
    plotno_tekst(p, 324, 244, &CZ_TEKST, "modułu", 1, DO_SRODKA);
    pokaz_stan(p);
}

void ekran_stan_tekst(const char *tytul, const char *opis) {
    uint8_t *p = naglowek();
    if (!p) return;
    plotno_tekst(p, 20, 110, &CZ_TEKST_GRUBY, tytul, 1, DO_LEWEJ);
    plotno_akapit(p, 20, 140, 360, 22, &CZ_TEKST, opis, DO_LEWEJ);
    pokaz_stan(p);
}

int ekran_json(char *buf, size_t cap) {
    int64_t temu = s_ostatnie_us ? (esp_timer_get_time() - s_ostatnie_us) / 1000000 : -1;
    return snprintf(buf, cap,
        "\"ekran\":{\"pelnych\":%d,\"szybkich\":%d,\"ostatnie\":%lld,\"szary\":%s,\"ha\":%s,\"obrot\":%s,"
        "\"vcom\":%u,\"producent\":%s,\"roznicowe\":%s,\"temp\":%u,\"pelne_co\":%d,\"sen\":%s,\"rozladowanie\":%s,\"przebieg_otp\":%s,\"klatki\":%u,\"pelne_gx\":%s,\"pelne_biel\":%s,\"przerwij_ms\":%u,\"pelne_ms\":%lu,\"szybkie_x2\":%s,\"szybkie_ms\":%lu,\"temp_czujnik\":%d,\"temp_przebieg\":%d}",
        s_pelnych, s_szybkich, (long long)temu, s_szary ? "true" : "false",
        s_obraz_ha ? "true" : "false", s_obrot ? "true" : "false",
        (unsigned)s_u.vcom, s_u.producent ? "true" : "false", s_u.roznicowe ? "true" : "false",
        (unsigned)s_u.temp, s_pelne_co, s_u.sen ? "true" : "false", s_u.eopt_otp ? "false" : "true",
        s_u.przebieg_otp ? "true" : "false", (unsigned)(s_u.klatki ? s_u.klatki : 15),
        s_u.pelne_gx ? "true" : "false", s_u.pelne_1etap ? "false" : "true", (unsigned)s_u.przerwij_ms, (unsigned long)epd_czas_pelnego(),
        s_u.szybkie_x2 ? "true" : "false", (unsigned long)epd_czas_szybkiego(), epd_temp_czujnik(), epd_temp_przebieg());
}
