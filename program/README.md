# Nori — akwarium ewolucyjne na Raspberry Pi i Waveshare TFT

Jeśli masz paczkę na Raspberry Pi, otwórz `START.txt` w katalogu nadrzędnym i uruchom `bash instaluj.sh`. Instalator umieszcza program w `~/akwarium-pi/program` i zapisuje akwarium w `~/akwarium-pi/dane`. Kolejna instalacja wczyta tę samą populację. Polecenia uruchamiania ręcznego poniżej odnoszą się do samodzielnej kopii programu.

Każda nowa populacja zaczyna się od **Nori, Figi, Mango i rekina Matuzale**. Rysunki ryb, ślimaka, zamku i roślin pochodzą z renderera firmware’u Nori 3.2 z Arduino Uno. Matuzale jest czwartym założycielem, a między wizytami przebywa poza akwarium. Licznik populacji go uwzględnia, a licznik „W akwarium” pokazuje, ile ryb jest obecnie w scenie.

Panel pokazuje populację na żywo, rodowód danej ryby, mutacje i średnie cechy kolejnych pokoleń. Symulacja i zapis działają w procesie Pythona także po zamknięciu podglądu.

Słońce i księżyc przesuwają się po niebie zgodnie z godziną akwarium. Świt i zachód zmieniają kolor wody. Na tafli nakładają się drobne fale, a błyski przesuwają się wzdłuż ich grzbietów. Sylwetki ryb mieszczą się pod taflą także podczas skrętu. Wpadające do wody wiązki mają miękkie brzegi. Ich słoneczne krawędzie rozszczepiają się na ciepłe i chłodne barwy, a słabsze ślady światła docierają do dna. TFT i przeglądarka używają tej samej palety i atlasu wiązek.

Podczas skrętu ryby przechylają się, lekko skracają sylwetkę i przyspieszają ruch ogona. Mogą wpływać do zamku lub wypływać za boczną krawędź kadru, a po krótkiej przerwie wracają. Nadal starzeją się i zużywają energię w trakcie tych wypraw. Stan wyprawy zapisuje się razem z rybą.

W dzień od czasu do czasu przelatuje jedna mewa albo para. Ryby blisko powierzchni reagują na lokalny cień. Ciekawska, spokojna ryba może wybrać eksplorację i popłynąć pod ptakiem. Głód i strach osłabiają ten bodziec.

Po lewej stronie zamku stoi tablica. „RYBY” liczy wszystkich żyjących, łącznie z Matuzale między wizytami. „POK.” pokazuje najwyższe pokolenie wśród obecnie żyjących ryb. Jeśli umrze ostatni przedstawiciel najdalszego pokolenia, ta liczba może się zmniejszyć. Historyczny rekord nadal widać w panelu.

Od 22.00 do 07.00 tarcza świeci. TFT przyciemnia wodę i obniża globalne podświetlenie, a cyfry zachowują wyraźny kolor. Światło w pobliżu tablicy pobudza neuron eksploracji. Ryba może skierować się ku niej, zależnie od odziedziczonej ciekawości, głodu i alarmu. Kontakt z tablicą osłabia następną reakcję tej konkretnej ryby. Po dłuższej przerwie ciekawość może powrócić. Liczby służą obserwatorowi. Ryba odbiera jedynie pobliskie światło. Opcja karmienia „Przy tablicy” pozwala jej dodatkowo zapamiętać to miejsce jako łowisko.

## Szybka próba

Wypakuj archiwum do katalogu domowego na Raspberry Pi. Wymagany jest Raspberry Pi OS z Pythonem 3.10 lub nowszym i systemową bazą stref czasowych. Do próby w przeglądarce wystarcza biblioteka standardowa Pythona.

```sh
cd ~/akwarium-pi
python3 akwarium.py --demo
```

Otwórz w przeglądarce na Pi adres `http://127.0.0.1:8765/`. W próbie doba mija w **22 sekundy**. Pierwsze karmienie wypada po około 3 sekundach od startu nowej populacji. Kliknij rybę albo wybierz ją z listy, aby zobaczyć rodziców, cechy i wydatki energii zapisane podczas życia. W trybie testowym użyj „Nakarm teraz” i „Zaproś Matuzale”, żeby obejrzeć reakcje na jedzenie podczas wizyty.

Przycisk „Widok ekranowy” otwiera samo akwarium, w proporcjach oryginalnego obrazu 480 × 320 px. Dotyk lub kliknięcie u góry na środku podaje porcję w przeglądarce. Natywne wyjście TFT opisano poniżej. Podświetlenie TFT płynnie rozjaśnia się rano i przygasa wieczorem.

