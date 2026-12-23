// SIH Note – edytor stron e-ink (panel w pasku bocznym Home Assistant).
//
// Strona to lista elementów w pikselach ekranu 400×300. Edytor rysuje tylko
// ramki elementów; obraz pod nimi to podgląd z integracji (ten sam kod, który
// rysuje panel), więc to, co widać tutaj, trafia na e-papier piksel w piksel.
// Zapis i podgląd idą przez websocket HA (sih_panel/…).

const TYPY = {
  tekst: ["Tekst", "mdi:format-text"],
  encja: ["Encja", "mdi:eye-outline"],
  przycisk: ["Przycisk stanu", "mdi:gesture-tap-button"],
  pasek: ["Pasek / bateria", "mdi:battery-70"],
  baterie: ["Baterie czujników", "mdi:battery-alert-variant-outline"],
  czas: ["Zegar / data", "mdi:clock-outline"],
  pogoda: ["Pogoda", "mdi:weather-partly-cloudy"],
  zadania: ["Lista zadań", "mdi:format-list-bulleted"],
  kalendarz: ["Kalendarz", "mdi:calendar-month-outline"],
  odjazdy: ["Odjazdy", "mdi:bus-clock"],
  odliczanie: ["Odliczanie", "mdi:timer-sand"],
  imieniny: ["Imieniny i święta", "mdi:calendar-heart"],
  podpowiedzi: ["Podpowiedzi", "mdi:lightbulb-on-outline"],
  slonce: ["Słońce i księżyc", "mdi:weather-sunset"],
  zdjecie: ["Zdjęcie", "mdi:image-outline"],
  ikona: ["Ikona", "mdi:emoticon-outline"],
  linia: ["Linia", "mdi:minus"],
  prostokat: ["Prostokąt", "mdi:rectangle-outline"],
  wifi: ["Sygnał Wi‑Fi", "mdi:wifi"],
  kropki: ["Kropki stron", "mdi:dots-horizontal"],
};

// Lewa kolumna: elementy w grupach
const GRUPY = [
  ["Dane z domu", ["encja", "przycisk", "pasek", "pogoda", "podpowiedzi", "kalendarz", "odjazdy", "zadania", "baterie"]],
  ["Czas i kalendarium", ["czas", "odliczanie", "imieniny", "slonce"]],
  ["Tekst i grafika", ["tekst", "ikona", "zdjecie", "linia", "prostokat"]],
  ["Stan panelu", ["wifi", "kropki"]],
];
// Gotowe warianty elementów w lewej kolumnie (element zapisuje się pod swoim typem)
const PRZYCISK = { styl: "przycisk", gruba_nazwa: true, gruby: false, tlo: "ramka", czarne_gdy: "wlaczone", zmiana: "godzina" };
const WARIANTY = { przycisk: { typ: "encja", w: 126, h: 48, ...PRZYCISK } };
const PRZYCISK_MIN_H = 44;
// Prawa kolumna: pola spoza tych list trafiają do sekcji „Co pokazuje”
const SEKCJE = {
  wyglad: ["styl", "rozmiar", "gruby", "gruba_nazwa", "wyrownanie", "odwrocony", "tlo", "promien", "grubosc", "wyglad_paska", "kierunek", "segmenty",
    "wypelnienie_paska", "napis", "wyglad", "widok", "wyglad_odj", "numer", "kreski", "czarne_min", "calodniowe", "sasiednie", "ikony", "wyroznij", "wyglad_odl", "czarne_od", "kolumny", "dopasowanie", "dithering",
    "autokontrast", "jasnosc", "kontrast", "wypelniony"],
  wykres: ["godziny", "wypelnienie", "okres", "agregacja", "liczba", "podpisy", "dzis_czarny"],
  filtry: ["linie", "bez_linii", "kierunki", "bez_kierunkow", "dojscie", "zakres_min", "na_zywo", "odwolane"],
  stan: ["czarne_gdy", "czarne_wartosc", "ikona_wl", "tekst_wl", "tekst_wyl", "zmiana", "negacja_alert"],
};
const sekcjaPola = (pole) => Object.keys(SEKCJE).find((k) => SEKCJE[k].includes(pole)) || "dane";
// Zmiana tych pól pokazuje albo ukrywa inne pola
const ZMIENIA_POLA = ["styl", "kierunek", "tlo", "widok", "wyglad", "pokaz_gdy", "wyglad_paska", "napis", "alarm", "data_z", "wyglad_odl", "nazwa", "pod_baterie", "zrodlo", "czarne_gdy", "sek_teraz", "sek_godziny", "sek_dni", "ile_tygodni", "wyglad_odj", "naglowek"];
// Po dodaniu tych elementów od razu otwiera się wybór encji
const WYMAGA_ENCJI = ["encja", "pasek", "kalendarz", "odjazdy"];
// Rozkłady z integracji Polish Transport: poznajemy je po liście odjazdów w atrybucie
const MA_ODJAZDY = (s) => Array.isArray(s?.attributes.departures);
const IKONY_DOMEN = { binary_sensor: "checkbox-blank-circle-outline", sensor: "gauge", light: "lightbulb-outline", switch: "toggle-switch-outline", input_boolean: "toggle-switch-outline",
  person: "account-outline", device_tracker: "map-marker-outline", weather: "weather-partly-cloudy", todo: "clipboard-list-outline", calendar: "calendar-outline", climate: "thermostat",
  cover: "window-shutter", media_player: "speaker", input_datetime: "calendar-clock", sun: "white-balance-sunny", automation: "robot-outline", script: "script-text-outline",
  camera: "camera-outline", lock: "lock-outline", number: "ray-vertex", input_number: "ray-vertex", select: "format-list-bulleted", input_select: "format-list-bulleted", update: "package-up", zone: "map-marker-radius-outline" };
const TYP_STRONY = "application/x-sih-strona";
const PUSTY_OBRAZ = "data:image/gif;base64,R0lGODlhAQABAIAAAP///wAAACwAAAAAAQABAAACAkQBADs=";

// Tło kafelka – wspólne dla encji, pogody, kalendarza i listy zadań
const POLA_TLA = [
  ["tlo", "tlo", "Tło"],
  ["promien", "int:0:40", "Zaokrąglenie rogów", (el, w) => w(el, "tlo") !== "brak"],
  ["grubosc", "int:1:6", "Grubość ramki", (el, w) => w(el, "tlo") === "ramka"],
];
// Widoczność – wspólna dla wszystkich elementów (jak karta warunkowa w HA)
const WARUNEK = (el, w) => (w(el, "pokaz_gdy") || "zawsze") !== "zawsze";
const POLA_WIDOCZNOSC = [
  ["pokaz_gdy", "pokaz_gdy", "Pokaż element"],
  ["pokaz_encja", "encja", "Encja warunku|Wybierz encję", WARUNEK],
  ["pokaz_wartosc", "text", "Stan albo liczba|kilka stanów po przecinku, np. on, home", WARUNEK],
];
const ROZSZ_ZDJEC = /\.(jpe?g|png|webp|gif|bmp)$/i;
const FOLDER = (el) => /^media-source:\/\/media_source\//.test(el.zrodlo || "") && !ROZSZ_ZDJEC.test(el.zrodlo || "");
const PROGNOZA = (el, w) => ["dni", "godziny"].includes(w(el, "wyglad"));
const STRONA_POG = (el, w) => w(el, "wyglad") === "strona";
const MIESIAC_WYD = (el, w) => w(el, "widok") === "miesiac_wyd";
const MIESIAC = (el, w) => ["miesiac", "miesiac_wyd"].includes(w(el, "widok"));
const BIEZACA = (el, w) => !PROGNOZA(el, w) && (!STRONA_POG(el, w) || w(el, "sek_teraz"));
const LISTA_KAL = (el, w) => ["dni", "lista"].includes(w(el, "widok"));
const SLUPKI = (el, w) => w(el, "styl") === "slupki";
const DATA_Z = (z) => (el, w) => w(el, "data_z") === z;

