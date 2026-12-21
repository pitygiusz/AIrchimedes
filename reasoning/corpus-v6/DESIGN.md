# Korpus v6: ślady spoza modelu dla luki 1/8, podziału i podwójnej sprzeczności

Stan: zbudowany i zweryfikowany deterministycznie (`build_v6.py`, `test_corpus_v6.py`, seed 42).
Przeznaczony do **Rundy 5** (ślady rozumowania generowane przez mocniejszy model-nauczyciel, a nie
przez własne próbki Qwen3-14B).

## Po co

Po rundzie 4 (ocena w ciemno 210 odpowiedzi, `reasoning/results-gpu/grading-long4/`) model z
podpowiedziami umie złożyć dowód, zsumować szereg i na L4 domknąć granicę (9/20), ale nadal:
1. **`one_eighth_proved` = 0/210** — nie przeprowadził rachunku typu Prop. 19–21 (prawo półcięciw →
   wysokość nowego trójkąta → stosunek pól). W rundzie 4 rodziny `f_route`, `f_route_letters` i
   `f_apex_line` dały tylko po 2 przyjęte ślady.
2. **`split` bez podpowiedzi (`premises`) = 0/50** — bez wskazówki nie zaczyna wpisywać kolejnych
   trójkątów.

Samouczenie na własnych śladach (STaR/RFT) nie może wzmocnić kroków, których model nie wytwarza.
Korpus v6 dostarcza zadania i wzorcowe dowody pod generowanie zewnętrznych śladów nauczyciela
(`traces.py tasks --recipe round5 --teacher-style`).

## Cztery filary korpusu

| Filar | Rodziny `train` | Rekordy | Co ćwiczy |
|---|---|---:|---|
| 1. Krok „1/8” na innych krzywych (`k ≠ 2`) | `g_power_step_letters`, `g_power_midpoint`, `g_power_fractional`, `restricted_g_power_step`, `g_power_pitfall_check` | 228 | Ten sam łańcuch syntetyczny (linia przez `Y`, równoległobok `WQYZ`, prawo potęgowe/ułamkowe, cięcie trójkąta `AQP` wzdłuż `QY ∥ PV`) na potęgach `e ∈ {3, 4, 6}` i wykładniku ułamkowym `k = 3/2` (ściśle wypukły łuk na zewnątrz; `k = 1/2` usunięto po przeglądzie), w tym z punktem `Y` w połowie `PA` dla `e = 6` oraz odrzucaniem błędów z rundy 4 |
| 2. Samodzielny podział rekurencyjny | `g_open_koch`, `g_open_selfsimilar`, `g_open_circle_exhaust` | 120 | Pytania bez wzmianki o dzieleniu, środku łuku, kolejnych trójkątach ani szeregu; dowód zaczyna się od `The plan.` i sam wprowadza konstrukcję |
| 3. Podwójna sprzeczność (Prop. 23–24) | `g_double_reductio` | 42 | Jawna tożsamość skończonej sumy `s_n + (q/(1-q)) a_n = M` i obustronne sprowadzenie do sprzeczności dla `q = b·r < 1/2` |
| 4. Program nauczania L4 → L0 | `g_curr_guided` (L4/L3), `g_curr_partial` (L2/L1), `g_curr_open` (L0) | 126 | Ta sama klasa figur samopodobnych (`d = 2`, skala `u/v`) od pełnych podpowiedzi do braku wskazówek i listy numerowanych faktów |

Łącznie: **train = 516**, **validation = 100** (`v_power_numeric` 50, `v_curr_three_way` 50),
**test = 120** (`t_transfer_k5_letters` 40, `t_transfer_k5_midpoint` 40, `t_transfer_open_exhaust` 40).
Wszystkie 17 rodzin jest rozłącznych między podziałami.

## Świadome przesunięcie granicy przecieku

> **Decyzja użytkownika (20.12.2026):** korpus v6 służy jako kontrolowany test, czy model po
> otrzymaniu czystych śladów spoza modelu potrafi przenieść metodę na niewidzianą krzywą.

- **Przesunięcie względem v5:** `g_power_midpoint` ćwiczy przypadek **`Y` w połowie `PA`** (`t = 1/2`),
  lecz **wyłącznie dla `e = 6`** (`1/64`, `31/64`, `31/128`, `31/64`). Wcześniej v5 zakazywało
  `Y` w połowie `AP`. Pozostałe rodziny potęgowe używają `e ∈ {3, 4}` z `t ≠ 1/2` albo `k = 3/2`.
