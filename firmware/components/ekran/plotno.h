#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "czcionki.h"

// Bufor obrazu 1-bit jak pamięć SSD1683: wiersze od góry, MSB = lewy piksel,
// bit 1 = biały. Ten sam format wysyła Home Assistant (PIL "1" tobytes()).
#define EKRAN_SZER   400
#define EKRAN_WYS    300
#define EKRAN_WIERSZ (EKRAN_SZER / 8)
#define EKRAN_BAJTY  (EKRAN_WIERSZ * EKRAN_WYS)

typedef enum { DO_LEWEJ, DO_SRODKA, DO_PRAWEJ } wyrownanie_t;

void plotno_czysc(uint8_t *p);
void plotno_piksel(uint8_t *p, int x, int y, bool czarny);
void plotno_prost(uint8_t *p, int x, int y, int w, int h, bool czarny);
// Ramka o grubości g pikseli
void plotno_ramka(uint8_t *p, int x, int y, int w, int h, int g);

// Tekst UTF-8; y = linia bazowa; skala 1, 2, 3… powiększa piksele.
// Zwraca szerokość narysowanego tekstu.
int  plotno_szer(const czcionka_t *f, const char *s, int skala);
int  plotno_tekst(uint8_t *p, int x, int y, const czcionka_t *f, const char *s, int skala,
                  wyrownanie_t wyr);
// Akapit zawijany na granicy słów do szerokości w. Zwraca linię bazową
// następnego wiersza (y + liczba wierszy * odstęp).
int  plotno_akapit(uint8_t *p, int x, int y, int w, int odstep, const czcionka_t *f,
                   const char *s, wyrownanie_t wyr);

// Wiersz obrazu w kolejności wysyłania do wyświetlacza: przy obrocie o 180°
// wiersze idą od dołu, a piksele w wierszu od prawej.
void plotno_wiersz(const uint8_t *src, int py, bool obrot, uint8_t *out);