Na Pi bez ekranu możesz otworzyć podgląd na swoim komputerze przez tunel. Wpisz swoją nazwę użytkownika i adres Pi.

```sh
ssh -N -L 8765:127.0.0.1:8765 uzytkownik@adres-pi
```

Po zestawieniu tunelu otwórz ten sam adres `http://127.0.0.1:8765/` na swoim komputerze.

## Nasz Waveshare TFT 480 × 320

Sterownik obsługuje **Waveshare 4inch TFT Touch Shield z ILI9486 i dwoma rejestrami 74HC4094**, używany dotąd z Uno. Obraz idzie bezpośrednio do SPI0 i regulacja nocna steruje podświetleniem przez PWM. Sterownik zachowuje ramkowanie z firmware’u Uno. Pakiet korzysta z połączenia przewodami pomiędzy złączami shielda i 40-pinowym złączem Raspberry Pi.

Przy wyłączonym zasilaniu zdejmij shield z Uno. Na shieldzie ustaw przełącznik **SPI Config** w pozycję D11–D13. Podłącz sygnały według nazw w poniższej tabeli. Dla modułu z innej rewizji sprawdź układ wyprowadzeń w jego instrukcji.

| Waveshare | Raspberry Pi | Fizyczny pin Pi |
| --- | --- | --- |
| Zasilanie 5V | 5V | 2 |
| GND | GND | 6 |
| D13 / SCLK | GPIO11 / SPI0 SCLK | 23 |
| D11 / MOSI | GPIO10 / SPI0 MOSI | 19 |
| D10 / LCD_CS | GPIO5 | 29 |
| D9 / LCD_BL | GPIO18 | 12 |
| D8 / LCD_RST | GPIO27 | 13 |
| D7 / LCD_DC | GPIO25 | 22 |
| D4 / TP_CS | 3,3 V przez rezystor 10 kΩ | 1 |
| D5 / SD_CS | 3,3 V przez osobny rezystor 10 kΩ | 1 |

