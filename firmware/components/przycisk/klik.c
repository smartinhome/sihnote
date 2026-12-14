#include "klik.h"
#include <string.h>

enum { BEZCZYNNY, PIERWSZY, PRZERWA, DRUGI, DLUGI };

void klik_init(klik_stan_t *s) { memset(s, 0, sizeof(*s)); }

const char *klik_nazwa(klik_t k) {
    switch (k) {
    case KLIK_POJEDYNCZY: return "single";
    case KLIK_PODWOJNY:   return "double";
    case KLIK_DLUGI:      return "long";
    default:              return "";
    }
}

klik_t klik_krok(klik_stan_t *s, bool wcisniety, uint32_t teraz) {
    if (wcisniety != s->surowy) {
        s->surowy = wcisniety;
        s->surowy_od = teraz;
    }
    bool zmiana = false;
    if (s->surowy != s->stan && teraz - s->surowy_od >= KLIK_DREGANIA_MS) {
        s->stan = s->surowy;
        zmiana = true;
    }
    uint32_t dt = teraz - s->t;

    switch (s->faza) {
    case BEZCZYNNY:
        if (zmiana && s->stan) { s->faza = PIERWSZY; s->t = teraz; }
        return KLIK_BRAK;

    case PIERWSZY:
        if (s->stan && dt >= KLIK_DLUGI_MS) {
            s->faza = DLUGI;
            s->reset_wyslany = false;
            return KLIK_DLUGI;
        }
        if (zmiana && !s->stan) {
            s->pierwszy_krotki = dt <= KLIK_POD_MAX_MS;
            s->faza = dt <= KLIK_POJ_MAX_MS ? PRZERWA : BEZCZYNNY;
            s->t = teraz;
        }
        return KLIK_BRAK;

    case PRZERWA:
        if (zmiana && s->stan) {
            if (s->pierwszy_krotki && dt <= KLIK_POD_PRZERWA_MS) {
                s->faza = DRUGI;
                s->t = teraz;
                return KLIK_BRAK;
            }
            // Za późno na podwójne: pierwsze było pojedyncze, to jest nowy dotyk
            s->faza = PIERWSZY;
            s->t = teraz;
            return KLIK_POJEDYNCZY;
        }
        if (dt > KLIK_POJ_CISZA_MS) {
            s->faza = BEZCZYNNY;
            return KLIK_POJEDYNCZY;
        }
        return KLIK_BRAK;

    case DRUGI:
        if (s->stan && dt >= KLIK_DLUGI_MS) {
            s->faza = DLUGI;
            s->reset_wyslany = false;
            return KLIK_DLUGI;
        }
        if (zmiana && !s->stan) {
            s->faza = BEZCZYNNY;
            return dt <= KLIK_POD_MAX_MS ? KLIK_PODWOJNY : KLIK_BRAK;
        }
        return KLIK_BRAK;

    case DLUGI:
        if (zmiana && !s->stan) { s->faza = BEZCZYNNY; return KLIK_BRAK; }
        if (!s->reset_wyslany && dt >= KLIK_RESET_MS) {
            s->reset_wyslany = true;
            return KLIK_RESET;
        }
        return KLIK_BRAK;
    }
    return KLIK_BRAK;
}
