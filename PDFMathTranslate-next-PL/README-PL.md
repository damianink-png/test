# PDFMathTranslate Next 2.10.2+pl.11

Polski interfejs, profil tłumaczenia dokumentacji technicznej i dwa wbudowane glosariusze. Aplikacja tłumaczy PDF, pliki Office i tekst. Na Windows x64 można uruchomić ją z przenośnego ZIP-a. [Wydanie dla Windows x64](https://github.com/damianink-png/test/releases/tag/pdfmathtranslate-next-pl-windows-2.10.2-pl.11)

Profil techniczny EN/DE → PL kontroluje rozpoznane parametry i kody w plikach XLSX, XLSM, DOCX, PPTX, CSV i TXT tłumaczonych przez usługę LLM. Sprawdza wartości, jednostki, granice i odniesienia do punktu rosy. Sprawdza też oznaczenia takie jak `EN ISO 12944-5`, `EN 1090-2:2018+A1:2024`, `S355J2+N`, `EXC3` i `Sa 2½`. Jeśli model zmieni rozpoznany element, aplikacja ponawia przekład fragmentu. Gdy nadal nie można potwierdzić zgodności, zachowuje oryginalny fragment i pokazuje ostrzeżenie.

Dla plików XLSX i XLSM z takimi fragmentami pojawia się też **Pobierz raport kontroli parametrów Excela**. Raport podaje nazwę arkusza i adres każdej komórki wymagającej sprawdzenia. Jest również dostępny w archiwum **Pobierz wszystko (ZIP)**.

W wykazach materiałowych program porównuje kolejność i wartości wymiarów zakończonych jednostką długości, np. `300 × 150 × 12 mm`. Przy tłumaczeniu kilku komórek dobiera podpowiedzi słownika osobno dla każdej z nich. Usługa Ollama otrzymuje żądanie odpowiedzi JSON, które pozwala przypisać tłumaczenia do właściwych pól.

## Uruchomienie

**Windows x64**

Rozpakuj cały przenośny ZIP do nowego katalogu, w którym możesz zapisywać pliki. Kliknij dwukrotnie **PDFMathTranslate.exe**. Python i biblioteki są w paczce.

Aplikacja otwiera domyślną przeglądarkę bez okna CMD. Kolejny dwuklik otwiera kartę działającej aplikacji. Serwer nasłuchuje na `127.0.0.1` i działa w tle także po zamknięciu karty. Jeśli start się nie powiedzie, komunikat wskaże plik `pdf2zh-start.log` w rozpakowanym katalogu.

**Linux lub macOS**

Otwórz terminal w katalogu kodu źródłowego i wykonaj poniższe polecenia.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install .
.venv/bin/pdf2zh_next --gui
```

Instalacja zależności i pobranie zasobów BabelDOC wymagają internetu.

## Gemma 3 4B i 12B w Ollama

1. Zainstaluj i uruchom Ollama. [Pobierz Ollama](https://ollama.com/download)
2. W PDFMathTranslate otwórz **Ustawienia**, wybierz usługę **Ollama** i na liście **Model Ollama** wybierz `gemma3:4b` albo `gemma3:12b`. Domyślny adres lokalnego serwera to `http://localhost:11434`.
3. Kliknij **Pobierz wybrany model Gemma**. Po zakończeniu pobierania możesz tłumaczyć tym modelem. Jeśli model jest już w Ollama, od razu przejdź do tłumaczenia.

Modele pobierają się osobno do biblioteki Ollama. Pobierz tylko ten wariant, którego chcesz używać. W polu **Model Ollama** możesz nadal wpisać własny tag modelu. Profil techniczny dobiera słownik EN–PL lub DE–PL także w Ollama.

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
| EN → PL | 8 564 | *fillet weld* → spoina pachwinowa · *clearance between machines* → odstęp między maszynami |
| DE → PL | 6 605 | *Bearbeitungszugabe* → naddatek na obróbkę skrawaniem · *Schweißverfahren* → proces spawania |

Pliki zbiorcze znajdują się w [katalogu glosariuszy aplikacji](pdf2zh_next/assets/glossaries/). W folderze [slowniki](slowniki/README.md) są profile tematyczne, wykaz identyfikatorów IATE, dane warsztatowe i próbne PDF-y. Słownik podaje modelowi odpowiedniki terminów, a model dobiera ich odmianę w kontekście. Wymagania odbiorowe i dopuszczalne wartości sprawdź w wydaniu normy wskazanym w dokumentacji zamówienia.

Profil zawiera 1 806 dodatkowych haseł i zwrotów technicznych. Zbiór obejmuje opracowania projektu i wybrane odpowiedniki z ESCO v1.2.1, CPV oraz bazy Download IATE, European Union, 2019. [Źródła i metodyka](https://github.com/damianink-png/test/tree/dab212dab399c48a6e5645f60d3fdaace9f8be3c/benchmark/real-documents/glossary-context)

W słowniku powłokowym `coating` i `Beschichtung` mają odpowiednik „powłoka”. Pełny zwrot `Strahlen auf Sa 2½` podpowiada „oczyścić strumieniowo-ściernie do stopnia Sa 2½”.

Wersja pl.11 dodaje 84 wpisy angielskie i 91 niemieckich związanych z naprawą spoin, kontrolą jakości, malowaniem, obróbką i wykazami materiałów. Dla docelowego `pl-PL` własny CSV może zawierać zarówno ogólne hasła `pl`, jak i właściwe dla regionu `pl-PL`. Przy powtórzeniu terminu program wybiera wariant regionalny.

## Testy

Skrypt porównawczy zapisuje tłumaczenia przed zmianą i po niej, hasła przekazane modelowi i wyniki dla każdego zdania. [Próba EN/DE → PL z Hy-MT3](slowniki/testy-jakosci/)

`python -m pytest -q` uruchamia testy projektu po instalacji pakietu i `pytest`. Skrypt `slowniki/sprawdz_slowniki.py` sprawdza oba CSV przez BabelDOC i porównuje je z profilami tematycznymi. Przykładowe dokumenty znajdują się w katalogach `slowniki/EN-PL` i `slowniki/DE-PL`.

Wersja bazowa pochodzi z [oficjalnego repozytorium PDFMathTranslate Next](https://github.com/PDFMathTranslate/PDFMathTranslate-next/commit/07022b4).
