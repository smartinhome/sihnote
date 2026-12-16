#pragma once
#include <stdbool.h>
#include <stdint.h>

// Rozpoznawanie dotknięć przycisku (czysta logika, bez sprzętu - testy na komputerze).
// Czasy jak w poprzednim firmware ESPHome:
//   pojedyncze: dotyk do 0,6 s, potem 0,35 s spokoju
//   podwójne:   dwa dotyki do 0,4 s z przerwą do 0,3 s
//   długie:     dotyk 0,8 s (zgłaszane jeszcze w trakcie trzymania)
//   reset:      trzymanie 10 s - kasowanie sieci Wi-Fi
// Tryb szybki (domyślny): pojedyncze zgłaszane od razu przy dotknięciu, bez podwójnego
// (nie trzeba czekać na puszczenie i przerwę, żeby wykluczyć drugie dotknięcie).

typedef enum { KLIK_BRAK, KLIK_POJEDYNCZY, KLIK_PODWOJNY, KLIK_DLUGI, KLIK_RESET } klik_t;

#define KLIK_DREGANIA_MS   10   // przycisk dotykowy daje czysty sygnał – wystarczy jedno potwierdzenie
#define KLIK_POJ_MAX_MS    600
#define KLIK_POJ_CISZA_MS  350
#define KLIK_POD_MAX_MS    400
#define KLIK_POD_PRZERWA_MS 300
#define KLIK_DLUGI_MS      800
#define KLIK_RESET_MS      10000

typedef struct {
    bool     surowy, stan;          // odczyt z wejścia i stan po odfiltrowaniu drgań
    uint32_t surowy_od;             // od kiedy odczyt jest taki sam
    int      faza;
    uint32_t t;                     // początek bieżącej fazy
    bool     pierwszy_krotki;
    bool     reset_wyslany;
    bool     szybki;                // pojedyncze przy dotknięciu, bez rozpoznawania podwójnego
} klik_stan_t;

void    klik_init(klik_stan_t *s);
// Zmiana trybu działa od następnego dotknięcia
void    klik_szybki(klik_stan_t *s, bool szybki);
// Wywoływać co ok. 10 ms z odczytem wejścia (true = dotknięty)
klik_t  klik_krok(klik_stan_t *s, bool wcisniety, uint32_t teraz_ms);
const char *klik_nazwa(klik_t k);   // "single" / "double" / "long" dla Home Assistant
