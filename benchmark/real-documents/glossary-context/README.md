# Słownik zwrotów technicznych

Wybierz w ustawieniach zaawansowanych PDFMathTranslate plik `Zwroty-EN-PL.csv` przy tłumaczeniu z angielskiego albo `Zwroty-DE-PL.csv` przy tłumaczeniu z niemieckiego. Oba uzupełniają wbudowany profil techniczny wersji 2.10.2+pl.6.

Słownik kontekstowy przyjmuje wszystkie wpisy z mniejszej paczki sprzed XL. Dochodzą do niej pełne frazy z dokumentacji i kontroli produkcji oraz poprawione odpowiedniki z audytu XL.

| Kierunek | Zachowane | Dodane względem mniejszej paczki | Łącznie |
| --- | ---: | ---: | ---: |
| EN–PL | 584 | 309 | 893 |
| DE–PL | 603 | 310 | 913 |

Wśród 619 dodanych wpisów jest 470 par opracowanych dla projektu, 142 wybrane pary z ESCO i 7 korekt XL. `reviewed-xl.tsv` dokumentuje 19 decyzji dotyczących problematycznych haseł. `sources.csv` i `inventory.json` podają źródła i liczby. Dane ESCO v1.2.1 zestawiono między językami według identyfikatora oraz wybrano zwroty dotyczące branż. Poprzednie dwa terminy IATE pochodzą z bazy Download IATE, European Union, 2019. [ESCO](https://esco.ec.europa.eu/en/use-esco/download) · [Komisja Europejska, informacja prawna](https://commission.europa.eu/legal-notice_en) · [IATE](https://iate.europa.eu/download-iate) · [CPV](https://eur-lex.europa.eu/eli/reg/2008/213/oj)

## Test porównawczy

GitHub Actions porównuje pierwotny XL ze słownikiem kontekstowym na 7 324 dokumentach z wcześniejszego testu i 40 nowych zdaniach kontrolnych. Oba warianty korzystają z wbudowanego profilu. Dobór fragmentów z rzeczywistych dokumentów używa tej samej reguły co wcześniej. Osobna tabela przypadków kontrolnych liczy trafienia oczekiwanych terminów, wystąpienia wycofanych błędnych podpowiedzi i wykryte granice liczbowe. Kontrola liczb rozpoznaje typowe warianty przecinka dziesiętnego, zakresu, znaków porównania i tolerancji z jednostkami. Kontrola leksykalna i liczbowa działa w benchmarku.