// [pole, rodzaj, etykieta, warunek pokazania]
const POLA = {
  tekst: [
    ["tekst", "tekst", "Tekst"],
    ["rozmiar", "rozmiar", "Rozmiar"],
    ["gruby", "bool", "Pogrubienie"],
    ["wyrownanie", "wyr", "Wyrównanie"],
    ["odwrocony", "bool", "Białe na czarnym"],
  ],
  encja: [
    ["encja", "encja", "Encja"],
    ["styl", "styl", "Styl"],
    ["etykieta", "text", "Etykieta|nazwa encji"],
    ["atrybut", "atrybut", "Wartość"],
    ["ikona", "ikona", "Ikona|automatyczna, „brak” = bez"],
    ["jednostka", "bool", "Pokaż jednostkę"],
    ["precyzja", "precyzja", "Miejsca po przecinku"],
    ["rozmiar", "rozmiar", "Rozmiar tekstu"],
    ["gruby", "bool", "Pogrubiona wartość"],
    ["gruba_nazwa", "bool", "Pogrubiona nazwa i podpisy", (el, w) => ["wiersz", "kafel", "przycisk", "slupki"].includes(w(el, "styl"))],
    ["wyrownanie", "wyr", "Wyrównanie wartości", (el, w) => w(el, "styl") !== "przycisk"],
    ...POLA_TLA,
    ["czarne_gdy", "czarne_gdy", "Czarne tło", (el, w) => w(el, "tlo") !== "czarne"],
    ["czarne_wartosc", "text", "Stan albo liczba|kilka stanów po przecinku, np. on, home",
      (el, w) => w(el, "tlo") !== "czarne" && ["rowny", "powyzej", "ponizej"].includes(w(el, "czarne_gdy"))],
    ["zmiana", "zmiana", "Kiedy stan się zmienił", (el, w) => ["wiersz", "kafel", "przycisk"].includes(w(el, "styl"))],
    ["ikona_wl", "ikona", "Ikona, gdy włączone|taka sama"],
    ["tekst_wl", "text", "Tekst, gdy włączone|np. Świeci", (el, w) => w(el, "styl") !== "slupki"],
    ["tekst_wyl", "text", "Tekst, gdy wyłączone|np. Zgaszone", (el, w) => w(el, "styl") !== "slupki"],
    ["negacja_alert", "bool", "Alert odwraca kolory|meteoalarm, dym, zalanie…"],
    ["godziny", "godziny", "Zakres historii", (el, w) => w(el, "styl") === "wykres"],
    ["wypelnienie", "bool", "Jasnoszare wypełnienie pod linią", (el, w) => w(el, "styl") === "wykres"],
    ["okres", "okres", "Okres", SLUPKI],
    ["agregacja", "agregacja", "Słupek to", SLUPKI],
    ["liczba", "liczba_slupki", "Liczba u góry", SLUPKI],
    ["podpisy", "bool", "Wartości nad słupkami", SLUPKI],
    ["dzis_czarny", "bool", "Bieżący słupek czarny|poprzednie jasnoszare", SLUPKI],
  ],
  pasek: [
    ["encja", "encja", "Encja|Wybierz encję z liczbą"],
    ["atrybut", "atrybut", "Wartość"],
    ["wyglad_paska", "wyglad_paska", "Wygląd"],
    ["kierunek", "kierunek", "Kierunek"],
    ["min", "liczba", "Wartość pustego paska"],
    ["max", "liczba", "Wartość pełnego paska"],
    ["segmenty", "int:0:20", "Segmenty|0 = pasek ciągły"],
    ["wypelnienie_paska", "wypelnienie_paska", "Wypełnienie"],
    ["napis", "napis", "Napis"],
    ["nazwa", "bool", "Pokaż nazwę"],
    ["etykieta", "text", "Nazwa|nazwa encji", (el, w) => w(el, "nazwa")],
    ["rozmiar", "rozmiar", "Rozmiar wartości"],
    ["gruby", "bool", "Pogrubienie"],
    ["promien", "int:0:99", "Zaokrąglenie rogów", (el, w) => w(el, "wyglad_paska") === "pasek"],
    ["znacznik", "liczba", "Znacznik progu|np. cel ładowania, puste = bez"],
    ["ladowanie", "encja", "Błyskawica przy ładowaniu|Wybierz encję ładowania"],
    ["alarm", "alarm", "Alarm: odwróć kolory"],
    ["prog", "liczba", "Próg alarmu", (el, w) => w(el, "alarm") !== "brak"],
    ["jednostka", "bool", "Pokaż jednostkę", (el, w) => w(el, "napis") === "wartosc"],
    ["precyzja", "precyzja", "Miejsca po przecinku", (el, w) => w(el, "napis") === "wartosc"],
  ],
  baterie: [
    ["etykieta", "text", "Nagłówek|bez nagłówka"],
    ["ponizej", "int:0:100", "Pokaż baterie do (%)|100 = wszystkie"],
    ["prog", "liczba", "Słaba bateria od (%)|biel na czerni"],
    ["sortuj", "sortuj", "Kolejność"],
    ["filtr", "text", "Tylko zawierające|np. termometr, czujnik"],
    ["ile", "int:0:20", "Ile pozycji|0 = ile się zmieści"],
    ["kolumny", "kolumny", "Kolumny"],
    ["rozmiar", "rozmiar_maly", "Rozmiar"],
    ["gruby", "bool", "Pogrubienie"],
    ...POLA_TLA,
  ],
  czas: [
    ["format", "format", "Format"],
    ["rozmiar", "rozmiar", "Rozmiar"],
    ["gruby", "bool", "Pogrubienie"],
    ["wyrownanie", "wyr", "Wyrównanie"],
  ],
  pogoda: [
    ["encja", "encja:weather", "Pogoda|Domyślna z ustawień integracji"],
    ["wyglad", "wyglad", "Wygląd"],
    ["ile", "int:2:8", "Liczba kolumn prognozy", PROGNOZA],
    ["sek_teraz", "bool", "Pogoda teraz", STRONA_POG],
    ["sek_godziny", "bool", "Najbliższe godziny", STRONA_POG],
    ["ile_godzin", "int:3:12", "Liczba kolumn z godzinami", (el, w) => STRONA_POG(el, w) && w(el, "sek_godziny")],
    ["co_ile", "co_ile", "Odstęp między kolumnami", (el, w) => w(el, "wyglad") === "godziny" || (STRONA_POG(el, w) && w(el, "sek_godziny"))],
    ["sek_dni", "bool", "Kolejne dni", STRONA_POG],
    ["ile_dni", "int:2:8", "Liczba dni", (el, w) => STRONA_POG(el, w) && w(el, "sek_dni")],
    ["wiatr_dni", "bool", "Wiatr w kolejnych dniach", (el, w) => STRONA_POG(el, w) && w(el, "sek_dni")],
    ["rozmiar", "rozmiar", "Rozmiar temperatury", (el, w) => w(el, "wyglad") === "duzy"],
    ["gruby", "bool", "Pogrubienie"],
    ["pokaz_opis", "bool", "Opis|np. „Pochmurno, potem deszcz”", BIEZACA],
    ["pokaz_zakres", "bool", "Temperatura dziś|najniższa i najwyższa", (el, w) => BIEZACA(el, w) && !STRONA_POG(el, w)],
    ["odczuwalna", "bool", "Temperatura odczuwalna", BIEZACA],
    ["wilgotnosc", "bool", "Wilgotność", BIEZACA],
    ["wiatr", "bool", "Wiatr|prędkość i kierunek", BIEZACA],
    ["porywy", "bool", "Porywy wiatru", BIEZACA],
    ["cisnienie", "bool", "Ciśnienie", BIEZACA],
    ["uv", "bool", "Indeks UV", BIEZACA],
    ["zachmurzenie", "bool", "Zachmurzenie", BIEZACA],
    ["zasieg", "bool", "Widoczność", BIEZACA],
    ["rosa", "bool", "Punkt rosy", BIEZACA],
    ["opady", "bool", "Opady|szansa w %, a na pełnej stronie też ilość"],
    ...POLA_TLA,
  ],
  zadania: [
    ["encja", "encja:todo", "Lista|Domyślna z ustawień integracji"],
    ["rozmiar", "rozmiar_maly", "Rozmiar"],
    ["gruby", "bool", "Pogrubienie"],
    ...POLA_TLA,
  ],
  kalendarz: [
    ["encja", "encja:calendar", "Kalendarz|Wybierz kalendarz"],
    ["encja2", "encja:calendar", "Drugi kalendarz|bez", (el, w) => w(el, "encja")],
    ["encja3", "encja:calendar", "Trzeci kalendarz|bez", (el, w) => w(el, "encja2") || w(el, "encja3")],
    ["encja4", "encja:calendar", "Czwarty kalendarz|bez", (el, w) => w(el, "encja3") || w(el, "encja4")],
    ["widok", "widok", "Widok"],
    ["ile_tygodni", "ile_tygodni", "Zakres siatki", MIESIAC_WYD],
    ["ktory_miesiac", "ktory_miesiac", "Miesiąc", (el, w) => MIESIAC_WYD(el, w) && !w(el, "ile_tygodni")],
    ["sasiednie", "bool", "Dni sąsiednich miesięcy", (el, w) => MIESIAC_WYD(el, w) && !w(el, "ile_tygodni")],
    ["calodniowe", "calodniowe", "Wydarzenia całodniowe", MIESIAC_WYD],
    ["etykieta", "text", "Nagłówek|bez nagłówka"],
    ["filtr", "text", "Tylko zawierające|np. plastik, papier"],
    ["kiedy", "kiedy", "Jak pokazywać termin", (el, w) => !MIESIAC(el, w) && w(el, "widok") !== "tydzien"],
    ["ile", "int:0:20", "Ile wydarzeń|0 = ile się zmieści", (el, w) => !MIESIAC(el, w) && w(el, "widok") !== "tydzien"],
    ["zakres_dni", "int:0:400", "Tylko najbliższe dni|0 = bez limitu", (el, w) => !MIESIAC(el, w)],
    ["ikony", "bool", "Ikony wydarzeń|plastik, papier, szkło, urodziny, lekarz…", (el, w) => !MIESIAC(el, w)],
    ["wyroznij", "bool", "Wyróżnij dziś i jutro|białe na czarnym", LISTA_KAL],
    ["pokaz_godziny", "bool", "Godzina wydarzenia", (el, w) => w(el, "widok") !== "miesiac"],
    ["rozmiar", "rozmiar_kal", "Rozmiar", (el, w) => w(el, "widok") !== "tydzien"],
    ["gruby", "bool", "Pogrubienie"],
    ...POLA_TLA,
  ],
  odjazdy: [
    ["encja", "encja:odjazdy", "Przystanek|Wybierz encję z odjazdami"],
    ["encja2", "encja:odjazdy", "Drugi przystanek|bez", (el, w) => w(el, "encja")],
    ["encja3", "encja:odjazdy", "Trzeci przystanek|bez", (el, w) => w(el, "encja2") || w(el, "encja3")],
    ["encja4", "encja:odjazdy", "Czwarty przystanek|bez", (el, w) => w(el, "encja3") || w(el, "encja4")],
    ["naglowek", "bool", "Nagłówek"],
    ["etykieta", "text", "Tekst nagłówka|nazwa przystanku", (el, w) => w(el, "naglowek")],
    ["zegar", "bool", "Godzina w nagłówku", (el, w) => w(el, "naglowek")],
    ["czas_odj", "czas_odj", "Czas odjazdu"],
    ["opoznienia", "bool", "Opóźnienia|np. +3 minuty"],
    ["ile", "int:0:20", "Ile odjazdów|0 = ile się zmieści"],
    ["komunikaty", "bool", "Komunikaty przewoźnika|objazdy, utrudnienia"],
    ["stanowisko", "bool", "Stanowisko albo peron"],
    ["przystanek", "bool", "Nazwa przystanku przy odjeździe|gdy przystanków jest kilka"],
    ["pojazd", "bool", "Numer pojazdu albo pociągu"],
    ["udogodnienia", "bool", "Udogodnienia|niska podłoga, rower, klimatyzacja"],
    ["odswiezono", "bool", "Godzina odświeżenia danych"],
    ["linie", "text", "Tylko linie|np. 2, 3, 21"],
    ["bez_linii", "text", "Ukryj linie|np. 13S"],
    ["kierunki", "text", "Tylko kierunki zawierające|np. Sienkiewicza"],
    ["bez_kierunkow", "text", "Ukryj kierunki zawierające|np. zajezdnia"],
    ["dojscie", "int:0:60", "Dojście na przystanek (min)|ukrywa kursy, na które już nie zdążysz"],
    ["zakres_min", "int:0:1440", "Tylko najbliższe minuty|0 = bez limitu"],
    ["na_zywo", "bool", "Tylko z danymi na żywo"],
    ["odwolane", "bool", "Odwołane kursy|przekreślona godzina"],
    ["wyglad_odj", "wyglad_odj", "Wygląd"],
    ["numer", "numer", "Numer linii"],
    ["czarne_min", "int:0:60", "Biel na czerni tyle minut przed odjazdem|0 = nigdy"],
    ["kreski", "bool", "Kreski między odjazdami"],
    ["kolumny", "kolumny", "Kolumny"],
    ["rozmiar", "rozmiar_kal", "Rozmiar"],
    ["gruby", "bool", "Pogrubienie"],
    ...POLA_TLA,
  ],
  odliczanie: [
    ["etykieta", "text", "Nazwa|tytuł wydarzenia z kalendarza"],
    ["data_z", "data_z", "Data z"],
    ["data", "text", "Data|np. 24.12 albo 27.06.2027", DATA_Z("data")],
    ["encja", "encja", "Encja z datą|Wybierz encję z datą", DATA_Z("encja")],
    ["encja", "encja:calendar", "Kalendarz|Wybierz kalendarz", DATA_Z("kalendarz")],
    ["filtr", "text", "Tytuł zawiera|opcjonalnie, kilka po przecinku", DATA_Z("kalendarz")],
    ["co_roku", "bool", "Co roku|urodziny, rocznica", (el, w) => w(el, "data_z") !== "kalendarz"],
    ["wyglad_odl", "wyglad_odl", "Wygląd"],
    ["ikona", "ikona", "Ikona|bez ikony albo dobrana do tytułu"],
    ["rozmiar", "rozmiar", "Rozmiar liczby|największy, jaki się zmieści", (el, w) => w(el, "wyglad_odl") !== "wiersz"],
    ["gruby", "bool", "Pogrubienie"],
    ["czarne_od", "int:-1:365", "Biel na czerni tyle dni przed|−1 = nigdy, 0 = w dniu terminu"],
    ["po_terminie", "po_terminie", "Po terminie"],
    ["tygodnie", "bool", "Dalekie daty w tygodniach|„za 6 tygodni”"],
    ...POLA_TLA,
  ],
  imieniny: [
    ["imieniny", "bool", "Imieniny"],
    ["swieta", "bool", "Święta i dni wolne|też Wielkanoc, Boże Ciało"],
    ["nietypowe", "bool", "Dni nietypowe|przesilenie, Dzień Babci, Dzień Kota…"],
    ["info", "bool", "Numer tygodnia i dnia|oraz ile dni do końca roku"],
    ["ile", "int:1:6", "Imion najwyżej"],
    ["jutro_od", "jutro_od", "Dzień"],
    ["rozmiar", "rozmiar_kal", "Rozmiar"],
    ["gruby", "bool", "Pogrubienie"],
    ...POLA_TLA,
  ],
  podpowiedzi: [
    ["etykieta", "text", "Nagłówek|bez nagłówka"],
    ["pod_pogoda", "bool", "Pogoda|deszcz, śnieg, burza, mróz, upał"],
    ["pod_otwarte", "bool", "Otwarte okna i drzwi|wszystkie czujniki otwarcia"],
    ["encja", "encja:calendar", "Kalendarz (wywóz śmieci, wydarzenia)|Bez kalendarza"],
    ["pod_wolne", "bool", "Jutro dzień wolny"],
    ["pod_baterie", "bool", "Słabe baterie czujników"],
    ["prog", "liczba", "Słaba bateria od (%)", (el, w) => w(el, "pod_baterie")],
    ["ile", "int:0:20", "Najwyżej podpowiedzi|0 = ile się zmieści"],
    ["rozmiar", "rozmiar_kal", "Rozmiar"],
    ["gruby", "bool", "Pogrubienie"],
    ...POLA_TLA,
  ],
  slonce: [
    ["pokaz_slonce", "bool", "Słońce|wschód, zachód, długość dnia"],
    ["pokaz_ksiezyc", "bool", "Księżyc|faza i najbliższa pełnia albo nów"],
    ["gruby", "bool", "Pogrubienie"],
    ...POLA_TLA,
  ],
  zdjecie: [
    ["zrodlo", "zdjecie", "Zdjęcie"],
    ["pokaz_co", "pokaz_co", "Pokaz slajdów: następne zdjęcie", FOLDER],
    ["losowo", "bool", "Pokaz slajdów: losowa kolejność", FOLDER],
    ["dopasowanie", "dopasowanie", "Dopasowanie do ramki"],
    ["dithering", "dithering", "Przejścia między 4 odcieniami szarości"],
    ["autokontrast", "bool", "Automatyczny kontrast|pełny zakres od czerni do bieli"],
    ["jasnosc", "int:-100:100", "Jasność|od −100 do 100"],
    ["kontrast", "int:-100:100", "Kontrast|od −100 do 100"],
  ],
  ikona: [
    ["ikona", "ikona", "Ikona"],
    ["wyrownanie", "wyr", "Wyrównanie"],
  ],
  linia: [
    ["kierunek", "kierunek", "Kierunek"],
    ["grubosc", "int:1:20", "Grubość"],
  ],
  prostokat: [
    ["grubosc", "int:1:20", "Grubość ramki"],
    ["wypelniony", "bool", "Wypełniony na czarno"],
    ["promien", "int:0:150", "Zaokrąglenie rogów"],
  ],
  wifi: [],
  kropki: [],
};

const STYLE = [["wiersz", "Wiersz: nazwa … wartość"], ["kafel", "Kafel: nazwa nad dużą wartością"], ["przycisk", "Przycisk: ikona, nazwa i stan pod nią"], ["wykres", "Wykres: nazwa, wartość i wykres historii (jak kafelek HA)"],
  ["slupki", "Słupki: dzień po dniu ze statystyk (jak panel Energia)"], ["wartosc", "Sama wartość"]];
const OKRESY = [["24h", "24 godziny (słupek na godzinę)"], ["7d", "7 dni"], ["14d", "14 dni"], ["30d", "30 dni"], ["12m", "12 miesięcy"]];
const AGREGACJE = [["auto", "automatycznie: licznik – suma, czujnik – średnia"], ["suma", "suma (licznik: prąd, woda, gaz, PV)"],
  ["srednia", "średnia"], ["max", "maksimum"], ["min", "minimum"]];
const LICZBA_SLUPKI = [["dzis", "bieżący słupek (dziś)"], ["suma", "razem z całego okresu"], ["stan", "obecny stan encji"], ["brak", "bez liczby"]];
const DATA_ZRODLA = [["data", "stała data"], ["encja", "encja z datą (input_datetime)"], ["kalendarz", "najbliższe wydarzenie z kalendarza"]];
const WYGLAD_ODL = [["kafel", "kafel – duża liczba"], ["wiersz", "wiersz – nazwa … za 3 dni"], ["liczba", "sama liczba"]];
const JUTRO_OD = [[24, "zawsze dziś"], [18, "dziś (od 18:00 jutro)"], [20, "dziś (od 20:00 jutro)"], [22, "dziś (od 22:00 jutro)"], [0, "zawsze jutro"]];
const CZAS_STRONY = [[0, "domyślnie"], [1, "1 min"], [2, "2 min"], [3, "3 min"], [5, "5 min"], [10, "10 min"], [15, "15 min"],
  [30, "30 min"], [60, "godzinę"], [120, "2 godziny"]];
const WARUNKI_STRONY = [["zawsze", "zawsze"], ["kalendarz", "gdy w kalendarzu jest wydarzenie…"], ["rowny", "gdy encja ma stan…"],
  ["rozny", "gdy encja NIE ma stanu…"], ["powyzej", "gdy wartość jest większa niż…"], ["ponizej", "gdy wartość jest mniejsza niż…"]];
const DZIEN_WARUNKU = [["jutro", "jutro (np. dzień przed wywozem)"], ["dzis", "dziś"], ["dzis_jutro", "dziś albo jutro"]];
const GODZINY = [[1, "1 godzina"], [3, "3 godziny"], [6, "6 godzin"], [12, "12 godzin"], [24, "24 godziny"], [48, "2 dni"], [72, "3 dni"], [168, "tydzień"]];
const WIDOKI = [["dni", "Za ile dni (np. wywóz śmieci)"], ["lista", "Najbliższe wydarzenia z datą"],
  ["najblizsze", "Najbliższe wydarzenie – duże"], ["tydzien", "Tydzień: 7 kolumn od dziś"], ["miesiac", "Siatka miesiąca"], ["miesiac_wyd", "Miesiąc z wydarzeniami (cała strona)"]];
const WYGLADY = [["opis", "Ikona i opis"], ["duzy", "Duża temperatura"], ["kompakt", "Jeden wiersz"],
  ["dni", "Prognoza na kolejne dni"], ["godziny", "Prognoza godzinowa"], ["strona", "Cała strona: teraz, godziny i dni"]];
const KIEDY = [["auto", "automatycznie"], ["za_ile", "za ile dni (jutro, za 3 dni)"], ["data", "data (pt 18.12)"], ["oba", "data i za ile dni"]];
const CO_ILE = [[1, "co godzinę"], [2, "co 2 godziny"], [3, "co 3 godziny"], [6, "co 6 godzin"]];
const POKAZ_CO = [[1, "co minutę"], [5, "co 5 min"], [10, "co 10 min"], [15, "co 15 min"], [30, "co 30 min"], [60, "co godzinę"],
  [120, "co 2 godziny"], [180, "co 3 godziny"], [360, "co 6 godzin"], [720, "co 12 godzin"], [1440, "raz dziennie"]];
const WARUNKI = [["zawsze", "zawsze widoczny"], ["rowny", "gdy encja ma stan…"], ["rozny", "gdy encja NIE ma stanu…"],
  ["powyzej", "gdy wartość jest większa niż…"], ["ponizej", "gdy wartość jest mniejsza niż…"]];
