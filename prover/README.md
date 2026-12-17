# Weryfikator geometryczny (etap 1)

Mały sprawdzacz dowodów i dowód referencyjny kwadratury paraboli.
Nie ma tu żadnego modelu ani treningu. Wymaga tylko Pythona 3.10+.

```bash
python3 prover/kernel.py prover/proofs/quadrature.prf
python3 -m unittest discover -s prover
```

**`proofs/quadrature.prf` jest rozwiązaniem testu.** Służy wyłącznie ocenie;
nie może trafić do treningu, walidacji ani promptu.

## Pliki

- `rules.py`: pełna lista reguł geometrycznych, każda ze źródłem.
- `kernel.py`: składnia, twierdzenia, schemat etapów i wyczerpywania.
- `linear.py`: dokładna arytmetyka liniowa na ułamkach (równości i nierówności).
- `geometry.py`: fakty, wielkości i losowe diagramy do niezależnej kontroli.

## Schemat dowodu

1. `eighth`: trójkąt wpisany w boczny odcinek to 1/8 trójkąta nadrzędnego.
2. `half`: trójkąt zajmuje co najmniej połowę odcinka paraboli.
3. `step`: jeden etap podziału dla dowolnej cięciwy.
4. `quadrature`: indukcja po etapach, zasada X.1 i dwie nierówności dają 4/3.

W schemacie etapów `G` to suma pól wpisanych w etapie n, `R` reszta przed
tym etapem, a `I` suma pól z etapów wcześniejszych.

## Na czym opiera się poprawność

- Reguły geometryczne i schemat etapów są **założeniami weryfikatora**,
  nie są udowodnione w Lean ani innym systemie.
- Reguły sprawdzono na losowych diagramach. Wykrywa to błędy, ale nie jest
  dowodem. Próbne użycie każdej reguły jest wymagane przez test.

## Decyzje mogące podpowiadać rozwiązanie

Do rozstrzygnięcia przed zamrożeniem reguł:

- `stages` daje gotowy schemat powtarzanego podziału. To najsilniejsza pomoc.
- `cut_segment` i `segment_inside` mówią wprost o odcinku paraboli.
- `ax` to odcinki skierowane: współczesne uproszczenie, którego Archimedes nie używał.
- Program sam rozwiązuje zależności liniowe. Stałe (4/3, 1/2) podaje autor dowodu.

Brakuje jeszcze reguł dla koła i ostrosłupa, potrzebnych do uczenia
wyczerpywania na innych figurach. Dlatego lista **nie jest zamrożona**.
