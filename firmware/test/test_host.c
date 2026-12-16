// Testy logiki firmware na komputerze (bez ESP-IDF):
//   zig cc -std=c11 -Wall -Wextra -I../components/ekran -I../components/przycisk \
//       test_host.c ../components/ekran/plotno.c ../components/ekran/czcionki.c \
//       ../components/przycisk/klik.c -o test_host && ./test_host [katalog_na_obrazy]
#include "klik.h"
#include "plotno.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static int bledy = 0;
#define SPRAWDZ(w, ...) do { if (!(w)) { bledy++; printf("BŁĄD %s:%d: ", __FILE__, __LINE__); printf(__VA_ARGS__); printf("\n"); } } while (0)

// Przebieg dotknięć: lista (czas trwania ms, wciśnięty) -> zdarzenia
static int przebieg_t(const int *kroki, int n, klik_t *out, uint32_t *kiedy, int max, bool szybki) {
    klik_stan_t s;
    klik_init(&s);
    klik_szybki(&s, szybki);
    uint32_t t = 1000;
    int ile = 0;
    for (int i = 0; i < n; i++)
        for (int ms = 0; ms < kroki[2 * i]; ms += 10, t += 10) {
            klik_t z = klik_krok(&s, kroki[2 * i + 1], t);
            if (z != KLIK_BRAK && ile < max) { if (kiedy) kiedy[ile] = t; out[ile++] = z; }
        }
    return ile;
}

static int przebieg(const int *kroki, int n, klik_t *out, int max) {
    return przebieg_t(kroki, n, out, NULL, max, false);
}

static void test_klik(void) {
    klik_t z[8];
    int n;
    { int k[] = { 100, 0, 150, 1, 1000, 0 }; n = przebieg(k, 3, z, 8);
      SPRAWDZ(n == 1 && z[0] == KLIK_POJEDYNCZY, "pojedyncze: n=%d", n); }
    { int k[] = { 100, 0, 150, 1, 150, 0, 150, 1, 1000, 0 }; n = przebieg(k, 5, z, 8);
      SPRAWDZ(n == 1 && z[0] == KLIK_PODWOJNY, "podwójne: n=%d z0=%d", n, n ? z[0] : -1); }
    { int k[] = { 100, 0, 1200, 1, 500, 0 }; n = przebieg(k, 3, z, 8);
      SPRAWDZ(n == 1 && z[0] == KLIK_DLUGI, "długie: n=%d", n); }
    { int k[] = { 100, 0, 11000, 1, 500, 0 }; n = przebieg(k, 3, z, 8);
      SPRAWDZ(n == 2 && z[0] == KLIK_DLUGI && z[1] == KLIK_RESET, "reset: n=%d", n); }
    // drgania krótsze niż 20 ms nie są dotknięciem
    { int k[] = { 100, 0, 10, 1, 500, 0 }; n = przebieg(k, 3, z, 8);
      SPRAWDZ(n == 0, "drgania: n=%d", n); }
    // dwa dotyki z przerwą 0,5 s = dwa pojedyncze
    { int k[] = { 100, 0, 150, 1, 500, 0, 150, 1, 1000, 0 }; n = przebieg(k, 5, z, 8);
      SPRAWDZ(n == 2 && z[0] == KLIK_POJEDYNCZY && z[1] == KLIK_POJEDYNCZY, "dwa pojedyncze: n=%d", n); }
    // dotyk 0,7 s: za długi na pojedynczy, za krótki na długi
    { int k[] = { 100, 0, 700, 1, 1000, 0 }; n = przebieg(k, 3, z, 8);
      SPRAWDZ(n == 0, "0,7 s: n=%d", n); }
    // dotyk 0,5 s: za długi na podwójne - pojedyncze zaraz po puszczeniu, bez przerwy 0,35 s
    { uint32_t kiedy[8]; int k[] = { 100, 0, 500, 1, 1000, 0 }; n = przebieg_t(k, 3, z, kiedy, 8, false);
      SPRAWDZ(n == 1 && z[0] == KLIK_POJEDYNCZY && kiedy[0] <= 1000 + 100 + 500 + 40, "0,5 s: n=%d t=%u", n, n ? (unsigned)kiedy[0] : 0); }
    // tryb szybki: pojedyncze już przy dotknięciu (po odfiltrowaniu drgań), nie po puszczeniu
    { uint32_t kiedy[8]; int k[] = { 100, 0, 150, 1, 1000, 0 }; n = przebieg_t(k, 3, z, kiedy, 8, true);
      SPRAWDZ(n == 1 && z[0] == KLIK_POJEDYNCZY && kiedy[0] <= 1000 + 100 + 30, "szybki: n=%d t=%u", n, n ? (unsigned)kiedy[0] : 0); }
    // tryb szybki: dwa szybkie dotknięcia = dwa pojedyncze
    { int k[] = { 100, 0, 150, 1, 150, 0, 150, 1, 1000, 0 }; n = przebieg_t(k, 5, z, NULL, 8, true);
      SPRAWDZ(n == 2 && z[0] == KLIK_POJEDYNCZY && z[1] == KLIK_POJEDYNCZY, "szybki x2: n=%d", n); }
    // tryb szybki: trzymanie = pojedyncze od razu, potem długie i reset
    { int k[] = { 100, 0, 11000, 1, 500, 0 }; n = przebieg_t(k, 3, z, NULL, 8, true);
      SPRAWDZ(n == 3 && z[0] == KLIK_POJEDYNCZY && z[1] == KLIK_DLUGI && z[2] == KLIK_RESET, "szybki długie: n=%d", n); }
    SPRAWDZ(strcmp(klik_nazwa(KLIK_PODWOJNY), "double") == 0, "nazwa");
}

