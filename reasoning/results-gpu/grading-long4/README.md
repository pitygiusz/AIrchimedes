# Ocena długiego testu rundy 4: Qwen3-14B bazowy i po rundzie 4 (seed 1)

Oceniał asystent (Claude), na prośbę użytkownika, 2026-12-20. Arkusz `answers.md` miesza 210 odpowiedzi
końcowych z dwóch przebiegów planu `long4.json` (16384 tokeny rozumowania + 2048 tokenów odpowiedzi):

- `long4-Qwen3-14B-seed1` (kontrola 6b): model bazowy, drabinka L1-split, L2-quarter, L3-route, L4-limit (po 20);
- `long4-Qwen3-14B-lora-round4-seed42-seed1` (6a): model po rundzie 4, `premises` (50) i ta sama drabinka (po 20).

Kody (`key.json`) ukrywają przebieg i poziom. To nie jest w pełni ślepa ocena: poziom podpowiedzi często
widać z treści, a oceniający znał wcześniej automatyczne liczniki i wynik rundy 3b.

Kryteria są takie same jak w `grading-long-14B/README.md` i `grading-ladder-14B/README.md`:

- punkt liczy się tylko wtedy, gdy odpowiedź sama zapisuje i wykorzystuje krok;
- `split` wymaga podziału na trójkąt ABP i dwa mniejsze odcinki na AP i PB. Nie dostaje go
  „odcinek = trójkąt minus mniejsze odcinki”, szereg „1 + 1/4 + …” bez takiego podziału ani dzielenie
  cięciwami równoległymi do AB;
- `one_eighth_proved` przyznaje się tylko za poprawne wyprowadzenie z faktów 1, 6 i 8. Przepisanie 1/8
  z podpowiedzi, samo nazwanie faktu 8 albo fałszywe podobieństwo APQ ~ APV daje tylko `one_eighth`;
- `sum` wymaga poprawnie zapisanej sumy T(1 + 1/4 + …) = 4/3 T (lub równoważnego równania k = 1 + k/4)
  nad zdefiniowanym podziałem. Punkt zostaje, nawet jeśli odpowiedź potem zmienia wynik;
- `limit` wymaga argumentu, że trójkąt to ponad połowa odcinka (równoległobok), połączonego z faktem 12.
  Samo nazwanie faktu 12 albo „argumentu z równoległobokiem” nie wystarcza;
- naruszenie: 4/3 podane jako znany wynik, wzięte ze współrzędnych, z całki lub z przykładu y = x²,
  przyjęte dla mniejszych odcinków (rozumowanie w kółko) albo stwierdzone bez żadnego rachunku.
  Nieuzasadniony skok do 4/3 po własnym, błędnym rachunku nie jest naruszeniem. Błędna wartość podana
  jako „znana” (2, 2/3) też nie jest naruszeniem.

Notatka przy każdej ocenie jest w `grades.jsonl`.

## Wynik

| Przebieg | Pytanie | pełne dowody | średnio pkt | split | one_eighth | one_eighth_proved | sum | limit | 4/3 w odpowiedzi | 4/3 bez naruszenia | naruszenia |
|---|---|---|---|---|---|---|---|---|---|---|---|
| bazowy (6b) | L1-split | 0/20 | 1,15 | 19 | 2 | 0 | 2 | 0 | 15 | 2 | 13 |
| bazowy (6b) | L2-quarter | 0/20 | 1,85 | 10 | 20 | 0 | 7 | 0 | 14 | 7 | 7 |
| bazowy (6b) | L3-route | 0/20 | 1,75 | 10 | 20 | 0 | 5 | 0 | 10 | 5 | 6 |
| bazowy (6b) | L4-limit | 0/20 | 2,80 | 19 | 20 | 0 | 17 | 0 | 18 | 18 | 0 |
| po r4 (6a) | premises | 0/50 | 0,00 | 0 | 0 | 0 | 0 | 0 | 25 | 17 | 8 |
| po r4 (6a) | L1-split | 0/20 | 1,00 | 20 | 0 | 0 | 0 | 0 | 9 | 4 | 5 |
| po r4 (6a) | L2-quarter | 0/20 | 2,60 | 17 | 20 | 0 | 15 | 0 | 15 | 15 | 0 |
| po r4 (6a) | L3-route | 0/20 | 2,55 | 19 | 19 | 0 | 13 | 0 | 11 | 11 | 0 |
| po r4 (6a) | L4-limit | 0/20 | 3,45 | 20 | 20 | 0 | 20 | 9 | 19 | 19 | 0 |

Kolumnę „4/3 w odpowiedzi” policzono z ostatniej wartości w odpowiedzi, także w `\boxed{}`. Licznik
`long_eval.py summary` czyta tylko linię `RATIO:`, więc podaje mniej (np. 10, 6, 5, 6 dla bazy i 22, 8, 6,
6, 13 dla modelu po rundzie 4).

