// SIH Note – edytor stron e-ink (panel w pasku bocznym Home Assistant).
//
// Strona to lista elementów w pikselach ekranu 400×300. Edytor rysuje tylko
// ramki elementów; obraz pod nimi to podgląd z integracji (ten sam kod, który
// rysuje panel), więc to, co widać tutaj, trafia na e-papier piksel w piksel.
// Zapis i podgląd idą przez websocket HA (sih_panel/…).

const TYPY = {
  tekst: ["Tekst", "mdi:format-text"],
  encja: ["Encja", "mdi:eye-outline"],
  pasek: ["Pasek / bateria", "mdi:battery-70"],
  baterie: ["Baterie czujników", "mdi:battery-alert-variant-outline"],
  czas: ["Zegar / data", "mdi:clock-outline"],
  pogoda: ["Pogoda", "mdi:weather-partly-cloudy"],
  zadania: ["Lista zadań", "mdi:format-list-bulleted"],
  kalendarz: ["Kalendarz", "mdi:calendar-month-outline"],
  odliczanie: ["Odliczanie", "mdi:timer-sand"],
  imieniny: ["Imieniny i święta", "mdi:calendar-heart"],
  podpowiedzi: ["Podpowiedzi", "mdi:lightbulb-on-outline"],
  slonce: ["Słońce i księżyc", "mdi:weather-sunset"],
  zdjecie: ["Zdjęcie", "mdi:image-outline"],
  ikona: ["Ikona", "mdi:emoticon-outline"],
  linia: ["Linia", "mdi:minus"],
  prostokat: ["Prostokąt", "mdi:rectangle-outline"],
  wifi: ["Sygnał Wi-Fi", "mdi:wifi"],
  kropki: ["Kropki stron", "mdi:dots-horizontal"],
};

// Tło kafelka – wspólne dla encji, pogody, kalendarza i listy zadań
const POLA_TLA = [
  ["tlo", "tlo", "Tło kafelka"],
  ["promien", "int:0:40", "Zaokrąglenie rogów", (el, w) => w(el, "tlo") !== "brak"],
  ["grubosc", "int:1:6", "Grubość ramki", (el, w) => w(el, "tlo") === "ramka"],
];
// Widoczność – wspólna dla wszystkich elementów (jak karta warunkowa w HA)
const WARUNEK = (el, w) => (w(el, "pokaz_gdy") || "zawsze") !== "zawsze";
const POLA_WIDOCZNOSC = [
  ["pokaz_gdy", "pokaz_gdy", "Widoczność elementu"],
  ["pokaz_encja", "encja", "Encja warunku", WARUNEK],
  ["pokaz_wartosc", "text", "Stan albo liczba (kilka stanów po przecinku, np. on, home)", WARUNEK],
];
const ROZSZ_ZDJEC = /\.(jpe?g|png|webp|gif|bmp)$/i;
const FOLDER = (el) => /^media-source:\/\/media_source\//.test(el.zrodlo || "") && !ROZSZ_ZDJEC.test(el.zrodlo || "");
const PROGNOZA = (el, w) => ["dni", "godziny"].includes(w(el, "wyglad"));
const BIEZACA = (el, w) => !PROGNOZA(el, w);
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
    ["etykieta", "text", "Etykieta (puste = nazwa encji)"],
    ["atrybut", "atrybut", "Atrybut zamiast stanu (opcjonalnie)"],
    ["ikona", "ikona", "Ikona (puste = automatyczna, „brak” = bez)"],
    ["jednostka", "bool", "Pokaż jednostkę"],
    ["precyzja", "precyzja", "Miejsca po przecinku"],
    ["rozmiar", "rozmiar", "Rozmiar wartości"],
    ["gruby", "bool", "Pogrubiona wartość"],
    ["gruba_nazwa", "bool", "Pogrubiona nazwa i podpisy", (el, w) => ["wiersz", "kafel", "slupki"].includes(w(el, "styl"))],
    ["wyrownanie", "wyr", "Wyrównanie wartości"],
    ...POLA_TLA,
    ["negacja_alert", "bool", "Alert (meteoalarm, dym, zalanie…): odwróć kolory"],
    ["godziny", "godziny", "Wykres: zakres historii", (el, w) => w(el, "styl") === "wykres"],
    ["wypelnienie", "bool", "Wykres: jasnoszare wypełnienie pod linią", (el, w) => w(el, "styl") === "wykres"],
    ["okres", "okres", "Słupki: okres", SLUPKI],
    ["agregacja", "agregacja", "Słupek to", SLUPKI],
    ["liczba", "liczba_slupki", "Liczba u góry", SLUPKI],
    ["podpisy", "bool", "Wartości nad słupkami", SLUPKI],
    ["dzis_czarny", "bool", "Bieżący słupek czarny (poprzednie jasnoszare)", SLUPKI],
  ],
  pasek: [
    ["encja", "encja", "Encja (liczba: procent, poziom, postęp…)"],
    ["atrybut", "atrybut", "Atrybut zamiast stanu (opcjonalnie)"],
    ["wyglad_paska", "wyglad_paska", "Wygląd"],
    ["kierunek", "kierunek", "Kierunek"],
    ["min", "liczba", "Wartość pustego paska"],
    ["max", "liczba", "Wartość pełnego paska"],
    ["segmenty", "int:0:20", "Segmenty (0 = pasek ciągły)"],
    ["wypelnienie_paska", "wypelnienie_paska", "Wypełnienie"],
    ["napis", "napis", "Napis"],
    ["nazwa", "bool", "Pokaż nazwę"],
    ["etykieta", "text", "Nazwa (puste = nazwa encji)", (el, w) => w(el, "nazwa")],
    ["rozmiar", "rozmiar", "Rozmiar wartości"],
    ["gruby", "bool", "Pogrubienie"],
    ["promien", "int:0:99", "Zaokrąglenie rogów", (el, w) => w(el, "wyglad_paska") === "pasek"],
    ["znacznik", "liczba", "Znacznik progu (np. cel ładowania; puste = bez)"],
    ["ladowanie", "encja", "Ładowanie: encja (stan on/charging albo moc > 0 → błyskawica)"],
    ["alarm", "alarm", "Alarm: odwróć kolory"],
    ["prog", "liczba", "Próg alarmu", (el, w) => w(el, "alarm") !== "brak"],
    ["jednostka", "bool", "Pokaż jednostkę", (el, w) => w(el, "napis") === "wartosc"],
    ["precyzja", "precyzja", "Miejsca po przecinku", (el, w) => w(el, "napis") === "wartosc"],
  ],
  baterie: [
    ["etykieta", "text", "Nagłówek (puste = bez)"],
    ["ponizej", "int:0:100", "Pokaż baterie do (%) – 100 = wszystkie, np. 30 = tylko słabe"],
    ["prog", "liczba", "Słaba bateria (%) – wiersz białym na czarnym"],
    ["sortuj", "sortuj", "Kolejność"],
    ["filtr", "text", "Tylko zawierające (np. termometr, czujnik; puste = wszystkie)"],
    ["ile", "int:0:20", "Ile pozycji (0 = ile się zmieści)"],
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
    ["encja", "encja:weather", "Pogoda (puste = z ustawień integracji)"],
    ["wyglad", "wyglad", "Wygląd"],
    ["ile", "int:2:8", "Liczba kolumn prognozy", PROGNOZA],
    ["co_ile", "co_ile", "Odstęp między kolumnami", (el, w) => w(el, "wyglad") === "godziny"],
    ["rozmiar", "rozmiar", "Rozmiar temperatury", (el, w) => w(el, "wyglad") === "duzy"],
    ["gruby", "bool", "Pogrubienie"],
    ["pokaz_opis", "bool", "Opis (np. „Pochmurno, potem deszcz”)", BIEZACA],
    ["pokaz_zakres", "bool", "Temperatura dziś: min/max", BIEZACA],
    ["odczuwalna", "bool", "Temperatura odczuwalna", BIEZACA],
    ["wilgotnosc", "bool", "Wilgotność", BIEZACA],
    ["wiatr", "bool", "Wiatr: prędkość i kierunek", BIEZACA],
    ["cisnienie", "bool", "Ciśnienie", BIEZACA],
    ["opady", "bool", "Szansa opadów (%)"],
    ...POLA_TLA,
  ],
  zadania: [
    ["encja", "encja:todo", "Lista (puste = z ustawień integracji)"],
    ["rozmiar", "rozmiar_maly", "Rozmiar"],
    ["gruby", "bool", "Pogrubienie"],
    ...POLA_TLA,
  ],
  kalendarz: [
    ["encja", "encja:calendar", "Kalendarz"],
    ["widok", "widok", "Widok"],
    ["etykieta", "text", "Nagłówek (np. Wywóz śmieci; puste = bez nagłówka)"],
    ["filtr", "text", "Tylko wydarzenia zawierające (np. plastik, papier; puste = wszystkie)"],
    ["kiedy", "kiedy", "Jak pokazywać termin", (el, w) => w(el, "widok") !== "miesiac" && w(el, "widok") !== "tydzien"],
    ["ile", "int:0:20", "Ile wydarzeń (0 = ile się zmieści)", (el, w) => w(el, "widok") !== "miesiac" && w(el, "widok") !== "tydzien"],
    ["zakres_dni", "int:0:400", "Tylko najbliższe dni (0 = bez limitu)", (el, w) => w(el, "widok") !== "miesiac"],
    ["ikony", "bool", "Ikony wydarzeń (plastik, papier, szkło, bio, urodziny, lekarz…)", (el, w) => w(el, "widok") !== "miesiac"],
    ["wyroznij", "bool", "Dziś i jutro: białe na czarnym", LISTA_KAL],
    ["pokaz_godziny", "bool", "Godzina wydarzenia", (el, w) => w(el, "widok") !== "miesiac"],
    ["rozmiar", "rozmiar_kal", "Rozmiar", (el, w) => w(el, "widok") !== "tydzien"],
    ["gruby", "bool", "Pogrubienie"],
    ...POLA_TLA,
  ],
  odliczanie: [
    ["etykieta", "text", "Nazwa (puste = tytuł wydarzenia z kalendarza)"],
    ["data_z", "data_z", "Data z"],
    ["data", "text", "Data (np. 24.12 albo 27.06.2027)", DATA_Z("data")],
    ["encja", "encja", "Encja z datą (input_datetime, sensor daty)", DATA_Z("encja")],
    ["encja", "encja:calendar", "Kalendarz – najbliższe wydarzenie", DATA_Z("kalendarz")],
    ["filtr", "text", "Tytuł zawiera (opcjonalnie, kilka po przecinku)", DATA_Z("kalendarz")],
    ["co_roku", "bool", "Co roku (urodziny, rocznica)", (el, w) => w(el, "data_z") !== "kalendarz"],
    ["wyglad_odl", "wyglad_odl", "Wygląd"],
    ["ikona", "ikona", "Ikona (puste = bez, przy kalendarzu – dobrana do tytułu)"],
    ["rozmiar", "rozmiar", "Rozmiar liczby (największy, jaki się zmieści)", (el, w) => w(el, "wyglad_odl") !== "wiersz"],
    ["gruby", "bool", "Pogrubienie"],
    ["czarne_od", "int:-1:365", "Biel na czerni od tylu dni przed (−1 = nigdy, 0 = w dniu terminu)"],
    ["po_terminie", "po_terminie", "Po terminie"],
    ["tygodnie", "bool", "Dalekie daty w tygodniach („za 6 tygodni”)"],
    ...POLA_TLA,
  ],
  imieniny: [
    ["imieniny", "bool", "Imieniny"],
    ["swieta", "bool", "Święta i dni wolne (też Wielkanoc, Boże Ciało)"],
    ["nietypowe", "bool", "Dni nietypowe (przesilenie, Dzień Babci, Dzień Kota…)"],
    ["info", "bool", "Tydzień · dzień roku · do końca roku"],
    ["ile", "int:1:6", "Imion najwyżej"],
    ["jutro_od", "jutro_od", "Dzień"],
    ["rozmiar", "rozmiar_kal", "Rozmiar"],
    ["gruby", "bool", "Pogrubienie"],
    ...POLA_TLA,
  ],
  podpowiedzi: [
    ["etykieta", "text", "Nagłówek (puste = bez)"],
    ["pod_pogoda", "bool", "Pogoda: deszcz, śnieg, burza, mróz, upał"],
    ["pod_otwarte", "bool", "Otwarte okna i drzwi (wszystkie czujniki otwarcia)"],
    ["encja", "encja:calendar", "Kalendarz: wywóz śmieci i wydarzenia na dziś i jutro (puste = bez)"],
    ["pod_wolne", "bool", "Jutro dzień wolny"],
    ["pod_baterie", "bool", "Słabe baterie czujników"],
    ["prog", "liczba", "Słaba bateria od (%)", (el, w) => w(el, "pod_baterie")],
    ["ile", "int:0:20", "Najwyżej podpowiedzi (0 = ile się zmieści)"],
    ["rozmiar", "rozmiar_kal", "Rozmiar"],
    ["gruby", "bool", "Pogrubienie"],
    ...POLA_TLA,
  ],
  slonce: [
    ["pokaz_slonce", "bool", "Słońce: wschód, zachód, długość dnia"],
    ["pokaz_ksiezyc", "bool", "Księżyc: faza i najbliższa pełnia albo nów"],
    ["gruby", "bool", "Pogrubienie"],
    ...POLA_TLA,
  ],
  zdjecie: [
    ["zrodlo", "zdjecie", "Zdjęcie"],
    ["pokaz_co", "pokaz_co", "Pokaz slajdów: następne zdjęcie", FOLDER],
    ["losowo", "bool", "Pokaz slajdów: losowa kolejność", FOLDER],
    ["dopasowanie", "dopasowanie", "Dopasowanie do ramki"],
    ["dithering", "dithering", "Przejścia między 4 odcieniami szarości"],
    ["autokontrast", "bool", "Automatyczny kontrast (pełny zakres od czerni do bieli)"],
    ["jasnosc", "int:-100:100", "Jasność (−100…100)"],
    ["kontrast", "int:-100:100", "Kontrast (−100…100)"],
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
    ["wypelniony", "bool", "Wypełniony (czarny)"],
    ["promien", "int:0:150", "Zaokrąglenie rogów"],
  ],
  wifi: [],
  kropki: [],
};

