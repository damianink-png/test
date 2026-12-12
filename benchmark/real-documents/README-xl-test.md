# Porównanie słownika XL

Test używa listy 7 324 dokumentów i dotychczasowych kontroli formatów. Wbudowany glosariusz PDFMathTranslate Next PL 2.10.2+pl.6 jest aktywny w obu wariantach. Wariant podstawowy używa ponadto wcześniejszych plików EN–PL i DE–PL, a wariant XL aktualnych plików rozszerzonych.

W dokumentach branżowych Hy‑MT3 7B tłumaczy ten sam wybrany fragment dwa razy, gdy dopasowane podpowiedzi obu glosariuszy się różnią. Pliki kontrolne służą do kontroli pobierania, odczytu i obsługi formatu. Obie wersje przekładu są oceniane pod kątem wystąpienia oczekiwanych terminów, zachowania liczb, jednostek przy wartościach oraz oznaczeń. Raport pokazuje także zmiany dla haseł już obecnych w poprzednim słowniku. Krótsze hasło jest oceniane osobno, gdy wystąpi poza dłuższą frazą. W XLSX i XLSM test sprawdza poprawność zapisu przekładu w komórce i zachowanie formuł. Wyniki automatu wymagają weryfikacji znaczenia wieloznacznych terminów w kontekście.

Zbiorczy raport znajdzie się w `report-xl/` i artefakcie `glossary-xl-audit-report`.