const POWROT = [[0, "nie wracaj"], [1, "po 1 min"], [2, "po 2 min"], [5, "po 5 min"], [10, "po 10 min"], [15, "po 15 min"],
  [30, "po 30 min"], [60, "po godzinie"], [180, "po 3 godzinach"]];
const DITHERING = [["atkinson", "Atkinson – kontrastowe, czyste światła"], ["fs", "Floyd–Steinberg – więcej szczegółów"],
  ["brak", "bez rozpraszania – plakat (4 płaskie kolory)"]];
// Wgrane zdjęcia trafiają do Multimediów HA → Local Media → sihnote (folder tworzy integracja)
const FOLDER_ZDJEC = "media-source://media_source/local/sihnote";
const MAKS_BOK_ZDJECIA = 1600;
const POMOC_CZASU = "{HH} godz · {MM} min · {D}/{DD} dzień · {MC} miesiąc · {RRRR} rok · {dzien} nazwa dnia · {miesiaca} / {miesiac} nazwa miesiąca · {imieniny} · {swieto} · {tydzien} nr tygodnia · {dzien_roku} · {do_konca_roku}";

// Krótki wybór: przyciski obok siebie
const SEGMENTY = {
  tlo: [["brak", "Brak"], ["ramka", "Ramka"], ["czarne", "Czarne"]],
  wyr: [["l", "Do lewej", "format-align-left"], ["s", "Do środka", "format-align-center"], ["p", "Do prawej", "format-align-right"]],
  rozmiar_maly: [[12, "12 px"], [16, "16 px"]],
  rozmiar_kal: [[12, "12 px"], [16, "16 px"], [21, "21 px"]],
  kierunek: [["poziomo", "Poziomo"], ["pionowo", "Pionowo"]],
  precyzja: [[-1, "Auto"], [0, "0"], [1, "1"], [2, "2"], [3, "3"]],
  wyglad_paska: [["pasek", "Pasek"], ["bateria", "Bateria"]],
  napis: [["procent", "Procent"], ["wartosc", "Wartość"], ["brak", "Brak"]],
  wypelnienie_paska: [["czarne", "Czarne"], ["szare", "Szare"]],
  sortuj: [["poziom", "Od najsłabszej"], ["nazwa", "Po nazwie"]],
  kolumny: [[1, "1"], [2, "2"]],
  numer: [["czarny", "Czarny"], ["ramka", "Ramka"], ["tekst", "Sam tekst"]],
  ktory_miesiac: [[0, "Bieżący"], [1, "Następny"]],
  calodniowe: [["szare", "Szare"], ["czarne", "Czarne"], ["ramka", "Ramka"]],
  po_terminie: [["ukryj", "Ukryj"], ["pokaz", "„3 dni temu”"]],
  dopasowanie: [["wypelnij", "Wypełnij"], ["zmiesc", "Zmieść całe"]],
};
// Dłuższy wybór: lista
const LISTY = {
  godziny: GODZINY, widok: WIDOKI, wyglad: WYGLADY, kiedy: KIEDY, co_ile: CO_ILE, okres: OKRESY, agregacja: AGREGACJE, liczba_slupki: LICZBA_SLUPKI,
  data_z: DATA_ZRODLA, wyglad_odl: WYGLAD_ODL, jutro_od: JUTRO_OD, styl: STYLE, pokaz_co: POKAZ_CO, pokaz_gdy: WARUNKI, dithering: DITHERING,
  czarne_gdy: [["nigdy", "nie zmieniaj"], ["wlaczone", "gdy włączone (wł., otwarte, w domu…)"], ["wylaczone", "gdy wyłączone"],
    ["rowny", "gdy stan to…"], ["powyzej", "gdy wartość większa niż…"], ["ponizej", "gdy wartość mniejsza niż…"]],
  zmiana: [["brak", "nie pokazuj"], ["godzina", "od kiedy (od 14:20, od 12.12)"], ["ile", "ile temu (15 min temu, 2 h temu)"]],
  wyglad_odj: [["tablica", "Tablica: odjazd pod odjazdem"], ["duzy", "Najbliższy odjazd duży, pod nim kolejne"], ["linie", "Linie: kilka najbliższych godzin w wierszu"]],
  czas_odj: [["oba", "godzina i za ile minut"], ["godzina", "tylko godzina"], ["za_ile", "za ile minut (dalej niż godzina: godzina odjazdu)"]],
  ile_tygodni: [[0, "cały miesiąc"], [1, "ten tydzień"], [2, "2 tygodnie od bieżącego"], [3, "3 tygodnie od bieżącego"], [4, "4 tygodnie od bieżącego"], [5, "5 tygodni od bieżącego"], [6, "6 tygodni od bieżącego"]],
  alarm: [["brak", "nie"], ["ponizej", "gdy wartość poniżej progu (np. słaba bateria)"], ["powyzej", "gdy wartość powyżej progu (np. pełne szambo)"]],
};
const LICZBOWE = ["rozmiar", "rozmiar_maly", "rozmiar_kal", "precyzja", "godziny", "co_ile", "pokaz_co", "kolumny", "jutro_od", "ktory_miesiac", "ile_tygodni"];

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const ik = (n) => `<ha-icon icon="${esc(n.includes(":") ? n : "mdi:" + n)}"></ha-icon>`;
const klon = (o) => JSON.parse(JSON.stringify(o));
const losoweId = (p) => p + Math.random().toString(16).slice(2, 8);

const CSS = `
:host { display: block; position: relative; height: 100vh; height: 100dvh; container-type: inline-size; overflow: hidden;
  --akcent: var(--primary-color, #03a9f4); --na-akcencie: var(--text-primary-color, #fff);
  --tlo: var(--primary-background-color, #fafafa); --karta: var(--card-background-color, #fff); --linia: var(--divider-color, #e0e0e0);
  --tekst: var(--primary-text-color, #212121); --tekst2: var(--secondary-text-color, #727272); --zle: var(--error-color, #db4437);
  --pole: color-mix(in srgb, var(--tekst) 7%, var(--karta)); --pole-h: color-mix(in srgb, var(--tekst) 14%, var(--karta));
  --akcent-tlo: color-mix(in srgb, var(--akcent) 17%, transparent); --akcent-tekst: color-mix(in srgb, var(--akcent) 72%, var(--tekst));
  --cien: 0 10px 32px rgba(0,0,0,.32);
  color: var(--tekst); background: var(--tlo); font: 14px/1.4 var(--ha-font-family-body, Roboto, sans-serif); }
* { box-sizing: border-box; }
[hidden] { display: none !important; }
button, select, input { font: inherit; color: inherit; }
button { cursor: pointer; border: 0; background: none; padding: 0; }
button:disabled { opacity: .35; cursor: default; }
:focus-visible { outline: 2px solid var(--akcent); outline-offset: 1px; }
ha-icon { --mdc-icon-size: 20px; flex: none; display: inline-flex; }
.odstep { flex: 1; }
.calosc { height: 100%; display: flex; flex-direction: column; }

/* Góra */
.gora { flex: none; min-height: 56px; display: flex; align-items: center; gap: 8px; padding: 0 12px; background: var(--karta); border-bottom: 1px solid var(--linia); position: relative; }
.gora h1 { font-size: 18px; font-weight: 500; margin: 0 4px; white-space: nowrap; }
.gora select { max-width: 200px; }
.ib { width: 36px; height: 36px; border-radius: 10px; display: grid; place-items: center; color: var(--tekst2); flex: none; }
.ib:hover:not(:disabled) { background: var(--pole-h); color: var(--tekst); }
.status { display: flex; align-items: center; gap: 7px; font-size: 13px; color: var(--tekst2); margin-right: 6px; }
.status::before { content: ""; width: 8px; height: 8px; border-radius: 50%; background: #43a047; flex: none; }
.status.zmiany::before { background: #ffb300; }
.status.blad::before { background: var(--zle); }
.btn { min-height: 36px; padding: 0 14px; border-radius: 10px; display: inline-flex; align-items: center; justify-content: center; gap: 8px; font-weight: 500; background: var(--pole); white-space: nowrap; }
.btn:hover:not(:disabled) { background: var(--pole-h); }
.btn.glowny { background: var(--akcent); color: var(--na-akcencie); }
.btn.glowny:hover { background: color-mix(in srgb, var(--akcent) 88%, var(--tekst)); }
.btn ha-icon { --mdc-icon-size: 18px; }

/* Układ */
.uklad { flex: 1; min-height: 0; display: grid; grid-template-columns: 268px minmax(0, 1fr) 328px; }
.kolumna { background: var(--karta); overflow: hidden auto; scrollbar-width: thin; }
#lewa { border-right: 1px solid var(--linia); padding: 14px 12px; }
#prawa { border-left: 1px solid var(--linia); }
h2 { font-size: 13px; font-weight: 500; color: var(--tekst2); margin: 16px 4px 8px; }
h2:first-child { margin-top: 0; }
.paleta { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 6px; }
.kafelek { min-height: 42px; padding: 6px 8px; display: flex; align-items: center; gap: 9px; border-radius: 10px; background: var(--pole);
  font-size: 13px; line-height: 1.2; text-align: left; cursor: grab; user-select: none; }
.kafelek ha-icon { color: var(--akcent-tekst); }
.kafelek:hover:not(:disabled) { background: var(--pole-h); }

/* Strony i ekran */
.srodek { display: flex; flex-direction: column; min-width: 0; min-height: 0; }
.strony { flex: none; display: flex; gap: 10px; padding: 12px 16px 10px; overflow-x: auto; scrollbar-width: thin; align-items: flex-start; }
.str { width: 108px; flex: none; text-align: center; position: relative; border-radius: 8px; }
.str .min { width: 88px; height: 66px; margin: 0 auto; border-radius: 7px; background: #fff; overflow: hidden; box-shadow: 0 0 0 1px var(--linia); }
.str img { width: 100%; height: 100%; display: block; }
.str:hover .min { box-shadow: 0 0 0 2px var(--tekst2); }
.str.akt .min { box-shadow: 0 0 0 3px var(--akcent); }
.str.wyl .min { opacity: .4; }
.str.cel .min { box-shadow: 0 0 0 3px var(--akcent-tekst); transform: scale(1.05); }
.str .nz { display: flex; align-items: center; justify-content: center; gap: 4px; margin-top: 7px; font-size: 12.5px; color: var(--tekst2); }
.str .nz span.n { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.str .nz ha-icon { --mdc-icon-size: 14px; }
.str.akt .nz { color: var(--tekst); font-weight: 500; }
.str .teraz { width: 7px; height: 7px; border-radius: 50%; background: #43a047; flex: none; }
.str.nowa .min { background: none; box-shadow: none; border: 1.5px dashed var(--tekst2); display: grid; place-items: center; color: var(--tekst2); }
.str.nowa:hover .min { border-color: var(--akcent); color: var(--akcent-tekst); }
.str.nowa select { position: absolute; inset: 0; width: 100%; height: 100%; opacity: 0; cursor: pointer; }
.str.nowa select option { color: #212121; background: #fff; }
.str.nowa:focus-within .min { outline: 2px solid var(--akcent); outline-offset: 2px; }
.obszar { flex: 1; min-height: 0; overflow: auto; display: grid; padding: 14px; }
.obudowa { margin: auto; background: #eceae4; padding: 12px; border-radius: 14px; box-shadow: var(--cien); }
.scena { position: relative; outline: none; box-shadow: 0 0 0 1px rgba(0,0,0,.16); background: #fff; }
.scena img { position: absolute; inset: 0; width: 100%; height: 100%; image-rendering: pixelated; pointer-events: none; user-select: none; }
.scena.siatka::after { content: ""; position: absolute; inset: 0; pointer-events: none; background-image: radial-gradient(rgba(2,119,189,.5) 1px, transparent 1px); background-size: var(--oczko) var(--oczko); }
.scena.upuszczanie { box-shadow: 0 0 0 4px var(--akcent); }
.nakladka { position: absolute; inset: 0; }
.pusto { position: absolute; inset: 0; display: grid; place-items: center; text-align: center; padding: 20px; color: #5f6b73; pointer-events: none; }
.el { position: absolute; outline: 1px dashed rgba(2,119,189,.55); cursor: move; touch-action: none; }
.el.bez-ramek { outline-color: transparent; }
.el:hover { outline: 1.5px solid rgba(2,119,189,.85); }
.el.zazn { outline: 2px solid #0288d1; z-index: 5; }
.uchwyt { position: absolute; right: -8px; bottom: -8px; width: 14px; height: 14px; background: #fff; border: 2px solid #0288d1; border-radius: 4px; cursor: nwse-resize; touch-action: none; }
.dol { flex: none; min-height: 46px; display: flex; align-items: center; gap: 8px; padding: 5px 16px; font-size: 13px; color: var(--tekst2); }
.prz { height: 32px; padding: 0 10px; border-radius: 9px; display: flex; align-items: center; gap: 7px; white-space: nowrap; }
.prz ha-icon { --mdc-icon-size: 18px; }
.prz:hover { background: var(--pole-h); }
.prz.akt { background: var(--akcent-tlo); color: var(--akcent-tekst); }
.dol select { height: 32px; border: 0; border-radius: 9px; background: var(--pole); padding: 0 6px; }
.dol select option { background: var(--karta); color: var(--tekst); }
#skala { min-width: 42px; text-align: center; }

/* Ustawienia */
.nag { position: sticky; top: 0; z-index: 4; display: flex; align-items: center; gap: 11px; padding: 12px 14px; background: var(--karta); border-bottom: 1px solid var(--linia); }
.nag > div { min-width: 0; flex: 1; }
.nag .znak { width: 38px; height: 38px; border-radius: 11px; display: grid; place-items: center; background: var(--akcent-tlo); color: var(--akcent-tekst); flex: none; }
.nag b, .nag small { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.nag b { font-weight: 500; font-size: 15px; }
.nag small { color: var(--tekst2); font-size: 12.5px; }
.akcje { display: flex; gap: 6px; padding: 10px 14px; border-bottom: 1px solid var(--linia); }
.akcje button { flex: 1; min-height: 36px; border-radius: 10px; background: var(--pole); display: flex; align-items: center; justify-content: center; gap: 7px; color: var(--tekst2); }
.akcje button:hover:not(:disabled) { background: var(--pole-h); color: var(--tekst); }
.akcje button.usun:hover:not(:disabled) { color: var(--zle); }
.akcje.dolne { border: 0; }
details { border-bottom: 1px solid var(--linia); padding: 0 14px; }
summary { list-style: none; cursor: pointer; display: flex; align-items: center; gap: 8px; height: 44px; font-weight: 500; user-select: none; }
summary::-webkit-details-marker { display: none; }
summary ha-icon { color: var(--tekst2); transition: transform .15s; }
summary em { margin-left: auto; font-style: normal; font-weight: 400; font-size: 13px; color: var(--tekst2); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
details[open] summary ha-icon { transform: rotate(90deg); }
details[open] summary em { display: none; }
.wnetrze { padding-bottom: 14px; display: grid; grid-template-columns: minmax(0, 1fr); gap: 13px; }
.pole { display: block; min-width: 0; }
.pole > span { display: block; font-size: 13px; color: var(--tekst2); margin-bottom: 5px; }
.pole input[type=text], .pole input[type=number], .pole input[type=time], .pole select, .gora select {
  width: 100%; height: 38px; border: 1px solid transparent; border-radius: 10px; background: var(--pole); padding: 0 11px; }
.pole select option, .gora select option { background: var(--karta); color: var(--tekst); }
.pole input::placeholder { color: var(--tekst2); opacity: 1; }
.pole.bool { display: flex; align-items: center; gap: 12px; cursor: pointer; min-height: 26px; }
.pole.bool > span { flex: 1; margin: 0; font-size: 14px; color: var(--tekst); }
.pole.bool small { display: block; color: var(--tekst2); font-size: 12.5px; }
.pole.bool input { order: 2; appearance: none; width: 38px; height: 22px; border-radius: 11px; background: var(--tekst2); position: relative; margin: 0; flex: none; cursor: pointer; transition: background .15s; }
.pole.bool input::before { content: ""; position: absolute; width: 16px; height: 16px; left: 3px; top: 3px; border-radius: 50%; background: var(--karta); transition: left .15s; }
.pole.bool input:checked { background: var(--akcent); }
.pole.bool input:checked::before { left: 19px; background: var(--na-akcencie); }
.seg { display: flex; background: var(--pole); border-radius: 10px; padding: 3px; gap: 2px; min-width: 0; }
.seg label { flex: 1 1 auto; position: relative; min-width: 0; }
.seg input { position: absolute; inset: 0; width: 100%; height: 100%; margin: 0; opacity: 0; cursor: pointer; }
.seg span { height: 32px; border-radius: 8px; display: flex; align-items: center; justify-content: center; color: var(--tekst2); font-size: 13px; padding: 0 6px; white-space: nowrap; }
.seg ha-icon { --mdc-icon-size: 18px; }
.seg label:hover span { color: var(--tekst); }
.seg input:checked + span { background: color-mix(in srgb, var(--tekst) 14%, var(--karta)); color: var(--tekst); font-weight: 500; }
.seg input:focus-visible + span, .gruby input:focus-visible + span { outline: 2px solid var(--akcent); }
.rzad { display: flex; gap: 8px; }
.rzad > :first-child { flex: 1; min-width: 0; }
.gruby { position: relative; flex: none; }
.gruby input { position: absolute; inset: 0; width: 100%; height: 100%; margin: 0; opacity: 0; cursor: pointer; }
.gruby span { width: 40px; height: 38px; border-radius: 10px; background: var(--pole); display: grid; place-items: center; color: var(--tekst2); }
.gruby:hover span { background: var(--pole-h); }
.gruby input:checked + span { background: var(--akcent); color: var(--na-akcencie); }
.siatka4 { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px; }
.siatka4 .pole input { padding: 0 8px; }
.encja { width: 100%; min-height: 50px; display: flex; align-items: center; gap: 10px; text-align: left; padding: 7px 11px; border-radius: 10px; background: var(--pole); }
.encja:hover { background: var(--pole-h); }
.encja > div { flex: 1; min-width: 0; }
.encja > div, .encja small { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.encja small { display: block; color: var(--tekst2); font-size: 12px; }
.encja ha-icon, .encja .pusta { color: var(--tekst2); }
.encja small.blad { color: var(--zle); }
.przyciski { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 8px; }
.przyciski .btn { flex: 1; font-weight: 400; font-size: 13px; padding: 0 8px; }
.ikonaPodglad { display: flex; gap: 10px; align-items: center; }
.ikonaPodglad ha-icon { --mdc-icon-size: 26px; }
.pomoc { font-size: 12.5px; color: var(--tekst2); margin-top: 5px; line-height: 1.45; overflow-wrap: anywhere; }
.pomoc b { color: var(--tekst); font-weight: 500; }
.info { color: var(--tekst2); font-size: 13px; }
.blad { color: var(--zle); }
code { font-size: 11.5px; background: var(--pole); padding: 1px 4px; border-radius: 4px; }
.zdjMin { width: 100%; max-height: 120px; object-fit: contain; filter: grayscale(1); margin-top: 6px; border-radius: 8px; background: var(--pole); }

/* Wybór encji */
.wybor { position: absolute; z-index: 20; width: 380px; max-width: calc(100% - 24px); max-height: min(460px, calc(100% - 24px)); background: var(--karta); border: 1px solid var(--linia);
  border-radius: 14px; box-shadow: var(--cien); display: flex; flex-direction: column; overflow: hidden; }
.wybor .szukaj { flex: none; display: flex; align-items: center; gap: 9px; padding: 9px 13px; border-bottom: 1px solid var(--linia); color: var(--tekst2); }
.wybor input { flex: 1; min-width: 0; border: 0; background: none; height: 28px; outline: 0; color: var(--tekst); }
.wybor .lista { overflow: auto; padding: 6px; scrollbar-width: thin; }
.wybor .lista button { width: 100%; display: flex; align-items: center; gap: 11px; padding: 7px 9px; border-radius: 9px; text-align: left; }
.wybor .lista button.kursor { background: var(--pole-h); }
.wybor .lista button.wybrana .n { color: var(--akcent-tekst); font-weight: 500; }
.wybor .lista div { flex: 1; min-width: 0; }
.wybor .lista small { display: block; color: var(--tekst2); font-size: 12px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.wybor .lista ha-icon, .wybor .st { color: var(--tekst2); }
.wybor .st { font-size: 13px; max-width: 110px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.wybor p { margin: 12px 10px; color: var(--tekst2); font-size: 13px; }

/* Multimedia */
.okno { position: absolute; inset: 0; z-index: 20; background: rgba(0,0,0,.5); display: flex; align-items: center; justify-content: center; }
.okno-w { width: min(860px, 94%); height: min(640px, 88%); display: flex; flex-direction: column; background: var(--karta); border-radius: 16px; box-shadow: var(--cien); overflow: hidden; }
.okno-g { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; padding: 10px 12px; border-bottom: 1px solid var(--linia); }
.okno-g .sciezka { color: var(--tekst2); font-size: 13px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.media { flex: 1; overflow: auto; padding: 12px; display: grid; grid-template-columns: repeat(auto-fill, minmax(130px, 1fr)); gap: 10px; align-content: start; }
.media .poz { border-radius: 10px; background: var(--pole); cursor: pointer; overflow: hidden; display: flex; flex-direction: column; }
.media .poz:hover { box-shadow: 0 0 0 2px var(--akcent); }
.media .poz .min { height: 96px; display: flex; align-items: center; justify-content: center; }
.media .poz .min img { width: 100%; height: 100%; object-fit: cover; filter: grayscale(1); }
.media .poz .min ha-icon { --mdc-icon-size: 40px; color: var(--tekst2); }
.media .poz span { font-size: 12.5px; padding: 5px 8px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

/* Węższe okno, telefon */
.karty { display: none; }
@container (max-width: 1180px) {
  .uklad { grid-template-columns: 236px minmax(0, 1fr) 300px; }
  .kafelek { font-size: 12px; padding: 6px; gap: 6px; }
  .kafelek ha-icon { --mdc-icon-size: 18px; }
  .dol { gap: 4px; padding: 5px 10px; }
  .dol .prz { padding: 0 8px; }
  #siatka span { display: none; }
  #pokaz span, .ekran { display: none; }
  #pokaz { padding: 0 11px; }
}
@container (max-width: 860px) {
  .gora { gap: 4px; padding: 0 8px; }
  .status { margin: 0 2px; }
  .status span { display: none; }
  .status.blad { position: absolute; z-index: 9; left: 8px; right: 8px; top: calc(100% + 6px); margin: 0; padding: 9px 12px; border-radius: 10px; background: var(--karta); box-shadow: var(--cien); }
  .status.blad span { display: inline; }
  .uklad { display: flex; flex-direction: column; }
  .kafelek { font-size: 13px; padding: 6px 8px; gap: 9px; }
  .srodek { flex: none; }
  .strony { padding: 10px 12px 6px; }
  .str { width: 84px; } .str .min { width: 72px; height: 54px; }
  .obszar { padding: 8px; } .obudowa { padding: 6px; border-radius: 10px; }
  .dol { min-height: 40px; padding: 3px 10px; }
  .prz span { display: none; }
  .kolumna { display: none; order: 2; flex: 1; min-height: 0; border: 0 !important; border-top: 1px solid var(--linia) !important; }
  .uklad[data-karta=lewa] #lewa, .uklad[data-karta=prawa] #prawa { display: block; }
  .karty { display: flex; flex: none; background: var(--karta); border-top: 1px solid var(--linia); padding-bottom: env(safe-area-inset-bottom); }
  .karty button { flex: 1; height: 54px; display: grid; place-items: center; align-content: center; gap: 2px; font-size: 12px; color: var(--tekst2); }
  .karty button.akt { color: var(--akcent-tekst); }
}
@media (prefers-reduced-motion: reduce) { * { transition: none !important; } }
`;

