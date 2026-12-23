# SIH Note

> **English:** SIH Note is a 4.2″ black-and-white e-paper desk panel. Pages are designed in
> Home Assistant with a drag-and-drop editor; the panel displays them and has a touch button.
> Add this repository to the Marketplace as a custom link. The documentation below is in Polish.

Panel e-ink na biurko, 4,2″ czarno-biały. Strony układasz w Home Assistant, przeciągając elementy
myszą, a panel je wyświetla. Ekran zmienia się sam, gdy zmieniają się dane w domu.

![Pulpit](docs/podglad-pulpit-2x.png)

## Co potrafi

- **Edytor stron w HA**: przeciągasz elementy na ekran i od razu widzisz podgląd.
- **Elementy**: dowolne encje, zegar i data, pogoda z prognozą, kalendarz (np. wywóz śmieci),
  listy zadań, wykresy, słupki dzienne (np. zużycie prądu), paski postępu, baterie czujników,
  odliczanie dni, imieniny i święta, słońce i księżyc, ikony, zdjęcia w 4 odcieniach szarości.
- **Gotowe strony**: pogoda na cały ekran (teraz, najbliższe godziny, kolejne dni) i miesiąc z wydarzeniami
  nawet z czterech kalendarzy naraz.
- **Odjazdy z przystanku**: tablica z numerem linii, kierunkiem, godziną, opóźnieniem i czasem do odjazdu,
  z filtrami linii i kierunków. Dane daje integracja
  [Polish Transport](https://github.com/toczke/polish-public-transport-card).
- **Przyciski stanu**: kafelek z ikoną, nazwą i stanem, który robi się czarny, gdy światło jest włączone,
  drzwi otwarte itp., i pokazuje, od kiedy tak jest.
- **Podpowiedzi**: jeden element, który sam wybiera, co dziś ważne: deszcz, otwarte okna, wywóz śmieci,
  jutrzejszy dzień wolny, słabe baterie.
- **Kilka stron**: przełączanie przyciskiem dotykowym, z HA albo automatycznie. Każda strona może mieć
  własny czas i warunek, np. strona wywozu śmieci tylko dzień przed wywozem.
- **Powiadomienia**: encja `notify.sih_note` pokazuje wiadomość z automatyzacji na całym ekranie
  albo w pasku u góry; dotknięcie przycisku ją zamyka.
- **Widoczność elementu**: element może się pokazywać tylko przy określonym stanie, np. alert pogodowy.
- **Zdjęcia**: z Multimediów HA albo wysłane z telefonu przez stronę panelu.
- **Automatyzacje**: przycisk na panelu może uruchamiać dowolną automatyzację w HA.
- **Aktualizacje**: oprogramowanie panelu aktualizuje się z poziomu HA.

## Pierwsze uruchomienie

### 1. Połączenie z Wi-Fi

Po pierwszym włączeniu ekran pokazuje nazwę sieci panelu **SIH-Note-XXXX** i kod QR.

1. Połącz się z tą siecią telefonem (hasło `smartinhome`) albo zeskanuj kod QR.
2. Strona konfiguracji otworzy się sama. Jeśli nie, wejdź na `http://192.168.4.1`.
3. Wybierz swoją sieć Wi-Fi i wpisz hasło.

Po połączeniu ekran pokaże adres panelu i napis „Dodaj do Home Assistant”.

### 2. Instalacja integracji w Home Assistant

1. Otwórz **Marketplace → Dodaj z linku** i wklej `https://github.com/smartinhome/sihnote`
   (kategoria: integracja).
2. Pobierz **SIH Note** i uruchom ponownie Home Assistant.

### 3. Dodanie panelu do Home Assistant

1. HA sam wykryje panel: **Ustawienia → Urządzenia i usługi → Wykryte: SIH Note → Dodaj**.
   Jeśli panelu nie ma na liście, dodaj integrację **SIH Note** i wpisz adres z ekranu.
2. Strony ułóż w edytorze: pasek boczny HA → **SIH Note**.

Panel współpracuje tylko z jednym Home Assistant. Żeby przenieść go do innego, na stronie panelu
wybierz **Pulpit → Odłącz od Home Assistant**.

## Przycisk

| Gest | Działanie |
|---|---|
| krótkie dotknięcie | następna strona |
| długie | powrót na stronę domyślną |
| 10 sekund | zapomnienie Wi-Fi i powrót do konfiguracji |

## Aktualizacje

Nowe wersje pojawiają się w HA w **Ustawienia → Aktualizacje**: oprogramowanie panelu oraz
integracja (przez Marketplace).

## Licencja

[MIT](LICENSE). Czcionki Nunito i TRMNL są na licencji SIL OFL 1.1, a ikony Material Design
na licencji Apache 2.0.
