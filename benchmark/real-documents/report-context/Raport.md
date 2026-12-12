# Test publicznego korpusu dokumentów

Zaplanowano 7364 plików. Zapisano 7364 wyników.

| Status | Liczba |
| --- | ---: |
| download-error | 101 |
| read-error | 191 |
| read-only | 743 |
| structure-only | 3574 |
| translated-sample | 2755 |

Test mierzy odczyt, przekład wybranych fragmentów i techniczne kontrole.
Plik `glossary-review.csv` zawiera propozycje do sprawdzenia na podstawie powtarzalnych wyników.

| Język | Przetłumaczone fragmenty | Porównania słowników |
| --- | ---: | ---: |
| de | 347 | 197 |
| en | 2408 | 897 |

| Język | Hasła | Liczba ocen | Trafienia przed | Trafienia po | Poprawy | Pogorszenia |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| de | dodane | 56 | 3 | 56 | 53 | 0 |
| de | obecne wcześniej | 45 | 43 | 43 | 1 | 1 |
| en | dodane | 38 | 0 | 36 | 36 | 0 |
| en | obecne wcześniej | 348 | 321 | 328 | 10 | 3 |

## Przypadki kontrolne

| Język | Wariant | Oceniono | Poprawny termin | Błędna podpowiedź w tekście | Warunek zachowany | Wszystkie kontrole zaliczone |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| de | XL | 20 | 14 | 4 | 20 | 13 |
| de | kontekstowy | 20 | 20 | 0 | 20 | 20 |
| en | XL | 20 | 8 | 8 | 19 | 7 |
| en | kontekstowy | 20 | 20 | 0 | 19 | 19 |
