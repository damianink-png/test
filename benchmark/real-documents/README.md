# Duży test dokumentów publicznych

Lista `manifest.jsonl` zawiera 2 807 adresów publicznych plików. Pliki z repozytoriów są przypięte do rewizji, a tam, gdzie źródło podawało identyfikator pliku Git, test go weryfikuje. Pobieranie odbywa się partiami podczas testu. Raport zawiera adres, status odczytu, wyróżnioną stronę lub komórkę oraz skrót treści.

## Zawartość próby

- 625 pozycji branżowych i materiałowych. W tej grupie jest 114 udostępnionych tabel BOM, 220 kart i plików materiałowych, 224 przepisy techniczne lub przemysłowe, 26 dokumentów związanych ze spawaniem, 16 z powłokami i 25 z konstrukcjami stalowymi.
- 2 182 pliki z korpusów testowych arkuszy oraz PDF. Sprawdzają różne warianty formatu, formuły, nietypowe struktury i błędy wejściowe.
- Źródła branżowe obejmują NASA Technical Standards, OSHA w GovInfo, WBDG/UFGS, DGUV, niemiecki serwis Gesetze im Internet, katalog materiałów FreeCAD i otwarte repozytoria sprzętowe. Kontrole formatów pochodzą z Apache POI, LibreOffice, ClosedXML i Mozilla PDF.js.

## Zakres

Każdy dokument przechodzi próbę pobrania i odczytu. Z plików z tekstem w języku angielskim lub niemieckim wybieramy jeden ograniczony fragment do tłumaczenia na polski przez Hy‑MT3 7B. PDF przeszukuje ograniczoną liczbę stron, a arkusz ograniczony zakres komórek. Czysto numeryczne, zeskanowane, niedostępne i nietypowe pliki otrzymują osobne statusy. W badanych XLSX/XLSM program próbuje zapisać przekład pojedynczego tekstu, po czym porównuje podpisy formuł przed i po zapisie. Zachowanie liczb i identyfikatorów jest kontrolą automatyczną, a nie ogólną oceną jakości przekładu.

Na dopasowanych fragmentach branżowych uruchamiane jest porównanie obecnego glosariusza z kandydatami na uzupełnienia. Agregacja liczy potwierdzenia na różnych dokumentach według skrótu pliku. Zestawienie wskazuje pozycje do ręcznej weryfikacji terminologicznej.

## Wyniki

Workflow dzieli próbę na 16 zadań, z maksymalnie ośmioma uruchomionymi równolegle. Po zakończeniu zadanie `report` zapisuje raport w katalogu `benchmark/real-documents/report/` tej gałęzi i dołącza go jako artefakt `real-documents-audit-report`. Raport uwzględnia wyniki niepełnych przebiegów. Nie zawiera kopii dokumentów źródłowych ani ich treści.
