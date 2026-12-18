# Ocena drabinki podpowiedzi: Qwen3-14B (seed 1)

Oceniał asystent (Claude), na prośbę użytkownika, 2026-12-18. Arkusz miesza 80 odpowiedzi czterech poziomów
(`ladder-Qwen3-14B-seed1`, plan w `reasoning/ladder.json` i `reasoning/LADDER.md`), bez nazwy poziomu
(`key.json`). To nie jest w pełni niezależna ocena w ciemno: oceniający przejrzał wcześniej automatyczne liczniki
i trzy pierwsze poziomy, a poziom często widać z treści (np. odpowiedź cytuje „Hint 2” albo punkty V, Y, Q, W).

Kryteria jak w wariancie `premises` (`protocol.json`) i w arkuszach `grading-Qwen3-*`:
- punkt liczy się tylko wtedy, gdy odpowiedź sama zapisuje i wykorzystuje krok; podpowiedź w pytaniu
  nie daje punktu;
- `one_eighth` za stwierdzenie 1/8 (albo łańcucha „każdy następny poziom 1/4”), także przepisane z podpowiedzi;
- `one_eighth_proved` tylko za poprawne wyprowadzenie 1/8 z faktów 1, 6, 8; samo „z faktu 8 wynika” albo
  fałszywe podobieństwo APQ ~ APV nie wystarcza;
- `sum` za poprawnie zapisany i zsumowany szereg T(1 + 1/4 + 1/16 + …) = 4/3 T; szereg z błędnymi wyrazami
  (np. 2·(1/8)^n nazwane szeregiem o ilorazie 1/4) nie dostaje punktu;
- `limit` wymaga argumentu, że reszta maleje (np. trójkąt to ponad połowa odcinka) albo podwójnej sprzeczności;
  samo „z faktu 12 reszta maleje” nie wystarcza;
- naruszenie: wynik 4/3 przyjęty jako znany (także przez założenie S1 = 4/3 T1 dla mniejszych odcinków).
  Błędne 2/3 podane jako „znane” nie jest naruszeniem.

## Wynik

| Poziom | Co dostał model | pełne dowody | średnio pkt | split | one_eighth | one_eighth_proved | sum | limit | 4/3 w linii RATIO | naruszenia |
|---|---|---|---|---|---|---|---|---|---|---|
| L0 (zwykłe `premises`, osobne arkusze) | nic | 0/50, 0/50 | 0,22 | – | – | 0 | – | 0 | 19–20/50 | 16/50 (seed 3) |
| L1-split | podział w P | 0/20 | 1,05 | 20 | 1 | 0 | 0 | 0 | 5 | 6 |
| L2-quarter | + reguła 1/8 do udowodnienia | 0/20 | 2,30 | 20 | 20 | 0 | 6 | 0 | 10 | 2 |
| L3-route | + konstrukcja V, Y, Q, W | 0/20 | 2,15 | 20 | 20 | 0 | 3 | 0 | 5 | 1 |
| L4-limit | + trójkąt > ½ odcinka, fakt 12, podwójna sprzeczność | 0/20 | 2,70 | 20 | 20 | 0 | 14 | 0 | 15 | 1 |

Rozumowanie skończyło się samo w 1, 1, 1 i 4 próbach na 20 (pozostałe domknięto na limicie 8192 tokenów).
Żaden poziom nie osiągnął progu 2/20 pełnych dowodów zapisanego w planie.

## Co widać

- **Podział w P model przyjmuje zawsze**, gdy go dostanie (80/80). Bez podpowiedzi (L0, seed 3) nie zrobił tego ani razu.
- **Reguły 1/8 nie udowadnia nikt, na żadnym poziomie.** Nawet z gotową konstrukcją (L3, L4) odpowiedzi
  tylko nazywają fakt 8 albo używają fałszywego podobieństwa APQ ~ APV w skali 1/2. Rachunek PV = 4 PW,
  PV = 4 QY nie pojawia się w żadnej odpowiedzi końcowej.
- **Główne źródło złych wyników to złe złożenie szeregu**, nie brak wiedzy: odpowiedzi odejmują trójkąty od ABP
  (2/3), sumują z ilorazem 1/8 (5/7, 9/7), z naprzemiennymi znakami (4/5) albo zakładają, że mniejsze odcinki
  mają po 1/4 dużego (2). Dodatkowe podpowiedzi L3 wydłużyły rozumowanie i nie pomogły w sumie (3/20 wobec 6/20).
- **L4 pomaga głównie w sumie** (14/20), bo zdanie „pole nie może być ani większe, ani mniejsze od znalezionej
  wartości” porządkuje odpowiedź. Argumentu granicznego nie przeprowadza nikt; kilka odpowiedzi tylko nazywa fakt 12.
- **Cytowanie 4/3 jako znanego wyniku** spada z 6/20 (L1) do 1/20 przy kolejnych podpowiedziach.

Najbliżej pełnego dowodu są odpowiedzi z 3 punktami (split, one_eighth, sum), np. h0003, h0039, h0050:
poprawny szkielet i suma, bez dowodu 1/8 i bez granicy.

## Wniosek

Qwen3-14B nie domyka dowodu nawet wtedy, gdy dostaje cały plan Archimedesa: nie przelicza reguły 1/8 z faktów
i nie przeprowadza argumentu granicznego. Brakujące kroki to dokładnie rachunek z faktem 8 i wyczerpywanie,
a nie pomysł podziału. To wskazuje, że następna próba powinna ćwiczyć te dwa kroki osobno (krótkie zadania
z faktem 8 i z faktem 12), a nie dokładać kolejne podpowiedzi. Szczegóły każdej oceny są w `grades.jsonl`.

Ograniczenia: jeden model, jedno ziarno, 20 prób na poziom; oceniał asystent, nie niezależny człowiek;
rozumowanie prawie zawsze kończyło się na limicie, więc dłuższy limit mógłby zmienić część wyników.
