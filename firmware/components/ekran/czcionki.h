#pragma once
#include <stdint.h>

// Glif czcionki pikselowej: bitmapa w=h pikseli (wiersze od góry, MSB = lewy
// piksel, wiersz zaokrąglony do bajtu), przesunięcie względem punktu bazowego
// linii (dx, dy – dy ujemne = nad linią) i szerokość kroku.
typedef struct {
    uint16_t kod;
    uint8_t  w, h;
    int8_t   dx, dy;
    uint8_t  krok;
    uint16_t poz;     // początek bitmapy w tablicy bitów czcionki
} glif_t;

typedef struct {
    const glif_t  *glify;
    uint16_t       ile;
    const uint8_t *bity;
    uint8_t        wznios, zejscie;
} czcionka_t;

extern const czcionka_t CZ_TEKST;         // TRMNL 16 px
extern const czcionka_t CZ_TEKST_GRUBY;   // TRMNL 16 px pogrubiona
extern const czcionka_t CZ_TYTUL;         // TRMNL 21 px pogrubiona
