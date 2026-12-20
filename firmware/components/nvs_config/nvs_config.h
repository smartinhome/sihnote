#pragma once
#include <stdint.h>
#include <stdbool.h>

#define NVS_NAMESPACE "sih_cfg"

// Konfiguracja zapisywana w NVS jako jeden blob.
// Nowe pola ZAWSZE na koncu (zgodnosc blobu przy aktualizacji firmware).
typedef struct {
    char wifi_ssid[33];
    char wifi_pass[65];
    char ap_pass[32];      // haslo punktu dostepowego SIH-Note-XXXX
    bool upd_check;        // sprawdzaj nowa wersje oficjalna co 12 h
    char ha_token[65];     // klucz Home Assistant, ktory sparowal modul ("" = wolny)
    bool obrot;            // ekran obrocony o 180 stopni (zlacze u gory)
    uint8_t epd_vcom;      // rejestr VCOM 0x2C (0 = wartosc fabryczna z pamieci OTP panelu)
    bool epd_producent;    // sekwencja startowa producenta panelu E042A87 (0x74, 0x7E, 0x0C, 0x2B, 0x3A, 0x3B)
    bool epd_roznicowe;    // szybkie odswiezanie tylko zmienionych pikseli (bez docisku tla)
    uint8_t epd_temp;      // temperatura do wyboru przebiegu z OTP w st. C (0 = czujnik panelu)
    uint8_t epd_pelne_co;  // co tyle szybkich odswiezen jedno pelne (0 = domyslnie 30)
    bool epd_sen;          // usypiaj kontroler po odswiezeniu (domyslnie nie – wyjscia panelu trzymane)
    bool epd_eopt_otp;     // zostaw EOPT (0x3F) z przebiegu OTP zamiast 0x22 z dokumentacji SSD1683
    bool epd_przebieg_otp; // szybkie odswiezanie fabrycznym przebiegiem z OTP (blysk) zamiast wlasnego
    uint8_t epd_klatki;    // dlugosc wlasnego przebiegu w klatkach 50 Hz (0 = domyslnie 15)
    bool wifi_bez_oszcz;   // radio Wi-Fi bez oszczedzania energii (domyslnie oszczedzanie jak ESPHome)
    uint8_t wifi_moc;      // maks. moc nadajnika w dBm (0 = 20 dBm)
    bool epd_pelne_gx;     // pelne odswiezenie jak GxEPD2: temperatura 0x1A = 0x6E (przebieg z OTP dla 110 st. C)
    bool epd_pelne_1etap;  // pelne odswiezenie po staremu: obraz od razu przebiegiem pelnym z OTP (domyslnie: biel, potem obraz szybkim)
    uint16_t epd_przerwij_ms; // test: przerwij pelne odswiezenie resetem po tylu ms (0 = nie przerywaj)
    bool przycisk_podwojny;   // rozpoznawaj podwojne dotkniecie (reakcja po puszczeniu); domyslnie od razu przy dotyku
    uint8_t epd_domywanie;    // po szybkim: klatki 50 Hz wybielania pikseli po starej tresci (0 = wyl.)
} sih_config_t;

void                nvs_config_init(void);
sih_config_t        nvs_config_get(void);
const sih_config_t *nvs_config_ptr(void);
bool                nvs_config_save(const sih_config_t *cfg);
// Kasuje tylko siec domowa - po restarcie modul startuje w trybie AP.
void                nvs_config_forget_wifi(void);
// Kasuje parowanie z Home Assistant - kolejna instancja HA moze przejac modul.
void                nvs_config_forget_ha(void);
// Ustawienia fabryczne: zaznacza w pamieci RTC i po restarcie (przed nvs_flash_init,
// gdy nic nie trzyma otwartych uchwytow NVS) kasuje cala partycje NVS.
void                nvs_config_fabryczne_po_restarcie(void);
// Wywolywane na poczatku app_main; true = pamiec NVS zostala skasowana.
bool                nvs_config_wykonaj_fabryczne(void);
