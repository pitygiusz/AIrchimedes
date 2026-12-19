# Korpus v4: okrąg i Euklides XII.2

Stan: projekt z 2026-12-18, zaakceptowany przez użytkownika tego dnia. Generator: `build_v4.py`.
Służy jako źródło zadań do rundy 3 (ślady rozumowania Qwen3-14B, `FINETUNE.md`).

## Po co

Drabinka podpowiedzi (`results-gpu/grading-ladder-14B`) pokazała dwa kroki, których 14B nie
wykonał w żadnej z 80 odpowiedzi, nawet z podaną drogą:
1. dowodu reguły 1/8 z faktu 8 (kwadraty półcięciw → długości → pola trójkątów),
2. przejścia granicznego (wyczerpywanie, „ani większe, ani mniejsze”).

Korpus v3 ćwiczył oba składniki osobno. Zadania o paraboli nie mówiły tam o polach,
a wyczerpywanie dotyczyło figur bez krzywych. v4 ćwiczy cały łańcuch na okręgu, czyli na
materiale znanym przed Archimedesem (Euklides III, VI i XII, Eudoksos):

| Krok u Archimedesa (parabola) | Odpowiednik w v4 (okrąg) |
|---|---|
| fakt 8: kwadraty półcięciw → odcinki średnicy | kwadrat półcięciwy = iloczyn odcinków średnicy (III.31, VI.8) |
| długości → stosunek pól trójkątów | trójkąty o wierzchołku na końcu średnicy i podstawach na cięciwach prostopadłych |
| trójkąt > połowa odcinka | to samo dla odcinka koła; kwadrat wpisany > połowa koła (krok z XII.2) |
| podwójny dowód nie wprost | pełny dowód XII.2: koła są jak kwadraty średnic |

## Zmiana granicy przecieku względem v3

**Decyzja użytkownika z 2026-12-18:** dopuszczamy to, co było znane przed Archimedesem,
w tym Euklidesa XII.2. Uchyla to decyzję nr 1 z `corpus-v3/DESIGN.md`. Konsekwencja:
model widzi schemat wpisywania trójkątów w odcinki koła, z których każdy zabiera ponad połowę.
Do samodzielnego wykonania zostaje mu zastosowanie go do paraboli, dowód reguły 1/8 z faktu 8,
suma szeregu i domknięcie. Wynik trzeba raportować jako słabszą wersję „odkrycia”.

Bez zmian obowiązuje:
- brak słowa „parabola” w całym v4 (ostrzej niż w v3);
- żaden stosunek w deklaracjach liczbowych ani jego odwrotność nie jest 1/4, 3/4, 1/8, 3/8, 4/3,
  4, 8, 1/16 ani 16;
- zakazane terminy z `finetune_lora.py` i v3 (m.in. „4/3”, „1/4”, „1/8”, „quarter”, „eighth”,
  „Archimedes”, „quadrature”, „pyramid”, „XII.3–XII.5”, „Proposition 17–24”), poza „XII.2”;
- piramidy (XII.3–5) zostają wyłączone, choć są sprzed Archimedesa: dzielą bryłę na dwie
  części po 1/8, a ich dowód daje wprost P = 4/3 · graniastosłupy;
- zdania pytań protokołu i zadań diagnostycznych.

## Rodziny

| Podział | Rodzina | Co ćwiczy |
|---|---|---|
| train | `a_half_chord` | półcięciwa z odcinków średnicy, z dowodem reguły |
| train | `a_chord_ratio` | stosunek kwadratów dwóch półcięciw |
| train | `b_apex` | trójkąty o wierzchołkach na końcach średnicy: stosunek wysokości |
| train | `b_two_chords` | pola dwóch trójkątów o wierzchołku na końcu średnicy; stosunek złożony z półcięciw i wysokości |
| train | `c_more_than_half` | trójkąt w odcinku koła > połowa odcinka; reszta to dwa mniejsze odcinki |
| train | `c_square_half` | kwadrat wpisany > połowa koła |
| train | `d_circles` | pełny dowód XII.2 (podwójny dowód nie wprost) i przykład liczbowy |
| train | `restricted_*` (3) | `b_two_chords`, `c_more_than_half`, `d_circles` z numerowaną listą faktów i cytowaniem |
| validation | `v_diameter`, `v_semicircles` | średnica z cięciwy; półkola na bokach trójkąta prostokątnego |
| test | `t_trapezoid`, `t_ring` | trapez z dwóch cięciw; pierścień między kołami współśrodkowymi |

Po 54 rekordy na rodzinę treningową (540), po 50 w walidacji i teście.

## Ograniczenia

- Szablony: rodzina to jeden dowód z różnymi oznaczeniami, liczbami i trzema zakończeniami
  pytania. Rodziny literowe (`c_*`, `d_circles`) różnią się tylko oznaczeniami.
- Dowody przejrzał asystent, nie człowiek; nie są weryfikowane formalnie. Liczby sprawdza test
  na dokładnych ułamkach.
- Fakty o okręgu (np. „łuk mniejszy od półkola leży w prostokącie na cięciwie”) są podane jako
  znane, tak jak fakt 9 w protokole, a nie dowodzone.
- Walidacja i test mają po dwie rodziny, więc mierzą przeniesienie wąsko.
