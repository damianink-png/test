# Ponowny test zapisu Excel i słownika

Próba obejmuje te same 7 324 adresy co poprzedni przebieg. Wersję słownika dostarczaną z aplikacją porównujemy z wersją odtworzoną z kolumny `previous_target` w `reviewed-glossary-changes.csv`. Oba warianty tłumaczą ten sam wybrany fragment dokumentu. Raport liczy trafienia dodanych lub zmienionych terminów, zachowanie liczb i jednostek oraz różnice według języka. Trafienia terminów wymagają oceny w kontekście.

Excel jest odczytywany bezpośrednio z części XML skoroszytu. Przy próbie zapisu tekst z komórki o mieszanym formatowaniu tłumaczymy osobno w grupach o jednakowym stylu. Po zapisie sprawdzamy tekst w tej samej komórce i porównujemy formuły. Skoroszyt makr z błędnym rozszerzeniem XLSX otrzymuje komunikat o wymaganym rozszerzeniu XLSM.

Wyniki trafią do `report-regression/` i artefaktu `technical-regression-report`.
