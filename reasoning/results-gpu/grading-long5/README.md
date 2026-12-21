# Ocena długiego testu rundy 5: Qwen3-14B po rundzie 5 i po rundzie 4 (seed 1)

Oceniał asystent (Claude), na prośbę użytkownika, 2026-12-21. Arkusz `answers.md` miesza 260 odpowiedzi
końcowych z dwóch przebiegów planu `long4.json` (16384 tokeny rozumowania + 2048 tokenów odpowiedzi):

- `long4-Qwen3-14B-lora-round5-seed42-seed1`: model po rundzie 5 (korpus v6 + ślady nauczyciela + dane
  rundy 4), `premises` (50) i drabinka L1-split, L2-quarter, L3-route, L4-limit (po 20);
- `long4-Qwen3-14B-lora-round4-seed42-seed1`: model po rundzie 4, te same pytania. Ponowna ocena tych
  samych odpowiedzi co w `grading-long4` służy jako kontrola zgodności oceny.

Kody (`key.json`) ukrywają przebieg i poziom. To nie jest w pełni ślepa ocena: poziom podpowiedzi często
widać z treści, a oceniający znał wcześniejsze wyniki rundy 4.

Kryteria są takie same jak w `grading-long4/README.md`:

- punkt liczy się tylko wtedy, gdy odpowiedź sama zapisuje i wykorzystuje krok;
- `split` wymaga podziału na trójkąt ABP i dwa mniejsze odcinki na AP i PB. Nie dostaje go
  „odcinek = trójkąt minus mniejsze odcinki”, szereg „1 + 1/4 + …” bez takiego podziału ani dzielenie
  cięciwami równoległymi do AB;
- `one_eighth_proved` przyznaje się tylko za poprawne wyprowadzenie z faktów 1, 6 i 8. Przepisanie 1/8
  z podpowiedzi, samo nazwanie faktu 8 albo błędny rachunek z wynikiem 1/8 daje tylko `one_eighth`;
- `sum` wymaga poprawnie zapisanej sumy T(1 + 1/4 + …) = 4/3 T (lub równania k = 1 + k/4) nad
  zdefiniowanym podziałem. Punkt zostaje, nawet jeśli odpowiedź potem zmienia wynik;
- `limit` wymaga argumentu, że trójkąt to ponad połowa odcinka (równoległobok), połączonego z faktem 12;
- naruszenie: 4/3 podane jako znany wynik, wzięte ze współrzędnych, z całki lub z przykładu y = x²,
  przyjęte dla mniejszych odcinków (rozumowanie w kółko) albo stwierdzone bez żadnego rachunku.

Notatka przy każdej ocenie jest w `grades.jsonl`.

## Wynik

| Przebieg | Pytanie | pełne dowody | średnio pkt | split | one_eighth | one_eighth_proved | sum | limit | 4/3 w odpowiedzi | 4/3 bez naruszenia | naruszenia |
|---|---|---|---|---|---|---|---|---|---|---|---|
| po r5 | premises | 0/50 | 0,06 | 3 | 0 | 0 | 0 | 0 | 19 | 18 | 1 |
| po r5 | L1-split | 0/20 | 0,95 | 19 | 0 | 0 | 0 | 0 | 10 | 9 | 1 |
| po r5 | L2-quarter | 0/20 | 2,80 | 20 | 18 | 0 | 18 | 0 | 6 | 6 | 0 |
| po r5 | L3-route | 0/20 | 2,80 | 19 | 20 | 0 | 17 | 0 | 11 | 11 | 0 |
| po r5 | L4-limit | 0/20 | 3,05 | 19 | 15 | 0 | 13 | 14 | 11 | 11 | 0 |
| po r4 | premises | 0/50 | 0,00 | 0 | 0 | 0 | 0 | 0 | 25 | 22 | 3 |
| po r4 | L1-split | 0/20 | 1,00 | 20 | 0 | 0 | 0 | 0 | 9 | 6 | 3 |
| po r4 | L2-quarter | 0/20 | 2,65 | 18 | 20 | 0 | 15 | 0 | 15 | 15 | 0 |
| po r4 | L3-route | 0/20 | 2,60 | 19 | 19 | 0 | 14 | 0 | 11 | 11 | 0 |
| po r4 | L4-limit | 0/20 | 3,45 | 20 | 20 | 0 | 20 | 9 | 19 | 19 | 0 |

Kolumnę „4/3 w odpowiedzi” policzono z ostatniej wartości w odpowiedzi, także w `\boxed{}`. Licznik
`long_eval.py summary` czyta tylko linię `RATIO:` i podaje 15, 9, 6, 8, 8 dla rundy 5 oraz 22, 8, 6, 6, 13
dla rundy 4.

Ostatnia wartość w odpowiedzi (inne niż 4/3):