- **Usunięcie `k = 1/2` (przegląd 21.12.2026):** pierwotna wersja `g_power_fractional` zawierała
  22 rekordy `k = 1/2` (`PV² : PW² = VA : WQ`), czyli obróconą parabolę ze styczną w wierzchołku
  równoległą do średnicy zamiast do cięciwy (łuk wpadał do wnętrza trójkąta `ABP`). Wszystkie 22
  rekordy i ich ślady zastąpiono ściśle wypukłymi przykładami `k = 3/2` (pozostałe 594 ID bez zmian).
- **Gdy model zobaczy prawa `k = 3, 4, 6` i `3/2`, podstawienie `k = 2` jest blisko interpolacji.**
  W artykule i raporcie należy to opisać wprost: sukces z korpusem v6 nie jest samodzielnym
  odkryciem, lecz testem transferu analogii i procedury dowodowej.
- **Zbiór testowy przeniesienia (`test.jsonl`):** potęga **`k = 5`** (`t_transfer_k5_letters`,
  `t_transfer_k5_midpoint`) i skale `u/v` rozłączne od treningu (`t_transfer_open_exhaust`) występują
  **wyłącznie w teście** — nigdy w `train` ani `validation`. Pozwala to zmierzyć transfer na
  niewidzianą krzywą (`k = 5`) przed sprawdzaniem paraboli (`k = 2`).
- **Nadal bezwzględnie zakazane w całym v6:**
  - `k = 2` (nigdy w żadnym podziale),
  - słowa: `parabola`, `parabolic`, `pyramid`, `prism`, `quarter`, `eighth`, `archimedes`,
    `curve`, `axis`, `koch`, `fractal` (poza standardowym wstępem `v4.D_INTRO`),
  - zakazane wartości i ich odwrotności: `1/4, 3/4, 1/8, 3/8, 4/3, 4, 8, 1/16, 16`,
  - zakazane podciągi tekstowe sprawdzane przez `finetune_lora.leaks()` (np. `1/49` zawiera `"1/4"`),
  - błędne odpowiedzi z ocen rund 2–4 w wynikach (`5/7, 9/7, 4/5, 2/3, 2`).

## Kontrola matematyczna i styl śladów nauczyciela

- Generator `build_v6.py` jest deterministyczny (`--seed 42`) i zapisuje `manifest.json` ze skrótami
  SHA-256.
- Testy `reasoning/test_corpus_v6.py` sprawdzają każdą deklarację liczbową dokładną arytmetyką
  wymierną (`Fraction`), niezależną wyrocznię współrzędnościową dla wszystkich rodzin potęgowych i
  ułamkowych (`e = 3, 4, 5, 6`, `k = 3/2, 1/2`), tożsamości skończonej sumy w `g_open_koch` i
  `g_double_reductio`, brak przecieków i zakazanych podciągów, rozłączność `k = 5` i skal testowych,
  brak podpowiedzi w rodzinach otwartych oraz dokładną zgodność cytowań `(fact i)` z listą faktów.
- Do generowania śladów nauczyciela służy `traces.py tasks --recipe round5 --teacher-style`:
  polecenie `HINT_TEACHER` (usuwane przed treningiem) prosi o naturalne rozumowanie w bloku `<think>`
  z samosprawdzaniem i odrzucaniem typowych błędów (fałszywe podobieństwo, mylenie środka cięciwy
  ze środkiem łuku, mylenie linii środkowej ze strzałką, odejmowanie zamiast dodawania,
  współrzędne / `π`).
- Skrypt generujący ślady nauczyciela znajduje się w repozytorium: `reasoning/generate_v6_traces.py`
  (modelami są zarządzane przez platformę warstwy `flash` i `pro`, bez przypiętej rewizji checkpointu;
  przed ewentualną publikacją danych lub wag należy zweryfikować warunki korzystania dostawcy).

## Znane ograniczenia (przegląd 21.12.2026)

- **`g_open_koch`:** ponieważ figura `F` jest zdefiniowana wprost jako suma dokładanych trójkątów,
  argument „ponad połowa reszty” w czapce ograniczającej jest tam pomocniczym domknięciem stylu
  Archimedesa, a nie koniecznym krokiem. Jedna z konfiguracji `(3, 4, 3)` daje klasyczny wynik `8/5`
  znany z literatury (dla płatka Kocha).
- **`g_curr_open` (L0):** usuwa wszystkie podpowiedzi proceduralne (`Hints:`), ale sama definicja
  figury wspomina o dwóch podobnych mniejszych częściach. Prawdziwie otwarty podział bez tej
  informacji ćwiczą wyłącznie rodziny `g_open_*`.
