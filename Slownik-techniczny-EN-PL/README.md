# Słownik techniczny EN–PL v2 dla PDFMathTranslate Next

**7 453 unikalne hasła angielsko-polskie**, w tym **6 276 par z IATE** i **1 177 pozycji warsztatowych**. Część warsztatowa obejmuje 765 wcześniejszych haseł i 412 nowych terminów oraz wskazówek z rysunków, instrukcji i protokołów. Są tu m.in. wymagania dotyczące przygotowania złącza, kolejności operacji obróbkowych, pomiarów, warunków malowania oraz odbiorów.

## Wybór pliku

| Plik CSV | Hasła | Zakres |
| --- | ---: | --- |
| `slownik-techniczny-en-pl.csv` | 7 453 | Wszystkie poniższe profile w jednym pliku |
| `01-konstrukcje-spawanie-obrobka.csv` | 2 504 | Stal, spoiny i złącza, obróbka cieplna i skrawaniem, montaż, NDT, malowanie i oznaczenia norm |
| `02-materialy-powloki-chemia.csv` | 471 | Materiały, powłoki, tworzywa, rozpuszczalniki i procesy chemiczne |
| `03-pomiary-jakosc-automatyka.csv` | 1 778 | Pomiary, ocena zgodności, badania, aparatura i sterowanie |
| `04-elektrotechnika-i-energia.csv` | 1 083 | Elektrotechnika, urządzenia, zasilanie i energetyka |
| `05-transport-i-okretownictwo.csv` | 1 446 | Pojazdy, kolej, osprzęt i konstrukcje okrętowe |
| `06-instalacje-srodowisko-bhp.csv` | 171 | Instalacje przemysłowe, środowisko pracy i bezpieczeństwo |

## Jak wczytać w PDFMathTranslate Next

1. Rozpakuj ZIP. Do rysunków, instrukcji spawania i specyfikacji wykonania zacznij od pliku `01-konstrukcje-spawanie-obrobka.csv`.
2. W aplikacji wybierz **Angielski → Polski** oraz skonfigurowany silnik obsługujący glosariusze, np. OpenAI lub Ollama.
3. Wejdź w **Ustawienia (⚙️) → Zaawansowane opcje → Pliki słowników CSV** i wgraj jeden CSV lub kilka profili. Plik zbiorczy obejmuje wszystkie profile i słownik wbudowany w polską aplikację.
4. Wróć do tłumaczenia, dodaj PDF i kliknij **Tłumacz**.

Format plików to UTF-8 z przecinkami i nagłówkiem `source,target,tgt_lng`. Możesz edytować odpowiedniki i dodać własne wiersze z kodem `pl`. W CLI ścieżkę przekaż przez `--glossaries`.

## Przykładowe hasła

| EN | PL |
| --- | --- |
| remove weld slag and spatter | usunąć żużel i odpryski spawalnicze |
| machine both faces in one setup | obrobić obie powierzchnie w jednym zamocowaniu |
| observe the minimum overcoating interval | przestrzegać minimalnego odstępu przed nałożeniem kolejnej warstwy |
| hot-dip galvanisation | cynkowanie na gorąco |
| specific tensile strength | wytrzymałość właściwa na rozciąganie |
| dynamic viscosity | lepkość dynamiczna |
| track stiffness | sztywność toru |

BabelDOC przekazuje dopasowane pary jako wskazówki do zapytania tłumaczeniowego. Przy nazwach wieloznacznych model nadal dobiera odpowiednik i odmianę do kontekstu. Profile opierają się na dziedzinach IATE i filtrach terminologicznych. Porównuj kluczowe wymagania z dokumentacją kontraktową i wydaniem normy wskazanym w zamówieniu.

## Pochodzenie i odtworzenie

**Download IATE, European Union, 2019.** Użyto publicznego pliku `IATE_export_26022019.tbx` z archiwum udostępnionego na stronie pobierania IATE. Pary wybrano z rekordów zawierających oba języki, z oceną wiarygodności 3 lub 4 po obu stronach. Odrzucono m.in. ogólne hasła, duplikaty oraz różne polskie odpowiedniki z tą samą najwyższą oceną w osobnych rekordach. Import jest automatyczny, a hasła warsztatowe opracowano osobno. [Pobieranie IATE](https://iate.europa.eu/download-iate) · [Warunki wykorzystania](https://iate.europa.eu/assets/i18n/en/static_pages/iate_dl_conditions.html)

W `pochodzenie-iate.tsv` są identyfikatory rekordów i oceny wiarygodności każdej pary z IATE. `zwroty-warsztatowe.txt` zawiera 412 nowych pozycji warsztatowych. Plik `LICENSE-AGPL-3.0` dotyczy autorskich haseł i kodu skryptów. Parom z IATE towarzyszą warunki źródła.

Do odtworzenia pobierz oryginalny ZIP IATE, zainstaluj `lxml` i wskaż wbudowany plik `steelwork-en-pl.csv` z pakietu aplikacji.

```bash
python export_iate.py IATE_download.zip steelwork-en-pl.csv --output export
```

Suma SHA-256 użytego ZIP IATE `ac50c2a701484f3108eec6aea80ee23b5da0c0a2062fd5cc72790ac57ccf5c6f`.

## Weryfikacja

`python sprawdz_slownik.py` sprawdza składnię CSV, unikalność haseł, zgodność pliku zbiorczego z profilami, odczyt przez BabelDOC, filtrowanie języka docelowego oraz dopasowanie przykładowych terminów.

Do próby tłumaczenia użyj załączonego pliku `Proba-slownika-EN.pdf`.
