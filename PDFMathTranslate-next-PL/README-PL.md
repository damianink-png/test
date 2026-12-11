# PDFMathTranslate Next 2.10.2+pl.2

Polska wersja interfejsu PDFMathTranslate Next ze wbudowanym słownikiem terminów używanych w dokumentacji konstrukcji stalowych. Wersja bazowa pochodzi z [oficjalnego repozytorium PDFMathTranslate Next](https://github.com/PDFMathTranslate/PDFMathTranslate-next/commit/07022b4).

## Instalacja i uruchomienie

**Windows x64**

Zainstaluj 64-bitowego Pythona 3.10–3.13 z obsługą plików `.pyw` (zalecany Python 3.12). Rozpakuj cały ZIP do katalogu, w którym możesz zapisywać pliki. Kliknij dwukrotnie **Uruchom PDFMathTranslate.pyw**.

Przy pierwszym starcie aplikacja tworzy lokalne środowisko i pobiera zależności w tle. Kiedy jest gotowa, otwiera domyślną przeglądarkę. Kolejny dwuklik otwiera kartę działającej aplikacji. Serwer nasłuchuje na `127.0.0.1` i działa w tle także po zamknięciu karty. Jeśli start się nie powiedzie, komunikat wskaże plik `pdf2zh-start.log` w rozpakowanym katalogu.

Modele analizy układu dokumentów i czcionki BabelDOC pobierają się w razie potrzeby przy tłumaczeniu. Instalacja i pierwsze użycie wymagają dostępu do Internetu. [Instalator Pythona dla Windows](https://www.python.org/downloads/windows/)

**Linux lub macOS**

```bash
python3 -m venv .venv
.venv/bin/python -m pip install ./pdf2zh_next-2.10.2+pl.2-py3-none-any.whl
.venv/bin/pdf2zh_next --gui --ui-lang pl --lang-in en --lang-out pl
```

Polecenie CLI pobiera zasoby BabelDOC przed otwarciem aplikacji. Plik WHL jest instalatorem pakietu Pythona. Z kodu źródłowego możesz też zainstalować aplikację poleceniem `python -m pip install .` w katalogu zawierającym `pyproject.toml`.

## Tłumaczenie ze słownikiem

1. W **Ustawieniach** (⚙️) wybierz skonfigurowany silnik obsługujący glosariusze, np. OpenAI lub Ollama. Jeżeli potrzeba, uzupełnij dane modelu i klucz API.
2. Na stronie głównej wybierz **Angielski** jako język źródłowy, a **Polski** jako język docelowy. Zaznacz **Słownik konstrukcji stalowych (EN → PL)**, dodaj PDF i kliknij **Tłumacz**.
3. Własne pliki CSV możesz dodać w **Ustawienia → Zaawansowane opcje → Pliki słowników CSV**. Kolumny mają nazwy `source,target,tgt_lng`, a kod języka polskiego to `pl`. Zapisz plik w UTF-8 i użyj przecinków jako separatorów.

Rozszerzony słownik jest w osobnej paczce. Rozpakuj ją i dodaj zbiorczy CSV albo plik z wybranej branży. Słownik zbiorczy zawiera także hasła wbudowane w aplikację, więc przy jego użyciu możesz pozostawić pole **Słownik konstrukcji stalowych (EN → PL)** puste. [Rozszerzony słownik EN–PL](https://github.com/damianink-png/test/blob/pdfmathtranslate-next-pl/Slownik-techniczny-EN-PL-v2.zip)

Język aplikacji zmienisz w polu **Język interfejsu**. Słownik działa również po przełączeniu interfejsu na inny język. Dla CLI przekaż plik [steelwork-en-pl.csv](pdf2zh_next/assets/steelwork-en-pl.csv) przez `--glossaries`, np. z katalogu kodu źródłowego i z kluczem `OPENAI_API_KEY` ustawionym w swoim środowisku.

```bash
pdf2zh_next instrukcja.pdf --lang-in en --lang-out pl --openai --glossaries pdf2zh_next/assets/steelwork-en-pl.csv
```

## Glosariusz EN → PL

**765 haseł** obejmuje spawanie, prefabrykację i montaż, przygotowanie powierzchni i powłoki, obróbkę mechaniczną, badania NDT, metrologię, normy i dokumentację jakości. BabelDOC dopasowuje hasła do fragmentu dokumentu i przekazuje polskie odpowiedniki jako wskazówki dla modelu. Model dobiera odmianę i może dobrać inny odpowiednik zależnie od kontekstu.

| Termin angielski | Polskie tłumaczenie |
| --- | --- |
| fillet weld | spoina pachwinowa |
| welding procedure specification | instrukcja technologiczna spawania |
| abrasive blast cleaning | czyszczenie strumieniowo-ścierne |
| nominal dry film thickness | nominalna grubość suchej powłoki |
| machining allowance | naddatek na obróbkę skrawaniem |
| magnetic particle testing | badania magnetyczno-proszkowe |
| factory production control | zakładowa kontrola produkcji |
| inspection certificate 3.1 | świadectwo odbioru 3.1 |

Oznaczenia norm zachowują formę z dokumentu. Przykładowe odniesienia wpisane do słownika

| Oznaczenie | Zakres tematyczny |
| --- | --- |
| EN 1090-1 / EN 1090-2 | Ocena zgodności elementów konstrukcyjnych oraz wymagania techniczne wykonania konstrukcji stalowych |
| EN 10204 | Rodzaje dokumentów kontroli wyrobów metalowych, w tym świadectwa odbioru |
| ISO 3834 / ISO 5817 | Wymagania jakości dotyczące spawania oraz poziomy jakości według niezgodności spawalniczych |
| ISO 15609-1 / ISO 15614-1 | Instrukcja technologiczna i kwalifikowanie technologii spawania |
| ISO 8501-1 / ISO 8502 / ISO 8503 | Wizualna ocena czystości, badania powierzchni i chropowatość po obróbce strumieniowo-ściernej |
| ISO 12944 / ISO 19840 | Ochrona antykorozyjna systemami malarskimi oraz pomiar grubości suchej powłoki na chropowatych powierzchniach |
| ISO 13920 / ISO 1101 | Ogólne tolerancje konstrukcji spawanych oraz tolerancje geometryczne |

Wymagania odbiorowe i dopuszczalne wartości sprawdź w wydaniu normy wskazanym w dokumentacji zamówienia.

## Testy

`python -m pytest -q` uruchamia testy projektu po instalacji pakietu i `pytest`. Test glosariusza weryfikuje ładowanie całego CSV przez BabelDOC, filtrowanie języka docelowego, dopasowanie terminów oraz podgląd w aplikacji.