const WYROWNANIE = [["l", "do lewej"], ["s", "do środka"], ["p", "do prawej"]];
const STYLE = [["wiersz", "Wiersz: nazwa … wartość"], ["kafel", "Kafel: nazwa nad dużą wartością"], ["wykres", "Wykres: nazwa, wartość i wykres historii (jak kafelek HA)"],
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
  ["najblizsze", "Najbliższe wydarzenie – duże"], ["tydzien", "Tydzień: 7 kolumn od dziś"], ["miesiac", "Siatka miesiąca"]];
const WYGLADY = [["opis", "Ikona i opis"], ["duzy", "Duża temperatura"], ["kompakt", "Jeden wiersz"],
  ["dni", "Prognoza na kolejne dni"], ["godziny", "Prognoza godzinowa"]];
const KIEDY = [["auto", "automatycznie"], ["za_ile", "za ile dni (jutro, za 3 dni)"], ["data", "data (pt 18.12)"], ["oba", "data i za ile dni"]];
const CO_ILE = [[1, "co godzinę"], [2, "co 2 godziny"], [3, "co 3 godziny"], [6, "co 6 godzin"]];
const POKAZ_CO = [[1, "co minutę"], [5, "co 5 min"], [10, "co 10 min"], [15, "co 15 min"], [30, "co 30 min"], [60, "co godzinę"],
  [120, "co 2 godziny"], [180, "co 3 godziny"], [360, "co 6 godzin"], [720, "co 12 godzin"], [1440, "raz dziennie"]];
const WARUNKI = [["zawsze", "zawsze widoczny"], ["rowny", "gdy encja ma stan…"], ["rozny", "gdy encja NIE ma stanu…"],
  ["powyzej", "gdy wartość jest większa niż…"], ["ponizej", "gdy wartość jest mniejsza niż…"]];
const POWROT = [[0, "nie wracaj"], [1, "po 1 min"], [2, "po 2 min"], [5, "po 5 min"], [10, "po 10 min"], [15, "po 15 min"],
  [30, "po 30 min"], [60, "po godzinie"], [180, "po 3 godzinach"]];