static void test_obrot(void) {
    uint8_t *p = malloc(EKRAN_BAJTY), w[EKRAN_WIERSZ];
    plotno_czysc(p);
    plotno_piksel(p, 0, 0, true);                 // lewy górny róg
    plotno_wiersz(p, 0, false, w);
    SPRAWDZ(w[0] == 0x7F, "bez obrotu: %02X", w[0]);
    plotno_wiersz(p, EKRAN_WYS - 1, true, w);      // po obrocie: ostatni wiersz, prawy koniec
    SPRAWDZ(w[EKRAN_WIERSZ - 1] == 0xFE && w[0] == 0xFF, "obrót: %02X %02X", w[0], w[EKRAN_WIERSZ - 1]);
    plotno_piksel(p, 9, 299, true);
    plotno_wiersz(p, 0, true, w);                  // (9,299) -> (390,0)
    SPRAWDZ(w[48] == 0xFD, "obrót 2: %02X", w[48]);
    free(p);
}

static void test_tekst(void) {
    int a = plotno_szer(&CZ_TEKST, "Łódź", 1), b = plotno_szer(&CZ_TEKST, "Lodz", 1);
    SPRAWDZ(a > 20 && abs(a - b) <= 4, "szerokość polskich liter: %d vs %d", a, b);
    SPRAWDZ(plotno_szer(&CZ_TYTUL, "SIH", 2) == 2 * plotno_szer(&CZ_TYTUL, "SIH", 1), "skala");
    uint8_t *p = malloc(EKRAN_BAJTY);
    plotno_czysc(p);
    int y = plotno_akapit(p, 0, 20, 120, 20, &CZ_TEKST, "Ala ma kota a kot ma Alę i jeszcze coś", DO_LEWEJ);
    SPRAWDZ(y >= 80, "zawijanie: y=%d", y);
    int czarne = 0;
    for (int i = 0; i < EKRAN_BAJTY; i++) czarne += 8 - __builtin_popcount(p[i]);
    SPRAWDZ(czarne > 100, "tekst narysowany: %d px", czarne);
    free(p);
}

