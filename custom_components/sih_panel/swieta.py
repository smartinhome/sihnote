"""Polski kalendarz z kartki: imieniny, święta (też ruchome), dni nietypowe, numer tygodnia.

Wszystko liczone lokalnie, bez internetu i bez Home Assistant.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

# Imieniny w dopełniaczu („imieniny Tomasza”), najczęściej podawane imiona dnia
_IMIENINY = """
01-01 Mieczysława, Mieszka, Masława
01-02 Izydora, Bazylego, Grzegorza
01-03 Genowefy, Danuty, Arlety
01-04 Elżbiety, Anieli, Eugeniusza
01-05 Edwarda, Szymona, Telesfora
01-06 Kacpra, Melchiora, Baltazara
01-07 Juliana, Lucjana, Rajmunda
01-08 Seweryna, Mścisława, Juliusza
01-09 Marceliny, Marcjanny, Juliana
01-10 Wilhelma, Dobrosława, Danuty
01-11 Honoraty, Teodozjusza, Matyldy
01-12 Grety, Arkadiusza, Rajmunda
01-13 Bogumiły, Weroniki, Hilarego
01-14 Feliksa, Niny, Hilarego
01-15 Pawła, Arnolda, Izydora
01-16 Marcelego, Włodzimierza, Waldemara
01-17 Antoniego, Rościsława, Jana
01-18 Piotra, Małgorzaty, Jaropełka
01-19 Henryka, Mariusza, Marty
01-20 Fabiana, Sebastiana
01-21 Agnieszki, Jarosława
01-22 Wincentego, Anastazego, Dobromysła
01-23 Ildefonsa, Rajmunda, Klemensa
01-24 Felicji, Franciszka, Rafała
01-25 Pawła, Miłosza, Elwiry
01-26 Tymoteusza, Tytusa, Michała
01-27 Anieli, Przybysława, Jerzego
01-28 Tomasza, Walerego, Radomira
01-29 Zdzisława, Franciszka, Józefa
01-30 Macieja, Martyny, Teofila
01-31 Jana, Marceli, Ludwiki
02-01 Brygidy, Ignacego, Seweryna
02-02 Marii, Miłosława
02-03 Błażeja, Oskara, Hipolita
02-04 Andrzeja, Weroniki, Joanny
02-05 Agaty, Adelajdy, Izydora
02-06 Doroty, Bogdana, Pawła
02-07 Ryszarda, Romualda, Teodora
02-08 Hieronima, Sebastiana, Ireny
02-09 Apolonii, Eryki, Cyryla
02-10 Elwiry, Jacka, Scholastyki
02-11 Lucjana, Olgierda, Grzegorza
02-12 Eulalii, Radosława, Modesta
02-13 Grzegorza, Katarzyny
02-14 Walentego, Cyryla, Metodego
02-15 Faustyna, Jowity, Zygfryda
02-16 Danuty, Juliany, Daniela
02-17 Łukasza, Aleksego, Zbigniewa
02-18 Szymona, Konstancji, Flawiana
02-19 Arnolda, Konrada, Marcelego
02-20 Leona, Ludmiły, Lecha
02-21 Eleonory, Fortunata, Feliksa
02-22 Małgorzaty, Marty, Izabeli
02-23 Romany, Damiana, Polikarpa
02-24 Macieja, Bogusza, Sergiusza
02-25 Wiktora, Cezarego
02-26 Mirosława, Aleksandra
02-27 Gabriela, Anastazji
02-28 Romana, Ludomira, Lecha
02-29 Lutosława, Romana, Oswalda
03-01 Antoniny, Albina, Radosława
03-02 Heleny, Halszki, Pawła
03-03 Maryny, Kunegundy, Tycjana
03-04 Kazimierza, Łucji, Adriana
03-05 Fryderyka, Teofila, Oliwii
03-06 Róży, Wiktora, Jordana
03-07 Tomasza, Felicyty, Pawła
03-08 Beaty, Wincentego, Jana
03-09 Franciszki, Katarzyny, Brunona
03-10 Cypriana, Marcela, Aleksandra
03-11 Benedykta, Konstantego, Ludosława
03-12 Grzegorza, Bernarda, Józefiny
03-13 Bożeny, Krystyny, Marka
03-14 Leona, Matyldy, Łazarza
03-15 Klemensa, Longina, Ludwiki
03-16 Izabeli, Hilarego, Henryka
03-17 Patryka, Zbigniewa, Gertrudy
03-18 Cyryla, Edwarda, Aleksandra
03-19 Józefa, Bogdana
03-20 Klaudii, Eufemii, Maurycego
03-21 Lubomira, Benedykta
03-22 Bogusława, Katarzyny, Pauliny
03-23 Pelagii, Feliksa, Oktawiana
03-24 Marka, Gabriela, Katarzyny
03-25 Marii, Wieńczysława, Ireneusza
03-26 Larysy, Teodora, Emanuela
03-27 Lidii, Ernesta, Ruperta
03-28 Aleksandra, Anieli, Jana
03-29 Wiktoryny, Helmuta, Eustachego
03-30 Anieli, Leonarda, Amelii
03-31 Balbiny, Beniamina, Kornelii
04-01 Grażyny, Teodory, Hugona
04-02 Władysława, Franciszka, Teodozji
04-03 Ryszarda, Pankracego, Ingi
04-04 Izydora, Wacława
04-05 Ireny, Wincentego
04-06 Izoldy, Celestyna, Wilhelma
04-07 Rufina, Celestyna, Jana
04-08 Dionizego, Julii, Waltera
04-09 Marii, Dymitra, Heliodora
04-10 Michała, Makarego
04-11 Leona, Filipa, Stanisława
04-12 Juliusza, Wiktora, Zenona
04-13 Przemysława, Idy, Hermenegildy
04-14 Waleriana, Justyny, Tyburcjusza
04-15 Wacławy, Anastazji, Tytusa
04-16 Kseni, Cecylii, Bernadety
04-17 Rudolfa, Roberta, Anicety
04-18 Bogusławy, Apoloniusza, Gościsławy
04-19 Adolfa, Tymona, Leona
04-20 Agnieszki, Szymona, Czesława
04-21 Anzelma, Bartosza, Feliksa
04-22 Kai, Leonii, Łukasza
04-23 Jerzego, Wojciecha, Idziego
04-24 Horacego, Feliksa, Grzegorza
04-25 Marka, Jarosława
04-26 Marzeny, Klaudiusza, Marceliny
04-27 Zyty, Teofila, Felicji
04-28 Piotra, Walerii, Witalisa
04-29 Piotra, Katarzyny, Roberta
04-30 Mariana, Donaty, Tamary
05-01 Józefa, Jeremiasza, Filipa
05-02 Zygmunta, Atanazego, Anatola
05-03 Marii, Mariana, Antoniny
05-04 Floriana, Moniki, Michała
05-05 Ireny, Waldemara, Piusa
05-06 Judyty, Jakuba, Filipa
05-07 Gizeli, Ludmiły, Benedykta
05-08 Stanisława, Wiktora, Dezyderiusza
05-09 Bożydara, Grzegorza, Karoliny
05-10 Izydora, Antoniny, Symeona
05-11 Igi, Miry, Władysławy
05-12 Pankracego, Dominika, Achillesa
05-13 Serwacego, Roberta, Glorii
05-14 Bonifacego, Dobiesława, Macieja
05-15 Zofii, Nadziei, Izydora
05-16 Andrzeja, Jędrzeja, Szymona
05-17 Brunona, Sławomira, Paschalisa
05-18 Eryka, Feliksa, Aleksandry
05-19 Iwa, Piotra, Celestyna
05-20 Bernardyna, Aleksandra, Bazylego
05-21 Wiktora, Kryspina, Tymoteusza
05-22 Heleny, Wiesława, Julii
05-23 Iwony, Dezyderiusza, Kryspina
05-24 Joanny, Zuzanny, Estery
05-25 Grzegorza, Urbana, Magdaleny
05-26 Filipa, Pauliny, Eweliny
05-27 Augustyna, Juliana, Magdaleny
05-28 Jaromira, Justa, Justyny
05-29 Magdaleny, Bogusławy, Urszuli
05-30 Ferdynanda, Karola, Jana
05-31 Anieli, Petroneli, Kamili
06-01 Jakuba, Konrada, Justyna
06-02 Marianny, Marzeny, Erazma
06-03 Leszka, Klotyldy, Karola
06-04 Franciszka, Karola, Kwiryny
06-05 Waltera, Bonifacego, Walerii
06-06 Norberta, Laurentego, Bogumiła
06-07 Roberta, Wiesława
06-08 Medarda, Maksyma, Seweryna
06-09 Felicjana, Pelagii, Dominika
06-10 Bogumiła, Małgorzaty, Diany
06-11 Barnaby, Feliksa, Radomiła
06-12 Jana, Janiny, Onufrego
06-13 Antoniego, Lucjana, Herminii
06-14 Bazylego, Elizy, Walerego
06-15 Wita, Jolanty, Bernarda
06-16 Aliny, Justyny, Anety
06-17 Alberta, Laury, Marcjana
06-18 Marka, Elżbiety, Marcelego
06-19 Gerwazego, Protazego, Romualda
06-20 Diny, Bogny, Florentyny
06-21 Alicji, Alojzego, Rudolfa
06-22 Pauliny, Tomasza, Achacego
06-23 Wandy, Zenona, Józefa
06-24 Jana, Danuty, Janiny
06-25 Łucji, Wilhelma, Doroty
06-26 Jana, Pawła, Jeremiasza
06-27 Maryli, Władysława, Cyryla
06-28 Ireneusza, Leona, Pawła
06-29 Piotra, Pawła
06-30 Emilii, Lucyny, Rudolfa
07-01 Haliny, Mariana, Teobalda
07-02 Jagody, Urbana, Marii
07-03 Jacka, Anatola, Tomasza
07-04 Elżbiety, Malwiny, Teodora
07-05 Antoniego, Karoliny, Filomeny
07-06 Dominiki, Łucji, Gotarda
07-07 Estery, Kiry, Metodego
07-08 Elżbiety, Adrianny, Eugeniusza
07-09 Zenona, Weroniki, Lukrecji
07-10 Filipa, Amelii, Daniela
07-11 Olgi, Kaliny, Benedykta
07-12 Jana, Brunona, Weroniki
07-13 Henryka, Ernesta, Małgorzaty
07-14 Kamila, Marceliny, Bonawentury
07-15 Henryka, Włodzimierza, Dawida
07-16 Marii, Benity, Eustachego
07-17 Anety, Aleksego, Bogdana
07-18 Kamila, Szymona, Arnolda
07-19 Wincentego, Wodzisława, Arseniusza
07-20 Czesława, Hieronima, Małgorzaty
07-21 Daniela, Wiktora, Andrzeja
07-22 Magdaleny, Marii, Bolesławy
07-23 Bogny, Brygidy, Sławy
07-24 Kingi, Krystyny, Olgi
07-25 Jakuba, Krzysztofa, Walentyny
07-26 Anny, Grażyny, Mirosławy
07-27 Natalii, Julii, Celestyny
07-28 Wiktora, Innocentego, Pantaleona
07-29 Marty, Olafa, Beatrycze
07-30 Julity, Ludmiły, Abdona
07-31 Ignacego, Heleny, Lubomira
08-01 Piotra, Justyna, Konrada
08-02 Gustawa, Alfonsa, Kariny
08-03 Lidii, Augusta, Nikodema
08-04 Dominika, Jana, Mariana
08-05 Marii, Oswalda, Karoliny
08-06 Sławy, Jakuba, Stefana
08-07 Kajetana, Doroty, Donata
08-08 Cypriana, Dominika, Emiliana
08-09 Romana, Romualda, Edyty
08-10 Wawrzyńca, Bogdana, Borysa
08-11 Klary, Zuzanny, Lukrecji
08-12 Lecha, Euzebii, Innocentego
08-13 Diany, Hipolita, Kasjana
08-14 Alfreda, Euzebiusza, Maksymiliana
08-15 Marii, Napoleona, Stefana
08-16 Rocha, Stefana, Joachima
08-17 Anity, Eliasza, Jacka
08-18 Heleny, Ilony, Bronisława
08-19 Bolesława, Juliana, Ludwika
08-20 Bernarda, Sabiny, Samuela
08-21 Joanny, Kazimiery, Piusa
08-22 Cezarego, Tymoteusza, Marii
08-23 Filipa, Apolinarego, Róży
08-24 Bartłomieja, Jerzego, Malwiny
08-25 Ludwika, Luizy, Józefa
08-26 Marii, Aleksandra, Zefiryna
08-27 Moniki, Józefa, Cezarego
08-28 Augustyna, Patrycji, Adeliny
08-29 Jana, Sabiny, Beaty
08-30 Róży, Szczęsnego, Feliksa
08-31 Rajmunda, Bohdana, Ramona
09-01 Bronisławy, Idziego, Bronisława
09-02 Stefana, Juliana, Wilhelma
09-03 Izabeli, Szymona, Grzegorza
09-04 Rozalii, Idy, Lilianny
09-05 Doroty, Wawrzyńca, Teodora
09-06 Beaty, Eugeniusza, Zachariasza
09-07 Reginy, Melchiora, Domosława
09-08 Marii, Adrianny, Serafiny
09-09 Piotra, Sergiusza, Ścibora
09-10 Mikołaja, Łukasza, Aldony
09-11 Jacka, Prota, Dagny
09-12 Gwidona, Radzimira, Marii
09-13 Eugenii, Aureliusza, Filipa
09-14 Bernarda, Roksany, Cypriana
09-15 Albina, Nikodema, Marii
09-16 Edyty, Kornela, Cypriana
09-17 Hildegardy, Justyny, Franciszka
09-18 Ireny, Józefa, Stanisława
09-19 Januarego, Konstancji, Teodora
09-20 Filipiny, Eustachego, Faustyny
09-21 Hipolita, Mateusza, Jonasza
09-22 Tomasza, Maurycego, Joachima
09-23 Bogusława, Linusa, Tekli
09-24 Gerarda, Ruperta, Tomira
09-25 Aurelii, Władysława, Kleofasa
09-26 Justyny, Cypriana, Kosmy
09-27 Wincentego, Damiana, Urbana
09-28 Wacława, Tymona, Marka
09-29 Michała, Gabriela, Rafała
09-30 Hieronima, Wery, Zofii
10-01 Danuty, Remigiusza, Teresy
10-02 Teofila, Dionizego, Sławomira
10-03 Teresy, Gerarda, Kandydy
10-04 Rozalii, Edwina, Franciszka
10-05 Placyda, Apolinarego, Faustyny
10-06 Brunona, Artura, Fryderyka
10-07 Marii, Marka, Justyny
10-08 Pelagii, Brygidy, Walerii
10-09 Arnolda, Dionizego, Wincentego
10-10 Pauliny, Franciszka, Daniela
10-11 Emila, Aldony, Brunona
10-12 Maksymiliana, Eustachego, Edwina
10-13 Edwarda, Geralda, Teofila
10-14 Kaliksta, Bernarda, Fortunaty
10-15 Teresy, Jadwigi, Sewera
10-16 Gawła, Florentyny, Ambrożego
10-17 Małgorzaty, Wiktora, Ignacego
10-18 Łukasza, Juliana, Ambrożego
10-19 Piotra, Ziemowita, Pawła
10-20 Ireny, Kleopatry, Jana
10-21 Urszuli, Hilarego, Jakuba
10-22 Haliny, Kordiana, Donata
10-23 Seweryna, Igi, Teodora
10-24 Marcina, Rafała, Antoniego
10-25 Darii, Wilhelminy, Kryspina
10-26 Lucjana, Ewarysta, Damiana
10-27 Iwony, Sabiny, Wincentego
10-28 Szymona, Tadeusza, Judy
10-29 Wioletty, Narcyza, Euzebii
10-30 Zenobii, Przemysława, Edmunda
10-31 Urbana, Saturnina, Krzysztofa
11-01 Wiktoryny, Seweryny, Konrada
11-02 Bohdany, Bożydara, Tobiasza
11-03 Huberta, Sylwii, Bogumiła
11-04 Karola, Olgierda, Emeryka
11-05 Elżbiety, Sławomira, Zachariasza
11-06 Feliksa, Leonarda, Ziemowita
11-07 Antoniego, Przemiła, Ernesta
11-08 Seweryna, Bogdana, Godfryda
11-09 Teodora, Ursyna, Aleksandra
11-10 Leny, Leona, Ludomira
11-11 Marcina, Bartłomieja, Teodora
11-12 Renaty, Witolda, Jozafata
11-13 Stanisława, Mikołaja, Arkadiusza
11-14 Emila, Serafina, Ryszarda
11-15 Alberta, Leopolda, Gertrudy
11-16 Edmunda, Gertrudy, Marka
11-17 Grzegorza, Salomei, Dionizego
11-18 Romana, Klaudyny, Karoliny
11-19 Elżbiety, Seweryny, Pawła
11-20 Anatola, Feliksa, Edmunda
11-21 Janusza, Marii, Konrada
11-22 Cecylii, Wszelaty, Marka
11-23 Adeli, Klemensa, Felicyty
11-24 Flory, Emmy, Chryzogona
11-25 Katarzyny, Erazma, Elżbiety
11-26 Delfiny, Sylwestra, Konrada
11-27 Waleriana, Wirgiliusza, Maksyma
11-28 Lesława, Zdzisława, Stefana
11-29 Błażeja, Saturnina, Fryderyka
11-30 Andrzeja, Justyny, Konstantego
12-01 Natalii, Eligiusza, Edmunda
12-02 Balbiny, Bibianny, Pauliny
12-03 Franciszka, Ksawerego, Kasjana
12-04 Barbary, Krystiana, Piotra
12-05 Sabiny, Kryspiny, Saby
12-06 Mikołaja, Jaremy, Emiliana
12-07 Ambrożego, Marcina, Teodora
12-08 Marii, Światozara, Makarego
12-09 Wiesława, Leokadii, Joachima
12-10 Julii, Danieli, Bogdana
12-11 Damazego, Waldemara, Daniela
12-12 Dagmary, Aleksandra, Joanny
12-13 Łucji, Otylii, Jodoka
12-14 Alfreda, Izydora, Jana
12-15 Niny, Celiny, Walerii
12-16 Albiny, Zdzisławy, Alicji
12-17 Olimpii, Łazarza, Floriana
12-18 Gracjana, Bogusława, Laurencji
12-19 Gabrieli, Dariusza, Urbana
12-20 Bogumiły, Dominika, Zefiryna
12-21 Tomasza, Piotra, Seweryna
12-22 Zenona, Honoraty, Franciszki
12-23 Wiktorii, Sławomiry, Jana
12-24 Adama, Ewy, Irminy
12-25 Anastazji, Eugenii, Piotra
12-26 Szczepana, Dionizego, Wrocisława
12-27 Jana, Żanety, Fabioli
12-28 Teofili, Godzisława, Antoniego
12-29 Dawida, Tomasza, Dominika
12-30 Sabiny, Rainera, Eugeniusza
12-31 Sylwestra, Melanii, Mariusza
"""

IMIENINY: dict[str, list[str]] = {
    w[:5]: [i.strip() for i in w[6:].split(",") if i.strip()]
    for w in _IMIENINY.strip().splitlines()
}

# Dni wolne od pracy (stała data)
WOLNE = {
    "01-01": "Nowy Rok", "01-06": "Trzech Króli", "05-01": "Święto Pracy",
    "05-03": "Święto Konstytucji 3 Maja", "08-15": "Wniebowzięcie NMP", "11-01": "Wszystkich Świętych",
    "11-11": "Narodowe Święto Niepodległości", "12-24": "Wigilia", "12-25": "Boże Narodzenie",
    "12-26": "Drugi dzień świąt",
}
# Święta i dni ważne, ale pracujące
SWIETA = {
    "01-21": "Dzień Babci", "01-22": "Dzień Dziadka", "02-14": "Walentynki", "03-08": "Dzień Kobiet",
    "05-26": "Dzień Matki", "06-01": "Dzień Dziecka", "06-23": "Dzień Ojca", "09-30": "Dzień Chłopaka",
    "10-14": "Dzień Edukacji Narodowej", "11-02": "Zaduszki", "11-29": "Andrzejki", "12-04": "Barbórka",
    "12-06": "Mikołajki", "12-31": "Sylwester",
}
NIETYPOWE = {
    "01-18": "Dzień Kubusia Puchatka", "02-17": "Dzień Kota", "03-14": "Dzień Liczby Pi",
    "03-20": "Dzień Szczęścia", "04-01": "Prima aprilis", "04-22": "Dzień Ziemi", "05-04": "Dzień Strażaka",
    "10-01": "Dzień Kawy", "10-31": "Halloween", "11-25": "Dzień Pluszowego Misia", "12-15": "Dzień Herbaty",
}
# Ruchome: dni od Wielkanocy
RUCHOME_WOLNE = {0: "Wielkanoc", 1: "Poniedziałek Wielkanocny", 49: "Zielone Świątki", 60: "Boże Ciało"}
RUCHOME = {-52: "Tłusty Czwartek", -47: "Ostatki", -46: "Środa Popielcowa", -7: "Niedziela Palmowa",
           -2: "Wielki Piątek", -1: "Wielka Sobota"}

# Równonoce i przesilenia (Meeus, tab. 27.B, lata 2000–3000; dokładność ok. 30 min)
_PORY = (
    ("Pierwszy dzień wiosny", (2451623.80984, 365242.37404, 0.05169, -0.00411, -0.00057)),
    ("Przesilenie letnie – najdłuższy dzień", (2451716.56767, 365241.62603, 0.00325, 0.00888, -0.00030)),
    ("Pierwszy dzień jesieni", (2451810.21715, 365242.01767, -0.11575, 0.00337, 0.00078)),
    ("Przesilenie zimowe – najkrótszy dzień", (2451900.05952, 365242.74049, -0.06223, -0.00823, 0.00032)),
)


def wielkanoc(rok: int) -> date:
    """Wielkanoc (kalendarz gregoriański, algorytm Meeusa/Jonesa/Butchera)."""
    a, b, c = rok % 19, rok // 100, rok % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    miesiac, dzien = divmod(h + l - 7 * m + 114, 31)
    return date(rok, miesiac, dzien + 1)


def pory_roku(rok: int, strefa=None) -> dict[date, str]:
    """Data lokalna równonocy i przesileń w danym roku."""
    y = (rok - 2000) / 1000
    wynik = {}
    for nazwa, (a, b, c, d, e) in _PORY:
        jd = a + b * y + c * y**2 + d * y**3 + e * y**4
        chwila = datetime(2000, 1, 1, 12, tzinfo=timezone.utc) + timedelta(days=jd - 2451545.0)
        wynik[(chwila.astimezone(strefa) if strefa else chwila).date()] = nazwa
    return wynik


def imieniny(dzien: date, ile: int = 3) -> list[str]:
    return IMIENINY.get(f"{dzien.month:02d}-{dzien.day:02d}", [])[: max(1, ile)]


def swieta(dzien: date, *, wolne: bool = True, inne: bool = True, nietypowe: bool = True, strefa=None) -> list[tuple[str, str]]:
    """Co wypada danego dnia: [(nazwa, rodzaj)], rodzaj: wolne | swieto | nietypowe | pora."""
    md = f"{dzien.month:02d}-{dzien.day:02d}"
    od_wielkanocy = (dzien - wielkanoc(dzien.year)).days
    wynik: list[tuple[str, str]] = []
    if wolne:
        if md in WOLNE:
            wynik.append((WOLNE[md], "wolne"))
        if od_wielkanocy in RUCHOME_WOLNE:
            wynik.append((RUCHOME_WOLNE[od_wielkanocy], "wolne"))
    if inne:
        if od_wielkanocy in RUCHOME:
            wynik.append((RUCHOME[od_wielkanocy], "swieto"))
        if md in SWIETA:
            wynik.append((SWIETA[md], "swieto"))
    if nietypowe:
        if (p := pory_roku(dzien.year, strefa).get(dzien)):
            wynik.append((p, "pora"))
        if md in NIETYPOWE:
            wynik.append((NIETYPOWE[md], "nietypowe"))
        if dzien.timetuple().tm_yday == 256:
            wynik.append(("Dzień Programisty", "nietypowe"))
    return wynik


def tydzien(dzien: date) -> int:
    return dzien.isocalendar()[1]


def dzien_roku(dzien: date) -> int:
    return dzien.timetuple().tm_yday


def do_konca_roku(dzien: date) -> int:
    return (date(dzien.year, 12, 31) - dzien).days
