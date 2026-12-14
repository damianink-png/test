# Porównanie tłumaczeń technicznych EN/DE → PL

Skrypt tłumaczy pojedyncze zdania tym samym lokalnym modelem, kolejno z podpowiedziami dwóch wersji profilu technicznego. Każdy przebieg wczytuje słownik i funkcję doboru terminów z podanego katalogu aplikacji. Raport zapisuje tekst źródłowy, podpowiedzi przekazane modelowi, jego pełną odpowiedź i wynik każdego sprawdzenia.

Zestaw regresyjny zawiera po osiem angielskich i niemieckich zdań o spawalnictwie, obróbce, powłokach i wykazach materiałowych. Część poprawek w słowniku wynika z błędów zaobserwowanych na tych przykładach. Dodatkowa próba zawiera po dwa inne zdania w każdym języku, wybrane przed porównaniem finalnych profili. [Zestaw regresyjny](cases.jsonl) · [Dodatkowa próba](holdout.jsonl)

Skrypt osobno liczy dopasowania polskich zwrotów, wyrażeń opisujących warunek lub zakaz oraz oznaczeń technicznych. Wskaźnik `all_checks_per_sentence` liczy zdania spełniające wszystkie przypisane im sprawdzenia. Rozpoznawanie zwrotów wykorzystuje wyrażenia regularne. Zdanie może otrzymać komplet punktów mimo błędnej nazwy innego elementu, a poprawny synonim może wypaść poza zapisany wzorzec. Porównanie dotyczy podpowiedzi słownikowych w trybie pojedynczych zdań. Obsługę formatów dokumentów, grupowanie komórek i ponawianie przekładu sprawdzają testy aplikacji.

## Wynik dla Hy-MT3 1.8B

Tabela podaje liczbę zdań spełniających wszystkie przypisane im sprawdzenia.

| Próba | pl.10 | pl.11 |
| --- | ---: | ---: |
| Regresyjna EN → PL | 5/8 | 6/8 |
| Regresyjna DE → PL | 8/8 | 8/8 |
| Dodatkowa EN → PL | 1/2 | 1/2 |
| Dodatkowa DE → PL | 1/2 | 1/2 |

W EN06 nowy profil pomógł przetłumaczyć *datum surface* jako „powierzchnię bazową”. W EN03 model zastosował poprawną formę „podkładek”, której wzorzec testowy nie rozpoznaje. W HE01 model nadal użył nienaturalnego określenia badania magnetyczno-proszkowego. Pełne odpowiedzi umożliwiają samodzielną ocenę. [pl.10](wyniki-pl10.json) · [pl.11](wyniki-pl11.json)

## Powtórzenie pomiaru

Potrzebne są dwa katalogi kodu aplikacji, Python z jej zależnościami oraz serwer modelu udostępniający `/v1/chat/completions`. W pomiarze wydania użyto llama.cpp b13171 i pliku `Hy-MT3-1.8B-Q4_K_M.gguf` o sumie SHA-256 `bae6e591103654ff43ef0de7d1492f6e6df1f955505f6bb2cc52e86fc399a942`. Parametry serwera w obu próbach były jednakowe.

```bash
llama-server -m Hy-MT3-1.8B-Q4_K_M.gguf --alias hy-mt3-1.8b-q4 \
  --host 127.0.0.1 --port 8080 --threads 3 --parallel 1 --ctx-size 2048
```

W osobnym terminalu, z katalogu `PDFMathTranslate-next-PL` aktualnej wersji, uruchom porównanie. Ścieżka `../poprzednia/PDFMathTranslate-next-PL` powinna wskazywać katalog poprzedniej wersji zawierający moduł `pdf2zh_next`.

```bash
python slowniki/testy-jakosci/porownaj.py run --app-root ../poprzednia/PDFMathTranslate-next-PL --model hy-mt3-1.8b-q4 --output przed.json
python slowniki/testy-jakosci/porownaj.py run --app-root . --model hy-mt3-1.8b-q4 --output po.json
python slowniki/testy-jakosci/porownaj.py compare przed.json po.json
```

Opcja `--endpoint` pozwala wskazać inny lokalny adres serwera. Temperatura wynosi 0, ziarno 42, limit odpowiedzi 180 tokenów. Raport zapisuje sumy kontrolne plików słowników, modułu wybierającego hasła, obu zestawów zdań i skryptu.
