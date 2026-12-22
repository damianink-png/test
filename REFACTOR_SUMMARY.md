# DS Compare Portable 0.6.81 — audyt i refaktoryzacja

Porównanie dotyczy [wersji 0.6.78](https://github.com/damianink-png/test/tree/9506c0b8697939573be40c676b9075d87be2ad96) i [źródeł kompilacji 0.6.81](https://github.com/damianink-png/test/tree/143298ce97b8ff41b20a99245b56d2d4e973a64c) z gałęzi `fix/diagnostyka-modeli-0615`. [Przebieg Windows i paczki](https://github.com/damianink-png/test/actions/runs/50836287402)

**Windows x64 — 1220 zaliczonych testów** (1181 w Pythonie, 15 w Vitest i 24 w Rust). Kompilacja przeszła bez błędów i ostrzeżeń. Oba warianty otworzyły okno programu podczas testu na Windows.

- [Pobierz paczkę z pojedynczym DSCompare.exe](https://github.com/damianink-png/test/actions/runs/50836287402/artifacts/17454606775)
- [Pobierz wersję folderową](https://github.com/damianink-png/test/actions/runs/50836287402/artifacts/17454511890)
- [Wyniki testów Windows, raporty i zrzuty ekranu](https://github.com/damianink-png/test/actions/runs/50836287402/artifacts/17452804344)

Pobieranie w GitHub Actions wymaga zalogowania. Termin przechowywania paczek Windows upływa 20 stycznia 2027 r. Archiwum OneEXE zawiera pojedynczy plik `DSCompare.exe` o rozmiarze 526 190 004 bajtów. Suma SHA-256 tego pliku po rozpakowaniu wynosi `0b9356e34f8f63f9acc4542434929b3f848e8cf5d07dc9ff2c9257632e79e49a`.

## Zakres i najważniejsze ustalenia

Sprawdziłem źródła, z których powstaje aplikacja Portable. Obejmują one 103 moduły Pythona po złożeniu źródeł, kod Svelte i TypeScript, obsługę procesów w Rust, podglądy WebGL i Qt/VTK, raporty, program startowy, pakowanie i konfigurację Windows. Sprawdzałem też odwołania w starszych wydaniach i skryptach budowania. Zmiany dotyczą aktualnej aplikacji, jej testów, narzędzi budowania i dokumentacji. Zachowałem formaty wyników i dotychczasowe sposoby wywoływania funkcji publicznych.

Najważniejszy błąd w porównaniu powtarzanych detali występował podczas ponownej próby po wyrównaniu. Pierwsze wyszukiwanie korzystało z położeń punktów charakterystycznych CAD i środków masy. Ponowna próba mogła pominąć parę widoczną tylko w jednym z tych indeksów. W teście regresji stary kod rozpoznawał 105 ze 106 nieruchomych kopii. Obie próby korzystają teraz z tego samego wyboru kandydatów. Każda kopia nadal wymaga potwierdzenia położenia. Dowód zgodności geometrii można przenieść wyłącznie na zgodne definicje i położenie względne.

W czterech próbach na osobno wygenerowanych plikach AP214 i AP242 program prawidłowo przypisał **106 powtórzeń bez zmian, 2 usunięte i 2 dodane**. Wszystkie 12 unikatowych części odniesienia również pozostało bez zmian. Sprawdziłem indeksy wszystkich par w eksporcie hierarchicznym i płaskim, z przesunięciem i bez niego. Po przesunięciu B o (130, 280, 524) mm program wyznaczył korektę (−130, −280, −524) mm. Dwa lokalne ruchy o 0,02 mm i 6 mm pozostały widoczne przy tolerancji 0,01 mm. Nie pojawiło się pytanie o wyrównanie. Test [verify_mixed_exports.py](portable/tests/verify_mixed_exports.py) używa wygenerowanych brył, w tym stożków ze zmienionym położeniem szwu. Wynik dotyczy tego zestawu. Weryfikacja rzeczywistych plików z ZW3D 2019 wymaga próby u użytkownika.

Lokalnie przeprowadziłem 12 dodatkowych prób spakowanego silnika. W czterech zamieniłem A z B. W ośmiu pozostałych przetestowałem oba kierunki porównania po losowej zmianie kolejności brył w drugim pliku (ziarno 60832). Oczekiwane przypisanie ustaliłem ze znanych współrzędnych wejściowych. W każdej z 16 prób otrzymałem właściwe 122 rekordy, w tym 118 par bez zmian i cztery osobne rekordy ruchów lokalnych. Odwrócenie porównania zmieniło znak korekty.

W kontroli masy użyłem obu plików po 120 brył i powtórzyłem jedną ścieżkę na liście wejściowej. W każdej próbie program policzył dwa odrębne pliki modeli, 240 brył i 26 pozycji zestawienia. Sprawdziłem każdą pozycję drzewa, mapy grup, CSV, raport i podglądy. Masy obliczone z wymiarów 216 stożków ściętych i 24 prostopadłościanów zgadzały się z raportem do sześciu miejsc po przecinku. Dla 7850 kg/m³ z podglądem suma wyniosła 30,170306 kg, dla 2700 kg/m³ bez podglądu 10,377048 kg.

## Zmiany w działaniu i wydajności

| Obszar | Co się zmieniło |
| --- | --- |
| Import STEP | Przy wyłączonej pamięci podręcznej program pomija powtórne wyszukiwanie danych. Dla wystąpień wspólnej definicji zachowuje oddzielne położenia. Odczyt postępu obsługuje podzielone znaki UTF-8 i ostatni komunikat procesu. |
| Wyrównanie | Kolejne próbki wykorzystują już obliczonych kandydatów. Klucz uwzględnia zmianę współrzędnych. Niezamknięte powłoki nie potwierdzają układu odniesienia. Pełny wynik nadal wymaga sprawdzenia części poza próbką. Usunięto powtórzony komunikat decyzji i fałszywe ostrzeżenie dla zgodnej pary pojedynczych brył. |
| Porównanie | Program wykorzystuje wcześniej policzone macierze położenia i odległości. W trybie rewizji pamięć wyników wstępnej kwalifikacji ruchu obejmuje tylko bieżący wiersz. Usunięto ponowną ocenę tej samej pary przy wyborze rodzaju testu. Wspólna nazwa nadana przez eksporter nie blokuje rozpoznania ruchu unikatowej bryły. |
| Procesy OCCT | Przy bezpośrednim wywołaniu `compare` i zliczaniu wystąpień program może wykorzystać ten sam proces pomocniczy przez maksymalnie 16 żądań. Każde ma osobne dane, odpowiedź i limit czasu. Po przekroczeniu limitu lub uszkodzonej odpowiedzi proces jest zamykany. Ponowienia Common zachowują osobną izolację. Odrzucane są również odpowiedzi bez wymaganych pól i wartość logiczna w miejscu objętości. |
| Common i historia SQLite | Ujednolicono dobór wystąpień. Usunięto nieosiągalną ścieżkę wykonywania Common bez izolacji. Prawidłowo obsługiwany jest pierwszy wpis w pustej bazie. Zapis odbywa się w partiach do 16 wyników i 8 MiB, przy zachowaniu limitów historii i sprawdzania wpisów. |
| B-Rep | Rejestr definicji, normalizacja i eksport korzystają ze wspólnego strumieniowego odczytu. Pusty plik nie może potwierdzić zgodności. Plik roboczy jest sprzątany także po błędzie zapisu. Brak dowodu pozostawia wynik nierozstrzygnięty. |
| BOM i masa | Jeden przebieg sprawdza poprawność mapy i przygotowuje pełne lub częściowe przeniesienie grup. Niepoprawne i wielokrotne przypisania są odrzucane. Silnik respektuje anulowanie i przekazuje wyjątki także przy długiej operacji. Ograniczono wielokrotne sortowanie i tworzenie tych samych wierszy. Ujednolicono kontrolę gęstości i liczności w interfejsie oraz w silniku. |
| Raporty i eksport | Zapis HTML przebiega strumieniowo przez plik tymczasowy. Uniknięto ponownego odczytu całego podsumowania JSON do pobrania czasów. Uporządkowano zapis CSV i weryfikację kolorów. Eksport STEP współdzieli wynik liczenia rekordów i nie serializuje ponownie znanych brył. |
| Interfejs i podgląd | Po uruchomieniu aplikacja raz sprawdza stan zadania. Potem odpytuje silnik wyłącznie przy aktywnym zadaniu. Obsługuje natychmiastowe zakończenie i spóźnione odpowiedzi. WebGL współdzieli bufory i oblicza przekrój raz na klatkę. Przy wyborze pary aktualizowane są zmienione wiersze drzewa. Starszy podgląd Qt/VTK rysuje scenę raz po przygotowaniu i używa `SetData` dla trójkątów. |
| Procesy i diagnostyka | Rust odczytuje ostatnie zdarzenia JSONL bez powtórnego parsowania i odrzuca błędne ustawienia przed utworzeniem wyników. Równoczesne starty rezerwują osobne katalogi wyników nawet przy identycznym czasie. Program ponawia tylko próbę zajęcia istniejącej nazwy. Dziennik awarii zwalnia poprzedni uchwyt. Katalog powierzchni pozostaje dostępny podczas ponowienia wyszukiwania i jest zwalniany po nim. Windows korzysta z jednorazowo przygotowanego odczytu pamięci. |
| Dystrybucja | Oba warianty programu startowego ponownie używają bufora 1 MiB i prawidłowo liczą procenty dla skrajnych rozmiarów. Pakowanie oblicza sumy w trakcie kopiowania i zachowuje poprzedni pakiet po nieudanym zapisie. Weryfikacja źródeł działa również w trybie `python -O`. Testy sprawdzają zgodność wersji silnika, interfejsu i programu startowego, w tym zasoby wersji EXE. W razie błędu testów Windows zapisuje kod wyjścia Pythona i dostępne dzienniki awarii. |

### Dziennik diagnostyczny i trwałość zapisów

Program przekazuje każdy wpis o parze bezpośrednio do systemu operacyjnego. Przy szybkiej serii porównań zleca synchronizację z dyskiem po upływie 0,25 s przy kolejnym wpisie. Zmiany etapu i błędy wymuszają synchronizację od razu. Test z nagłym zakończeniem procesu potwierdził obecność ostatniej rozpoczętej pary w dzienniku. Po utracie zasilania mogą zniknąć wpisy o parach powstałe od ostatniej synchronizacji. Ustawienie `DSCOMPARE_TRACE_BREP=1` przywraca synchronizację każdej pary. Zmiana dotyczy tylko śladu diagnostycznego.

## Usunięte pliki, funkcje i zależności

Usunąłem 17 skryptów z `review/fix06/ci/`. Ich zadania przejęły gotowe moduły z `review/fix06/dsac29/` — [`compare.py`](review/fix06/dsac29/compare.py), [`geometry_registry.py`](review/fix06/dsac29/geometry_registry.py), [`native_guard.py`](review/fix06/dsac29/native_guard.py), [`material_guard.py`](review/fix06/dsac29/material_guard.py), [`step_reexport_tolerance.py`](review/fix06/dsac29/step_reexport_tolerance.py), [`parametric_identity.py`](review/fix06/dsac29/parametric_identity.py). Przy zastępowaniu skryptów porównałem złożone źródła i testy przed kolejnymi zmianami logiki. Z usuniętymi skryptami zniknęły też lokalne funkcje zamiany tekstu `replace` i `once`.

- `patch_bernstein_degree.py`
- `patch_bernstein_partition.py`
- `patch_boundary_descriptor.py`
- `patch_boundary_work.py`
- `patch_compare_revision_policy.py`
- `patch_invalid_material_volume.py`
- `patch_mixed_export_dispatch.py`
- `patch_nurbs_orientation.py`
- `patch_occurrence_identity.py`
- `patch_occurrence_placement_zw3d.py`
- `patch_original_boundary.py`
- `patch_registered_world_lookup.py`
- `patch_repeated_motion_policy.py`
- `patch_repeated_world_recovery.py`
- `patch_rigid_timeout_partial.py`
- `patch_surface_registration_worker.py`
- `patch_world_stage_379.py`

| Miejsce | Usunięcie lub zastąpienie |
| --- | --- |
| `portable/launcher/src/splash.rs` | Usunięto nieużywane funkcje rysowania `poly`, `cube`, `panel`, `outline_cube` i `oval`. Pozostała animacja korzystająca z zatwierdzonego obrazu startowego. |
| `portable/package.py` | Usunięto funkcję `sha` wykonującą dodatkowy odczyt. Zastępuje ją `transfer` łącząca kopiowanie i liczenie sumy. |
| `dsac29/compare.py`, `revision_overlap.py` | Usunięto nieużywaną `_topology_id`, lokalną `known_same_definition`, zdublowane sprawdzanie wykluczeń oraz stały przełącznik `guarded_large` i jego martwą gałąź. Funkcja `motion_candidates` przejęła zadania lokalnej `motion_exclusions`. Lokalną funkcję `prove_matching` zastąpiono przez `proven` z kontrolą już sprawdzonych par. |
| `dsac29/trace_r22.py` | Powtarzane deklarowanie struktury `PMC` w każdym odczycie zastąpiła struktura `ProcessMemoryCounters` wiązana z API Windows raz na proces. |
| Składanie źródeł | Usunięto wielokrotne wstawianie fragmentów kodu porównania oraz modyfikowanie mostu Rust przez kolejne zamiany tekstu. Źródłem mostu jest [lib.rs](portable/frontend/lib.rs). Usunięto nieużywane importy (w tym 21 w testach), dwa nieużywane wyniki w kodzie RC9 i zbędne obliczenie punktów charakterystycznych w teście. |
| Zależności | Wycofany `lucide-svelte` zastąpiono `@lucide/svelte` 0.545.0 w aplikacji i pliku blokady. `memmap2` jest opcjonalny i włączany w wariancie OneEXE. Nie usunięto żadnej biblioteki Pythona. |
| Windows CI | Usunięto ponowne pobieranie dostępnego lokalnie, zweryfikowanego archiwum, powtórzoną instalację Playwright i Chromium oraz zbędny warunek kodu wyjścia. Dedykowany mechanizm PyInstallera sprawdza i pakuje publiczne moduły OCP, metadane i rozszerzenie natywne. Pomija wadliwe zagnieżdżone katalogi wygenerowanych deklaracji. |

Przy sprawdzaniu odwołań uwzględniłem źródła złożone, skrypty CI, importy dynamiczne, użycia w testach i 27 archiwów. Zachowano oryginalny ZIP i manifest, archiwalne wydania oraz skrypty potrzebne w innych konfiguracjach. Pozostawiono eksport `gui46.Window`, nazwy klas Qt udostępniane przez `__all__`, palety kolorów i import VTK, który rejestruje obsługę interakcji. Dla ostatniego importu oznaczono lokalnie przyczynę wyjątku od reguły F401 i dodano test obecności obu modułów VTK. W osobnym procesie potwierdziłem, że te importy rejestrują obsługę renderera OpenGL i interakcji. Narzędzie Vulture wskazało też parametr zastępujący czas oczekiwania w teście. Zostawiłem go, bo wywołanie `sleep` przekazuje ten argument. Archiwalne moduły `compare_legacy` i `quick_report` pozostają w zweryfikowanej bazie źródłowej RC9. Kontrola zawartości pliku EXE wykazała, że PyInstaller pomija je przy pakowaniu.

## Pomiary

### Porównanie całych rewizji

| Przypadek | Pomiar | 0.6.78 | 0.6.81 | Zmiana |
| --- | --- | ---: | ---: | ---: |
| Płaski AP242 z przesunięciem względem AP214 | Od uruchomienia do zakończenia procesu | 18,44 s | 13,19 s | −28,5 % |
| Ten sam przypadek | Czas analizy w `CZASY_ANALIZY.json` | 16,15 s | 10,77 s | −33,3 % |
| Ten sam przypadek | W tym etap dopasowania materiału | 8,05 s | 1,78 s | −77,8 % |
| Hierarchiczny AP242 bez przesunięcia względem AP214 | Od uruchomienia do zakończenia procesu | 4,98 s | 4,60 s | −7,5 % |
| Ten sam przypadek | Czas analizy w `CZASY_ANALIZY.json` | 2,68 s | 2,75 s | +2,9 % |

Wykonałem 24 porównania na tej samej maszynie z Linuksem. Dla każdej wersji i każdego przypadku podaję medianę sześciu oddzielnych uruchomień silnika w Pythonie 3.11. Zmieniałem kolejność wersji, każda próba zaczynała się z pustą pamięcią podręczną DS Compare. We wszystkich 24 próbach otrzymałem te same prawidłowe indeksy, statusy i oczekiwane wyrównanie. Osobny test regresji odtwarzał zgubienie jednej pary.

Największa oszczędność czasu przy przesunięciu dotyczy ustalania liczebności i kwalifikacji wystąpień. W tych modelach nie było potrzeby wykonywania operacji Common na zmienionym kształcie. Bez przesunięcia sam silnik pracował o około 0,08 s dłużej. Różnica mieściła się w rozrzucie pomiarów, więc nie zakładam przyspieszenia tego wariantu na innych modelach. Oba zestawy różnią się też strukturą eksportu. Procenty dotyczą porównania wersji programu na tych samych wejściach.

Pliki testowe STEP tworzy [verify_mixed_exports.py](portable/tests/verify_mixed_exports.py). Użyłem `old.step` i odpowiednio `mixed_flat_1_shift_1.step` lub `mixed_flat_0_shift_0.step`. Poniższe polecenie wykonuje się w katalogu złożonej aplikacji z oddzielnym katalogiem wyników i nową wartością `DSCOMPARE_CACHE_DIR` dla każdej próby.

```sh
python DSCompareV3.py --worker compare --a old.step --b mixed_flat_1_shift_1.step --output wynik --revision-style --generate-step --preview3d --align-auto
```

### Poszczególne operacje

| Pomiar | 0.6.78 | 0.6.81 | Spadek |
| --- | ---: | ---: | ---: |
| Filtr wyrównania 2500 wystąpień, próbki 24, 48, 64 | 15 000 | 2 500 | 83,33 % |
| Wyliczenia macierzy położenia dla 160 kopii | 636 | 320 | 49,69 % |
| Procesor, porównanie 160 kopii w tych samych współrzędnych [ms] | 1018,84 | 283,98 | 72,13 % |
| Procesor, pełna mapa BOM 50 000 wystąpień [ms] | 42,94 | 27,41 | 36,18 % |
| Procesor, mapa BOM z jedną zmianą na 50 000 [ms] | 54,70 | 32,18 | 41,17 % |
| Szczyt alokacji Pythona podczas przenoszenia mapy BOM [B] | 7 155 152 | 981 962 | 86,28 % |
| Zapisy B-Rep dla 100 różnych brył pod jedną nazwą | 198 | 100 | 49,49 % |
| Pamięć Pythona zajęta po przygotowaniu 100 siatek podglądu [B] | 4 862 948 | 57 356 | 98,82 % |

Test [benchmark_refactor.py](ci/benchmark_refactor.py) mierzy czas procesora po jednej rozgrzewce. Wynik to mediana siedmiu prób na Linuksie w tym samym środowisku Pythona 3.11. Liczby wywołań mierzono osobno. `tracemalloc` obejmuje pamięć przydzielaną przez Pythona. Zestawienie nie obejmuje całej pamięci procesu, bibliotek OCCT ani karty graficznej. Test siatek korzysta z przygotowanych tablic trójkątów.

Aby odtworzyć pomiar, przygotuj obie wersje źródeł według [README](README.md) w osobnych katalogach. Uruchom ten sam skrypt z wersji 0.6.81, wskazując przez `PYTHONPATH` odpowiedni katalog złożonych źródeł. Przykładowe wywołanie na Linuksie po przygotowaniu katalogu `portable-src` wygląda tak.

```sh
PYTHONPATH=portable-src OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python ci/benchmark_refactor.py
```

### Koszt dziennika

W próbie 80 × 80 zasymulowałem błąd geometrii i negatywny wynik sprawdzania ruchu. Profiler wykazał 12 815 wywołań `fsync`, zajmujących łącznie 9,06 s. Po ograniczeniu wymuszeń zapisu czas tej próby z profilowaniem zmalał z 13,26 s do 3,74 s, a po usunięciu powtórnych obliczeń do 2,26 s. Liczba zdarzeń w każdej próbie pozostała równa 12 815. To pomiar narzutu programu na lokalnym dysku. W tym teście nie mierzono czasu rozwiązywania 6400 rzeczywistych operacji OCCT.

## Weryfikacja

| Zakres | Wynik |
| --- | --- |
| Python na Windows | 1167 w złożonym pakiecie CAD i zgodności interfejsu, 8 dla składania źródeł i pakowania, 6 dodatkowych integracji. Zero pominiętych i błędnych przypadków w trzech raportach XML. Ostrzeżenia Pythona traktowano jako błędy. |
| Interfejs i Rust na Windows | Svelte bez błędów i ostrzeżeń. Vitest 15/15, aplikacja desktopowa 14/14, program startowy 10/10. Przeszły też testy Playwright obejmujące widok pary, powrót do złożenia, WebGL, skalowanie 125%, upuszczanie plików i zmianę materiału pojedynczej części. |
| Silnik po spakowaniu | 12 prób diagnostycznych, 12 porównań, osobna operacja Common o oczekiwanej objętości 1400 mm³ oraz cztery porównania AP214 i AP242. Zweryfikowałem 17 zapisów wersji i identyfikatora źródeł uruchomionego silnika. |
| Dystrybucja | Oba warianty przeszły kontrolę integralności przy pierwszym i kolejnym uruchomieniu, kontrolę otwarcia okna i zgodności numeru wersji 0.6.81.0. Zweryfikowałem sumę SHA-256, rozmiar i ścieżkę każdego z 1886 plików manifestu w obu pobranych paczkach oraz osobno sumy plików startowych. Zawartość źródeł pobranych z GitHuba odpowiada 433 plikom rewizji kompilacji. |
| Dodatkowe próby lokalne | Na Linuksie przeszło 1166 testów CAD. Test procesów potomnych Windows pominięty na Linuksie przeszedł na Windows. Przeszły też próby spakowanego silnika, 5/5 scenariuszy wyrównania (w tym 8 stabilnych brył na 80), kontrola zgodności zależności, Ruff, Clippy, actionlint i rozszerzone sprawdzenie Svelte. |

Sprawdziłem również listę importów z analizy statycznej PyInstallera. Część nazw Open CASCADE pojawia się dopiero po załadowaniu rozszerzenia natywnego. W gotowej paczce Windows potwierdziłem obecność tego rozszerzenia, metadanych i wszystkich modułów potrzebnych z punktów wejścia aplikacji. Z 102 używanych symboli OCP jeden to opcjonalna funkcja `Standard_Version_s`. Przy jej braku odczyt wersji do klucza pamięci podręcznej korzysta z metadanych pakietu. Sprawdziłem, że zwraca `cadquery-ocp-7.9.3.1.1`.

Wcześniejszy przebieg Windows ujawnił konflikt nazw katalogów wynikowych. Poprawkę tworzenia katalogów sprawdziłem przy ośmiu jednoczesnych próbach i identycznym czasie. W kolejnym przebiegu proces testów zakończył się przy 97% bez kodu błędu Pythona. Nie da się na tej podstawie ustalić jednej przyczyny. Dodałem zapis kodu wyjścia i dzienników awarii. W udanym przebiegu wcześniej przerwany przypadek trwał 1,58 s. W archiwum diagnostyki jest jeden okresowy zrzut stosu z mechanizmu `faulthandler` po trzech minutach. Wskazany w nim test ponowień Common zakończył się poprawnie.

Osobno sprawdziłem 11 testów starszych narzędzi RC9 i 27 testów pomocniczych Trident. W tej drugiej próbie użyłem [historycznej bazy przeznaczonej dla tych testów](https://github.com/damianink-png/test/tree/1b58a8aecb942df2ecbffd34d09a3185b4586910), uzupełniłem lokalnie dwa moduły pominięte w dawnej konfiguracji (`name_encoding`, `standalone_mass_materials`) i sprawdziłem z nią bieżący rejestr geometrii oraz transport B-Rep. Stary rejestr pozostawiał tymczasowe katalogi do zakończenia procesu. Po podmianie komplet testów przeszedł z `-W error`. Te dodatkowe próby są poza sumą 1220 testów Windows. Nie uruchamiałem odrębnych historycznych zadań na pełnych zestawach Trident i Swerve.

Polecenia kompilacji i testów znajdują się w [desktop-portable.yml](.github/workflows/desktop-portable.yml). Składanie projektu wymaga Pythona 3.11. Po przygotowaniu źródeł według README komendę `python -X faulthandler -m pytest -W error -q tests` wykonuje się w `portable-src`. Testy interfejsu i kompilację produkcyjną Vite uruchamia się przez `npm run check`, `npm test` i `npm run build` w `portable-src/desktop`. Windows buduje także silnik przez `./BUDUJ_WINDOWS.ps1 -NoInstall`, interfejs przez `npm run tauri -- build --no-bundle` i oba warianty startowe przez Cargo.

Testy dodawano przed zmianami w kolejnych obszarach. Część testów z historycznej paczki RC9 oczekiwała starego okna, innych kolorów, automatycznego łączenia powtarzanych ruchów albo przerwania całego zadania po pojedynczej awarii. [Migracja testów](review/fix06/ci/patch_portable_contracts.py) sprawdza w ich miejsce aktualne kontrakty, w tym kompletność indeksów, statusy, zachowanie danych przy błędzie i obie struktury eksportu. Starsza paczka pozostaje niezmieniona. Konfiguracja Windows uruchamia cały katalog testów, dodatkowe kontrole integracyjne oraz próby gotowych plików EXE.

## Do ręcznej weryfikacji

- [ ] Porównać w obu kierunkach własne pliki z ZW3D 2019 i drugiego eksportera, najpierw bez przesunięcia, potem z przesunięciem całego złożenia. Sprawdzić wektor B względem A i położenia konkretnych kopii. Zgodna nazwa lub liczba sztuk sama nie potwierdza zgodności.
- [ ] Sprawdzić na własnej zmienionej rewizji części z różnymi końcówkami nazw, rzeczywistą zmianą materiału i różną liczbą kopii. Skontrolować objętości Common, materiał dodany i usunięty oraz kolory po ponownym otwarciu STEP w CAD.
- [ ] W dużym złożeniu sprawdzić podgląd A/B, powrót do całego modelu, zaznaczenie, przekrój i płynność na docelowej karcie graficznej. W zakładce masy zweryfikować grupy, podzłożenia, wyłączenia, gęstości i raport po zmianie zakładki.
- [ ] Zmierzyć pierwszą i kolejną analizę tego samego rzeczywistego zestawu z tą samą konfiguracją. Porównać pliki `CZASY_ANALIZY.json` i liczbę pozycji nierozstrzygniętych. Przeprowadzić próbę anulowania i ponownego uruchomienia.
- [ ] Uruchomić OneEXE na docelowym komputerze Windows z normalnym kontem, firmowymi zasadami ochrony i używaną wersją ZW3D. Sprawdzić dostęp do katalogu wyników, skalowanie ekranu i ewentualne wywołanie makra.