const DOPASOWANIE = [["wypelnij", "wypełnij ramkę (przytnij brzegi)"], ["zmiesc", "zmieść całe (białe pasy)"]];
const DITHERING = [["atkinson", "Atkinson – kontrastowe, czyste światła"], ["fs", "Floyd–Steinberg – więcej szczegółów"],
  ["brak", "bez rozpraszania – plakat (4 płaskie kolory)"]];
// Wgrane zdjęcia trafiają do Multimediów HA → Local Media → sihnote (folder tworzy integracja)
const FOLDER_ZDJEC = "media-source://media_source/local/sihnote";
const MAKS_BOK_ZDJECIA = 1600;
const PRECYZJA = [[-1, "automatycznie"], [0, "0"], [1, "1"], [2, "2"], [3, "3"]];
const POMOC_CZASU = "{HH} godz · {MM} min · {D}/{DD} dzień · {MC} miesiąc · {RRRR} rok · {dzien} nazwa dnia · {miesiaca} / {miesiac} nazwa miesiąca · {imieniny} · {swieto} · {tydzien} nr tygodnia · {dzien_roku} · {do_konca_roku}";

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const klon = (o) => JSON.parse(JSON.stringify(o));
const losoweId = (p) => p + Math.random().toString(16).slice(2, 8);