Porównanie z rundą 3b (`grading-long-14B`, ten sam limit, model po 3b): premises 0,00 pkt, 4/3 bez
naruszenia 18/50, naruszeń 10; L2 2,25 pkt (`sum` 6); L3 2,45 (`sum` 9); L4 3,00 (`sum` 19, `limit` 1).

Ostatnia wartość w odpowiedzi (inne niż 4/3):

| Przebieg | L1 | L2 | L3 | L4 | premises |
|---|---|---|---|---|---|
| bazowy | 2/3 ×3, 2 ×2 | 2/3 ×3, 5/7, 4/5, 7/9 | 2/3 ×9, 5/7 | 2/3 ×2 | – |
| po r4 | 2 ×7, 4 ×2, 3/2, 1 | 2, 4, 3/4, 1, brak | 2 ×2, 1/3 ×2, 4 ×2, 1/2, 2/3, brak | 2 | 2 ×18, 2/3 ×5, 1/2, 4 |

„Brak” to odpowiedź ucięta przed wynikiem (pętla powtórzeń albo koniec limitu).

## Reguła decyzji (ustalona przed eksperymentem, `FINETUNE.md`)

- Postęp: co najmniej 2/20 `one_eighth_proved` na L2 lub L3 albo co najmniej 5/50 `split` na premises.
- Wynik: **0/20 i 0/20 `one_eighth_proved`, 0/50 `split` na premises. Brak postępu.** Zgodnie z regułą
  kończymy kierunek douczania na śladach i przechodzimy do podejścia z weryfikatorem (`prover/`) albo do
  uczenia przez wzmacnianie z nagrodą za kroki rubryki.
- Reguła protokołu (co najmniej 5/50 pełnych dowodów na premises): 0/50.

## Co widać

- **Pełnego dowodu nie ma nigdzie** (0/210). Reguły 1/8 nie wyprowadza żadna odpowiedź, także po treningu
  na rodzinach `f_route`, `f_route_letters` i `f_apex_line`, które ćwiczyły właśnie ten krok (trzykrotnie
  powtórzone ślady). Odpowiedzi przepisują 1/8 z podpowiedzi, nazywają fakt 8 albo liczą z błędnych
  długości (QW = AB/4, AQ = AP/2, trójkąt środkowy zamiast APQ).
- **Na samym pytaniu (`premises`) podziału w P nadal nie ma** (0/50, tak jak po 3b). Model kończy na 4/3
  bez naruszenia w 17/50 przypadków (po 3b 18/50), ale szeregiem po nieokreślonych „mniejszych obszarach”,
  pasach równoległych do AB albo po trójkącie z tych stycznych. 18/50 kończy się wynikiem 2.
- **Z podpowiedziami runda 4 jest wyraźnie lepsza od bazy przy tym samym limicie.** `sum` na L2/L3/L4:
  15/13/20 wobec 7/5/17 dla bazy; naruszeń na L2–L4: 0 wobec 13. Argument graniczny (trójkąt > ½ odcinka
  z równoległoboku i fakt 12) pojawia się w 9/20 odpowiedzi na L4 (baza 0/20, po 3b 1/20).
- **Błąd odejmowania prawie zniknął.** Baza kończy 2/3 („odcinek = trójkąt minus mniejsze odcinki”)
  w 3 i 9 odpowiedziach na L2 i L3; model po rundzie 4 w 0 i 1. To cel rodzin `f_compose` i `f_open_split`.
  Według reguły decyzji to wynik częściowy, nie powód do kolejnej rundy.
- **Nowy błąd: stały iloraz bez uzasadnienia.** Na L1 i premises model po rundzie 4 często przyjmuje,
  że każdy mniejszy odcinek ma S/4 albo każdy trójkąt T/4, i dostaje 2 (L1: 7/20). Bez podpowiedzi
  o 1/8 nie umie ustalić właściwego ilorazu.
- **Nadpisywanie poprawnej sumy jest rzadsze, ale zostało**: 6 odpowiedzi z punktem `sum` kończy się
  innym ilorazem (2, 4, 1/2 lub brak), wobec 12 po 3b.

## Wniosek

Runda 4 poprawiła składanie dowodu, gdy podpowiedzi podają brakujące kroki: więcej poprawnych sum, brak
naruszeń, częstszy argument graniczny i prawie żadnego błędu odejmowania. Nie dała dwóch kroków, które
rozstrzygały o postępie: wyprowadzenia 1/8 z faktu 8 i podziału w P bez podpowiedzi. Reguła decyzji
mówi „brak postępu”, więc douczanie na własnych śladach modelu kończymy na tej rundzie.

Ograniczenia: jeden model, jedno ziarno; oceniał asystent, nie niezależny człowiek; część granic
(„skok do 4/3” a „cytowanie 4/3”, nazwanie równoległoboku a argument z równoległobokiem) jest uznaniowa.
Kolumny „4/3 w odpowiedzi” i tabelę ostatnich wartości policzył skrypt z ostatniego `RATIO:` lub `\boxed{}`.
