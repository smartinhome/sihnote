# SIH Note

> **English:** SIH Note is a 4.2″ black-and-white e-paper desk panel (WeAct 4.2″ + ESP32-C3).
> Pages are designed entirely in Home Assistant with a drag-and-drop editor (entities, progress bars,
> battery levels, weather, calendar, to-do lists, photos in 4 grey levels); the module only displays
> them and reports touch-button events. This repository contains the Home Assistant integration
> (`custom_components/sih_panel`, installable from the Marketplace) and the ESP-IDF firmware.
> The documentation below is in Polish.

Panel e-ink na biurko (WeAct 4,2″ czarno-biały + ESP32-C3). Wygląd stron układa się wyłącznie
w Home Assistant, a moduł tylko je wyświetla i zgłasza dotknięcia przycisku.

![Pulpit](docs/podglad-pulpit-2x.png)

## Architektura

```
┌──────────────────────── Home Assistant ────────────────────────┐
│  integracja SIH Note (custom_components/sih_panel)             │
│   • edytor stron w pasku bocznym                               │
│   • zbiera dane: pogoda, listy zadań, dowolne encje            │
│   • rysuje stronę 400×300 (1 bit albo 4 odcienie szarości)     │
│   • wysyła ją do modułu co minutę i od razu po zmianie encji   │
│   • encje: podgląd, przycisk, strona, Wi-Fi, aktualizacje      │
└─────────▲───────────────────────────────────────┬──────────────┘
  WebSocket /api/zdarzenia                         │ POST /api/obraz
  (przycisk, stan, sygnał)                         │ (klucz z parowania)
┌─────────┴───────────────────────────────────────▼──────────────┐
│  moduł SIH Note (firmware/, ESP-IDF)                           │
│   • strona WWW: Wi-Fi, stan ekranu, aktualizacje, system       │
│   • sterownik SSD1683: szybkie i pełne odświeżanie, szarości   │
│   • ekrany własne: konfiguracja Wi-Fi, „dodaj do HA” (QR)      │
│   • mDNS _sihnote._tcp → HA sam wykrywa moduł                  │
└────────────────────────────────────────────────────────────────┘
```

Moduł nie wymaga ESPHome ani konfiguracji w YAML. Wystarczy go podłączyć do Wi-Fi i dodać w HA.

**Szybkie odświeżanie bez błysku i bez szarzenia.** Fabryczny przebieg szybkiego odświeżania
zapisany w panelu przy każdej zmianie błyska bielą, a po nim białe tło po chwili szarzeje i szumi.
Dlatego SIH Note, tak jak SIHOS17, wgrywa przy szybkim odświeżaniu własną tablicę przebiegu
(komenda 0x32, format „black/white mode” z dokumentacji SSD1683):
- piksele, które się zmieniły, dostają 15 klatek (0,3 s) sterowania do czerni albo bieli;
- wszystkie piksele dostają krótkie podtrzymanie swojego koloru, żeby tło nie traciło bieli;
- na końcu kontroler rozładowuje piksele (EOPT 0x22, jak zaleca dokumentacja). Bez tego napięcie
  zostaje na pikselach i obraz po chwili szarzeje.

Napięcia (VGH, VSH, VSL, VCOM) zostają fabryczne z pamięci panelu. Kontroler nie jest usypiany.
Co 30 szybkich odświeżeń jest jedno pełne, które czyści ślady i przy którym mignięcie jest normalne.

**Drobne punkty na białym tle przy włączonym zasilaniu.** Radio Wi-Fi pracujące bez przerwy tuż
przy panelu zakłóca e-papier: po odświeżeniu na bieli pojawiają się rozsiane punkty, a po odłączeniu
zasilania obraz zostaje czysty. Dlatego, tak jak ESPHome, SIH Note domyślnie włącza oszczędzanie
energii Wi-Fi (radio budzi się tylko na ramki od routera). Moc nadajnika można też zmniejszyć.