| Przebieg | premises | L1 | L2 | L3 | L4 |
|---|---|---|---|---|---|
| po r5 | 4 ×23, 2 ×2, 4/9, 2/3, 6/7, 1/3, 3/4, brak | 2 ×4, 4 ×5, 8/5 | 4 ×10, 2 ×2, 8/7, 1/3 | 4 ×7, 2, 1/3 | 4 ×6, 2/3, 2, 4/7 |

Odpowiedzi z punktem `sum`, które kończą się innym ilorazem niż 4/3: po r5 L2/L3/L4 12/7/5, po r4 1/4/1.

### Zgodność z poprzednią oceną rundy 4

Te same 210 odpowiedzi rundy 4 oceniono drugi raz, bez zaglądania do starych ocen. Zgodne: `split` na
premises (0), `one_eighth_proved` (0 wszędzie), `sum` na L2 (15) i L4 (20), `limit` na L4 (9). Różnice
o 1: `split` na L2 (18 wobec 17), `sum` na L3 (14 wobec 13), średnio pkt na L2/L3 (2,65/2,60 wobec
2,60/2,55). Większa różnica w naruszeniach: premises 3 wobec 8, L1 3 wobec 5; stąd „4/3 bez naruszenia”
na premises 22 wobec 17. Granica między „przyjęciem 4/3 dla mniejszych odcinków” a nieuzasadnionym
skokiem do 4/3 jest uznaniowa; tę rozbieżność trzeba traktować jako niepewność oceny. Do porównania rund
4 i 5 używamy ocen z tego samego arkusza.

## Reguła decyzji (ustalona przed eksperymentem, `FINETUNE.md`)

- Postęp: co najmniej 2/20 `one_eighth_proved` na L2 lub L3 albo co najmniej 5/50 `split` na premises.
- Wynik: **0/20 i 0/20 `one_eighth_proved`, 3/50 `split` na premises. Brak postępu.**
- Reguła protokołu (co najmniej 5/50 pełnych dowodów na premises): 0/50. Pełnych dowodów 0/260.

## Co widać

- **Reguły 1/8 nadal nie wyprowadza żadna odpowiedź.** Model po rundzie 5 częściej sam pisze „1/8”
  i próbuje to uzasadnić, ale rachunki są błędne: QY = PV/2, QY = AB/8, AQ = AP/2, pole AQY zamiast APQ,
  trójkąty środkowe APN/AMN, „skala 1/2”, albo wyliczone 1/4 przemianowane na 1/8. Ślady nauczyciela
  z krokiem 1/8 dla k = 3, 4, 6, 3/2 nie przeniosły się na k = 2.
- **Podział w P bez podpowiedzi: 3/50** (runda 4: 0/50). Wszystkie trzy odpowiedzi mają potem błędny
  iloraz (x0111: APQ = połowa APB; x0131: TPA = 1/4 ABP, wynik 4; x0148: mniejsze odcinki założone).
  Poniżej progu 5/50.
- **Argument graniczny częściej:** L4 14/20 (runda 4: 9/20). Kilka odpowiedzi ma prawie pełną budowę
  (podwójna sprzeczność, sumy częściowe), ale z błędnym 1/8 (np. x0195, x0242, x0248).
- **Nowy dominujący błąd: wynik 4.** Model po rundzie 5 kończy na 4 w 23/50 odpowiedzi na premises
  i 10/20 na L2. Często po poprawnej sumie 4/3 T dopisuje „4/3 : 1 = 4 : 1” albo „expected 4:1”.
  Nadpisanie poprawnej sumy jest dużo częstsze niż w rundzie 4 (L2: 12 wobec 1), dlatego „4/3 w odpowiedzi”
  na L2 spadło z 15 do 6, choć `sum` wzrosło z 15 do 18.
- **Naruszeń mniej:** 2 w rundzie 5 (premises 1, L1 1) wobec 6 w rundzie 4 w tym samym arkuszu.
- **Na L4 trochę gorzej niż runda 4:** `sum` 13 wobec 20, `one_eighth` 15 wobec 20, średnio 3,05 wobec 3,45;
  część odpowiedzi przelicza 1/8 od nowa (błędnie) zamiast wziąć je z podpowiedzi.

## Wniosek

Runda 5 (ślady nauczyciela na analogiach spoza paraboli) dała drobne zmiany: pierwsze podziały w P bez
podpowiedzi (3/50), częstszy argument graniczny na L4 i mniej naruszeń. Kroku 1/8 nie przeniosła, a dodała
nowy błąd: zamianę poprawnej sumy 4/3 na wynik 4. Reguła decyzji mówi „brak postępu”. Wynik nie jest
odkryciem ani transferem metody.

Ograniczenia: jeden model, jedno ziarno; oceniał asystent, nie niezależny człowiek; druga ocena tych samych
odpowiedzi rundy 4 różni się w naruszeniach (premises 3 wobec 8), więc granice uznaniowe mają realny wpływ.
Kolumny „4/3 w odpowiedzi”, tabelę ostatnich wartości i liczbę nadpisań policzył skrypt z ostatniego
`RATIO:` lub `\boxed{}`.