// Podgląd ekranów stanu jako PBM (bez kodów QR - te rysuje esp_qrcode w module)
static void zapisz_pbm(const char *plik, const uint8_t *p) {
    FILE *f = fopen(plik, "wb");
    if (!f) return;
    fprintf(f, "P4\n%d %d\n", EKRAN_SZER, EKRAN_WYS);
    for (int i = 0; i < EKRAN_BAJTY; i++) fputc((uint8_t)~p[i], f);   // PBM: 1 = czarny
    fclose(f);
}

static uint8_t *naglowek(void) {
    uint8_t *p = malloc(EKRAN_BAJTY);
    plotno_czysc(p);
    plotno_tekst(p, 20, 50, &CZ_TYTUL, "SIH Note", 2, DO_LEWEJ);
    plotno_prost(p, 20, 64, 360, 3, true);
    return p;
}

static void podglady(const char *kat) {
    char plik[512];
    uint8_t *p = naglowek();
    plotno_tekst(p, 20, 96, &CZ_TEKST_GRUBY, "Konfiguracja sieci Wi-Fi", 1, DO_LEWEJ);
    plotno_tekst(p, 20, 126, &CZ_TEKST, "1. Połącz telefon z siecią:", 1, DO_LEWEJ);
    plotno_tekst(p, 36, 148, &CZ_TEKST_GRUBY, "SIH-Note-1A2B", 1, DO_LEWEJ);
    plotno_tekst(p, 36, 170, &CZ_TEKST, "hasło: smartinhome", 1, DO_LEWEJ);
    plotno_tekst(p, 20, 200, &CZ_TEKST, "2. Strona modułu otworzy się", 1, DO_LEWEJ);
    plotno_tekst(p, 36, 222, &CZ_TEKST, "sama, a jeśli nie – wpisz:", 1, DO_LEWEJ);
    plotno_tekst(p, 36, 244, &CZ_TEKST_GRUBY, "http://192.168.4.1", 1, DO_LEWEJ);
    plotno_ramka(p, 262, 80, 124, 124, 2);
    plotno_tekst(p, 324, 222, &CZ_TEKST, "zeskanuj", 1, DO_SRODKA);
    plotno_tekst(p, 324, 244, &CZ_TEKST, "telefonem", 1, DO_SRODKA);
    snprintf(plik, sizeof(plik), "%s/ekran_ap.pbm", kat);
    zapisz_pbm(plik, p);
    free(p);

    p = naglowek();
    plotno_tekst(p, 20, 96, &CZ_TEKST_GRUBY, "Moduł jest w sieci Wi-Fi", 1, DO_LEWEJ);
    int y = plotno_akapit(p, 20, 126, 230, 22, &CZ_TEKST,
        "Dodaj go w Home Assistant: Ustawienia → Urządzenia i usługi. SIH Note pojawi się jako wykryte urządzenie.",
        DO_LEWEJ);
    plotno_tekst(p, 20, y + 10, &CZ_TEKST, "Strona modułu:", 1, DO_LEWEJ);
    plotno_tekst(p, 20, y + 32, &CZ_TEKST_GRUBY, "sih-note-1a2b.local", 1, DO_LEWEJ);
    plotno_tekst(p, 20, y + 54, &CZ_TEKST, "192.168.88.180", 1, DO_LEWEJ);
    plotno_ramka(p, 262, 80, 124, 124, 2);
    plotno_tekst(p, 324, 222, &CZ_TEKST, "strona", 1, DO_SRODKA);
    plotno_tekst(p, 324, 244, &CZ_TEKST, "modułu", 1, DO_SRODKA);
    snprintf(plik, sizeof(plik), "%s/ekran_dodaj.pbm", kat);
    zapisz_pbm(plik, p);
    free(p);
}

int main(int argc, char **argv) {
    test_klik();
    test_obrot();
    test_tekst();
    if (argc > 1) podglady(argv[1]);
    printf(bledy ? "Testy: %d błędów\n" : "Testy: OK\n", bledy);
    return bledy ? 1 : 0;
}