Na stronie modułu (Ekran → Ustawienia panelu) można zmienić:
- **oszczędzanie energii Wi-Fi**: domyślnie włączone;
- **moc nadajnika Wi-Fi**: od 20 dBm do 5 dBm. Zmniejszaj, dopóki sygnał jest dobry;
- **przebieg szybkiego odświeżania**: własny bez błysku (domyślnie) albo fabryczny z panelu;
- **siłę własnego przebiegu**: od 8 do 40 klatek. Więcej daje pełniejszą czerń i biel kosztem czasu;
- **rozładowanie pikseli** po odświeżeniu: domyślnie włączone;
- **temperatura przebiegu**: „z czujnika panelu +15 °C” odczytuje czujnik kontrolera (rejestr 0x1B) i wybiera przebieg jak dla temperatury o 15 °C wyższej – krótszy i łagodniejszy, mniej szumów na bieli, a nadal podąża za temperaturą otoczenia. Stała wartość (5–50 °C) wyłącza czujnik. Panel WWW pokazuje ostatni odczyt czujnika i temperaturę przebiegu
- **pełne odświeżenie: biel, potem obraz** (domyślnie włączone): pełny przebieg czyści ekran do bieli, a obraz rysuje się szybkim przebiegiem, tak samo jak przy zwykłym szybkim odświeżaniu. Fabryczny pełny przebieg na części egzemplarzy zostawia na bieli drobne ziarno, a przejścia szybkiego są głębokie (jak w [oxymesh PR #8](https://github.com/tduh42/oxymesh/pull/8)). Wyłączenie wraca do rysowania obrazu od razu przebiegiem pełnym
- **pełne odświeżenie jak GxEPD2**: temperatura `0x1A 0x6E` przed wczytaniem przebiegu, jak w GxEPD2
  i sterowniku waveshare w ESPHome. W nowszych panelach GDEY042T81 daje czystszą biel;
- **szybkie odświeżanie**: docisk wszystkich pikseli albo tylko zmienione piksele;
- **temperaturę przebiegu**: dotyczy tylko przebiegu fabrycznego;
- **częstość pełnego odświeżenia**: od co 5 do co 60 szybkich;
- **VCOM**: od −0,2 do −3,0 V. Wpisywany jest po wczytaniu przebiegu z panelu, bo wczytanie przywraca fabryczny VCOM;
- **sekwencję startową producenta** z dokumentacji E042A87;
- **usypianie kontrolera** po odświeżeniu: domyślnie wyłączone.

Na płytce WeAct zworki SB3/SB4/SB5 wybierają zasilanie: SB3 to tylko 3,3 V, a SB4 i SB5 to 3,3–5 V przez stabilizator.
Zworka „4-Lines SPI” musi pozostać zwarta, bo firmware używa linii D/C.

## Pierwsze uruchomienie

### 1. Wgranie firmware (raz, kablem USB)

1. Pobierz `sih-note-full.bin` z [Releases](https://github.com/smartinhome/sihnote/releases).
2. Otwórz w Chrome albo Edge stronę **https://espressif.github.io/esptool-js/**.
3. Podłącz moduł kablem USB i kliknij **Connect**, a potem wybierz port (USB JTAG/serial).
   Jeśli portu nie ma, odłącz moduł i podłącz go ponownie z wciśniętym przyciskiem BOOT.
4. Kliknij **Erase Flash**.
5. W polu adresu wpisz `0x0`, wybierz plik `sih-note-full.bin` i kliknij **Program**.
6. Po zakończeniu odłącz i podłącz moduł ponownie.

Kolejne wersje instalują się już przez Wi-Fi: na stronie modułu wybierz **Aktualizacje** albo
wgraj plik `sih-note.bin`.

## Aktualizacje z Home Assistant

Obie aktualizacje pojawiają się w Ustawienia → Aktualizacje:
- **Firmware** (encja urządzenia SIH Note): moduł sam pobiera nowe wydanie z GitHub, a HA pokazuje postęp
  i czeka, aż moduł wróci po restarcie;
- **integracja**: aktualizuje ją Marketplace (repozytorium dodane przez *Dodaj z linku*). Nowa wersja
  zacznie działać po ponownym uruchomieniu HA, o czym przypomni komunikat w Naprawach.

Domyślnie proponowane są tylko wersje stabilne. Wersje beta włącza się w opcjach integracji:
Ustawienia → Urządzenia i usługi → SIH Note → Konfiguruj → **Aktualizacje: także wersje beta**.

### 2. Wi-Fi

Ekran pokazuje nazwę sieci modułu **SIH-Note-XXXX** (hasło `smartinhome`) i kod QR.

1. Połącz się z tą siecią telefonem. Strona konfiguracji otworzy się sama, a jeśli nie, wejdź na `http://192.168.4.1`.
2. Wybierz swoją sieć Wi-Fi i wpisz hasło.

Po połączeniu ekran pokaże adres modułu i napis „Dodaj do Home Assistant”.

### 3. Dodanie do Home Assistant

1. Skopiuj `custom_components/sih_panel` do `/config/custom_components/` (albo zainstaluj przez HACS)
   i zrestartuj HA.
2. HA sam wykryje moduł: **Ustawienia → Urządzenia i usługi → Wykryte: SIH Note → Dodaj**.
   Jeśli moduł nie pojawi się na liście, dodaj integrację **SIH Note** i wpisz adres z ekranu.
3. Strony ułóż w edytorze: pasek boczny HA → **SIH Note** (tylko administrator).

Moduł przyjmuje obrazy tylko od Home Assistant, z którym został sparowany. Żeby przenieść go do
innego HA, na stronie modułu kliknij **Pulpit → Odłącz od Home Assistant**.

### Przejście z wersji na ESPHome

Kreator dodawania modułu pyta, czy przenieść strony ze starego panelu („SIH Panel” z ESPHome).
Strony, ustawienia i automatyzacje na akcjach `sih_panel.*` zostają bez zmian. Stare urządzenie
ESPHome można potem usunąć.

## Przycisk

| Gest | Działanie |
|---|---|
| krótkie dotknięcie | następna strona – od razu przy dotknięciu |
| podwójne | poprzednia strona – tylko po włączeniu w panelu modułu (System → Serwis); wtedy krótkie dotknięcie działa dopiero po puszczeniu przycisku i krótkiej przerwie |
| długie (≥ 0,8 s) | powrót na stronę domyślną (w edytorze **strona domyślna**; bez niej – pierwsza) |
| 10 s (albo BOOT 5 s) | zapomnienie Wi-Fi i powrót do konfiguracji |

**Ustawienia fabryczne:** strona modułu → **System → Serwis → Ustawienia fabryczne** (podwójne potwierdzenie).
Kasuje sieć Wi-Fi, parowanie z Home Assistant i wszystkie ustawienia ekranu i modułu; firmware zostaje.
Moduł uruchamia się jako punkt dostępowy, a w HA trzeba usunąć SIH Note i dodać go ponownie.

Każde dotknięcie zmienia też encję zdarzeń **Przycisk** i wysyła zdarzenie `sih_panel_przycisk`
(`typ`, `strona`). Oba nadają się do własnych automatyzacji.

Przy stronie domyślnej można ustawić **wracaj na nią po … min**: jeśli nikt nie dotknie przycisku
przez ten czas, panel sam wraca na stronę domyślną.

## Zdjęcie z telefonu lub komputera

Na stronie modułu (adres modułu w przeglądarce → **Pulpit → Zdjęcie**) wybierz albo upuść zdjęcie.
Przeglądarka pokazuje podgląd w 4 odcieniach, a po **Wyślij na ekran** moduł przekazuje zdjęcie do
Home Assistant. HA zapisuje je w Multimediach (`sihnote`) i pokazuje na stronie „Zdjęcie”, tak samo
jak akcja `sih_panel.pokaz_zdjecie`. Moduł musi być połączony z HA – sam zdjęcia nie przerabia.

## Akcje

- `sih_panel.odswiez` – narysuj i wyślij teraz, z pełnym odświeżeniem ekranu
- `sih_panel.pokaz_strone` – `strona: Pulpit` (nazwa z edytora, numer od 0 albo `test`)
- `sih_panel.nastepna_strona` – `krok: 1` / `-1`
- `sih_panel.pokaz_zdjecie` – zdjęcie z **Multimediów HA** (w oknie akcji można je wybrać albo od razu
  wgrać) na cały ekran w 4 odcieniach szarości. Akcja tworzy stronę „Zdjęcie” i przełącza na nią panel;
  kolejne zdjęcia podmieniają zdjęcie na tej stronie.

`pokaz_strone` i `pokaz_zdjecie` mają opcjonalne pole `na_ile` (np. `00:02:00`): po tym czasie panel
wraca na stronę sprzed zmiany. Dotknięcie przycisku w tym czasie kończy to wcześniej. Przykład:
po dzwonku klatka z kamery (`media-source://camera/camera.brama`) na 2 minuty.

Bieżącą stronę pokazuje i zmienia encja **Strona** (`select`), na przykład z karty na pulpicie
albo w automatyzacji `select.select_option`. Panel pamięta stronę po restarcie HA.

Encja **Zmiana strony co** (`number`, w minutach, na stronie urządzenia w sekcji Konfiguracja)
włącza automatyczne przełączanie stron po kolei, jak pokaz slajdów; `0` wyłącza. Zmiana strony
przyciskiem albo akcją liczy czas od nowa, a strona pokazana „na chwilę” ma pierwszeństwo.
Przy włączonym przełączaniu panel nie wraca na stronę domyślną po bezczynności. Wartość można
też ustawiać w automatyzacji, np. przełączanie w dzień, a wyłączenie w nocy (`number.set_value`).

Na stronie urządzenia są też:
- **Temperatura układu**: czujnik w krzemie ESP32-C3. Przy pracy Wi-Fi jest zwykle o 20–35 °C wyższa
  niż w pomieszczeniu, więc nadaje się do pilnowania przegrzania, nie do mierzenia temperatury pokoju;
- **Temperatura przy ekranie**: czujnik sterownika e-papieru, bliski temperaturze otoczenia,
  odczytywany przy odświeżeniu ekranu;
- **Następna strona**: jak dotknięcie przycisku na module, np. na karcie pulpitu albo w automatyzacji;
- **Pełne odświeżenie**: bieżąca strona od nowa pełnym odświeżeniem, które czyści ślady poprzednich obrazów;
- **Pełne odświeżenie co … szybkich**: co tyle szybkich odświeżeń moduł sam robi jedno pełne
  (to samo ustawienie co na stronie modułu, zapisywane w module). Mniejsza liczba daje czystszy obraz,
  ale ekran częściej miga;
- **Uruchom ponownie**: restart modułu, np. w automatyzacji.

Temperatury odświeżają się co minutę.

## Edytor stron

Strona to lista elementów w pikselach ekranu 400×300, zapisywana w `.storage/sih_panel.<entry_id>`.

- Elementy i encje przeciąga się z lewej kolumny na ekran.
- Ramkę przesuwa się myszą, a rozmiar zmienia uchwytem w rogu.
- Właściwości elementu ustawia się w prawej kolumnie.

Obraz pod ramkami rysuje integracja tym samym kodem co dla modułu, więc podgląd zgadza się
z e-papierem piksel w piksel.

| Element | Co pokazuje |
|---|---|
| Tekst | stały napis (`{podpis}` = podpis z ustawień), opcjonalnie białe na czarnym |
| Encja | stan lub atrybut encji: *wiersz* (nazwa … wartość), *kafel* (nazwa nad dużą wartością), *sama wartość*; ikona automatyczna wg typu encji albo dowolna `mdi:` |
| Zegar / data | format z polami `{HH} {MM} {D} {DD} {MC} {RRRR} {dzien} {miesiaca} {miesiac}` |
| Pogoda | wygląd do wyboru: **ikona i opis** („…, potem …” i zakres na dziś), **duża temperatura**, **jeden wiersz**, **prognoza na kolejne dni** (2–8 kolumn: dzień, ikona, max, min) albo **prognoza godzinowa** (co 1/2/3/6 h). Do tego opcjonalnie temperatura odczuwalna, wilgotność, wiatr z kierunkiem, ciśnienie i szansa opadów |
| Lista zadań | pozycje do zrobienia z encji `todo` |
| Encja – styl „wykres” | jak kafelek HA z wykresem: ikona i nazwa, wartość, a pod nimi wykres historii z recordera (1 h – tydzień) z jasnoszarym wypełnieniem z kropek – obraz zostaje czarno-biały, więc działa szybkie odświeżanie |
| Encja – alerty | czujniki alarmowe (bezpieczeństwo, dym, gaz, czad, zalanie, problem…) po polsku; **MeteoAlarm** opisany z kodów poziomu i rodzaju (np. „Żółte ostrzeżenie: śnieg i oblodzenie”, „brak ostrzeżeń”), niezależnie od języka kanału. Przy aktywnym alercie element rysuje się białym na czarnym (opcja „Alert: białe na czarnym”) |
| Encja – kafelek | **Tło kafelka**: ramka (obrys o wybranej grubości) albo czarne tło z białymi napisami, z **zaokrąglonymi rogami** – dla każdego stylu encji (wartość, wiersz, kafel, wykres) |
| Pasek / bateria | liczba z encji (albo atrybutu) jako wypełnienie: postęp pralki, poziom wody, szambo, stan naładowania magazynu energii. Wygląd **pasek** albo **bateria** (z biegunem), poziomo lub pionowo, ciągły albo w segmentach, czarny albo jasnoszary. Zakres min–max dowolny (np. 0–10 m³), napis: procent, wartość z jednostką albo bez. Opcje: nazwa, **znacznik progu** (np. cel ładowania 90%), **ładowanie** – błyskawica, gdy wskazana encja ma stan `on`/`charging` albo moc > 0, **alarm** – element białym na czarnym, gdy wartość spadnie poniżej / przekroczy próg |
| Baterie czujników | wszystkie encje z klasą *battery* (termometry, czujniki drzwi, piloty…), od najsłabszej: mała ikona baterii, nazwa bez dopisku „Bateria”, procent. Można pokazać tylko słabe (np. ≤ 30%), filtrować po nazwie, w 1 lub 2 kolumnach; baterie poniżej progu są białym na czarnym, nadmiar jako „+N więcej” |
| Szablony w tekście | element Tekst przyjmuje szablony Home Assistanta, np. `{{ states('sensor.temperatura') }} °C` – liczone przy każdym rysowaniu |
| Wiele encji naraz | w edytorze zaznacz encje na liście (filtr po **obszarze** i wyszukiwarka), wybierz styl, liczbę kolumn i tło, kliknij **Dodaj jako kafelki** – powstaje równa siatka pod istniejącymi elementami, jak karta w dashboardzie |
| Kalendarz | wydarzenia z encji `calendar`: **za ile dni** (najbliższy termin każdego rodzaju, np. „Plastik … za 3 dni” – do wywozu śmieci), **lista** najbliższych wydarzeń z datą albo **siatka miesiąca** (dziś w czarnym polu, dni z wydarzeniami podkreślone). Do tego widoki **najbliższe wydarzenie – duże** (z kolejnymi pod spodem) i **tydzień** (7 kolumn od dziś). Opcje: nagłówek, filtr słów (np. `plastik, papier`), format terminu (za ile dni / data / oba), limit wydarzeń i dni naprzód, godzina wydarzenia, **ikony wydarzeń** dobierane po tytule (plastik, papier, szkło, bio, zmieszane, gabaryty, urodziny, lekarz…) i wyróżnienie dziś/jutro białym na czarnym |
| Tło kafelka | ramka albo czarne tło z zaokrąglonymi rogami także dla pogody, kalendarza i listy zadań |
| Zdjęcie | zdjęcie z Multimediów HA (przycisk **Wybierz z multimediów**) albo wgrane z komputera (trafia do Multimedia → `sihnote`). Zdjęcie przechodzi na szarość i jest rozpraszane (dithering Atkinsona albo Floyda–Steinberga) do 4 odcieni panelu. Opcje: wypełnij / zmieść w ramce, automatyczny kontrast, jasność, kontrast. Strona ze zdjęciem wyświetla się w 4 odcieniach (pełne odświeżenie, ok. 5 s); inne elementy rysują się na zdjęciu, a kafelki z tłem je zakrywają. **Pokaz slajdów:** w oknie multimediów przycisk **Pokaz slajdów z folderu** – element pokazuje kolejno zdjęcia z folderu (co minutę … raz dziennie, po kolei albo losowo) |
| Ikona, Linia, Prostokąt | grafika (ikony Material Design po nazwie) |
| Sygnał Wi-Fi, Kropki stron | stan modułu |

Rozmiary 12, 16 i 21 px używają ostrej czcionki pikselowej TRMNL, a większe czcionki Nunito.
Strony *wbudowane* (np. test 4 odcieni szarości) są rysowane kodem w `pages.py`. W edytorze można
je tylko nazwać, przestawić albo wyłączyć.

Skróty: strzałki (z Shift o 10 px), Delete, Ctrl+D, Ctrl+Z / Ctrl+Y, Ctrl+S.

**Kiedy obraz trafia do modułu:**

- co minutę, ze względu na zegar;
- od razu, gdy zmieni się encja widoczna na bieżącej stronie. Pół sekundy zwłoki zbiera kilka
  zmian naraz, a kolejne wysyłki dzieli co najmniej 5 s.

Zmiana niewidoczna na ekranie (np. ta sama wartość po zaokrągleniu) niczego nie wysyła.

### Widoczność elementu

Każdy element ma na dole ustawień **Widoczność elementu** – jak karta warunkowa w HA: zawsze,
gdy encja ma stan (kilka stanów po przecinku, np. `on, triggered`), gdy go nie ma, albo gdy wartość
jest większa / mniejsza niż podana liczba. Ukryty element nie rysuje się na panelu, a zmiana stanu
encji warunku od razu odświeża ekran. Przykłady: alert pogodowy tylko przy ostrzeżeniu, prognoza
na jutro w miejscu listy zadań, gdy lista jest pusta (`todo.zakupy` ma stan `0`).

## Firmware

ESP-IDF 5.2, układ ESP32-C3, 4 MB flash z dwiema partycjami OTA. Plik `.bin` buduje tylko GitHub
Actions (`.github/workflows/build.yml`). Tag `vX.Y.Z` tworzy wydanie z plikami `sih-note.bin`
(aktualizacja OTA) i `sih-note-full.bin` (pierwsze wgranie od adresu 0x0).

| Pin | Funkcja |
|---|---|
| GPIO6 / 7 / 5 | SPI: CLK / MOSI / CS |
| GPIO4 / 3 / 0 | DC / RST / BUSY |
| GPIO1 | przycisk dotykowy TTP223 (stan wysoki = dotyk) |
| GPIO9 | BOOT |

**API modułu** (`firmware/components/ha_link`):

| Metoda i ścieżka | Opis |
|---|---|
| `GET /api/info` | id (MAC), wersja, czy sparowany |
| `POST /api/para {"token"}` | parowanie z HA (409, gdy moduł ma już innego właściciela) |
| `POST /api/obraz?tryb=auto\|pelny` | obraz z nagłówkiem `Authorization: Bearer <klucz>`: 15000 B (1 bit) albo 30000 B (dwa plany szarości) |
| `GET /api/zdarzenia` | WebSocket ze zdarzeniami `witaj`, `stan`, `przycisk` |

Testy rysowania i przycisku uruchamiane na komputerze: `firmware/test/test_host.c` (gcc albo `zig cc`).

## Podgląd bez HA

```
python tools/podglad.py       # PNG stron domyślnych do docs/
python tools/edytor_dev.py    # edytor na http://127.0.0.1:8766/ z przykładowymi encjami
python tools/mock_note.py     # strona WWW modułu na http://127.0.0.1:8720/ (udawany moduł)
```

## Testy integracji

Testy działają na prawdziwym rdzeniu HA (`pytest-homeassistant-custom-component`), z udawanym modułem:

```
pytest
```

Na Windows biblioteka testowa HA wymaga atrap modułów `fcntl` i `resource` w `PYTHONPATH`.
Plik conftest odblokowuje też gniazda dla pętli asyncio.

## Licencje

Kod SIH Note (integracja, firmware, panel modułu) jest na licencji [MIT](LICENSE).
Czcionki Nunito i TRMNL12/16/21 (Heavyweight Digital Type Foundry) są na licencji SIL OFL 1.1,
również w firmware (`firmware/components/ekran/OFL-TRMNL.txt`). Material Design Icons mają
licencję Apache 2.0.
