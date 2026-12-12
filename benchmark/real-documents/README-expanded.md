# Rozszerzony test dokumentacji technicznej

Przebieg zaplanowano dla 7 324 adresów publicznych, w tym 4 674 nowych adresów względem poprzedniej próby. Katalog obejmuje 1 533 dokumenty branżowe i 5 791 plików kontrolnych. Rozpoznane źródła niemieckojęzyczne obejmują 309 plików, w tym dodatkowe publikacje DGUV i teksty z archiwum przepisów. Archiwum zawiera historyczne wersje przepisów.

W katalogu są 112 tabel BOM, w tym 68 plików XLSX. Każdy z tych 68 adresów zwrócił początek archiwum ZIP. Adresy zasobów Git LFS odsyłają bezpośrednio do zawartości zamiast do pliku wskaźnikowego. Podczas testu dodatkowo sprawdzana jest suma SHA‑256 obiektu Git LFS.

Z jednego pliku test wybiera maksymalnie jeden fragment po angielsku lub niemiecku. W dokumentach branżowych pierwszeństwo mają fragmenty, w których można porównać dopasowane podpowiedzi ze słownika podstawowego i rozszerzonego. Liczone są zachowane i dodane liczby, zachowane pary wartości z jednostką, zachowane oznaczenia oraz przekłady ucięte przez limit odpowiedzi. Wyniki porównania słowników są podawane oddzielnie dla poszczególnych języków. Test kontroluje wystąpienie terminów i wartości. Ocena całych dokumentów wymaga oddzielnej próby.

W XLSX i XLSM test po zapisaniu przekładu sprawdza jego wartość w tej samej komórce i porównuje formuły w całym pliku. XLS służy do sprawdzania odczytu i tłumaczenia próbki. W DOCX i PPTX test sprawdza odczyt i tłumaczenie próbki.

Dokładny spis źródeł i plików znajduje się w `inventory-expanded.json` i `manifest-expanded.jsonl`. Błędy pobrania, odczytu i zapisu są widoczne w raporcie. Przebieg ma 36 zadań testowych. Zbiorczy raport jest zapisywany w `report-expanded/` oraz jako artefakt `expanded-documents-audit-report`.
