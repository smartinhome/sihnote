#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "epd.h"
#include "plotno.h"

// Kolejka obrazów dla wyświetlacza. Odświeżanie trwa 1–4 s, więc robi je
// osobne zadanie; nowy obraz zastępuje czekający (liczy się tylko najnowszy).

void ekran_init(const epd_piny_t *piny, bool obrot);

// Obraz z Home Assistant – funkcja przejmuje bufor (malloc) i sama go zwalnia.
// len = EKRAN_BAJTY (1-bit) albo 2 * EKRAN_BAJTY (4 odcienie: dwa plany).
// pelny = wymuś pełne odświeżenie. Identyczny obraz 1-bit nie odświeża ekranu.
bool ekran_obraz(uint8_t *buf, size_t len, bool pelny);
// Ten sam obraz jeszcze raz, pełnym odświeżeniem (czyści ślady)
void ekran_odswiez(void);
void ekran_obrot(bool obrot);
// Ustawienia panelu (patrz epd_ustaw); pelne_co = co tyle szybkich jedno pełne (0 = 30);
// odswiez = pełne odświeżenie od razu
void ekran_panel(const epd_ustawienia_t *u, uint8_t pelne_co, bool odswiez);
bool ekran_jest_obraz_ha(void);

// Ekrany stanu modułu (rysowane w module, pełne odświeżenie)
void ekran_stan_ap(const char *ssid, const char *haslo, const char *ip);
void ekran_stan_dodaj(const char *host, const char *ip);
void ekran_stan_tekst(const char *tytul, const char *opis);

// "ekran":{...} do /api/status
int  ekran_json(char *buf, size_t cap);
