# Nori Laguna

[English](README.md) · **Polski**

**Biurkowe akwarium ze sztucznym życiem na Raspberry Pi 4.** Ryby uczą się żerować, dziedziczą budowę ciała i sieci neuronowe oraz konkurują o pokarm w lagunie zmieniającej się wraz z pogodą i porami roku.

[Uruchom demo](#szybki-start) · [Zainstaluj na Raspberry Pi](#raspberry-pi) · [Oglądaj na telefonie](docs/viewer.md#polski) · [Wydania](https://github.com/MatuZale/nori-laguna/releases)

![Nocny panel Nori z rybami, zamkiem, wskaźnikami pory roku i profilem ryby](docs/nori-lagoon.png)

## Szybki start

Na macOS lub Linuksie wystarczy Python 3.10 lub nowszy i systemowa baza stref czasowych. Demo w przeglądarce używa biblioteki standardowej Pythona.

```sh
git clone https://github.com/MatuZale/nori-laguna.git
cd nori-laguna
python3 program/akwarium.py --weather-demo
```

Otwórz [panel akwarium](http://127.0.0.1:8765/?lang=pl), [laboratorium](http://127.0.0.1:8765/lab?lang=pl) lub [widok HDMI](http://127.0.0.1:8765/hdmi?lang=pl). Doba w demo trwa 22 sekundy. Domyślny język to angielski. Przeglądarka zapamiętuje wybór **EN / PL**. Parametry `?lang=pl` i `?lang=en` ustawiają język w udostępnianym linku.

Aktualny model jest na gałęzi `main`. [Wersja próbna 0.2.1](https://github.com/MatuZale/nori-laguna/releases/tag/v0.2.1) i [wydanie 0.1.0](https://github.com/MatuZale/nori-laguna/releases/tag/v0.1.0) zawierają wcześniejsze wersje.

## Żywa laguna

Światło odnawia zapasy pokarmu w **czterech kępach roślin i pięciu dryfujących koloniach planktonu**. Ryby konkurują o te zasoby. Rośliny osłabiają ruch wody, a symulowana temperatura zmienia wydatek energetyczny ryb. W trybie rzeczywistym pora roku wynika z kalendarza. W przyspieszonym demo trwa pięć dób.

W sekcji **Warunki w akwarium → Ekosystem** wybierz stałą porcję, niedobór, obfitość lub karmienie sezonowe. Ręczna porcja zależy od liczby obecnych ryb. W akwarium mieści się do 128 okruchów. W nowej populacji pogodowej **Żywa laguna** włącza się automatycznie. Po aktualizacji starszego akwarium zaznacz ją w ustawieniach i zapisz, aby wprowadzić nowe środowisko dla obecnej populacji.

W trybie Trójmiasto pomiary z Gdańska-Rębiechowa (EPGD) sterują deszczem, śniegiem i wiatrem. Gdy pomiaru brakuje lub jest starszy niż dwie godziny, włączają się symulowane fronty. Stacja podaje warunki na zewnątrz. Temperaturę wody oblicza model.

## Jak dorasta ryba

Każda ryba w trybie pogodowym ma sieć rekurencyjną z **64 neuronami i 600 połączeniami**. Znalezienie pokarmu i dopłynięcie do spokojniejszej wody mogą wzmacniać decyzje i zmieniać wagi sieci za życia. Młode dziedziczą wygląd, temperament i wagi od obojga rodziców. Mutacje mogą zmienić cechę, wagę lub przebieg połączenia.

Wybierz rybę, aby sprawdzić jej dietę, czas na poszczególnych głębokościach, czas obok innych ryb i odwiedzone pola siatki 12 × 6. Po 24 godzinach obserwacji panel wyświetla opis jej zachowania. W widoku **Zobacz rodzinę** porównasz wzór, płetwy i temperament z rzeczywistym zachowaniem. Karta **Pierwsza doba** pokazuje młodą rybę i oboje rodziców w tym samym oknie 24 godzin. Wybór ławicy i pływanie blisko innych ryb w podobnym kierunku są mierzone osobno.

![Porównanie pierwszej doby młodej ryby i obojga rodziców](docs/nori-family-pl.png)

Ryby mogą odpoczywać przy zamku, zrywać się po spłoszeniu i oswajać z wizytami Matuzale. [Zobacz Nori, Figę i Mango w ruchu](docs/nori-ryby-w-ruchu.gif).

## Porównaj dwa akwaria

![Dwa akwaria z różnymi porcjami i porównaniem energii w pięciu parach](docs/nori-lab-pl.png)

W **Laboratorium** zacznij oba akwaria od tego samego ziarna lub kopii aktualnej populacji pogodowej. Dla każdej strony dobierz pogodę, porcję i ekosystem. Próba działa w osobnym procesie, z symulowaną pogodą i stałą porcją. Możesz porównać jedną kopię populacji albo 1, 5 lub 10 kolejnych ziaren, łącznie do 365 dób liczonych po parach.

Odtwórz ostatnią pełną dobę pierwszego ziarna, porównuj wyniki dzień po dniu i pobierz surowy CSV. Przy kilku ziarnach zobaczysz orientacyjny przedział ufności 95% dla różnicy ostatniej doby, obliczony z 2000 losowań całych par ze zwracaniem. Pobierz wyniki przed restartem Nori lub uruchomieniem kolejnej próby.

W próbie z pięcioma ziarnami, automatyczną pogodą i włączonymi ekosystemami średnia energia po jednej dobie wyniosła **78%** przy 1,8 okrucha na rybę z populacji docelowej i **60%** przy 0,5 okrucha. Dane każdej pary są w CSV. [Pięć ziaren przez dobę](docs/nori-lab-947-951.csv) · [Jedno ziarno przez pięć dób](docs/nori-lab-947.csv) · [Wcześniejsze badanie nauki w burzy](docs/wyniki-pogody-0.2.json).

## Raspberry Pi

Zrób kopię obecnej bazy przed aktualizacją. W Raspberry Pi OS przejdź do katalogu z instalatorem i uruchom

```sh
bash instaluj.sh --two-screens
```

Polecenie `NORI_LANG=pl bash instaluj.sh --two-screens` wybiera polski dla TFT i HDMI. Na Waveshare 480 × 320 widać lagunę. Panel HDMI pokazuje pogodę, populację i stan zapisu. Akwarium pogodowe zapisuje bazę SQLite co pięć minut oraz po narodzinach, śmierci i karmieniu. [Instalacja i ekrany](START.pl.txt) · [Połączenia i tryb klasyczny](program/README.md).

Panel sterowania pozostaw na adresie lokalnym. Z telefonu możesz oglądać akwarium przez opcjonalną usługę tylko do odczytu. [Konfiguracja prywatnego podglądu](docs/viewer.md#polski).

## Testy i licencja

`python3 -B -m unittest discover -s program` sprawdza zapisy, profile rodzin, odtwarzanie zasobów, karmienie, próby porównawcze, uruchamianie HDMI i uprawnienia podglądu. Działanie fizycznych ekranów sprawdza się na Raspberry Pi.

Kod jest dostępny na [licencji MIT](LICENSE). Grafiki, materiały podglądowe i marka Matuzale są poza zakresem licencji na kod. [Informacje o sterowniku Waveshare i pozostałych licencjach](program/THIRD_PARTY_NOTICES.md).