const CSS = `
:host { display: block; height: 100%; color: var(--primary-text-color); background: var(--primary-background-color);
  font-family: var(--ha-font-family-body, Roboto, sans-serif); font-size: 14px; }
* { box-sizing: border-box; }
.gora { display: flex; align-items: center; gap: 8px; height: 56px; padding: 0 12px; background: var(--app-header-background-color, var(--primary-color));
  color: var(--app-header-text-color, #fff); }
.gora h1 { font-size: 20px; font-weight: 400; margin: 0 12px 0 0; white-space: nowrap; }
.gora .odstep { flex: 1; }
.gora .status { font-size: 13px; opacity: .9; white-space: nowrap; }
.gora select { max-width: 200px; }
button, select, input { font: inherit; }
button { cursor: pointer; border: 1px solid var(--divider-color); background: var(--card-background-color); color: var(--primary-text-color);
  border-radius: 6px; padding: 6px 10px; }
button:disabled { opacity: .45; cursor: default; }
button.glowny { background: var(--primary-color); color: var(--text-primary-color, #fff); border-color: var(--primary-color); }
.gora button { border-color: rgba(255,255,255,.4); }
.gora button.glowny { background: #fff; color: var(--primary-color); }
.uklad { display: grid; grid-template-columns: 230px minmax(0, 1fr) 290px; height: calc(100% - 56px); }
@media (max-width: 900px) {
  .uklad { grid-template-columns: 1fr; height: auto; }
  .kolumna { border: 0; border-bottom: 1px solid var(--divider-color); max-height: 320px; }
  .gora h1 { display: none; }
}
.kolumna { overflow: auto; padding: 12px; border-right: 1px solid var(--divider-color); background: var(--card-background-color); }
.kolumna.prawa { border-right: 0; border-left: 1px solid var(--divider-color); }
.srodek { overflow: auto; padding: 12px 16px; }
h2 { font-size: 13px; font-weight: 500; text-transform: uppercase; letter-spacing: .04em; color: var(--secondary-text-color); margin: 14px 0 8px; }
h2:first-child { margin-top: 0; }
.paleta { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; }
.kafelek { display: flex; align-items: center; gap: 6px; padding: 6px 8px; border: 1px solid var(--divider-color); border-radius: 6px;
  cursor: grab; user-select: none; background: var(--primary-background-color); font-size: 13px; }
.kafelek:hover { border-color: var(--primary-color); }
.kafelek ha-icon { --mdc-icon-size: 18px; color: var(--secondary-text-color); }
input[type=text], input[type=number], input[type=search], select { width: 100%; padding: 6px 8px; border: 1px solid var(--divider-color);
  border-radius: 6px; background: var(--primary-background-color); color: var(--primary-text-color); }
.encje { margin-top: 6px; display: flex; flex-direction: column; gap: 2px; }
.encje .poz { padding: 5px 6px; border-radius: 4px; cursor: grab; user-select: none; }
.encje .poz:hover { background: var(--secondary-background-color); }
.encje .poz { display: flex; gap: 6px; align-items: flex-start; }
.encje .poz > span { min-width: 0; }
.encje .poz input { margin-top: 2px; }
.masowo { margin: 8px 0 4px; padding: 8px; border: 1px solid var(--primary-color); border-radius: 6px; display: grid; gap: 6px; font-size: 13px; }
.masowo label { display: grid; grid-template-columns: 70px 1fr; align-items: center; gap: 6px; }
code { font-size: 11px; background: var(--secondary-background-color); padding: 0 3px; border-radius: 3px; }
.encje .poz small { display: block; color: var(--secondary-text-color); font-size: 11px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.zakladki { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; margin-bottom: 10px; }
.zakladki button.akt { background: var(--primary-color); color: var(--text-primary-color, #fff); border-color: var(--primary-color); }
.zakladki button.wyl { opacity: .55; text-decoration: line-through; }
.zakladki .naPanelu::after { content: " ●"; font-size: 10px; }
.narzedzia { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; margin-bottom: 10px; }
.narzedzia input[type=text] { width: 200px; }
.narzedzia label { display: flex; align-items: center; gap: 4px; white-space: nowrap; }
.scena { position: relative; outline: none; box-shadow: 0 2px 10px rgba(0,0,0,.25); background: #fff; margin: 4px 0 12px; }
.scena img { position: absolute; inset: 0; width: 100%; height: 100%; image-rendering: pixelated; pointer-events: none; user-select: none; }
.nakladka { position: absolute; inset: 0; }
.el { position: absolute; outline: 1px dashed rgba(33,150,243,.55); cursor: move; }
.el.bez-ramek { outline-color: transparent; }
.el:hover { outline: 1px solid rgba(33,150,243,.9); }
.el.zazn { outline: 2px solid #2196f3; z-index: 5; }
.uchwyt { position: absolute; right: -6px; bottom: -6px; width: 12px; height: 12px; background: #2196f3; border: 2px solid #fff;
  border-radius: 2px; cursor: nwse-resize; }
.scena.upuszczanie { box-shadow: 0 0 0 3px var(--primary-color); }
.info { color: var(--secondary-text-color); font-size: 13px; line-height: 1.45; }
.pole { margin-bottom: 10px; }
.pole > span { display: block; font-size: 12px; color: var(--secondary-text-color); margin-bottom: 3px; }
.pole.bool { display: flex; align-items: center; gap: 6px; }
.pole.bool > span { margin: 0; font-size: 14px; color: var(--primary-text-color); }
.siatka4 { display: grid; grid-template-columns: repeat(4, 1fr); gap: 6px; margin-bottom: 10px; }
.siatka4 label span { display: block; font-size: 11px; color: var(--secondary-text-color); }
.przyciski { display: flex; flex-wrap: wrap; gap: 6px; margin: 6px 0 14px; }
.przyciski button { font-size: 12px; padding: 4px 8px; }
.ikonaPodglad { display: flex; gap: 6px; align-items: center; }
.ikonaPodglad ha-icon { --mdc-icon-size: 28px; }
.blad { color: var(--error-color, #db4437); }
.ustawienia { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; font-size: 13px; color: var(--secondary-text-color); }
.ustawienia select { width: auto; }
.okno { position: fixed; inset: 0; z-index: 20; background: rgba(0,0,0,.45); display: flex; align-items: center; justify-content: center; }
.okno-w { width: min(860px, 94vw); height: min(640px, 88vh); display: flex; flex-direction: column; background: var(--card-background-color);
  border-radius: 10px; box-shadow: 0 8px 30px rgba(0,0,0,.4); overflow: hidden; }
.okno-g { display: flex; align-items: center; gap: 8px; padding: 10px 12px; border-bottom: 1px solid var(--divider-color); }
.okno-g .odstep { flex: 1; }
.okno-g .sciezka { color: var(--secondary-text-color); font-size: 13px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.media { flex: 1; overflow: auto; padding: 12px; display: grid; grid-template-columns: repeat(auto-fill, minmax(130px, 1fr)); gap: 10px; align-content: start; }
.media .poz { border: 1px solid var(--divider-color); border-radius: 6px; cursor: pointer; overflow: hidden; display: flex; flex-direction: column; }
.media .poz:hover { border-color: var(--primary-color); }
.media .poz .min { height: 96px; display: flex; align-items: center; justify-content: center; background: var(--secondary-background-color); }
.media .poz .min img { width: 100%; height: 100%; object-fit: cover; filter: grayscale(1); }
.media .poz .min ha-icon { --mdc-icon-size: 40px; color: var(--secondary-text-color); }
.media .poz span { font-size: 12px; padding: 4px 6px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.zdjMin { width: 100%; max-height: 120px; object-fit: contain; filter: grayscale(1); margin-top: 6px; border-radius: 4px; background: var(--secondary-background-color); }
.pomoc { font-size: 12px; color: var(--secondary-text-color); margin-top: 4px; line-height: 1.4; }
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
    this._szukaj = "";
    this._obszar = "";
    this._wybrane = new Set();
    this._masowo = { styl: "kafel", kolumny: 2, tlo: "ramka" };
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
    window.addEventListener("beforeunload", this._bu);
  }
  disconnectedCallback() { window.removeEventListener("beforeunload", this._bu); }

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
    this._sel = null; this._hist = []; this._fut = []; this._ustawDirty(false);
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
    r.innerHTML = `<style>${CSS}</style>
      <div class="gora">
        <span id="menu"></span>
        <h1>SIH Note</h1>
        <span id="wyborPanelu"></span>
        <span class="odstep"></span>
        <span class="status" id="status"></span>
        <button id="cofnij" title="Cofnij (Ctrl+Z)">Cofnij</button>
        <button id="ponow" title="Ponów (Ctrl+Y)">Ponów</button>
        <button id="pokaz" title="Zapisz i przełącz panel na tę stronę">Pokaż na panelu</button>
        <button id="zapisz" class="glowny">Zapisz</button>
      </div>
      <div class="uklad">
        <div class="kolumna" id="lewa"></div>
        <div class="srodek">
          <div class="zakladki" id="zakladki"></div>
          <div class="narzedzia" id="narzedzia"></div>
          <div class="scena" id="scena" tabindex="0"><img id="podglad" alt=""><div class="nakladka" id="nakladka"></div></div>
          <div class="ustawienia" id="ustawienia"></div>
        </div>
        <div class="kolumna prawa" id="prawa"></div>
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
    this._podpnijScene();
    this.shadowRoot.addEventListener("keydown", (e) => this._klawisz(e));
    // Powiększenie „auto”: ekran wypełnia środkową kolumnę
    new ResizeObserver(() => { if (this._zoomWybor === "auto" && this._meta) this._rysujScene(); })
      .observe(r.querySelector(".srodek"));
  }

  _status(t, blad = false) {
    const s = this.shadowRoot.getElementById("status");
    if (!s) return;
    s.textContent = t;
    s.classList.toggle("blad", blad);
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
    box.innerHTML = `<select>${this._panele.map((p) => `<option value="${esc(p.entry_id)}">${esc(p.tytul)}</option>`).join("")}</select>`;
    box.querySelector("select").addEventListener("change", async (e) => {
      if (this._dirty && !confirm("Porzucić niezapisane zmiany?")) { e.target.value = this._entry; return; }
      await this._wczytaj(e.target.value);
    });
  }

  _rysujWszystko() {
    this._rysujLewa();
    this._rysujZakladki();
    this._rysujNarzedzia();
    this._rysujScene();
    this._rysujUstawienia();
    this._rysujPrawa();
    this._podglad(true);
  }

  // ── Lewa kolumna: elementy i encje ───────────────────────────────────────
  _rysujLewa() {
    const lewa = this.shadowRoot.getElementById("lewa");
    const wbud = this._strona?.typ === "wbudowana";
    lewa.innerHTML = `
      <h2>Elementy</h2>
      ${wbud ? `<div class="info">Ta strona jest wbudowana – nie ma elementów do edycji.</div>` : ""}
      <div class="paleta">${Object.entries(TYPY).map(([t, [n, ik]]) =>
        `<div class="kafelek" draggable="true" data-typ="${t}" title="Przeciągnij na ekran albo kliknij"><ha-icon icon="${ik}"></ha-icon>${esc(n)}</div>`).join("")}</div>
      <h2>Encje</h2>
      <input type="search" id="szukaj" placeholder="Szukaj encji…" value="${esc(this._szukaj)}">
      <select id="obszar" style="margin-top:6px">${[["", "Wszystkie obszary"], ...this._obszary()].map(([k, n]) =>
        `<option value="${esc(k)}" ${k === this._obszar ? "selected" : ""}>${esc(n)}</option>`).join("")}</select>
      <div id="masowo"></div>
      <div class="encje" id="encje"></div>`;
    lewa.querySelectorAll(".kafelek").forEach((k) => {
      k.addEventListener("dragstart", (e) => e.dataTransfer.setData("text/plain", JSON.stringify({ typ: k.dataset.typ })));
      k.addEventListener("click", () => this._dodaj({ typ: k.dataset.typ }));
    });
    lewa.querySelector("#szukaj").addEventListener("input", (e) => { this._szukaj = e.target.value; this._rysujEncje(); });
    lewa.querySelector("#obszar").addEventListener("change", (e) => { this._obszar = e.target.value; this._rysujEncje(); });
    this._rysujEncje();
  }

  _obszary() {
    return Object.values(this._hass.areas || {})
      .map((a) => [a.area_id, a.name]).sort((a, b) => a[1].localeCompare(b[1], "pl"));
  }

  _obszarEncji(id) {
    const wpis = this._hass.entities?.[id];
    if (!wpis) return null;
    return wpis.area_id || this._hass.devices?.[wpis.device_id]?.area_id || null;
  }

  _rysujMasowo() {
    const box = this.shadowRoot.getElementById("masowo");
    if (!box) return;
    const n = this._wybrane.size, m = this._masowo;
    if (!n) { box.innerHTML = `<div class="pomoc">Zaznacz kilka encji, żeby dodać je naraz jako kafelki.</div>`; return; }
    const opc = (lista, v) => lista.map(([k, t]) => `<option value="${k}" ${String(k) === String(v) ? "selected" : ""}>${t}</option>`).join("");
    box.innerHTML = `<div class="masowo">
      <b>Zaznaczone: ${n}</b>
      <label>Styl <select data-m="styl">${opc([["kafel", "kafel"], ["wiersz", "wiersz"], ["wykres", "wykres"], ["wartosc", "sama wartość"]], m.styl)}</select></label>
      <label>Kolumny <select data-m="kolumny">${opc([[1, "1"], [2, "2"], [3, "3"], [4, "4"]], m.kolumny)}</select></label>
      <label>Tło <select data-m="tlo">${opc([["ramka", "ramka"], ["czarne", "czarne"], ["brak", "brak"]], m.tlo)}</select></label>
      <div class="przyciski"><button id="dodajMasowo" class="glowny">Dodaj jako kafelki</button><button id="odznacz">Odznacz</button></div></div>`;
    box.querySelectorAll("select[data-m]").forEach((s) => s.addEventListener("change", () => {
      m[s.dataset.m] = s.dataset.m === "kolumny" ? Number(s.value) : s.value;
    }));
    box.querySelector("#dodajMasowo").addEventListener("click", () => this._dodajKafelki());
    box.querySelector("#odznacz").addEventListener("click", () => { this._wybrane.clear(); this._rysujEncje(); });
  }

  // Zaznaczone encje jako siatka kafelków pod istniejącymi elementami (jak karta w dashboardzie)
  _dodajKafelki() {
    const s = this._strona;
    if (!s || s.typ === "wbudowana" || !this._wybrane.size) return;
    const [W, H] = this._meta.rozmiar;
    const m = this._masowo, kol = m.kolumny, odst = 6, marg = 6;
    // Dolna stopka (linia i kropki stron) zostaje na dole
    const stopka = s.elementy.filter((e) => (e.typ === "kropki" || (e.typ === "linia" && e.w > e.h)) && e.y > H * 0.75);
    const dol = stopka.length ? Math.min(...stopka.map((e) => e.y)) - odst : H - marg;
    const reszta = s.elementy.filter((e) => !stopka.includes(e));
    const gora = reszta.length ? Math.max(...reszta.map((e) => e.y + e.h)) + odst : marg;
    const encje = [...this._wybrane];
    const wierszy = Math.ceil(encje.length / kol);
    const wysMin = { kafel: 44, wiersz: 22, wykres: 70, wartosc: 24 }[m.styl];
    const wysMax = { kafel: 70, wiersz: 30, wykres: 120, wartosc: 40 }[m.styl];
    let h = Math.floor((dol - gora - odst * (wierszy - 1)) / wierszy);
    h = Math.max(wysMin, Math.min(wysMax, h));
    const w = Math.floor((W - 2 * marg - odst * (kol - 1)) / kol);
    const nowe = encje.map((id, i) => {
      const dom = id.split(".")[0];
      const typ = dom === "weather" ? "pogoda" : dom === "todo" ? "zadania" : dom === "calendar" ? "kalendarz" : "encja";
      const el = { id: losoweId("e"), typ, ...klon(this._meta.domyslne[typ]), encja: id,
        x: marg + (i % kol) * (w + odst), y: gora + Math.floor(i / kol) * (h + odst), w, h };
      if (typ !== "encja") el.tlo = m.tlo;
      if (typ === "encja") {
        Object.assign(el, { styl: m.styl, tlo: m.tlo, promien: 8 });
        if (m.styl === "kafel") el.rozmiar = h >= 60 ? 28 : 21;
        if (m.styl === "wykres") el.rozmiar = 16;
      }
      return el;
    });
    this._zmiana(() => { s.elementy.push(...nowe); this._sel = nowe[0].id; });
    this._wybrane.clear();
    this._rysujEncje();
    if (gora + wierszy * (h + odst) > dol + odst) this._status("Kafelki nie mieszczą się w całości – zmniejsz je albo przenieś na nową stronę", true);
  }

  _listaEncji(domena) {
    return Object.values(this._hass.states)
      .filter((s) => !domena || s.entity_id.startsWith(domena + "."))
      .map((s) => ({ id: s.entity_id, nazwa: s.attributes.friendly_name || s.entity_id }))
      .sort((a, b) => a.nazwa.localeCompare(b.nazwa, "pl"));
  }

  _rysujEncje() {
    const box = this.shadowRoot.getElementById("encje");
    if (!box) return;
    const f = this._szukaj.trim().toLowerCase();
    const lista = this._listaEncji().filter((e) => (!f || e.id.toLowerCase().includes(f) || e.nazwa.toLowerCase().includes(f))
      && (!this._obszar || this._obszarEncji(e.id) === this._obszar));
    box.innerHTML = lista.slice(0, 150).map((e) =>
      `<div class="poz" draggable="true" data-encja="${esc(e.id)}" title="Przeciągnij na ekran albo kliknij"><input type="checkbox" class="wyb" data-encja="${esc(e.id)}" ${this._wybrane.has(e.id) ? "checked" : ""}><span>${esc(e.nazwa)}<small>${esc(e.id)}</small></span></div>`).join("")
      + (lista.length > 150 ? `<div class="info">… i ${lista.length - 150} więcej – zawęź wyszukiwanie</div>` : "");
    box.querySelectorAll(".poz").forEach((p) => {
      p.addEventListener("dragstart", (e) => e.dataTransfer.setData("text/plain", JSON.stringify({ encja: p.dataset.encja })));
      p.addEventListener("click", (e) => { if (!e.target.classList.contains("wyb")) this._dodaj({ encja: p.dataset.encja }); });
    });
    box.querySelectorAll("input.wyb").forEach((c) => c.addEventListener("change", () => {
      if (c.checked) this._wybrane.add(c.dataset.encja); else this._wybrane.delete(c.dataset.encja);
      this._rysujMasowo();
    }));
    this._rysujMasowo();
  }

  // ── Zakładki stron i narzędzia strony ────────────────────────────────────
  _rysujZakladki() {
    const box = this.shadowRoot.getElementById("zakladki");
    const opcje = [["pusta", "Pusta strona"], ["pulpit", "Szablon: pulpit"],
      ...this._meta.wbudowane.map((w) => [w.klucz, "Wbudowana: " + w.nazwa])];
    box.innerHTML = this._strony.map((s, i) =>
      `<button data-i="${i}" class="${i === this._i ? "akt" : ""} ${s.aktywna === false ? "wyl" : ""} ${s.id === this._naPanelu ? "naPanelu" : ""}"
        title="${s.aktywna === false ? "Wyłączona – przycisk ją pomija" : ""}${s.id === this._naPanelu ? " Teraz na panelu" : ""}${s.domyslna ? " Strona domyślna" : ""}">${s.domyslna ? "⌂ " : ""}${esc(s.nazwa)}</button>`).join("")
      + `<select id="nowa" title="Dodaj stronę"><option value="">+ Dodaj stronę…</option>${opcje.map(([v, n]) => `<option value="${v}">${esc(n)}</option>`).join("")}</select>`;
    box.querySelectorAll("button[data-i]").forEach((b) => b.addEventListener("click", () => {
      this._i = Number(b.dataset.i); this._sel = null; this._rysujWszystko();
    }));
    box.querySelector("#nowa").addEventListener("change", async (e) => {
      const szablon = e.target.value;
      e.target.value = "";
      if (!szablon) return;
      try {
        const { strona } = await this._ws({ type: "sih_panel/szablon", entry_id: this._entry, szablon });
        this._zmiana(() => { this._strony.push(strona); this._i = this._strony.length - 1; this._sel = null; }, true);
      } catch (err) { this._status(this._blad(err), true); }
    });
  }

  _rysujNarzedzia() {
    const box = this.shadowRoot.getElementById("narzedzia");
    const s = this._strona;
    if (!s) { box.innerHTML = ""; return; }
    box.innerHTML = `
      <input type="text" id="nazwa" value="${esc(s.nazwa)}" maxlength="60" title="Nazwa strony">
      <label title="Wyłączona strona nie pojawia się przy przełączaniu przyciskiem"><input type="checkbox" id="aktywna" ${s.aktywna !== false ? "checked" : ""}>przełączana przyciskiem</label>
      <label title="Przytrzymanie przycisku wraca na tę stronę (bez zaznaczenia – na pierwszą)"><input type="checkbox" id="domyslna" ${s.domyslna ? "checked" : ""}>strona domyślna</label>
      ${s.domyslna ? `<label title="Bez dotknięcia przycisku przez ten czas panel sam wraca na stronę domyślną">wracaj na nią
        <select id="powrot">${POWROT.map(([k, n]) => `<option value="${k}" ${k === (s.powrot_min || 0) ? "selected" : ""}>${n}</option>`).join("")}</select></label>` : ""}
      <button id="wlewo" title="Przesuń wcześniej" ${this._i === 0 ? "disabled" : ""}>◀</button>
      <button id="wprawo" title="Przesuń dalej" ${this._i === this._strony.length - 1 ? "disabled" : ""}>▶</button>
      <button id="duplikuj">Duplikuj stronę</button>
      <button id="usun" ${this._strony.length < 2 ? "disabled" : ""}>Usuń stronę</button>`;
    const $ = (id) => box.querySelector("#" + id);
    $("nazwa").addEventListener("change", (e) => this._zmiana(() => { s.nazwa = e.target.value.trim() || "Strona"; }, true));
    $("aktywna").addEventListener("change", (e) => this._zmiana(() => { s.aktywna = e.target.checked; }, true));
    $("domyslna").addEventListener("change", (e) => this._zmiana(() => {
      this._strony.forEach((x) => { x.domyslna = false; });
      s.domyslna = e.target.checked;
    }, true));
    $("powrot")?.addEventListener("change", (e) => this._zmiana(() => { s.powrot_min = Number(e.target.value); }, true));
    $("wlewo").addEventListener("click", () => this._przesunStrone(-1));
    $("wprawo").addEventListener("click", () => this._przesunStrone(1));
    $("duplikuj").addEventListener("click", () => this._zmiana(() => {
      const kopia = klon(s);
      kopia.id = losoweId("s");
      kopia.nazwa = (s.nazwa + " (kopia)").slice(0, 60);
      kopia.elementy.forEach((el) => { el.id = losoweId("e"); });
      this._strony.splice(this._i + 1, 0, kopia);
      this._i += 1; this._sel = null;
    }, true));
    $("usun").addEventListener("click", () => {
      if (!confirm(`Usunąć stronę „${s.nazwa}”?`)) return;
      this._zmiana(() => { this._strony.splice(this._i, 1); this._i = Math.max(0, this._i - 1); this._sel = null; }, true);
    });
  }

  _przesunStrone(o) {
    const j = this._i + o;
    if (j < 0 || j >= this._strony.length) return;
    this._zmiana(() => {
      const [s] = this._strony.splice(this._i, 1);
      this._strony.splice(j, 0, s);
      this._i = j;
    }, true);
  }

  _rysujUstawienia() {
    const box = this.shadowRoot.getElementById("ustawienia");
    box.innerHTML = `
      <label>Siatka <select id="krok">${[1, 2, 4, 8].map((k) => `<option value="${k}" ${k === this._krok ? "selected" : ""}>${k} px</option>`).join("")}</select></label>
      <label>Powiększenie <select id="zoom">${["auto", 1, 1.5, 2, 3].map((z) => `<option value="${z}" ${String(z) === String(this._zoomWybor) ? "selected" : ""}>${z === "auto" ? "dopasuj" : z + "×"}</option>`).join("")}</select></label>
      <label><input type="checkbox" id="ramki" ${this._ramki ? "checked" : ""}> ramki elementów</label>
      <span>Ekran ${this._meta.rozmiar[0]}×${this._meta.rozmiar[1]} px, <span id="tryb">1 bit</span></span>`;
    box.querySelector("#krok").addEventListener("change", (e) => { this._krok = Number(e.target.value); });
    box.querySelector("#zoom").addEventListener("change", (e) => { this._zoomWybor = e.target.value; this._rysujScene(); });
    box.querySelector("#ramki").addEventListener("change", (e) => { this._ramki = e.target.checked; this._rysujScene(); });
  }

  // ── Scena: ramki elementów nad podglądem ─────────────────────────────────
  _rysujScene() {
    const tryb = this.shadowRoot.getElementById("tryb");
    if (tryb) tryb.textContent = this._strona?.elementy?.some((e) => e.typ === "zdjecie") ? "4 odcienie (strona ze zdjęciem)" : "1 bit";
    const [W, H] = this._meta.rozmiar;
    if (this._zoomWybor === "auto") {
      const dostepne = this.shadowRoot.querySelector(".srodek").clientWidth - 34;
      this._zoom = Math.min(3, Math.max(1, Math.floor((dostepne / W) * 4) / 4));
    } else {
      this._zoom = Number(this._zoomWybor);
    }
    const scena = this.shadowRoot.getElementById("scena");
    scena.style.width = W * this._zoom + "px";
    scena.style.height = H * this._zoom + "px";
    const nak = this.shadowRoot.getElementById("nakladka");
    const s = this._strona;
    if (!s || s.typ === "wbudowana") { nak.innerHTML = ""; return; }
    nak.innerHTML = s.elementy.map((el) => `<div class="el ${el.id === this._sel ? "zazn" : ""} ${this._ramki ? "" : "bez-ramek"}" data-id="${el.id}"
        title="${esc(TYPY[el.typ]?.[0] || el.typ)}${el.encja ? ": " + esc(el.encja) : ""}">${el.id === this._sel ? '<div class="uchwyt"></div>' : ""}</div>`).join("");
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
      if (this._strona?.typ === "wbudowana") return;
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
    let typ = dane.typ;
    const pola = {};
    if (dane.encja) {
      const dom = dane.encja.split(".")[0];
      typ = dom === "weather" ? "pogoda" : dom === "todo" ? "zadania" : dom === "calendar" ? "kalendarz" : "encja";
      pola.encja = dane.encja;
    }
    const dom = this._meta.domyslne[typ];
    if (!dom) return;
    const [W, H] = this._meta.rozmiar;
    const k = this._krok, sn = (v) => Math.round(v / k) * k;
    const w = dom.w, h = dom.h;
    const x = Math.min(Math.max(sn((px ?? W / 2) - w / 2), 0), Math.max(0, W - w));
    const y = Math.min(Math.max(sn((py ?? H / 2) - h / 2), 0), Math.max(0, H - h));
    const el = { id: losoweId("e"), typ, x, y, ...klon(dom), ...pola };
    el.x = x; el.y = y;
    this._zmiana(() => { s.elementy.push(el); this._sel = el.id; });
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
    if (cel && ["INPUT", "SELECT", "TEXTAREA"].includes(cel.tagName)) return;
    const ctrl = e.ctrlKey || e.metaKey;
    if (ctrl && e.key.toLowerCase() === "z") { e.preventDefault(); e.shiftKey ? this._ponow() : this._cofnij(); return; }
    if (ctrl && e.key.toLowerCase() === "y") { e.preventDefault(); this._ponow(); return; }
    if (ctrl && e.key.toLowerCase() === "s") { e.preventDefault(); this._zapisz(); return; }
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

  // ── Prawa kolumna: właściwości ───────────────────────────────────────────
  _rysujPrawa() {
    const prawa = this.shadowRoot.getElementById("prawa");
    const s = this._strona, el = this._el;
    if (!s) { prawa.innerHTML = ""; return; }
    if (s.typ === "wbudowana") {
      prawa.innerHTML = this._polaStrony(s) + `<h2>Strona wbudowana</h2><div class="info">„${esc(s.nazwa)}” jest rysowana kodem integracji.
        Możesz zmienić jej nazwę, kolejność albo ją wyłączyć.</div>`;
      this._podepnijPolaStrony(prawa, s);
      return;
    }
    if (!el) {
      prawa.innerHTML = this._polaStrony(s) + `<h2>Jak edytować</h2><div class="info">
        Przeciągnij element albo encję z lewej kolumny na ekran (albo kliknij, żeby dodać na środku).<br><br>
        Kliknij element, żeby go zaznaczyć: przesuwasz myszą, rozmiar zmienia niebieski uchwyt w rogu.<br><br>
        <b>Strzałki</b> – przesunięcie o 1 px (z Shift o 10 px)<br>
        <b>Delete</b> – usuń · <b>Ctrl+D</b> – duplikuj<br>
        <b>Ctrl+Z / Ctrl+Y</b> – cofnij / ponów · <b>Ctrl+S</b> – zapisz<br><br>
        Napisy 12, 16 i 21 px używają ostrej czcionki pikselowej; większe – Nunito.
        Zmiany trafiają na panel po zapisaniu.</div>`;
      this._podepnijPolaStrony(prawa, s);
      return;
    }
    const pola = [...(POLA[el.typ] || []), ...POLA_WIDOCZNOSC];
    prawa.innerHTML = `
      <h2>${esc(TYPY[el.typ]?.[0] || el.typ)}</h2>
      <div class="przyciski">
        <button data-a="dup">Duplikuj</button><button data-a="gora">Na wierzch</button>
        <button data-a="dol">Pod spód</button><button data-a="usun">Usuń</button>
      </div>
      <div class="siatka4">${["x", "y", "w", "h"].map((p) =>
        `<label><span>${{ x: "X", y: "Y", w: "Szer.", h: "Wys." }[p]}</span><input type="number" data-poz="${p}" value="${el[p]}"></label>`).join("")}</div>
      ${pola.filter(([, , , war]) => !war || war(el, this._wart.bind(this)))
        .map(([pole, rodzaj, etyk]) => this._pole(el, pole, rodzaj, etyk)).join("")}`;
    prawa.querySelectorAll("button[data-a]").forEach((b) => b.addEventListener("click", () => {
      ({ dup: () => this._duplikuj(), gora: () => this._kolejnosc(true), dol: () => this._kolejnosc(false), usun: () => this._usunElement() })[b.dataset.a]();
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

  // ── Ustawienia strony: czas w rotacji i warunek pokazania ───────────────
  _polaStrony(s) {
    const opc = (lista, v) => lista.map(([k, n]) => `<option value="${esc(k)}" ${String(k) === String(v) ? "selected" : ""}>${esc(n)}</option>`).join("");
    const domyslny = this._meta.zmiana_co ? `co ${this._meta.zmiana_co} min` : "wyłączona";
    const war = s.warunek || "zawsze";
    const kal = war === "kalendarz";
    const encje = kal ? this._listaEncji("calendar") : this._listaEncji();
    const st = this._hass.states[s.warunek_encja || ""];
    return `<h2>Strona „${esc(s.nazwa)}”</h2>
      <label class="pole"><span>Czas wyświetlania w rotacji</span><select data-sp="czas_min" data-num="1">${opc(CZAS_STRONY.map(([k, n]) =>
        [k, k ? n : `${n} (encja „Zmiana strony co”: ${domyslny})`]), s.czas_min || 0)}</select></label>
      <div class="pole"><span>Pokazuj w godzinach (puste = całą dobę)</span>
        <div class="siatka4" style="grid-template-columns:1fr auto 1fr;align-items:center;margin:0">
        <input type="time" data-sp="godz_od" value="${esc(s.godz_od || "")}"><span>–</span><input type="time" data-sp="godz_do" value="${esc(s.godz_do || "")}"></div></div>
      <label class="pole"><span>Pokazuj stronę</span><select data-sp="warunek">${opc(WARUNKI_STRONY, war)}</select></label>
      ${war === "zawsze" ? "" : `
      <label class="pole"><span>${kal ? "Kalendarz" : "Encja"}</span><input type="text" list="sp_encje" data-sp="warunek_encja"
        value="${esc(s.warunek_encja || "")}" placeholder="${kal ? "calendar.…" : "sensor.…"}">
        <datalist id="sp_encje">${encje.map((e) => `<option value="${esc(e.id)}">${esc(e.nazwa)}</option>`).join("")}</datalist>
        <div class="pomoc">${st ? esc(st.attributes.friendly_name || "") + (kal ? "" : " · stan: " + esc(st.state)) : s.warunek_encja ? '<span class="blad">nie ma takiej encji</span>' : ""}</div></label>
      ${kal ? `<label class="pole"><span>Kiedy</span><select data-sp="warunek_dzien">${opc(DZIEN_WARUNKU, s.warunek_dzien || "jutro")}</select></label>` : ""}
      <label class="pole"><span>${kal ? "Tytuł zawiera (opcjonalnie, np. plastik, papier)" : "Stan albo liczba (kilka stanów po przecinku)"}</span>
        <input type="text" data-sp="warunek_wartosc" value="${esc(s.warunek_wartosc || "")}"></label>`}
      <label class="pole bool"><input type="checkbox" data-sp="pomin_puste" ${s.pomin_puste ? "checked" : ""}><span>Pomiń stronę, gdy wszystkie elementy z warunkiem widoczności są ukryte</span></label>
      <label class="pole bool"><input type="checkbox" data-sp="od_razu" ${s.od_razu ? "checked" : ""}><span>Gdy strona się pojawi, pokaż ją od razu (raz)</span></label>
      <div class="pomoc" style="margin-bottom:12px">Strona bez spełnionego warunku jest pomijana w rotacji i przy dotknięciu przycisku.</div>`;
  }

  _podepnijPolaStrony(box, s) {
    box.querySelectorAll("[data-sp]").forEach((inp) => inp.addEventListener("change", () => {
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
    okno.innerHTML = `<div class="okno-w"><div class="okno-g"><button data-o="gora" title="Folder wyżej">◀</button>
      <b>Multimedia</b><span class="sciezka"></span><span class="odstep"></span>
      <button data-o="folder" title="Element pokazuje kolejno wszystkie zdjęcia z tego folderu">Pokaz slajdów z folderu</button>
      <button data-o="wgraj">Wgraj tutaj…</button><input type="file" accept="image/*" hidden><button data-o="x">Zamknij</button></div>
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

  _odswiezPolaPolozenia() {
    const el = this._el;
    if (!el) return;
    this.shadowRoot.querySelectorAll("input[data-poz]").forEach((inp) => { inp.value = el[inp.dataset.poz]; });
  }

  _pole(el, pole, rodzaj, etyk) {
    const v = this._wart(el, pole);
    const id = `p_${pole}`;
    const sel = (opcje) => `<select data-pole="${pole}" data-rodzaj="${rodzaj}">${opcje.map(([k, n]) =>
      `<option value="${esc(k)}" ${String(k) === String(v) ? "selected" : ""}>${esc(n)}</option>`).join("")}</select>`;
    let wej;
    if (rodzaj === "bool") {
      return `<label class="pole bool"><input type="checkbox" data-pole="${pole}" data-rodzaj="bool" ${v ? "checked" : ""}><span>${esc(etyk)}</span></label>`;
    } else if (rodzaj === "rozmiar") {
      wej = sel(this._meta.rozmiary.map((r) => [r, [12, 16, 21].includes(r) ? `${r} px – pikselowa` : `${r} px`]));
    } else if (rodzaj === "rozmiar_maly") {
      wej = sel([[12, "12 px"], [16, "16 px"]]);
    } else if (rodzaj === "tekst") {
      wej = `<input type="text" data-pole="${pole}" data-rodzaj="text" value="${esc(v)}">
        <div class="pomoc">{podpis} – podpis z ustawień, {imieniny} – dzisiejsze imieniny, {swieto} – co dziś wypada. Szablony jak w Home Assistant, np.
        <code>{{ states('sensor.temperatura') }} °C</code> albo
        <code>{{ state_attr('sun.sun', 'next_rising') | as_timestamp | timestamp_custom('%H:%M') }}</code>
        – liczone co minutę.</div>`;
    } else if (rodzaj === "rozmiar_kal") {
      wej = sel([[12, "12 px"], [16, "16 px"], [21, "21 px"]]);
    } else if (rodzaj === "tlo") {
      wej = sel([["brak", "brak"], ["ramka", "ramka (obrys)"], ["czarne", "czarne – białe napisy"]]);
    } else if (rodzaj === "kierunek") {
      wej = sel([["poziomo", "pozioma —"], ["pionowo", "pionowa |"]]);
    } else if (rodzaj === "godziny") {
      wej = sel(GODZINY);
    } else if (rodzaj === "widok") {
      wej = sel(WIDOKI);
    } else if (rodzaj === "wyglad") {
      wej = sel(WYGLADY);
    } else if (rodzaj === "kiedy") {
      wej = sel(KIEDY);
    } else if (rodzaj === "co_ile") {
      wej = sel(CO_ILE);
    } else if (rodzaj === "okres") {
      wej = sel(OKRESY) + `<div class="pomoc">Słupki ze statystyk długoterminowych – encja musi je mieć (jak w panelu Energia).</div>`;
    } else if (rodzaj === "agregacja") {
      wej = sel(AGREGACJE);
    } else if (rodzaj === "liczba_slupki") {
      wej = sel(LICZBA_SLUPKI);
    } else if (rodzaj === "data_z") {
      wej = sel(DATA_ZRODLA);
    } else if (rodzaj === "wyglad_odl") {
      wej = sel(WYGLAD_ODL);
    } else if (rodzaj === "po_terminie") {
      wej = sel([["ukryj", "ukryj element"], ["pokaz", "pokaż „3 dni temu”"]]);
    } else if (rodzaj === "jutro_od") {
      wej = sel(JUTRO_OD);
    } else if (rodzaj === "wyr") {
      wej = sel(WYROWNANIE);
    } else if (rodzaj === "styl") {
      wej = sel(STYLE);
    } else if (rodzaj === "precyzja") {
      wej = sel(PRECYZJA);
    } else if (rodzaj === "pokaz_co") {
      wej = sel(POKAZ_CO);
    } else if (rodzaj === "wyglad_paska") {
      wej = sel([["pasek", "pasek"], ["bateria", "bateria (z biegunem)"]]);
    } else if (rodzaj === "napis") {
      wej = sel([["procent", "procent (65%)"], ["wartosc", "wartość z jednostką (7,8 m³)"], ["brak", "bez napisu"]]);
    } else if (rodzaj === "wypelnienie_paska") {
      wej = sel([["czarne", "czarne"], ["szare", "jasnoszare (kropki)"]]);
    } else if (rodzaj === "alarm") {
      wej = sel([["brak", "nie"], ["ponizej", "gdy wartość poniżej progu (np. słaba bateria)"], ["powyzej", "gdy wartość powyżej progu (np. pełne szambo)"]]);
    } else if (rodzaj === "sortuj") {
      wej = sel([["poziom", "od najsłabszej"], ["nazwa", "po nazwie"]]);
    } else if (rodzaj === "kolumny") {
      wej = sel([[1, "1"], [2, "2"]]);
    } else if (rodzaj === "liczba") {
      wej = `<input type="number" step="any" data-pole="${pole}" data-rodzaj="liczba" value="${v === null || v === undefined ? "" : esc(v)}">`;
    } else if (rodzaj === "pokaz_gdy") {
      wej = sel(WARUNKI) + `<div class="pomoc">Ukryty element nie rysuje się na panelu (ramka zostaje w edytorze).
        Np. alert tylko przy ostrzeżeniu, pogoda na jutro gdy lista zadań ma stan 0.</div>`;
    } else if (rodzaj === "dopasowanie") {
      wej = sel(DOPASOWANIE);
    } else if (rodzaj === "dithering") {
      wej = sel(DITHERING);
    } else if (rodzaj === "zdjecie") {
      // <div>, nie <label> – w środku są przyciski
      return `<div class="pole"><span>${esc(etyk)}</span>
        <div class="przyciski zdj"><button type="button" data-zdj="wybierz">Wybierz z multimediów…</button>
        <button type="button" data-zdj="wgraj">Wgraj z komputera…</button><input type="file" accept="image/*" hidden></div>
        <input type="text" data-pole="${pole}" data-rodzaj="text" value="${esc(v)}" placeholder="media-source://… albo https://…">
        <img class="zdjMin" hidden>
        <div class="pomoc">Strona ze zdjęciem wyświetla się w 4 odcieniach szarości (pełne odświeżenie, ok. 5 s).
        Wgrane zdjęcia są w Multimediach HA (folder sihnote). Zdjęcie na cały ekran pokażesz też akcją
        <code>sih_panel.pokaz_zdjecie</code> albo z przeglądarki na stronie modułu.</div></div>`;
    } else if (rodzaj.startsWith("int:")) {
      const [, mn, mx] = rodzaj.split(":");
      wej = `<input type="number" min="${mn}" max="${mx}" data-pole="${pole}" data-rodzaj="int" value="${esc(v)}">`;
    } else if (rodzaj === "format") {
      wej = `<input type="text" list="${id}_l" data-pole="${pole}" data-rodzaj="text" value="${esc(v)}">
        <datalist id="${id}_l">${this._meta.formaty_czasu.map((f) => `<option value="${esc(f)}">`).join("")}</datalist>
        <div class="pomoc">${esc(POMOC_CZASU)}</div>`;
    } else if (rodzaj.startsWith("encja")) {
      const dom = rodzaj.split(":")[1];
      const st = this._hass.states[v];
      wej = `<input type="text" list="${id}_l" data-pole="${pole}" data-rodzaj="encja" value="${esc(v)}" placeholder="${dom ? "domyślna" : "sensor.…"}">
        <datalist id="${id}_l">${this._listaEncji(dom).map((e) => `<option value="${esc(e.id)}">${esc(e.nazwa)}</option>`).join("")}</datalist>
        <div class="pomoc">${st ? esc(st.attributes.friendly_name || "") + " · stan: " + esc(st.state) + " " + esc(st.attributes.unit_of_measurement || "") : v ? '<span class="blad">nie ma takiej encji</span>' : ""}</div>`;
    } else if (rodzaj === "atrybut") {
      const st = this._hass.states[el.encja];
      const atr = st ? Object.keys(st.attributes).filter((a) => !["friendly_name", "icon", "entity_picture"].includes(a)) : [];
      wej = sel([["", "— stan encji —"], ...atr.map((a) => [a, `${a}: ${String(st.attributes[a]).slice(0, 30)}`])]);
    } else if (rodzaj === "ikona") {
      wej = `<div class="ikonaPodglad"><input type="text" list="${id}_l" data-pole="${pole}" data-rodzaj="ikona" value="${esc(v)}" placeholder="mdi:…">
        <ha-icon icon="${esc(v && v !== "brak" ? v : "")}"></ha-icon></div><datalist id="${id}_l"></datalist>`;
    } else {
      wej = `<input type="text" data-pole="${pole}" data-rodzaj="text" value="${esc(v)}">`;
    }
    return `<label class="pole"><span>${esc(etyk)}</span>${wej}</label>`;
  }

  _podepnijPole(el, inp) {
    const pole = inp.dataset.pole, rodzaj = inp.dataset.rodzaj;
    const odczyt = () => {
      if (rodzaj === "bool") return inp.checked;
      if (rodzaj === "int") return Math.round(Number(inp.value) || 0);
      if (rodzaj === "liczba") return inp.value.trim() === "" ? null : Number(inp.value.replace(",", "."));
      if (inp.tagName === "SELECT") {
        const v = inp.value;
        return ["rozmiar", "rozmiar_maly", "rozmiar_kal", "precyzja", "godziny", "co_ile", "pokaz_co", "kolumny", "jutro_od"].includes(rodzaj) ? Number(v) : v;
      }
      return inp.value;
    };
    let przed = null;
    inp.addEventListener("focus", () => { przed = JSON.stringify(this._strony); });
    // Na żywo: model + podgląd (bez wpisu w historii przy każdym znaku)
    inp.addEventListener("input", () => {
      if (rodzaj === "bool" || inp.tagName === "SELECT") return;
      if (przed === null) przed = JSON.stringify(this._strony);
      el[pole] = odczyt();
      if (rodzaj === "ikona") {
        const ik = inp.parentElement.querySelector("ha-icon");
        if (ik) ik.icon = el[pole] && el[pole] !== "brak" ? el[pole] : "";
        this._podpowiedzIkon(inp);
      }
      this._ustawDirty(true);
      this._rysujScene();
      this._podglad();
    });
    inp.addEventListener("change", () => {
      const nowa = odczyt();
      if (przed === null) przed = JSON.stringify(this._strony);
      if (rodzaj === "kierunek" && nowa !== this._wart(el, "kierunek")) {
        const [w, h] = [el.w, el.h];
        el.w = h; el.h = w;
      }
      el[pole] = nowa;
      if (przed !== JSON.stringify(this._strony)) { this._hist.push(przed); this._fut = []; }
      przed = JSON.stringify(this._strony);
      this._ustawDirty(true);
      this._rysujScene();
      if (["encja", "styl", "kierunek", "tlo", "widok", "wyglad", "pokaz_gdy", "wyglad_paska", "napis", "alarm", "data_z", "wyglad_odl"].includes(rodzaj) || pole === "nazwa") this._rysujPrawa();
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

  async _pobierzPodglad() {
    const s = this._strona;
    if (!s) return;
    const nr = ++this._seq;
    try {
      const akt = this._strony.filter((x) => x.aktywna !== false);
      const lista = akt.length ? akt : this._strony.slice(0, 1);
      const pozycja = [Math.max(0, lista.indexOf(s)), lista.length];
      const { png } = await this._ws({ type: "sih_panel/podglad", entry_id: this._entry, strona: s, pozycja });
      if (nr !== this._seq) return;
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
      this._rysujZakladki();
      return true;
    } catch (e) {
      this._status("Nie zapisano: " + this._blad(e), true);
      return false;
    }
  }

  async _pokazNaPanelu() {
    if (this._dirty && !(await this._zapisz())) return;
    const s = this._strona;
    if (s.aktywna === false) { this._status("Strona jest wyłączona – włącz „przełączana przyciskiem”", true); return; }
    try {
      const r = await this._ws({ type: "sih_panel/pokaz", entry_id: this._entry, strona: s.id });
      this._naPanelu = r.biezaca;
      this._rysujZakladki();
      this._status("Wysłano na panel");
    } catch (e) { this._status(this._blad(e), true); }
  }
}

if (!customElements.get("sih-panel-editor")) customElements.define("sih-panel-editor", SihPanelEditor);
