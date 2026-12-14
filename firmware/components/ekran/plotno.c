#include "plotno.h"
#include <string.h>

void plotno_czysc(uint8_t *p) { memset(p, 0xFF, EKRAN_BAJTY); }

void plotno_piksel(uint8_t *p, int x, int y, bool czarny) {
    if (x < 0 || y < 0 || x >= EKRAN_SZER || y >= EKRAN_WYS) return;
    uint8_t *b = &p[y * EKRAN_WIERSZ + (x >> 3)];
    uint8_t m = (uint8_t)(0x80 >> (x & 7));
    if (czarny) *b &= (uint8_t)~m;
    else        *b |= m;
}

void plotno_prost(uint8_t *p, int x, int y, int w, int h, bool czarny) {
    for (int yy = y; yy < y + h; yy++)
        for (int xx = x; xx < x + w; xx++) plotno_piksel(p, xx, yy, czarny);
}

void plotno_ramka(uint8_t *p, int x, int y, int w, int h, int g) {
    plotno_prost(p, x, y, w, g, true);
    plotno_prost(p, x, y + h - g, w, g, true);
    plotno_prost(p, x, y, g, h, true);
    plotno_prost(p, x + w - g, y, g, h, true);
}

// Następny znak UTF-8 (BMP); błędny bajt = '?'
static uint16_t utf8_znak(const char **s) {
    const uint8_t *u = (const uint8_t *)*s;
    uint16_t c;
    if (u[0] < 0x80) { c = u[0]; *s += 1; }
    else if ((u[0] & 0xE0) == 0xC0 && (u[1] & 0xC0) == 0x80) {
        c = (uint16_t)(((u[0] & 0x1F) << 6) | (u[1] & 0x3F)); *s += 2;
    } else if ((u[0] & 0xF0) == 0xE0 && (u[1] & 0xC0) == 0x80 && (u[2] & 0xC0) == 0x80) {
        c = (uint16_t)(((u[0] & 0x0F) << 12) | ((u[1] & 0x3F) << 6) | (u[2] & 0x3F)); *s += 3;
    } else { c = '?'; *s += 1; }
    return c;
}

static const glif_t *glif(const czcionka_t *f, uint16_t kod) {
    int lo = 0, hi = f->ile - 1;
    while (lo <= hi) {
        int m = (lo + hi) / 2;
        if (f->glify[m].kod == kod) return &f->glify[m];
        if (f->glify[m].kod < kod) lo = m + 1; else hi = m - 1;
    }
    return kod == '?' ? NULL : glif(f, '?');
}

int plotno_szer(const czcionka_t *f, const char *s, int skala) {
    int w = 0;
    while (*s) {
        const glif_t *g = glif(f, utf8_znak(&s));
        if (g) w += g->krok * skala;
    }
    return w;
}

static void rysuj_glif(uint8_t *p, int x, int y, const czcionka_t *f, const glif_t *g, int skala) {
    int wiersz = (g->w + 7) / 8;
    const uint8_t *b = f->bity + g->poz;
    for (int gy = 0; gy < g->h; gy++)
        for (int gx = 0; gx < g->w; gx++)
            if (b[gy * wiersz + (gx >> 3)] & (0x80 >> (gx & 7))) {
                int px = x + (g->dx + gx) * skala, py = y + (g->dy + gy) * skala;
                if (skala == 1) plotno_piksel(p, px, py, true);
                else plotno_prost(p, px, py, skala, skala, true);
            }
}

int plotno_tekst(uint8_t *p, int x, int y, const czcionka_t *f, const char *s, int skala,
                 wyrownanie_t wyr) {
    int w = plotno_szer(f, s, skala);
    if (wyr == DO_SRODKA) x -= w / 2;
    else if (wyr == DO_PRAWEJ) x -= w;
    while (*s) {
        const glif_t *g = glif(f, utf8_znak(&s));
        if (!g) continue;
        rysuj_glif(p, x, y, f, g, skala);
        x += g->krok * skala;
    }
    return w;
}

int plotno_akapit(uint8_t *p, int x, int y, int w, int odstep, const czcionka_t *f,
                  const char *s, wyrownanie_t wyr) {
    char linia[160];
    int dl = 0;
    int ax = wyr == DO_SRODKA ? x + w / 2 : wyr == DO_PRAWEJ ? x + w : x;
    while (*s) {
        while (*s == ' ') s++;
        if (!*s) break;
        const char *k = s;
        while (*k && *k != ' ' && *k != '\n') k++;
        int ds = (int)(k - s);
        if (ds > (int)sizeof(linia) - 2) ds = (int)sizeof(linia) - 2;
        char proba[160];
        int dp = dl;
        memcpy(proba, linia, dl);
        if (dp) proba[dp++] = ' ';
        if (dp + ds >= (int)sizeof(proba)) ds = (int)sizeof(proba) - 1 - dp;
        memcpy(proba + dp, s, ds);
        proba[dp + ds] = 0;
        if (dl && plotno_szer(f, proba, 1) > w) {
            linia[dl] = 0;
            plotno_tekst(p, ax, y, f, linia, 1, wyr);
            y += odstep;
            memcpy(linia, s, ds);
            dl = ds;
        } else {
            memcpy(linia, proba, dp + ds);
            dl = dp + ds;
        }
        s = k;
        if (*s == '\n') {
            s++;
            linia[dl] = 0;
            plotno_tekst(p, ax, y, f, linia, 1, wyr);
            y += odstep;
            dl = 0;
        }
    }
    if (dl) {
        linia[dl] = 0;
        plotno_tekst(p, ax, y, f, linia, 1, wyr);
        y += odstep;
    }
    return y;
}

static uint8_t odwroc(uint8_t b) {
    b = (uint8_t)((b & 0xF0) >> 4 | (b & 0x0F) << 4);
    b = (uint8_t)((b & 0xCC) >> 2 | (b & 0x33) << 2);
    b = (uint8_t)((b & 0xAA) >> 1 | (b & 0x55) << 1);
    return b;
}

void plotno_wiersz(const uint8_t *src, int py, bool obrot, uint8_t *out) {
    if (!obrot) {
        memcpy(out, src + py * EKRAN_WIERSZ, EKRAN_WIERSZ);
        return;
    }
    const uint8_t *r = src + (EKRAN_WYS - 1 - py) * EKRAN_WIERSZ;
    for (int bx = 0; bx < EKRAN_WIERSZ; bx++) out[bx] = odwroc(r[EKRAN_WIERSZ - 1 - bx]);
}
