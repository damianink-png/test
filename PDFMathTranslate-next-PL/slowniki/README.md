# Glosariusze dokumentacji technicznej EN–PL i DE–PL

Oba słowniki zbiorcze są ładowane automatycznie przez aplikację według wybranej pary języków. Do wykorzystania w innym narzędziu są dostępne jako CSV UTF-8 z kolumnami `source,target,tgt_lng`. Pliki używają kodu docelowego `pl`. [EN–PL · 8 564 haseł](../pdf2zh_next/assets/glossaries/technical-en-pl.csv) · [DE–PL · 6 605 haseł](../pdf2zh_next/assets/glossaries/technical-de-pl.csv)

| Profil | EN–PL | DE–PL |
| --- | ---: | ---: |
| Konstrukcje stalowe, spawanie, montaż i skrawanie | 2 549 | 1 576 |
| Materiały, powłoki i chemia | 492 | 663 |
| Pomiary, jakość i automatyka | 1 796 | 1 313 |
| Elektrotechnika i energia | 1 083 | 929 |
| Transport i okrętownictwo | 1 446 | 911 |
| Instalacje, środowisko i BHP | 171 | 159 |
| **Razem w profilach tematycznych** | **7 537** | **5 551** |

Każdy profil ma oddzielny plik CSV. W folderach języków znajdują się też pliki `pochodzenie-iate.tsv`, `zwroty-warsztatowe.txt` i próbne PDF-y. [Profile EN–PL](EN-PL/) · [Profile DE–PL](DE-PL/)

Pliki zbiorcze zawierają także dodatkowe terminy i zwroty kontekstowe z kolejnych aktualizacji profilu. [Źródła dodatkowych zwrotów](https://github.com/damianink-png/test/tree/dab212dab399c48a6e5645f60d3fdaace9f8be3c/benchmark/real-documents/glossary-context)

## Źródło i warunki wykorzystania

**Download IATE, European Union, 2019.** Z publicznego pliku `IATE_export_26022019.tbx` wybrano odpowiedniki o ocenie wiarygodności 3 lub 4 po obu stronach. Wersja DE–PL sięga po niemieckie odpowiedniki pojęć technicznych wybranych wcześniej z IATE do wersji angielskiej. Numery rekordów i oceny zachowano w tabelach TSV. [Pobieranie IATE](https://iate.europa.eu/download-iate) · [Warunki wykorzystania](https://iate.europa.eu/assets/i18n/en/static_pages/iate_dl_conditions.html)

| Źródło haseł | EN–PL | DE–PL |
| --- | ---: | ---: |
| Pary z publicznego eksportu IATE | 6 275 | 4 820 |
| Terminy i zwroty warsztatowe opracowane w projekcie (profile tematyczne) | 1 262 | 731 |

Opracowane w projekcie teksty i skrypty są dostępne na licencji aplikacji. Dla par z IATE obowiązują warunki źródła. Suma SHA-256 użytego ZIP IATE to `ac50c2a701484f3108eec6aea80ee23b5da0c0a2062fd5cc73190ac57ccf5c6f`. [Licencja projektu](../LICENSE)

## Sprawdzenie i odtworzenie

```bash
python slowniki/sprawdz_slowniki.py
```

Skrypt sprawdza duplikaty, zgodność plików zbiorczych z profilami, odczyt przez BabelDOC oraz dopasowanie przykładowych terminów i zwrotów. Do odtworzenia słowników ze źródłowego ZIP IATE potrzebujesz biblioteki `lxml`.

```bash
python slowniki/narzedzia/export_iate_en.py IATE_download.zip pdf2zh_next/assets/steelwork-en-pl.csv --phrases slowniki/EN-PL/zwroty-warsztatowe.txt --output export/EN-PL
python slowniki/narzedzia/export_iate_de.py IATE_download.zip export/EN-PL/pochodzenie-iate.tsv slowniki/DE-PL/zwroty-warsztatowe.txt export/DE-PL
```
