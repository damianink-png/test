# DS Compare Portable 0.6.80

DS Compare porównuje rewizje STEP, pokazuje różnice w 3D i oblicza masę części oraz podzłożeń. Interfejs Svelte 5 i Tauri 2 uruchamia silnik Python z Open CASCADE w osobnym procesie.

## Pobieranie na Windows x64

Wybierz udaną [kompilację Portable](https://github.com/damianink-png/test/actions/workflows/desktop-portable.yml?query=branch%3Afix%2Fdiagnostyka-modeli-0615) i przejdź do **Artifacts**. Pobieranie artefaktów w GitHub Actions wymaga zalogowania. Pliki są przechowywane przez 30 dni.

- **Portable-OneEXE** pozwala po rozpakowaniu przenosić sam plik `DSCompare.exe`.
- **Portable-ZIP** uruchamia się z rozpakowanego folderu. Zachowaj katalog `app` obok `DSCompare.exe`.

Szczegóły uruchamiania zawiera [instrukcja Portable](portable/README.md).

## Źródła i budowanie

[Pobierz całą gałąź DS Compare](https://github.com/damianink-png/test/archive/refs/heads/fix/diagnostyka-modeli-0615.zip). Sam plik `DSCompare_RC9_KOMPLET_ZRODLA.zip` zawiera starszą bazę. Bieżące poprawki silnika znajdują się w [review/fix06](review/fix06), a interfejs, program rozruchowy i narzędzia pakowania w [portable](portable).

Aby odtworzyć źródła używane w kompilacji, w katalogu głównym repozytorium uruchom w Pythonie 3.11 poniższe polecenia. Wybierz pusty katalog docelowy.

```sh
python portable/prepare_source.py DSCompare_RC9_KOMPLET_ZRODLA.zip portable-src
python portable/assemble_engine.py portable-src
```

Pierwszy skrypt weryfikuje sumę SHA-256 archiwum i przygotowuje aplikację desktopową. Drugi nakłada aktualne moduły i testy silnika. Dokładne polecenia instalacji zależności, kompilacji i testów są w [konfiguracji Windows](.github/workflows/desktop-portable.yml).

## Historia wersji RC9 i Desktop 0.5.1

Nowy przegląd wyników łączy listę części, model 3D i szczegóły. Obejmuje diagnostykę części, oddzielenie wyrównania całego złożenia od ruchu elementów, widok A/B ze wspólną kamerą, oryginalne położenie B, przekroje, postęp etapów i raporty z wyraźnym zakresem pełności.

Optymalizacja ponownie wykorzystuje ukończone dowody tylko dla dokładnie identycznych zapisów B-Rep i zgodnego położenia. Kontrola STEP korzysta z mapowania pliku, a scena HTML jest zapisywana fragmentami. W kontrolnym zestawie powtarzanych złączek: **21,27 s → 2,16 s**, te same 624 dopasowania. Wynik całych dużych złożeń wymaga nowego przebiegu Windows.

Szczegóły, pomiary i sposób uruchomienia kontroli: [REVIEW_WORKSPACE_06.md](REVIEW_WORKSPACE_06.md). Czytelne zmienione pliki: [review/fix06](review/fix06).

Poprzedni zweryfikowany Native05.1: 335 testów Windows, sześć scenariuszy V2/Trident, instalator i jawnie częściowy OpenArm — sukces w [run 41245568510](https://github.com/damianink-png/test/actions/runs/41245568510). OpenArm pozostaje testem raportu częściowego; nie oznacza potwierdzenia wszystkich różnic materiału. Tolerancja CAD pozostaje 0,01 mm.

Poprawka Windows 0.5.1: stabilny dziennik procesu sesji oraz osobne potwierdzenie zakończenia wszystkich zapisów zadania. Zapobiega kolizji usuwania plików tymczasowych (WinError 32), która przerwała V2 revision_shift w run 41278032537. [Opis i kontrole](POPRAWKA_SESJI_NATIVE_06_1.md), [czytelne pliki poprawki](review/fix061).
