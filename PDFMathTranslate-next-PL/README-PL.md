# PDFMathTranslate Next 2.10.2+pl.4

Polski interfejs, profil tłumaczenia dokumentacji technicznej i dwa wbudowane glosariusze. Ten ZIP zawiera aplikację do tłumaczenia PDF, plików Office i tekstu, słowniki, plik instalacyjny WHL, plik startowy dla Windows oraz przykładowe PDF-y.

## Uruchomienie

**Windows x64**

Zainstaluj 64-bitowego Pythona 3.10–3.13 z obsługą plików `.pyw` (zalecany Python 3.12). Rozpakuj cały ZIP do nowego katalogu, w którym możesz zapisywać pliki. Kliknij dwukrotnie **Uruchom PDFMathTranslate.pyw**.

Przy pierwszym uruchomieniu aplikacja pobiera zależności w tle. Kiedy jest gotowa, otwiera domyślną przeglądarkę bez okna CMD. Kolejny dwuklik otwiera kartę działającej aplikacji. Serwer nasłuchuje na `127.0.0.1` i działa w tle także po zamknięciu karty. Jeśli start się nie powiedzie, komunikat wskaże plik `pdf2zh-start.log` w rozpakowanym katalogu. [Instalator Pythona dla Windows](https://www.python.org/downloads/windows/)

**Linux lub macOS**

Otwórz terminal w katalogu zawierającym plik WHL i wykonaj poniższe polecenia.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install ./pdf2zh_next-2.10.2+pl.4-py3-none-any.whl
.venv/bin/pdf2zh_next --gui
```

Instalacja zależności i pobranie zasobów BabelDOC wymagają Internetu. Z kodu źródłowego aplikację można też zainstalować poleceniem `python -m pip install .`.

## Tłumaczenie dokumentacji technicznej

1. Dodaj plik i ustaw **Angielski** lub **Niemiecki** jako język źródłowy, a **Polski** jako język docelowy. Na świeżej instalacji aplikacja zaczyna od **Angielski → Polski**.
2. Użyj silnika LLM obsługującego glosariusze. Aplikacja domyślnie wybiera SiliconFlow Free przy braku wcześniejszej konfiguracji. Możesz skonfigurować własny silnik, np. OpenAI lub Ollama, w **Ustawieniach** (⚙️).
3. Kliknij **Tłumacz**. Opcja **Automatyczny profil techniczny (EN/DE → PL)** jest domyślnie zaznaczona i ładuje odpowiedni słownik do wybranej pary języków.

Profil dodaje instrukcje zachowania symboli, numerów norm, gatunków materiałów, numerów pozycji i rysunków, wymiarów, tolerancji, jednostek oraz formuł. Domyślna minimalna długość tekstu to dwa znaki, co pozwala uwzględnić krótkie opisy. Dla PDF-ów otrzymujesz polski PDF i wersję dwujęzyczną do porównania z oryginałem. Dokumenty edytowalne pobierzesz w formacie wejściowym przez **Pobierz tłumaczenie**.

| Format | Zakres tłumaczenia |
| --- | --- |
| Excel `.xlsx`, `.xlsm` | Tekst komórek w arkuszach. Tłumaczenie zachowuje formuły, dane liczbowe, nazwy arkuszy, formaty komórek i zawartość projektu VBA. |
| Word `.docx` | Edytowalny tekst akapitów, tabel, nagłówków, stopek i przypisów. |
| PowerPoint `.pptx` | Edytowalny tekst slajdów, tabel i notatek. |
| CSV i TXT | Pola tekstowe i wiersze. CSV jest zapisywany w UTF-8 z BOM dla Excela. |

Starsze arkusze `.xls` zapisz w Excelu jako `.xlsx`. Plik podpisany cyfrowo zapisz jako kopię bez podpisu przed tłumaczeniem. W jednej operacji możesz przesłać kilka plików i pobrać wyniki w ZIP-ie.

Przy aktywnym profilu BabelDOC korzysta z glosariusza wbudowanego i ewentualnych glosariuszy dodanych w ustawieniach. Automatyczne wydobywanie terminów z pojedynczego PDF-u jest dostępne po wyłączeniu profilu. Własny CSV dodasz w **Ustawienia → Zaawansowane opcje → Pliki słowników CSV**.

CLI również dobiera słownik na podstawie pary języków. Przykład używa OpenAI z kluczem `OPENAI_API_KEY` ustawionym w swoim środowisku.

```bash
pdf2zh_next instrukcja.pdf --lang-in de --lang-out pl --openai
pdf2zh_next wykaz.xlsx --lang-in de --lang-out pl --openai
```

Jeśli chcesz wykonać tłumaczenie poza profilem, użyj opcji `--disable-technical-profile`.

## Słowniki

| Kierunek | Unikalne hasła | Przykłady |
| --- | ---: | --- |
| EN → PL | 7 453 | *fillet weld* → spoina pachwinowa · *hot-dip galvanisation* → cynkowanie na gorąco |
| DE → PL | 5 460 | *Bearbeitungszugabe* → naddatek na obróbkę skrawaniem · *Trockenschichtdicke* → grubość suchej powłoki |

Pliki zbiorcze znajdują się w [katalogu glosariuszy aplikacji](pdf2zh_next/assets/glossaries/). W folderze [slowniki](slowniki/README.md) są profile tematyczne, wykaz identyfikatorów IATE, dane warsztatowe i próbne PDF-y. Słownik podaje modelowi odpowiedniki terminów, a model dobiera ich odmianę w kontekście. Wymagania odbiorowe i dopuszczalne wartości sprawdź w wydaniu normy wskazanym w dokumentacji zamówienia.

## Testy

`python -m pytest -q` uruchamia testy projektu po instalacji pakietu i `pytest`. Skrypt `slowniki/sprawdz_slowniki.py` sprawdza oba CSV przez BabelDOC i porównuje je z profilami tematycznymi. Przykładowe dokumenty znajdują się w katalogach `slowniki/EN-PL` i `slowniki/DE-PL`.

Wersja bazowa pochodzi z [oficjalnego repozytorium PDFMathTranslate Next](https://github.com/PDFMathTranslate/PDFMathTranslate-next/commit/07022b4).