Linia 5 V zasila shield. Sygnały GPIO Pi pracują na 3,3 V. D4 i D5 podciągamy, żeby kontroler dotyku i gniazdo SD były nieaktywne na wspólnej magistrali. Przycisk karmienia i ustawienia są dostępne z panelu WWW. [Instrukcja Waveshare i oznaczenia złącza](https://files.waveshare.com/upload/4/47/4inch_TFT_Touch_Shield_User_Manual_EN.pdf) · [Schemat shielda](https://files.waveshare.com/upload/1/17/4inch_TFT_Touch_Shield_Schematic.pdf) · [Złącze i napięcia GPIO Raspberry Pi](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html)

Na Raspberry Pi OS zainstaluj zależności i włącz SPI w `sudo raspi-config` w sekcji *Interface Options*. Po włączeniu interfejsu powinien istnieć plik `/dev/spidev0.0`.

```sh
sudo apt install python3-pil python3-numpy python3-gpiozero python3-lgpio python3-spidev
cd ~/akwarium-pi
python3 akwarium.py --display tft --demo
```

Możesz ustawić obrót o 180° flagą `--tft-rotate`, a docelowe odświeżanie parametrem `--tft-fps`. Domyślne 12 to cel pętli renderującej. Rzeczywiste odświeżanie zależy od pracy magistrali i liczby zmienionych obszarów. `--tft-hz` pozwala obniżyć zegar z domyślnych 8 MHz. Panel w przeglądarce działa równolegle na porcie 8765.

## Doba zgodna z zegarem

Zatrzymaj próbę przez Ctrl+C i uruchom `python3 akwarium.py --display tft`. Polecenie `python3 akwarium.py` uruchamia ekran przeglądarkowy. Tryb rzeczywisty domyślnie karmi o **20:00 czasu Europe/Warsaw**, także po zamknięciu przeglądarki. Godzinę, wielkość porcji i rozmieszczenie pokarmu możesz zmienić w panelu. Przycisk „Nakarm teraz” daje osobną porcję.

Automatyczne karmienie zapisuje się raz na datę lokalną. Jeśli program wystartuje po wybranej godzinie i tego dnia jeszcze nie karmił, od razu poda dzisiejszą porcję. Rozwój ryb postępuje podczas pracy programu. Próba i tryb rzeczywisty zapisują osobne akwaria w `dane/nori-ekosystem-test.sqlite3` i `dane/nori-ekosystem.sqlite3`. Starszy zapis można otworzyć osobno przez `--state` z jego ścieżką.

W trybie rzeczywistym autosave **co godzinę nadpisuje jedną migawkę SQLite**. W próbie zapis odbywa się co cztery sekundy. Dodatkowy zapis następuje przy zwykłym zamknięciu, ręcznej zmianie ustawień i karmieniu z panelu. Program zapisuje położenie, aktywność sieci i oczekujące zdarzenia w jednej transakcji. Przy nagłej utracie zasilania przywraca ostatni udany zapis. Rodowód i dziennik zdarzeń zachowują historię w osobnych tabelach. SQLite ogranicza rozmiar pomocniczego dziennika po checkpointach.

### Uruchamianie po włączeniu Pi

Dołączona usługa domyślnie uruchamia wyjście TFT. Gdy tryb rzeczywisty działa w terminalu, zatrzymaj go przez Ctrl+C przed uruchomieniem usługi. Poniższe polecenia zakładają katalog `~/akwarium-pi`.

```sh
mkdir -p ~/.config/systemd/user
cp ~/akwarium-pi/akwarium.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now akwarium.service
```

Jeśli usługa ma ruszać już przy starcie Pi przed zalogowaniem, włącz `sudo loginctl enable-linger "$(id -un)"`. Stan usługi pokaże `systemctl --user status akwarium.service`. Wyłączysz autostart poleceniem `systemctl --user disable --now akwarium.service`.

## Co się dziedziczy

Każdy założyciel ma osobną sieć rekurencyjną z czterema neuronami i 32 połączeniami. Poprzednie pobudzenie neuronów, głód, pokarm, sąsiedzi i zagrożenie wpływają na kolejną decyzję. Wagi zmieniają się także między posiłkami. Podczas żerowania przybliżenie się do tego samego okruszka wzmacnia część aktywnych połączeń, a oddalenie osłabia ten ślad. Zjedzenie pokarmu daje dodatkowe wzmocnienie. Z czasem część zmian wygasa. W panelu „Połączenia wybranej ryby” widać wagi przy narodzinach, aktualne oraz zapis przy śmierci.

Oprócz tych połączeń każda ryba ma sześć osobistych wag odpowiadających rejonom akwarium. Po posiłku rośnie oczekiwanie pokarmu w danym rejonie. Głodna ryba może skierować się do zapamiętanego łowiska nawet wtedy, gdy w zasięgu wzroku nie ma pokarmu. Powrót do pustego miejsca osłabia to skojarzenie. W rodowodzie wybranej ryby widać mapę jej doświadczeń. Każde młode zaczyna z pustą mapą. Starsze zapisy zaczynają zbierać te obserwacje od chwili aktualizacji.

Potomek dziedziczy cechy od obojga rodziców, w tym śmiałość i aktualne wagi połączeń. Mutacja może zmienić wygląd, zachowanie lub wagę, a czasem dodać nowy neuron albo połączenie. Sieć może rozrosnąć się do dziewięciu neuronów i 64 połączeń. Profil rekina w scenie oznacza osobnika, który odbywa rzadkie wizyty.

Model ma cztery podstawowe działania. Są to eksploracja, żerowanie, trzymanie się ławicy i ucieczka. Dziedziczenie oraz doświadczenie wpływają na ich wybór. Między pokoleniami działają mieszanie cech rodziców, przejęcie wag zmienionych za ich życia i losowe mutacje.

Każda nowa zwykła ryba pochodzi od dwojga żyjących mieszkańców laguny. Rodzice muszą mieć co najmniej 32 modelowe godziny, energię co najmniej 0,42 i strach poniżej 0,46. Szukają gotowego partnera w tym samym lokalnym promieniu, w którym dostrzegają sąsiadów (145 jednostek). Każdy rodzic płaci 0,045 energii za młode i przechodzi 18-godzinną przerwę między rozrodami. Słabszy rodzic ogranicza liczbę młodych tak, by po rozrodzie obojgu zostało co najmniej 0,31 energii.

Domyślne pasmo docelowe wynosi **14–22** i obejmuje żyjącego Matuzale. Poniżej 14 para może mieć do trojga młodych, od 14 do 17 do dwojga, a od 18 najwyżej jedno. Przy zbliżaniu się do górnej granicy rozród jest rzadszy. Wielkość miotu ograniczają energia rodziców i liczba wolnych miejsc. Jeśli pozostał tylko jeden mieszkaniec, populacja może wygasnąć. Następstwo odwiedzającego Matuzale nadal korzysta z osobnego mechanizmu. Licznik „Z rezerwy” obejmuje następców rekina i historyczne wpisy ze starszej wersji.

Liczba podawanych okruchów nadal wynika z porcji na rybę. Przy co najmniej 18 rybach w scenie okruch pozostaje przez 6,5 modelowej godziny. Przy mniejszym stadzie okruchów jest mniej w tej samej przestrzeni, więc pozostają dłużej, maksymalnie przez jedną modelową dobę.

Tabela pokazuje średnie cechy modelu i liczbę neuronów przy narodzinach. Ryby zużywają energię na życie, pływanie, sprint i rozród. Okruchy pokarmu pozwalają ją odzyskać. Jeden punkt energii to pełny zapas, więc suma wydatków przez życie może przekroczyć jeden. Wyczerpanie zapasu albo osiągnięcie kresu życia kończy życie ryby. „Rodowód CSV” zawiera jej narodziny, pochodzenie, zgon i przyczynę śmierci. Aktualizacja wczytuje ten sam zapis SQLite, wraz z żyjącymi rybami, ich pamięcią i rodowodem.

## Wizyty Matuzale

W trybie rzeczywistym Matuzale wpływa po 60–120 minutach pracy akwarium i przepływa przez nie w około 20 sekund. Po wizycie losuje kolejną przerwę. W próbie pierwszą wizytę widać po 8–12 sekundach, kolejne pojawiają się po 24–40 sekundach przerwy, a samo przepłynięcie trwa 10 sekund. Zapis obejmuje też wizytę, która trwa w chwili restartu.

Spłoszona ryba może odpłynąć, schować się przy osłonie albo wrócić do żerowania, kiedy alarm wygasa. Głód i odziedziczona śmiałość zmieniają, ile ryzyka podejmie. Sprint zużywa dodatkową energię, bardzo bliskie spotkanie może wyczerpać osłabioną rybę. „Dziennik wizyt” liczy poszczególne ryby, które zauważyły rekina, uciekały, chowały się lub rzeczywiście jadły w jego pobliżu. Jedna ryba może być w kilku grupach.

```sh
python3 badania_ekosystemu.py --dni 36 > ekosystem.json
```

Badanie sprawdza reakcje głodnej i sytej ryby przy tej samej pozycji pokarmu oraz kilka dłuższych przebiegów z rozrodem i śmiercią. [Badanie związku między stanem ryby, śmiałością i ucieczką](https://pmc.ncbi.nlm.nih.gov/articles/PMC11825722/)

## Powtarzalny eksperyment bez okna

Poniższa próba liczy narodziny par i następców Matuzale osobno. Sprawdza w każdym kroku limit liczebności oraz żyjących rodziców każdego nowego mieszkańca. Domyślnie uruchamia dziesięć przebiegów po 365 modelowych dób.

```sh
python3 badania_rozrodu.py > rozrod.json
python3 badania_rozrodu.py --cel 8 --ziarna 3 947 4581 334 3510 76515 > male-stado.json
```

Pokolenia możesz porównać dwoma poleceniami.

```sh
python3 badania_pokolen.py --dni 36
python3 ~/akwarium-pi/program/badania_pokolen.py --baza ~/akwarium-pi/dane/nori-ekosystem.sqlite3
```

Pierwsze polecenie tworzy sześć osobnych akwariów w pamięci. Drugie odczytuje zapis Twojego akwarium w trakcie jego pracy. Program szuka przypadków, w których nowy neuron rodzica występuje również w sieci potomka. W drugim pomiarze testuje sieci z chwili narodzin w 12 ustawieniach głodu i odległości od rekina. W ten sposób porównuje skłonność do ucieczki u trzech założycieli pływających stale w akwarium oraz u potomków od G3 urodzonych z par. Raport osobno liczy narodziny z rezerwy. W świeżym akwarium pomiar drugiej grupy staje się dostępny po narodzinach odpowiednich ryb. Surowe wyniki testów wydania zawiera plik `wyniki-pokolen.json`.

Pamięć osobniczą możesz obserwować w trybie testowym. Wybierz „Karmnik po lewej” i zapisz ustawienia. Obserwuj jedną rybę przez kilka posiłków, po czym przestaw karmnik na prawą stronę. Gdy ryba następnym razem zgłodnieje, sprawdź na mapie, które miejsce pamięta i czy wraca tam podczas poszukiwań. Stare okruszki pozostają tam, gdzie zostały podane. Nowe porcje trafiają już do nowego karmnika.

```sh
python3 badania_pamieci.py
```

Ta próba daje każdej rybie cztery posiłki z jednej strony, pozwala jej odwiedzić puste miejsce i podaje cztery posiłki z przeciwnej strony. Potem kopie ryby zaczynają na środku, poza zasięgiem wzroku pokarmu. Jedna kopia korzysta z pamięci, a u drugiej wyłączony jest jej odczyt. Program sprawdza pierwszy wybrany kierunek oraz dotarcie do posiłku w osiem sekund. Plik `wyniki-pamieci.json` zawiera wyniki dla sześciu powtórzeń z różnymi ziarnami. Pozostałe ustawienia akwarium, w tym rozproszone podawanie pokarmu domyślnie o 20.00, możesz zmieniać jak dotychczas.

```sh
python3 badania_swiatla.py
```

Próba światła porównuje zachowanie w pobliżu tablicy przy zgaszonej lampce, przy pierwszym kontakcie ze światłem, po trzech wizytach oraz po 72 godzinach przerwy w zegarze modelu. Używa tych samych stanów startowych i mierzy fizyczne dotarcie przed upływem 4,5 sekundy. Wyniki zawiera `wyniki-swiatla.json`. W pliku `wyniki-wizyt.json` znajdziesz też obserwacje bez ustawiania ryb w pobliżu tablicy. W tym badaniu skuteczne podejście wymaga wejścia w strefę kontaktu poprzedzonego kierowaniem się na światło z zewnątrz w ciągu ostatniej sekundy.

```sh
python3 akwarium.py --simulate-days 30
python3 akwarium.py --simulate-days 30 --seed 334
```

Polecenie wypisze obserwowany zakres populacji, liczbę karmień, narodzin, mutacji wyglądu i mutacji sieci oraz wyniki pokoleń. Każde uruchomienie zaczyna od wybranego ziarna i korzysta z domyślnych ustawień. Długą próbę z własnymi warunkami możesz uruchomić przez `--demo --state dane/moj-eksperyment.sqlite3`.

## Porównanie zachowań

```sh
python3 badania.py --dni 36 > wyniki.json
python3 badania.py --dni 36 --wariant dynamiczne --bez-sytosci > kontrola-sytosci.json
```

Badanie porównuje sześć ziaren w czterech wariantach. Kontrola wyłącza uczenie i mutacje sieci, zachowując dziedziczenie cech. Pozostałe warianty dopuszczają uczenie tylko po posiłku, uczenie dynamiczne albo uczenie dynamiczne przy stałej liczbie neuronów i połączeń. Osobne próby wkładają wagi tej samej ryby z chwili narodzin i z końca jej życia w te same scenariusze podejścia do pokarmu. Liczebność, żerowanie, lokalne pływanie razem i mutacje są dostępne w danych każdego przebiegu.

Inspiracją były zależne od stanu przejścia między eksploracją i łowieniem u danio oraz interakcje ryb z najbliższymi sąsiadami. Nasze progi i wielkości są parametrami symulacji. [Badanie stanów żerowania danio](https://doi.org/10.1038/s41586-019-1858-z) · [Badanie lokalnych reguł ławicy](https://doi.org/10.1073/pnas.1109355108)

## Pomiar renderowania TFT

```sh
python3 pomiar_tft.py --klatki 160 --podglad nori.png
```

Pomiar używa tego samego renderera RGB565 i podziału na zmienione prostokąty co wyjście TFT. Porównuje cztery rozmiary kafli dla 4, 22 i 36 ryb, odtwarza każdą klatkę z wysłanych fragmentów i sprawdza polecenia SPI na modelu sterownika. Podaje liczbę bajtów na magistrali od drugiej klatki, wraz z poleceniami ograniczającymi obszar zapisu. Rzeczywiste odświeżanie podłączonego ekranu obejmuje jeszcze czas przełączania GPIO, operacji SPI i pracy systemu.

W porównaniu na Macu mini przy 22 rybach, dla tych samych 160 zmian stanu, mediana ilości danych na klatkę spadła z 46 817 do 35 517 bajtów. Czas przygotowania klatki, zaplanowania obszarów i złożenia buforów w 95. percentylu wzrósł z 1,23 do 1,80 ms. Nocną jasność i płynność na fizycznym TFT trzeba ocenić na podłączonym Raspberry Pi.