class SihPanelEditor extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._zoomWybor = "auto";
    this._zoom = 2;
    this._krok = 4;
    this._ramki = true;
    this._strony = [];
    this._i = 0;
    this._sel = null;
    this._dirty = false;
    this._hist = [];
    this._fut = [];
    this._seq = 0;
    this._siatka = false;
    this._min = new Map();      // miniatury stron: id → {klucz, src}
    this._otwarte = { dane: true, wyglad: true, stan: true, wykres: true, strona: true, kiedy: true };
  }

  set hass(h) {
    const pierwszy = !this._hass;
    this._hass = h;
    if (this._menu) this._menu.hass = h;
    if (pierwszy) this._start();
  }
  get hass() { return this._hass; }
  set narrow(v) { this._narrow = v; if (this._menu) this._menu.narrow = v; }
  set panel(_p) {}
  set route(_r) {}

  connectedCallback() {
    this._bu = (e) => { if (this._dirty) { e.preventDefault(); e.returnValue = ""; } };
    this._rozmiarOkna = () => this._wysokosc();
    window.addEventListener("beforeunload", this._bu);
    window.addEventListener("resize", this._rozmiarOkna);
    this._wysokosc();
  }
  disconnectedCallback() {
    window.removeEventListener("beforeunload", this._bu);
    window.removeEventListener("resize", this._rozmiarOkna);
  }

  // ── Start ────────────────────────────────────────────────────────────────
  async _start() {
    this._szkielet();
    try {
      const { panele } = await this._ws({ type: "sih_panel/lista" });
      this._panele = panele;
      if (!panele.length) { this._status("Brak skonfigurowanych paneli SIH Note", true); return; }
      this._rysujWyborPanelu();
      await this._wczytaj(panele[0].entry_id);
    } catch (e) { this._status(this._blad(e), true); }
  }

  async _wczytaj(entryId) {
    this._entry = entryId;
    const r = await this._ws({ type: "sih_panel/strony", entry_id: entryId });
    this._meta = r;
    this._strony = r.strony;
    this._naPanelu = r.biezaca;
    this._i = Math.max(0, this._strony.findIndex((s) => s.id === r.biezaca));
    this._sel = null; this._hist = []; this._fut = []; this._min.clear(); this._ustawDirty(false);
    this._rysujWszystko();
  }

  _ws(msg) { return this._hass.callWS(msg); }
  _blad(e) { return e?.message || e?.code || String(e); }

  get _strona() { return this._strony[this._i]; }
  get _el() { return this._strona?.elementy?.find((e) => e.id === this._sel) || null; }
  _wart(el, pole) {
    if (pole === "kierunek" && el.typ === "linia" && !el.kierunek) return el.w >= el.h ? "poziomo" : "pionowo";
    return el[pole] !== undefined ? el[pole] : this._meta.domyslne[el.typ]?.[pole];
  }

  // ── Szkielet ─────────────────────────────────────────────────────────────
  _szkielet() {
    const r = this.shadowRoot;
    r.innerHTML = `<style>${CSS}</style><div class="calosc">
      <header class="gora">
        <span id="menu"></span>
        <h1>SIH Note</h1>
        <span id="wyborPanelu"></span>
        <span class="odstep"></span>
        <span class="status" id="status" role="status"></span>
        <button class="ib" id="cofnij" title="Cofnij (Ctrl+Z)" aria-label="Cofnij">${ik("undo")}</button>
        <button class="ib" id="ponow" title="Ponów (Ctrl+Y)" aria-label="Ponów">${ik("redo")}</button>
        <button class="btn" id="pokaz" title="Zapisz i przełącz panel na tę stronę" aria-label="Pokaż na panelu">${ik("monitor-share")}<span>Pokaż na panelu</span></button>
        <button class="btn glowny" id="zapisz" title="Zapisz (Ctrl+S)">Zapisz</button>
      </header>
      <main class="uklad" data-karta="prawa">
        <aside class="kolumna" id="lewa"></aside>
        <section class="srodek">
          <nav class="strony" id="strony"></nav>
          <div class="obszar" id="obszar"><div class="obudowa">
            <div class="scena" id="scena" tabindex="0"><img id="podglad" alt=""><div class="nakladka" id="nakladka"></div></div></div></div>
          <div class="dol" id="dol"></div>
        </section>
        <aside class="kolumna" id="prawa"></aside>
      </main>
      <nav class="karty"><button data-karta="lewa">${ik("shape-outline")}Elementy</button><button data-karta="prawa">${ik("tune-variant")}Ustawienia</button></nav>
      </div>`;
    if (customElements.get("ha-menu-button")) {
      this._menu = document.createElement("ha-menu-button");
      this._menu.hass = this._hass;
      this._menu.narrow = this._narrow;
      r.getElementById("menu").appendChild(this._menu);
    }
    const $ = (id) => r.getElementById(id);
    $("zapisz").addEventListener("click", () => this._zapisz());
    $("pokaz").addEventListener("click", () => this._pokazNaPanelu());
    $("cofnij").addEventListener("click", () => this._cofnij());
    $("ponow").addEventListener("click", () => this._ponow());
    r.querySelectorAll(".karty button").forEach((b) => b.addEventListener("click", () => this._pokazKarte(b.dataset.karta)));
    this._pokazKarte("prawa");
    this._podpnijScene();
    r.addEventListener("keydown", (e) => this._klawisz(e));
    // Lista encji zamyka się po kliknięciu obok
    r.addEventListener("pointerdown", (e) => {
      if (this._wybor && !e.composedPath().some((x) => x === this._wybor || x.dataset?.encja !== undefined)) this._zamknijWybor();
    });
    // „Dopasuj”: cały ekran mieści się w środkowej kolumnie
    new ResizeObserver(() => { if (this._zoomWybor === "auto" && this._meta) this._rysujScene(); }).observe($("obszar"));
    this._wysokosc();
  }

  // HA nie narzuca panelowi wysokości – bez tego edytor przewijałby się w całości
  _wysokosc() {
    const gora = Math.max(0, this.getBoundingClientRect().top);
    this.style.height = gora < 200 ? `${window.innerHeight - gora}px` : "";
  }

  // Na telefonie pod ekranem jest jedna kolumna naraz
  _pokazKarte(k) {
    const r = this.shadowRoot;
    r.querySelector(".uklad").dataset.karta = k;
    r.querySelectorAll(".karty button").forEach((b) => b.classList.toggle("akt", b.dataset.karta === k));
  }

  _status(t, blad = false) {
    const s = this.shadowRoot.getElementById("status");
    if (!s) return;
    s.innerHTML = `<span>${esc(t)}</span>`;
    s.title = t;
    s.classList.toggle("blad", blad);
    s.classList.toggle("zmiany", !blad && this._dirty);
  }

  _ustawDirty(v) {
    this._dirty = v;
    this._status(v ? "Niezapisane zmiany" : "Zapisano");
    const r = this.shadowRoot;
    r.getElementById("cofnij").disabled = !this._hist.length;
    r.getElementById("ponow").disabled = !this._fut.length;
  }

  _rysujWyborPanelu() {
    const box = this.shadowRoot.getElementById("wyborPanelu");
    if (this._panele.length < 2) { box.innerHTML = ""; return; }
    box.innerHTML = `<select aria-label="Panel">${this._panele.map((p) => `<option value="${esc(p.entry_id)}">${esc(p.tytul)}</option>`).join("")}</select>`;
    box.querySelector("select").addEventListener("change", async (e) => {
      if (this._dirty && !confirm("Porzucić niezapisane zmiany?")) { e.target.value = this._entry; return; }
      await this._wczytaj(e.target.value);
    });
  }

  _rysujWszystko() {
    this._rysujLewa();
    this._rysujStrony();
    this._rysujDol();
    this._rysujScene();
    this._rysujPrawa();
    this._podglad(true);
  }

  // ── Lewa kolumna: elementy do dodania ────────────────────────────────────
  _rysujLewa() {
    const lewa = this.shadowRoot.getElementById("lewa");
    const wbud = this._strona?.typ === "wbudowana";
    lewa.innerHTML = (wbud ? `<p class="info">Ta strona jest wbudowana i nie ma elementów do edycji.</p>` : "")
      + GRUPY.map(([grupa, typy]) => `<h2>${grupa}</h2><div class="paleta">${typy.map((t) =>
        `<button class="kafelek" draggable="${!wbud}" ${wbud ? "disabled" : ""} data-typ="${t}" title="Przeciągnij na ekran albo kliknij">${ik(TYPY[t][1])}${esc(TYPY[t][0])}</button>`).join("")}</div>`).join("");
    lewa.querySelectorAll(".kafelek").forEach((k) => {
      k.addEventListener("dragstart", (e) => e.dataTransfer.setData("text/plain", JSON.stringify({ typ: k.dataset.typ })));
      k.addEventListener("click", () => this._dodaj({ typ: k.dataset.typ }));
    });
  }

  // ── Encje: lista z nazwą, pokojem i stanem ───────────────────────────────
  _obszarEncji(id) {
    const wpis = this._hass.entities?.[id];
    const obszar = wpis && (wpis.area_id || this._hass.devices?.[wpis.device_id]?.area_id);
    return this._hass.areas?.[obszar]?.name || "";
  }

  _stanEncji(st) {
    if (MA_ODJAZDY(st)) return `odjazdy: ${st.attributes.departures.length}`;   // zamiast daty w zapisie technicznym
    try {
      if (this._hass.formatEntityState) return this._hass.formatEntityState(st);
    } catch (_e) { /* starszy HA – stan surowy */ }
    return `${st.state} ${st.attributes.unit_of_measurement || ""}`.trim();
  }

  // Jest tylko jeden przystanek w HA – od razu trafia do nowego elementu
  _jedynyPrzystanek(el) {
    const jest = Object.values(this._hass.states).filter(MA_ODJAZDY);
    if (el.typ === "odjazdy" && !el.encja && jest.length === 1) el.encja = jest[0].entity_id;
  }

  _ikonaEncji(id) {
    return this._hass.states[id]?.attributes.icon || "mdi:" + (IKONY_DOMEN[id.split(".")[0]] || "eye-outline");
  }

  _przyciskEncji(id, dom, puste, atrybuty) {
    const st = this._hass.states[id];
    return `<button type="button" class="encja" data-encja data-dom="${esc(dom || "")}" data-puste="${esc(puste)}" ${atrybuty}>
      ${id ? ik(this._ikonaEncji(id)) : ik("magnify")}
      <div>${id ? `${esc(st?.attributes.friendly_name || id)}<small class="${st ? "" : "blad"}">${st ? esc(`${this._stanEncji(st)} · ${id}`) : "nie ma takiej encji"}</small>` : `<span class="pusta">${esc(puste)}</span>`}</div>
      ${ik("chevron-down")}</button>`;
  }

  _zamknijWybor() {
    this._wybor?.remove();
    this._wybor = null;
  }

  // Lista encji przy przycisku; wybrana trafia do gotowe(id), "" = bez encji
  _wybierzEncje(przycisk, wybrana, gotowe) {
    this._zamknijWybor();
    const { dom, puste } = przycisk.dataset;
    const wszystkie = Object.values(this._hass.states).filter((s) => !dom || (dom === "odjazdy" ? MA_ODJAZDY(s) : s.entity_id.startsWith(dom + ".")))
      .map((s) => ({ id: s.entity_id, nazwa: String(s.attributes.friendly_name || s.entity_id), obszar: this._obszarEncji(s.entity_id) }))
      .sort((a, b) => a.nazwa.localeCompare(b.nazwa, "pl"));
    const okno = document.createElement("div");
    okno.className = "wybor";
    okno.innerHTML = `<label class="szukaj">${ik("magnify")}<input type="text" placeholder="Szukaj po nazwie, pokoju lub ID" autocomplete="off" spellcheck="false"></label><div class="lista"></div>`;
    this.shadowRoot.appendChild(okno);
    this._wybor = okno;
    const lista = okno.querySelector(".lista"), inp = okno.querySelector("input");
    let kursor = 0;
    const przesun = (i) => {
      const poz = lista.querySelectorAll("button");
      if (!poz.length) return;
      kursor = Math.min(Math.max(i, 0), poz.length - 1);
      poz.forEach((b, n) => b.classList.toggle("kursor", n === kursor));
      poz[kursor].scrollIntoView({ block: "nearest" });
    };
    const rysuj = () => {
      const slowa = inp.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
      const pasuje = wszystkie.filter((e) => { const t = `${e.nazwa} ${e.obszar} ${e.id}`.toLowerCase(); return slowa.every((s) => t.includes(s)); });
      const poz = (id, ikona, nazwa, opis, stan) => `<button type="button" data-id="${esc(id)}" class="${id === wybrana ? "wybrana" : ""}">${ik(ikona)}<div><span class="n">${esc(nazwa)}</span>${opis ? `<small title="${esc(opis)}">${esc(opis)}</small>` : ""}</div><span class="st">${esc(stan)}</span></button>`;
      lista.innerHTML = (slowa.length ? "" : poz("", "close", puste, "", ""))
        + pasuje.slice(0, 100).map((e) => poz(e.id, this._ikonaEncji(e.id), e.nazwa, [e.obszar, e.id].filter(Boolean).join(" · "), this._stanEncji(this._hass.states[e.id]))).join("")
        + (pasuje.length > 100 ? `<p>Jest jeszcze ${pasuje.length - 100}. Wpisz więcej, żeby zawęzić listę.</p>` : "")
        + (pasuje.length ? "" : `<p>${dom === "odjazdy" && !wszystkie.length ? "Nie ma encji z odjazdami. Dodaj w HA integrację Polish Transport i przystanek." : "Nie ma takiej encji. Sprawdź pisownię albo szukaj po pokoju."}</p>`);
      const i = slowa.length ? 0 : Math.max(0, [...lista.querySelectorAll("button")].findIndex((b) => b.dataset.id === wybrana));
      przesun(i);
    };
    const wybierz = (b) => { this._zamknijWybor(); if (b.dataset.id !== wybrana) gotowe(b.dataset.id); };
    lista.addEventListener("click", (e) => { const b = e.target.closest("button"); if (b) wybierz(b); });
    lista.addEventListener("pointermove", (e) => {
      const b = e.target.closest("button");
      if (b && !b.classList.contains("kursor")) { lista.querySelector(".kursor")?.classList.remove("kursor"); b.classList.add("kursor"); kursor = [...lista.querySelectorAll("button")].indexOf(b); }
    });
    inp.addEventListener("input", rysuj);
    okno.addEventListener("keydown", (e) => {
      e.stopPropagation();   // strzałki i Delete nie ruszają elementu na ekranie
      if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); przesun(kursor + (e.key === "ArrowDown" ? 1 : -1)); }
      else if (e.key === "Enter") { e.preventDefault(); const b = lista.querySelector(".kursor"); if (b) wybierz(b); }
      else if (e.key === "Escape" || e.key === "Tab") { this._zamknijWybor(); przycisk.focus(); }
    });
    rysuj();
    // Pod przyciskiem, a gdy brak miejsca – nad nim albo przy dolnej krawędzi
    const h = this.getBoundingClientRect(), p = przycisk.getBoundingClientRect(), wys = okno.offsetHeight, szer = okno.offsetWidth;
    const pod = p.bottom - h.top + 6, nad = p.top - h.top - wys - 6;
    okno.style.left = `${Math.max(12, Math.min(h.width - szer - 12, p.right - h.left - szer))}px`;
    okno.style.top = `${pod + wys <= h.height - 12 ? pod : nad >= 12 ? nad : Math.max(12, h.height - wys - 12)}px`;
    inp.focus();
  }

  // ── Strony: miniatury nad ekranem ────────────────────────────────────────
  _rysujStrony() {
    const box = this.shadowRoot.getElementById("strony");
    const przewin = box.scrollLeft;
    const opcje = [["pusta", "Pusta strona"], ["pulpit", "Szablon: pulpit"], ["pogoda", "Szablon: pogoda na całą stronę"], ["kalendarz", "Szablon: miesiąc z wydarzeniami"], ["odjazdy", "Szablon: odjazdy z przystanku"],
      ...this._meta.wbudowane.map((w) => [w.klucz, "Wbudowana: " + w.nazwa])];
    box.innerHTML = this._strony.map((s, i) => {
      const opis = [s.nazwa, s.id === this._naPanelu && "teraz na panelu", s.domyslna && "strona domyślna", s.aktywna === false && "wyłączona, przycisk ją pomija"].filter(Boolean).join(", ");
      return `<button class="str ${i === this._i ? "akt" : ""} ${s.aktywna === false ? "wyl" : ""}" data-i="${i}" draggable="true" title="${esc(opis)}" ${i === this._i ? 'aria-current="page"' : ""}>
        <div class="min"><img data-min="${esc(s.id)}" alt="" draggable="false" src="${this._min.get(s.id)?.src || PUSTY_OBRAZ}"></div>
        <div class="nz">${s.id === this._naPanelu ? '<span class="teraz"></span>' : ""}${s.domyslna ? ik("home") : ""}${s.aktywna === false ? ik("eye-off-outline") : ""}<span class="n">${esc(s.nazwa)}</span></div></button>`;
    }).join("") + `<div class="str nowa"><div class="min">${ik("plus")}</div><div class="nz">Dodaj stronę</div>
      <select id="nowa" aria-label="Dodaj stronę" title="Dodaj stronę"><option value="">Dodaj stronę…</option>${opcje.map(([v, n]) => `<option value="${esc(v)}">${esc(n)}</option>`).join("")}</select></div>`;
    box.scrollLeft = przewin;
    box.querySelector(".akt")?.scrollIntoView({ block: "nearest", inline: "nearest" });
    box.querySelectorAll("[data-i]").forEach((b) => {
      const i = Number(b.dataset.i);
      b.addEventListener("click", () => { this._i = i; this._sel = null; this._rysujWszystko(); });
      b.addEventListener("dragstart", (e) => { this._ciagStr = i; e.dataTransfer.effectAllowed = "move"; e.dataTransfer.setData(TYP_STRONY, String(i)); });
      b.addEventListener("dragend", () => { this._ciagStr = null; });
      b.addEventListener("dragover", (e) => { if (this._ciagStr != null && this._ciagStr !== i) { e.preventDefault(); b.classList.add("cel"); } });
      b.addEventListener("dragleave", () => b.classList.remove("cel"));
      b.addEventListener("drop", (e) => { e.preventDefault(); if (this._ciagStr != null) this._przesunStrone(this._ciagStr, i); });
    });
    box.querySelector("#nowa").addEventListener("change", async (e) => {
      const szablon = e.target.value;
      e.target.value = "";
      if (!szablon) return;
      try {
        const { strona } = await this._ws({ type: "sih_panel/szablon", entry_id: this._entry, szablon });
        strona.elementy.forEach((x) => this._jedynyPrzystanek(x));
        this._zmiana(() => { this._strony.push(strona); this._i = this._strony.length - 1; this._sel = null; }, true);
        // Strona z jednego elementu: od razu jego ustawienia, a dla kalendarza wybór encji
        if (strona.elementy.length === 1) {
          this._sel = strona.elementy[0].id;
          this._rysujScene(); this._rysujPrawa();
          this._pokazKarte("prawa");
          if (["kalendarz", "odjazdy"].includes(strona.elementy[0].typ) && !strona.elementy[0].encja) this.shadowRoot.querySelector('#prawa .encja[data-pole="encja"]')?.click();
        }
      } catch (err) { this._status(this._blad(err), true); }
    });
    this._odswiezMiniatury();
  }

  _ustawMiniature(id, klucz, png) {
    const src = "data:image/png;base64," + png;
    this._min.set(id, { klucz, src });
    this.shadowRoot.querySelectorAll("[data-min]").forEach((m) => { if (m.dataset.min === id) m.src = src; });
  }

  // Miniatury pozostałych stron, po kolei; bieżącą daje główny podgląd
  async _odswiezMiniatury() {
    const nr = this._nrMin = (this._nrMin || 0) + 1;
    for (const s of [...this._strony]) {
      const klucz = JSON.stringify(s);
      if (s === this._strona || this._min.get(s.id)?.klucz === klucz) continue;
      try {
        const { png } = await this._ws({ type: "sih_panel/podglad", entry_id: this._entry, strona: s, pozycja: this._pozycja(s) });
        if (nr !== this._nrMin) return;
        this._ustawMiniature(s.id, klucz, png);
      } catch (_e) {
        if (nr !== this._nrMin) return;   // bez miniatury strona dalej działa
      }
    }
  }

  _duplikujStrone() {
    const s = this._strona;
    this._zmiana(() => {
      const kopia = klon(s);
      kopia.id = losoweId("s");
      kopia.nazwa = (s.nazwa + " (kopia)").slice(0, 60);
      (kopia.elementy || []).forEach((el) => { el.id = losoweId("e"); });
      delete kopia.domyslna;   // domyślna może być tylko jedna
      this._strony.splice(this._i + 1, 0, kopia);
      this._i += 1; this._sel = null;
    }, true);
  }

  _usunStrone() {
    if (this._strony.length < 2 || !confirm(`Usunąć stronę „${this._strona.nazwa}”?`)) return;
    this._zmiana(() => { this._strony.splice(this._i, 1); this._i = Math.max(0, this._i - 1); this._sel = null; }, true);
  }

  _przesunStrone(z, na) {
    if (z === na || na < 0 || na >= this._strony.length) return;
    this._zmiana(() => {
      const biezaca = this._strona;
      const [s] = this._strony.splice(z, 1);
      this._strony.splice(na, 0, s);
      this._i = this._strony.indexOf(biezaca);
    }, true);
  }

  // ── Pasek pod ekranem: ramki, siatka, powiększenie ───────────────────────
  _rysujDol() {
    const box = this.shadowRoot.getElementById("dol");
    box.innerHTML = `
      <button class="prz" id="ramki" title="Ramki elementów">${ik("vector-square")}<span>Ramki</span></button>
      <button class="prz" id="siatka" title="Pokaż siatkę">${ik("grid")}<span>Siatka</span></button>
      <select id="krok" title="Co ile pikseli przeskakuje przeciągany element" aria-label="Krok siatki">${[1, 2, 4, 8].map((k) => `<option value="${k}" ${k === this._krok ? "selected" : ""}>${k} px</option>`).join("")}</select>
      <span class="odstep"></span>
      <span class="ekran">${this._meta.rozmiar[0]} × ${this._meta.rozmiar[1]}, <span id="tryb"></span></span>
      <button class="ib" id="mniej" title="Pomniejsz" aria-label="Pomniejsz">${ik("magnify-minus-outline")}</button>
      <span id="skala"></span>
      <button class="ib" id="wiecej" title="Powiększ" aria-label="Powiększ">${ik("magnify-plus-outline")}</button>
      <button class="prz" id="dopasuj" title="Cały ekran bez przewijania">${ik("fit-to-screen-outline")}<span>Dopasuj</span></button>`;
    const $ = (id) => box.querySelector("#" + id);
    const skala = (o) => { this._zoomWybor = Math.min(4, Math.max(0.5, Math.round((this._zoom + o) * 4) / 4)); this._rysujScene(); };
    $("ramki").addEventListener("click", () => { this._ramki = !this._ramki; this._rysujScene(); });
    $("siatka").addEventListener("click", () => { this._siatka = !this._siatka; this._rysujScene(); });
    $("krok").addEventListener("change", (e) => { this._krok = Number(e.target.value); this._rysujScene(); });
    $("mniej").addEventListener("click", () => skala(-0.25));
    $("wiecej").addEventListener("click", () => skala(0.25));
    $("dopasuj").addEventListener("click", () => { this._zoomWybor = "auto"; this._rysujScene(); });
  }

  // ── Scena: ramki elementów nad podglądem ─────────────────────────────────
  _rysujScene() {
    const r = this.shadowRoot, $ = (id) => r.getElementById(id);
    const [W, H] = this._meta.rozmiar;
    const waski = this.clientWidth <= 860;
    if (this._zoomWybor === "auto") {
      const o = $("obszar"), margines = waski ? 30 : 54;
      const pasuje = waski ? (o.clientWidth - margines) / W : Math.min((o.clientWidth - margines) / W, (o.clientHeight - margines) / H);
      // Na komputerze skok co 0,25 – piksele e-papieru zostają równe
      this._zoom = Math.min(4, Math.max(0.5, waski ? pasuje : Math.floor(pasuje * 4) / 4));
    } else {
      this._zoom = this._zoomWybor;
    }
    $("tryb").textContent = this._strona?.elementy?.some((e) => e.typ === "zdjecie") ? "4 odcienie szarości" : "czarno-biały";
    $("skala").textContent = Math.round(this._zoom * 100) + "%";
    for (const [id, stan] of [["ramki", this._ramki], ["siatka", this._siatka], ["dopasuj", this._zoomWybor === "auto"]]) {
      $(id).classList.toggle("akt", stan);
      $(id).setAttribute("aria-pressed", String(stan));
    }
    const scena = $("scena");
    scena.style.width = W * this._zoom + "px";
    scena.style.height = H * this._zoom + "px";
    scena.style.setProperty("--oczko", (this._krok < 4 ? 4 : this._krok) * this._zoom + "px");
    scena.classList.toggle("siatka", this._siatka);
    const nak = $("nakladka");
    const s = this._strona;
    if (!s || s.typ === "wbudowana") { nak.innerHTML = ""; return; }
    nak.innerHTML = s.elementy.map((el) => `<div class="el ${el.id === this._sel ? "zazn" : ""} ${this._ramki ? "" : "bez-ramek"}" data-id="${el.id}"
        title="${esc(TYPY[el.typ]?.[0] || el.typ)}${el.encja ? ": " + esc(this._hass.states[el.encja]?.attributes.friendly_name || el.encja) : ""}">${el.id === this._sel ? '<div class="uchwyt"></div>' : ""}</div>`).join("")
      || `<div class="pusto">Pusta strona.<br>Przeciągnij tu element albo kliknij go na liście.</div>`;
    s.elementy.forEach((el) => this._ustawRamke(el));
  }

  _ustawRamke(el) {
    const d = this.shadowRoot.querySelector(`.el[data-id="${el.id}"]`);
    if (!d) return;
    const z = this._zoom;
    // Cienkie elementy (linie) dostają szerszą strefę chwytania
    const w = Math.max(el.w * z, 8), h = Math.max(el.h * z, 8);
    d.style.left = el.x * z - (w - el.w * z) / 2 + "px";
    d.style.top = el.y * z - (h - el.h * z) / 2 + "px";
    d.style.width = w + "px";
    d.style.height = h + "px";
  }

  _podpnijScene() {
    const r = this.shadowRoot;
    const scena = r.getElementById("scena");
    const nak = r.getElementById("nakladka");

    scena.addEventListener("dragover", (e) => {
      if (this._strona?.typ === "wbudowana" || e.dataTransfer.types.includes(TYP_STRONY)) return;
      e.preventDefault(); e.dataTransfer.dropEffect = "copy"; scena.classList.add("upuszczanie");
    });
    scena.addEventListener("dragleave", () => scena.classList.remove("upuszczanie"));
    scena.addEventListener("drop", (e) => {
      e.preventDefault(); scena.classList.remove("upuszczanie");
      let dane;
      try { dane = JSON.parse(e.dataTransfer.getData("text/plain")); } catch { return; }
      const b = scena.getBoundingClientRect();
      this._dodaj(dane, (e.clientX - b.left) / this._zoom, (e.clientY - b.top) / this._zoom);
    });

    nak.addEventListener("pointerdown", (e) => {
      if (e.button !== 0) return;
      scena.focus();
      const ramka = e.target.closest(".el");
      if (!ramka) { if (this._sel) { this._sel = null; this._rysujScene(); this._rysujPrawa(); } return; }
      const el = this._strona.elementy.find((x) => x.id === ramka.dataset.id);
      if (!el) return;
      if (this._sel !== el.id) { this._sel = el.id; this._rysujScene(); this._rysujPrawa(); }
      this._pokazKarte("prawa");
      this._ciag = {
        tryb: e.target.classList.contains("uchwyt") ? "rozmiar" : "ruch",
        el, sx: e.clientX, sy: e.clientY, ox: el.x, oy: el.y, ow: el.w, oh: el.h,
        przed: JSON.stringify(this._strony), ruszony: false,
      };
      nak.setPointerCapture(e.pointerId);
      e.preventDefault();
    });
    nak.addEventListener("pointermove", (e) => {
      const c = this._ciag;
      if (!c) return;
      const [W, H] = this._meta.rozmiar;
      const dx = (e.clientX - c.sx) / this._zoom, dy = (e.clientY - c.sy) / this._zoom;
      if (!c.ruszony && Math.abs(dx) < 1 && Math.abs(dy) < 1) return;
      c.ruszony = true;
      const k = this._krok, sn = (v) => Math.round(v / k) * k;
      if (c.tryb === "ruch") {
        c.el.x = Math.min(Math.max(sn(c.ox + dx), 0), Math.max(0, W - c.el.w));
        c.el.y = Math.min(Math.max(sn(c.oy + dy), 0), Math.max(0, H - c.el.h));
      } else {
        c.el.w = Math.min(Math.max(sn(c.ow + dx), 1), W - c.el.x);
        c.el.h = Math.min(Math.max(sn(c.oh + dy), 1), H - c.el.y);
      }
      this._ustawRamke(c.el);
      this._odswiezPolaPolozenia();
    });
    const koniec = () => {
      const c = this._ciag;
      this._ciag = null;
      if (!c || !c.ruszony) return;
      this._hist.push(c.przed); this._fut = [];
      this._ustawDirty(true);
      this._podglad();
    };
    nak.addEventListener("pointerup", koniec);
    nak.addEventListener("pointercancel", koniec);
  }

  // ── Dodawanie elementów ──────────────────────────────────────────────────
  _dodaj(dane, px, py) {
    const s = this._strona;
    if (!s || s.typ === "wbudowana") return;
    const wariant = WARIANTY[dane.typ], typ = wariant?.typ || dane.typ;
    if (!this._meta.domyslne[typ]) return;
    const dom = { ...this._meta.domyslne[typ], ...wariant };
    const [W, H] = this._meta.rozmiar;
    const k = this._krok, sn = (v) => Math.round(v / k) * k;
    const w = dom.w, h = dom.h;
    const x = Math.min(Math.max(sn((px ?? W / 2) - w / 2), 0), Math.max(0, W - w));
    const y = Math.min(Math.max(sn((py ?? H / 2) - h / 2), 0), Math.max(0, H - h));
    const el = { ...klon(dom), id: losoweId("e"), typ };
    el.x = x; el.y = y;
    this._jedynyPrzystanek(el);
    this._zmiana(() => { s.elementy.push(el); this._sel = el.id; });
    this._pokazKarte("prawa");
    if (WYMAGA_ENCJI.includes(typ) && !el.encja) this.shadowRoot.querySelector('#prawa .encja[data-pole="encja"]')?.click();
  }

  // ── Zmiany z historią ────────────────────────────────────────────────────
  _zmiana(fn, calosc = false) {
    this._hist.push(JSON.stringify(this._strony));
    if (this._hist.length > 100) this._hist.shift();
    this._fut = [];
    fn();
    this._ustawDirty(true);
    if (calosc) this._rysujWszystko();
    else { this._rysujScene(); this._rysujPrawa(); this._podglad(); }
  }

  _cofnij() {
    if (!this._hist.length) return;
    this._fut.push(JSON.stringify(this._strony));
    this._strony = JSON.parse(this._hist.pop());
    this._po_historii();
  }
  _ponow() {
    if (!this._fut.length) return;
    this._hist.push(JSON.stringify(this._strony));
    this._strony = JSON.parse(this._fut.pop());
    this._po_historii();
  }
  _po_historii() {
    this._i = Math.min(this._i, this._strony.length - 1);
    if (!this._el) this._sel = null;
    this._ustawDirty(true);
    this._rysujWszystko();
  }

  _klawisz(e) {
    const cel = e.composedPath()[0];
    const ctrl = e.ctrlKey || e.metaKey;
    if (ctrl && e.key.toLowerCase() === "s") { e.preventDefault(); this._zapisz(); return; }
    // W polach działają zwykłe klawisze; przełączniki i przyciski wyboru nie blokują skrótów z Ctrl
    if (cel && ["INPUT", "SELECT", "TEXTAREA"].includes(cel.tagName) && !(ctrl && ["checkbox", "radio"].includes(cel.type))) return;
    if (ctrl && e.key.toLowerCase() === "z") { e.preventDefault(); e.shiftKey ? this._ponow() : this._cofnij(); return; }
    if (ctrl && e.key.toLowerCase() === "y") { e.preventDefault(); this._ponow(); return; }
    const el = this._el;
    if (!el) return;
    if (ctrl && e.key.toLowerCase() === "d") { e.preventDefault(); this._duplikuj(); return; }
    if (e.key === "Delete" || e.key === "Backspace") { e.preventDefault(); this._usunElement(); return; }
    if (e.key === "Escape") { this._sel = null; this._rysujScene(); this._rysujPrawa(); return; }
    const kier = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key];
    if (kier) {
      e.preventDefault();
      const o = e.shiftKey ? 10 : 1;
      this._zmiana(() => { el.x += kier[0] * o; el.y += kier[1] * o; });
    }
  }

  _duplikuj() {
    const el = this._el;
    if (!el) return;
    const kopia = { ...klon(el), id: losoweId("e"), x: el.x + 8, y: el.y + 8 };
    this._zmiana(() => { this._strona.elementy.push(kopia); this._sel = kopia.id; });
  }
  _usunElement() {
    const s = this._strona;
    this._zmiana(() => { s.elementy = s.elementy.filter((x) => x.id !== this._sel); this._sel = null; });
  }
  _kolejnosc(gora) {
    const s = this._strona, el = this._el;
    this._zmiana(() => {
      s.elementy = s.elementy.filter((x) => x.id !== el.id);
      gora ? s.elementy.push(el) : s.elementy.unshift(el);
    });
  }

  // ── Prawa kolumna: ustawienia strony albo elementu ───────────────────────
  _sekcja(klucz, tytul, tresc, skrot = "", wymus = false) {
    if (!tresc) return "";
    return `<details data-sekcja="${klucz}" ${wymus || this._otwarte[klucz] ? "open" : ""}><summary>${ik("chevron-right")}${tytul}${skrot ? `<em>${esc(skrot)}</em>` : ""}</summary><div class="wnetrze">${tresc}</div></details>`;
  }

  _rysujPrawa() {
    const prawa = this.shadowRoot.getElementById("prawa");
    const s = this._strona, el = this._el;
    this._zamknijWybor();
    if (!s) { prawa.innerHTML = ""; return; }
    // Nowo zaznaczony element zaczyna od góry, ten sam zostaje przewinięty tam, gdzie był
    const co = el ? el.id : s.id, przewin = this._prawaCo === co ? prawa.scrollTop : 0;
    this._prawaCo = co;
    if (el) this._ustawieniaElementu(prawa, el); else this._ustawieniaStrony(prawa, s);
    prawa.querySelectorAll("details").forEach((d) => d.querySelector("summary").addEventListener("click", () => { this._otwarte[d.dataset.sekcja] = !d.open; }));
    prawa.scrollTop = przewin;
  }

  _ustawieniaElementu(prawa, el) {
    const w = this._wart.bind(this);
    const widoczne = (lista) => lista.filter(([, , , war]) => !war || war(el, w));
    const pola = widoczne(POLA[el.typ] || []);
    const grupa = (nazwa) => this._polaHtml(el, pola.filter(([p]) => sekcjaPola(p) === nazwa));
    const [nazwa, ikona] = TYPY[el.typ === "encja" && w(el, "styl") === "przycisk" ? "przycisk" : el.typ] || [el.typ, "mdi:help"];
    const encja = el.encja && (this._hass.states[el.encja]?.attributes.friendly_name || el.encja);
    const war = w(el, "pokaz_gdy") || "zawsze";
    prawa.innerHTML = `
      <div class="nag"><span class="znak">${ik(ikona)}</span><div><b>${esc(nazwa)}</b><small>${esc(encja || "Ustawienia elementu")}</small></div>
        <button class="ib" data-a="wroc" title="Wróć do ustawień strony (Esc)" aria-label="Wróć do ustawień strony">${ik("close")}</button></div>
      <div class="akcje">${[["dup", "Duplikuj (Ctrl+D)", "content-copy"], ["gora", "Na wierzch", "arrange-bring-to-front"], ["dol", "Pod spód", "arrange-send-to-back"], ["usun", "Usuń (Delete)", "delete-outline"]]
        .map(([a, t, i]) => `<button data-a="${a}" class="${a}" title="${t}" aria-label="${t}">${ik(i)}</button>`).join("")}</div>`
      + this._sekcja("dane", "Co pokazuje", grupa("dane"))
      + this._sekcja("filtry", "Które odjazdy", grupa("filtry"))
      + this._sekcja("wyglad", "Wygląd", grupa("wyglad"))
      + this._sekcja("stan", "Zależnie od stanu", grupa("stan"))
      + this._sekcja("wykres", "Wykres", grupa("wykres"))
      + this._sekcja("widocznosc", "Widoczność", this._polaHtml(el, widoczne(POLA_WIDOCZNOSC)), war === "zawsze" ? "zawsze" : "z warunkiem")
      + this._sekcja("polozenie", "Położenie i rozmiar", `<div class="siatka4">${["x", "y", "w", "h"].map((p) =>
        `<label class="pole"><span>${{ x: "X", y: "Y", w: "Szer.", h: "Wys." }[p]}</span><input type="number" data-poz="${p}" value="${el[p]}"></label>`).join("")}</div>`,
      this._opisPolozenia(el), !pola.length);
    prawa.querySelectorAll("button[data-a]").forEach((b) => b.addEventListener("click", () => {
      ({ dup: () => this._duplikuj(), gora: () => this._kolejnosc(true), dol: () => this._kolejnosc(false), usun: () => this._usunElement(),
        wroc: () => { this._sel = null; this._rysujScene(); this._rysujPrawa(); } })[b.dataset.a]();
    }));
    prawa.querySelectorAll("input[data-poz]").forEach((inp) => inp.addEventListener("change", () => {
      const v = Math.round(Number(inp.value));
      if (!Number.isFinite(v)) return;
      this._zmiana(() => { el[inp.dataset.poz] = ["w", "h"].includes(inp.dataset.poz) ? Math.max(1, v) : v; });
    }));
    prawa.querySelectorAll("[data-pole]").forEach((inp) => this._podepnijPole(el, inp));
    prawa.querySelectorAll("[data-zdj]").forEach((b) => b.addEventListener("click", () => {
      if (b.dataset.zdj === "wybierz") this._wybierzZdjecie(el);
      else b.parentElement.querySelector("input[type=file]").click();
    }));
    prawa.querySelectorAll(".zdj input[type=file]").forEach((f) => f.addEventListener("change", async () => {
      const plik = f.files[0];
      f.value = "";
      if (!plik) return;
      try { this._ustawZdjecie(el, await this._wgrajZdjecie(plik, FOLDER_ZDJEC)); } catch (e) { this._status("Nie wgrano zdjęcia: " + this._blad(e), true); }
    }));
    const min = prawa.querySelector(".zdjMin");
    if (min && el.zrodlo) this._miniatura(el.zrodlo).then((u) => { if (u) { min.src = u; min.hidden = false; } });
  }

  _ustawieniaStrony(prawa, s) {
    const opc = (lista, v) => lista.map(([k, n]) => `<option value="${esc(k)}" ${String(k) === String(v) ? "selected" : ""}>${esc(n)}</option>`).join("");
    const domyslny = this._meta.zmiana_co ? `co ${this._meta.zmiana_co} min` : "bez rotacji";
    const war = s.warunek || "zawsze", kal = war === "kalendarz", wbud = s.typ === "wbudowana";
    const przelacznik = (atr, wl, nazwa, opis) => `<label class="pole bool"><input type="checkbox" ${atr} ${wl ? "checked" : ""}><span>${nazwa}${opis ? `<small>${opis}</small>` : ""}</span></label>`;
    const kiedy = [war !== "zawsze" && "z warunkiem", (s.godz_od || s.godz_do) && `${s.godz_od || "0:00"}–${s.godz_do || "24:00"}`, s.czas_min && `${s.czas_min} min`].filter(Boolean).join(", ") || "zawsze";
    prawa.innerHTML = `
      <div class="nag"><span class="znak">${ik("dock-window")}</span><div><b>${esc(s.nazwa)}</b><small>${wbud ? "Strona wbudowana, rysuje ją integracja" : "Ustawienia strony"}</small></div></div>`
      + this._sekcja("strona", "Strona", `
        <label class="pole"><span>Nazwa</span><input type="text" id="nazwa" value="${esc(s.nazwa)}" maxlength="60"></label>
        ${przelacznik('id="aktywna"', s.aktywna !== false, "Przełączana przyciskiem", "wyłączona strona jest pomijana")}
        ${przelacznik('id="domyslna"', s.domyslna, "Strona domyślna", "wraca na nią przytrzymanie przycisku")}
        ${s.domyslna ? `<label class="pole"><span>Wracaj na nią bez dotykania przycisku</span><select id="powrot">${opc(POWROT, s.powrot_min || 0)}</select></label>` : ""}`)
      + this._sekcja("kiedy", "Kiedy pokazywać", `
        <label class="pole"><span>Czas w rotacji</span><select data-sp="czas_min" data-num="1">${opc(CZAS_STRONY.map(([k, n]) =>
          [k, k ? n : `${n}: ${domyslny}`]), s.czas_min || 0)}</select>
          <div class="pomoc">Domyślny czas ustawia encja „Zmiana strony co”.</div></label>
        <div class="pole"><span>Godziny (puste = całą dobę)</span><div class="siatka4" style="grid-template-columns:1fr 1fr">
          <input type="time" data-sp="godz_od" value="${esc(s.godz_od || "")}" aria-label="Od"><input type="time" data-sp="godz_do" value="${esc(s.godz_do || "")}" aria-label="Do"></div></div>
        <label class="pole"><span>Warunek</span><select data-sp="warunek">${opc(WARUNKI_STRONY, war)}</select></label>
        ${war === "zawsze" ? "" : `
        <div class="pole"><span>${kal ? "Kalendarz" : "Encja"}</span>${this._przyciskEncji(s.warunek_encja || "", kal ? "calendar" : "", kal ? "Wybierz kalendarz" : "Wybierz encję", 'id="warunek_encja"')}</div>
        ${kal ? `<label class="pole"><span>Kiedy</span><select data-sp="warunek_dzien">${opc(DZIEN_WARUNKU, s.warunek_dzien || "jutro")}</select></label>` : ""}
        <label class="pole"><span>${kal ? "Tytuł zawiera" : "Stan albo liczba"}</span><input type="text" data-sp="warunek_wartosc" value="${esc(s.warunek_wartosc || "")}"
          placeholder="${kal ? "opcjonalnie, np. plastik, papier" : "kilka stanów po przecinku"}"></label>`}
        ${przelacznik('data-sp="pomin_puste"', s.pomin_puste, "Pomiń, gdy nie ma co pokazać", "wszystkie elementy z warunkiem widoczności są ukryte")}
        ${przelacznik('data-sp="od_razu"', s.od_razu, "Pokaż od razu, gdy się pojawi", "raz, bez czekania na rotację")}
        <div class="pomoc">Strona bez spełnionego warunku jest pomijana w rotacji i przy dotknięciu przycisku.</div>`, kiedy)
      + this._sekcja("pomoc", "Skróty i wskazówki", `<div class="pomoc" style="margin:0">
        <b>Strzałki</b>: przesuń element o 1 px (z Shift o 10 px)<br><b>Delete</b>: usuń<br><b>Ctrl+D</b>: duplikuj<br>
        <b>Ctrl+Z, Ctrl+Y</b>: cofnij, ponów<br><b>Ctrl+S</b>: zapisz<br><b>Esc</b>: wróć do ustawień strony<br><br>
        Kolejność stron zmienisz też, przeciągając miniatury. Napisy 12, 16 i 21 px używają ostrej czcionki pikselowej, większe czcionki Nunito.
        Zmiany trafiają na panel po zapisaniu.</div>`)
      + `<div class="akcje dolne" style="padding-bottom:0">
        <button id="wlewo" title="Przesuń stronę wcześniej" ${this._i === 0 ? "disabled" : ""}>${ik("arrow-left")}Wcześniej</button>
        <button id="wprawo" title="Przesuń stronę dalej" ${this._i === this._strony.length - 1 ? "disabled" : ""}>Dalej${ik("arrow-right")}</button></div>
      <div class="akcje dolne"><button id="duplikuj">${ik("content-copy")}Duplikuj</button>
        <button id="usun" class="usun" ${this._strony.length < 2 ? "disabled" : ""}>${ik("delete-outline")}Usuń stronę</button></div>`;
    const $ = (id) => prawa.querySelector("#" + id);
    $("nazwa").addEventListener("change", (e) => this._zmiana(() => { s.nazwa = e.target.value.trim() || "Strona"; }, true));
    $("aktywna").addEventListener("change", (e) => this._zmiana(() => { s.aktywna = e.target.checked; }, true));
    $("domyslna").addEventListener("change", (e) => this._zmiana(() => {
      this._strony.forEach((x) => { x.domyslna = false; });
      s.domyslna = e.target.checked;
    }, true));
    $("powrot")?.addEventListener("change", (e) => this._zmiana(() => { s.powrot_min = Number(e.target.value); }, true));
    $("wlewo").addEventListener("click", () => this._przesunStrone(this._i, this._i - 1));
    $("wprawo").addEventListener("click", () => this._przesunStrone(this._i, this._i + 1));
    $("duplikuj").addEventListener("click", () => this._duplikujStrone());
    $("usun").addEventListener("click", () => this._usunStrone());
    $("warunek_encja")?.addEventListener("click", (e) => this._wybierzEncje(e.currentTarget, s.warunek_encja || "", (id) =>
      this._zmiana(() => { if (id) s.warunek_encja = id; else delete s.warunek_encja; })));
    prawa.querySelectorAll("[data-sp]").forEach((inp) => inp.addEventListener("change", () => {
      const pole = inp.dataset.sp;
      const v = inp.type === "checkbox" ? inp.checked : inp.dataset.num ? Number(inp.value) : inp.value.trim();
      this._zmiana(() => {
        if (v === "" || v === false || (pole === "czas_min" && !v) || (pole === "warunek" && v === "zawsze")) delete s[pole];
        else s[pole] = v;
      });
    }));
  }

  // ── Zdjęcia: multimedia HA ──────────────────────────────────────────────
  _ustawZdjecie(el, uri) {
    this._zmiana(() => { el.zrodlo = uri; });
  }

  async _miniatura(uri) {
    if (/^https?:\/\//.test(uri)) return uri;
    try {
      const { url } = await this._ws({ type: "media_source/resolve_media", media_content_id: uri, expires: 3600 });
      return url;
    } catch (_e) {
      return null;
    }
  }

  // Zmniejszenie w przeglądarce (zdjęcia z telefonu mają po kilka MB, HEIC itp.) i zapis jako JPEG
  async _zmniejsz(plik) {
    const bm = await createImageBitmap(plik, { imageOrientation: "from-image" });
    const k = Math.min(1, MAKS_BOK_ZDJECIA / Math.max(bm.width, bm.height));
    const cv = document.createElement("canvas");
    cv.width = Math.round(bm.width * k); cv.height = Math.round(bm.height * k);
    const ctx = cv.getContext("2d");
    ctx.fillStyle = "#fff"; ctx.fillRect(0, 0, cv.width, cv.height);
    ctx.drawImage(bm, 0, 0, cv.width, cv.height);
    bm.close?.();
    return new Promise((ok) => cv.toBlob(ok, "image/jpeg", 0.9));
  }

  async _wgrajZdjecie(plik, folder) {
    this._status("Wgrywanie zdjęcia…");
    let blob = plik;
    try { blob = await this._zmniejsz(plik); } catch (_e) { /* przeglądarka nie zna formatu – wysyłamy oryginał */ }
    const nazwa = (plik.name || "zdjecie").replace(/\.[^.]+$/, "").replace(/[^\w\-ąćęłńóśźżĄĆĘŁŃÓŚŹŻ ]+/g, "_").slice(0, 60) + (blob === plik ? (plik.name.match(/\.[^.]+$/)?.[0] || ".jpg") : ".jpg");
    const fd = new FormData();
    fd.append("media_content_id", folder);
    fd.append("file", blob, nazwa);
    const r = await this._hass.fetchWithAuth("/api/media_source/local_source/upload", { method: "POST", body: fd });
    if (!r.ok) {
      let opis = `HTTP ${r.status}`;
      try { opis = (await r.json()).message || opis; } catch (_e) { /* bez opisu */ }
      throw new Error(r.status === 401 ? "wgrywanie wymaga konta administratora" : opis);
    }
    this._status("Wgrano zdjęcie");
    return (await r.json()).media_content_id;
  }

  async _wybierzZdjecie(el) {
    const okno = document.createElement("div");
    okno.className = "okno";
    okno.innerHTML = `<div class="okno-w"><div class="okno-g"><button class="ib" data-o="gora" title="Folder wyżej" aria-label="Folder wyżej">${ik("arrow-left")}</button>
      <b>Multimedia</b><span class="sciezka"></span><span class="odstep"></span>
      <button class="btn" data-o="folder" title="Element pokazuje kolejno wszystkie zdjęcia z tego folderu">Pokaz slajdów z folderu</button>
      <button class="btn" data-o="wgraj">Wgraj tutaj…</button><input type="file" accept="image/*" hidden><button class="ib" data-o="x" title="Zamknij" aria-label="Zamknij">${ik("close")}</button></div>
      <div class="media"></div></div>`;
    this.shadowRoot.appendChild(okno);
    const siatka = okno.querySelector(".media"), sciezka = okno.querySelector(".sciezka");
    const btnGora = okno.querySelector('[data-o="gora"]'), btnWgraj = okno.querySelector('[data-o="wgraj"]');
    const btnFolder = okno.querySelector('[data-o="folder"]');
    const plik = okno.querySelector("input[type=file]");
    const stos = [];          // [id, tytuł] otwartych folderów
    const zamknij = () => okno.remove();
    okno.addEventListener("click", (e) => { if (e.target === okno) zamknij(); });
    okno.querySelector('[data-o="x"]').addEventListener("click", zamknij);
    const lokalny = () => (stos.at(-1)?.[0] || "").startsWith("media-source://media_source/");
    const otworz = async (id, tytul, nowy = true) => {
      siatka.textContent = "Wczytywanie…";
      let w;
      try {
        w = await this._ws({ type: "media_source/browse_media", ...(id ? { media_content_id: id } : {}) });
      } catch (e) {
        if (id && nowy && !stos.length) return otworz("", "Multimedia");   // brak folderu sihnote → korzeń
        siatka.textContent = "Nie można otworzyć: " + this._blad(e);
        return;
      }
      if (nowy) stos.push([id, w.title || tytul]);
      sciezka.textContent = stos.map(([, t]) => t).join(" › ");
      btnGora.disabled = stos.length < 2;
      btnWgraj.hidden = !lokalny();
      btnFolder.hidden = !lokalny();
      const dzieci = (w.children || []).filter((c) => c.can_expand || c.media_class === "image" || String(c.media_content_type || "").startsWith("image/"));
      if (!dzieci.length) { siatka.innerHTML = `<div class="info">Brak zdjęć w tym folderze${lokalny() ? " – wgraj je przyciskiem „Wgraj tutaj”" : ""}.</div>`; return; }
      siatka.innerHTML = dzieci.map((c, i) => `<div class="poz" data-i="${i}"><div class="min">${
        c.can_expand ? '<ha-icon icon="mdi:folder-outline"></ha-icon>' : c.thumbnail ? `<img loading="lazy" src="${esc(c.thumbnail)}">` : '<ha-icon icon="mdi:image-outline"></ha-icon>'}</div>
        <span title="${esc(c.title)}">${esc(c.title)}</span></div>`).join("");
      siatka.querySelectorAll(".poz").forEach((p) => p.addEventListener("click", () => {
        const c = dzieci[Number(p.dataset.i)];
        if (c.can_expand) otworz(c.media_content_id, c.title);
        else { zamknij(); this._ustawZdjecie(el, c.media_content_id); }
      }));
      // Miniatury lokalnych plików: adres podpisany przez HA (kolejno, żeby nie zasypać serwera)
      for (const [i, c] of dzieci.entries()) {
        if (c.can_expand || c.thumbnail || i >= 60 || !okno.isConnected || stos.at(-1)?.[0] !== id) continue;
        const u = await this._miniatura(c.media_content_id);
        const m = siatka.querySelector(`.poz[data-i="${i}"] .min`);
        if (u && m) m.innerHTML = `<img loading="lazy" src="${esc(u)}">`;
      }
    };
    btnGora.addEventListener("click", () => { if (stos.length > 1) { stos.pop(); const [id, t] = stos.at(-1); otworz(id, t, false); } });
    btnWgraj.addEventListener("click", () => plik.click());
    btnFolder.addEventListener("click", () => { const id = stos.at(-1)[0]; zamknij(); this._ustawZdjecie(el, id); });
    plik.addEventListener("change", async () => {
      const f = plik.files[0];
      plik.value = "";
      if (!f) return;
      try {
        const uri = await this._wgrajZdjecie(f, stos.at(-1)[0]);
        zamknij();
        this._ustawZdjecie(el, uri);
      } catch (e) { this._status("Nie wgrano zdjęcia: " + this._blad(e), true); }
    });
    otworz(FOLDER_ZDJEC, "sihnote");
  }

  _opisPolozenia(el) { return `${el.x}, ${el.y} · ${el.w} × ${el.h}`; }

  _odswiezPolaPolozenia() {
    const el = this._el, r = this.shadowRoot;
    if (!el) return;
    r.querySelectorAll("input[data-poz]").forEach((inp) => { inp.value = el[inp.dataset.poz]; });
    const opis = r.querySelector('[data-sekcja="polozenie"] em');
    if (opis) opis.textContent = this._opisPolozenia(el);
  }

  // Pola po kolei; „Pogrubienie” zaraz po rozmiarze staje się przyciskiem B w tym samym wierszu
  _polaHtml(el, pola) {
    const wynik = [];
    for (let i = 0; i < pola.length; i++) {
      const [pole, rodzaj, etyk] = pola[i], nast = pola[i + 1];
      const gruby = rodzaj.startsWith("rozmiar") && nast?.[0] === "gruby" ? nast : null;
      wynik.push(this._pole(el, pole, rodzaj, etyk, gruby));
      if (gruby) i++;
    }
    return wynik.join("");
  }

  // Etykieta „nazwa|dopisek”: dopisek to podpowiedź w pustym polu albo drobny tekst pod nazwą przełącznika
  _pole(el, pole, rodzaj, etykieta, gruby = null) {
    const v = this._wart(el, pole);
    const id = `p_${pole}`;
    const [etyk, dopisek = ""] = etykieta.split("|");
    const atr = `data-pole="${pole}" data-rodzaj="${rodzaj}"`;
    const [typ, ...arg] = rodzaj.split(":");
    let wej, podEtykieta = dopisek ? ` (${esc(dopisek)})` : "", tag = "label";
    if (typ === "bool") {
      return `<label class="pole bool"><input type="checkbox" ${atr} ${v ? "checked" : ""}><span>${esc(etyk)}${dopisek ? `<small>${esc(dopisek)}</small>` : ""}</span></label>`;
    } else if (SEGMENTY[typ]) {
      tag = "div";
      wej = `<div class="seg" role="radiogroup" aria-label="${esc(etyk)}">${SEGMENTY[typ].map(([k, n, ikona]) =>
        `<label ${ikona ? `title="${esc(n)}"` : ""}><input type="radio" name="${id}" ${atr} value="${esc(k)}" ${String(k) === String(v) ? "checked" : ""} aria-label="${esc(n)}"><span>${ikona ? ik(ikona) : esc(n)}</span></label>`).join("")}</div>`;
    } else if (LISTY[typ] || typ === "rozmiar" || typ === "atrybut") {
      let opcje = LISTY[typ];
      if (typ === "rozmiar") opcje = this._meta.rozmiary.map((r) => [r, [12, 16, 21].includes(r) ? `${r} px, pikselowa` : `${r} px`]);
      if (typ === "atrybut") {
        const st = this._hass.states[el.encja];
        const nazwy = st ? Object.keys(st.attributes).filter((a) => !["friendly_name", "icon", "entity_picture"].includes(a)) : [];
        opcje = [["", "stan encji"], ...nazwy.map((a) => [a, `${a}: ${String(st.attributes[a]).slice(0, 30)}`])];
        if (v && !nazwy.includes(v)) opcje.push([v, `${v} (brak)`]);
      }
      wej = `<select ${atr}>${opcje.map(([k, n]) => `<option value="${esc(k)}" ${String(k) === String(v) ? "selected" : ""}>${esc(n)}</option>`).join("")}</select>`;
      if (typ === "okres") wej += `<div class="pomoc">Encja musi mieć statystyki długoterminowe, jak w panelu Energia.</div>`;
      if (typ === "pokaz_gdy" && v && v !== "zawsze") wej += `<div class="pomoc">Ukryty element nie rysuje się na panelu, a jego ramka zostaje w edytorze.</div>`;
    } else if (typ === "encja") {
      tag = "div"; podEtykieta = "";
      wej = this._przyciskEncji(v || "", arg[0], dopisek || "Wybierz encję", atr);
    } else if (typ === "int" || typ === "liczba") {
      wej = `<input type="number" ${typ === "int" ? `min="${arg[0]}" max="${arg[1]}"` : 'step="any"'} ${atr} value="${v === null || v === undefined ? "" : esc(v)}">`;
    } else if (typ === "zdjecie") {
      tag = "div";
      wej = `<div class="przyciski zdj"><button type="button" class="btn" data-zdj="wybierz">${ik("image-outline")}Z multimediów</button>
        <button type="button" class="btn" data-zdj="wgraj">${ik("upload")}Z komputera</button><input type="file" accept="image/*" hidden></div>
        <input type="text" data-pole="${pole}" data-rodzaj="text" value="${esc(v)}" placeholder="media-source://… albo https://…" aria-label="Adres zdjęcia">
        <img class="zdjMin" alt="" hidden>
        <div class="pomoc">Strona ze zdjęciem wyświetla się w 4 odcieniach szarości (pełne odświeżenie, ok. 5 s).
        Wgrane zdjęcia są w Multimediach HA, w folderze sihnote. Zdjęcie na cały ekran pokażesz też akcją
        <code>sih_panel.pokaz_zdjecie</code> albo z przeglądarki na stronie modułu.</div>`;
    } else if (typ === "format") {
      wej = `<input type="text" list="${id}_l" ${atr} value="${esc(v)}">
        <datalist id="${id}_l">${this._meta.formaty_czasu.map((f) => `<option value="${esc(f)}">`).join("")}</datalist>
        <div class="pomoc">${esc(POMOC_CZASU)}</div>`;
    } else if (typ === "ikona") {
      podEtykieta = "";
      wej = `<div class="ikonaPodglad"><input type="text" list="${id}_l" ${atr} value="${esc(v)}" placeholder="${esc(dopisek || "mdi:…")}">
        <ha-icon icon="${esc(v && v !== "brak" ? v : "")}"></ha-icon></div><datalist id="${id}_l"></datalist>`;
    } else {
      podEtykieta = "";
      wej = `<input type="text" ${atr} value="${esc(v)}" placeholder="${esc(dopisek)}">`;
      if (typ === "tekst") wej += `<div class="pomoc">{podpis}: podpis z ustawień, {imieniny}: dzisiejsze imieniny, {swieto}: co dziś wypada. Szablony jak w Home Assistant, np.
        <code>{{ states('sensor.temperatura') }} °C</code> albo
        <code>{{ state_attr('sun.sun', 'next_rising') | as_timestamp | timestamp_custom('%H:%M') }}</code>, liczone co minutę.</div>`;
    }
    if (gruby) {
      tag = "div";
      wej = `<div class="rzad">${wej}<label class="gruby" title="${esc(gruby[2])}"><input type="checkbox" data-pole="gruby" data-rodzaj="bool" ${this._wart(el, "gruby") ? "checked" : ""} aria-label="${esc(gruby[2])}"><span>${ik("format-bold")}</span></label></div>`;
    }
    return `<${tag} class="pole"><span>${esc(etyk)}${podEtykieta}</span>${wej}</${tag}>`;
  }

  _podepnijPole(el, inp) {
    const pole = inp.dataset.pole, rodzaj = inp.dataset.rodzaj;
    if (inp.classList.contains("encja")) {
      inp.addEventListener("click", () => this._wybierzEncje(inp, this._wart(el, pole) || "", (id) => this._zmiana(() => { el[pole] = id; })));
      return;
    }
    const wybor = inp.tagName === "SELECT" || inp.type === "radio" || inp.type === "checkbox";
    const odczyt = () => {
      if (rodzaj === "bool") return inp.checked;
      if (rodzaj.startsWith("int")) return Math.round(Number(inp.value) || 0);
      if (rodzaj === "liczba") return inp.value.trim() === "" ? null : Number(inp.value.replace(",", "."));
      return LICZBOWE.includes(rodzaj) ? Number(inp.value) : inp.value;
    };
    let przed = null;
    inp.addEventListener("focus", () => { przed = JSON.stringify(this._strony); });
    // Na żywo: model + podgląd (bez wpisu w historii przy każdym znaku)
    inp.addEventListener("input", () => {
      if (wybor) return;
      if (przed === null) przed = JSON.stringify(this._strony);
      el[pole] = odczyt();
      if (rodzaj === "ikona") {
        const ikona = inp.parentElement.querySelector("ha-icon");
        if (ikona) ikona.icon = el[pole] && el[pole] !== "brak" ? el[pole] : "";
        this._podpowiedzIkon(inp);
      }
      this._ustawDirty(true);
      this._rysujScene();
      this._podglad();
    });
    inp.addEventListener("change", () => {
      const nowa = odczyt();
      if (wybor || przed === null) przed = JSON.stringify(this._strony);
      if (rodzaj === "kierunek" && nowa !== this._wart(el, "kierunek")) {
        const [w, h] = [el.w, el.h];
        el.w = h; el.h = w;
      }
      if (rodzaj === "styl" && nowa === "przycisk" && this._wart(el, "styl") !== nowa) {
        // Pola, których nikt nie zmieniał, dostają od razu wygląd przycisku
        const dom = this._meta.domyslne[el.typ];
        for (const [k, v] of Object.entries(PRZYCISK)) if (this._wart(el, k) === dom[k]) el[k] = v;
        el.h = Math.max(el.h, PRZYCISK_MIN_H);
      }
      // Wygląd na całą stronę: element od razu dostaje jego rozmiar i ustawienia
      const preset = this._meta.presety?.[el.typ]?.[pole]?.[nowa];
      if (preset && this._wart(el, pole) !== nowa) Object.assign(el, klon(preset));
      el[pole] = nowa;
      if (przed !== JSON.stringify(this._strony)) { this._hist.push(przed); this._fut = []; }
      przed = JSON.stringify(this._strony);
      this._ustawDirty(true);
      this._rysujScene();
      if (ZMIENIA_POLA.includes(pole)) {
        this._rysujPrawa();
        this.shadowRoot.querySelector(`#prawa [data-pole="${pole}"]${inp.type === "radio" ? ":checked" : ""}`)?.focus({ preventScroll: true });
      }
      this._podglad();
    });
  }

  async _podpowiedzIkon(inp) {
    const fraza = inp.value.trim();
    if (fraza.length < 2 || fraza === "brak") return;
    clearTimeout(this._tIkon);
    this._tIkon = setTimeout(async () => {
      try {
        const { ikony } = await this._ws({ type: "sih_panel/ikony", szukaj: fraza, limit: 40 });
        const dl = this.shadowRoot.getElementById(inp.getAttribute("list"));
        if (dl) dl.innerHTML = ikony.map((n) => `<option value="${esc(n)}">`).join("");
      } catch (_e) {
        // podpowiedzi są tylko pomocą
      }
    }, 200);
  }

  // ── Podgląd z serwera ────────────────────────────────────────────────────
  _podglad(natychmiast = false) {
    clearTimeout(this._tPodglad);
    this._tPodglad = setTimeout(() => this._pobierzPodglad(), natychmiast ? 0 : 250);
  }

  _pozycja(s) {
    const akt = this._strony.filter((x) => x.aktywna !== false);
    const lista = akt.length ? akt : this._strony.slice(0, 1);
    return [Math.max(0, lista.indexOf(s)), lista.length];
  }

  async _pobierzPodglad() {
    const s = this._strona;
    if (!s) return;
    const nr = ++this._seq;
    try {
      const klucz = JSON.stringify(s);
      const { png } = await this._ws({ type: "sih_panel/podglad", entry_id: this._entry, strona: s, pozycja: this._pozycja(s) });
      if (nr !== this._seq) return;
      this._ustawMiniature(s.id, klucz, png);
      this.shadowRoot.getElementById("podglad").src = "data:image/png;base64," + png;
      if (this._dirty) this._status("Niezapisane zmiany");
    } catch (e) {
      if (nr === this._seq) this._status("Podgląd: " + this._blad(e), true);
    }
  }

  // ── Zapis i panel ────────────────────────────────────────────────────────
  async _zapisz() {
    try {
      const r = await this._ws({ type: "sih_panel/zapisz", entry_id: this._entry, strony: this._strony });
      const id = this._strona?.id;
      this._strony = r.strony;
      this._naPanelu = r.biezaca;
      this._i = Math.max(0, this._strony.findIndex((s) => s.id === id));
      if (!this._el) this._sel = null;
      this._ustawDirty(false);
      this._rysujStrony();
      return true;
    } catch (e) {
      this._status("Nie zapisano: " + this._blad(e), true);
      return false;
    }
  }

  async _pokazNaPanelu() {
    if (this._dirty && !(await this._zapisz())) return;
    const s = this._strona;
    if (s.aktywna === false) { this._status("Strona jest wyłączona – włącz „Przełączana przyciskiem”", true); return; }
    try {
      const r = await this._ws({ type: "sih_panel/pokaz", entry_id: this._entry, strona: s.id });
      this._naPanelu = r.biezaca;
      this._rysujStrony();
      this._status("Wysłano na panel");
    } catch (e) { this._status(this._blad(e), true); }
  }
}

if (!customElements.get("sih-panel-editor")) customElements.define("sih-panel-editor", SihPanelEditor);
