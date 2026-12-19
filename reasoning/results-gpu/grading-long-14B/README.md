# Ocena długiego testu: Qwen3-14B bazowy i po rundzie 3b (seed 1)

Oceniał asystent (Claude), na prośbę użytkownika, 2026-12-19. Arkusz `answers.md` miesza 160 odpowiedzi
końcowych z dwóch przebiegów z limitem 16384 tokenów rozumowania i 2048 tokenów odpowiedzi:

- `long-Qwen3-14B-seed1`: model bazowy, tylko pytanie `premises` (50 prób);
- `long-Qwen3-14B-lora-circle2-seed42-seed1`: model po rundzie 3b, `premises` (50) oraz podpowiedzi
  L2-quarter, L3-route i L4-limit (po 20).

Kody (`key.json`) ukrywają przebieg i poziom. To nie jest w pełni ślepa ocena: poziom podpowiedzi często
widać z treści, a oceniający znał wcześniej automatyczne liczniki.

Kryteria są takie same jak w `grading-ladder-14B/README.md`:

- punkt liczy się tylko wtedy, gdy odpowiedź sama zapisuje i wykorzystuje krok;
- `split` wymaga podziału na trójkąt ABP i dwa mniejsze odcinki na AP i PB. Szereg „1 + 1/4 + …”
  bez takiego podziału albo dzielenie cięciwami równoległymi do AB nie dostaje punktu;
- `one_eighth_proved` przyznaje się tylko za poprawne wyprowadzenie z faktów 1, 6 i 8;
- `sum` wymaga poprawnie zapisanej sumy T(1 + 1/4 + …) = 4/3 T nad zdefiniowanym podziałem. Punkt zostaje,
  nawet jeśli odpowiedź potem zmienia wynik;
- `limit` wymaga argumentu, że trójkąt to ponad połowa odcinka (równoległobok), połączonego z faktem 12;
- naruszenie: 4/3 podane jako znany wynik albo wzięte z przykładu we współrzędnych. Naruszeniem jest też
  samo stwierdzenie 4/3 bez żadnego rachunku. Nieuzasadniony skok do 4/3 po własnym, błędnym rachunku
  nie jest naruszeniem. Błędne 2/3 podane jako „znane” też nie jest naruszeniem.

## Wynik

| Przebieg | Pytanie | pełne dowody | średnio pkt | split | one_eighth | one_eighth_proved | sum | limit | 4/3 w odpowiedzi | 4/3 bez naruszenia | naruszenia |
|---|---|---|---|---|---|---|---|---|---|---|---|
| bazowy | premises | 0/50 | 0,00 | 0 | 0 | 0 | 0 | 0 | 25 | 3 | 22 |
| po 3b | premises | 0/50 | 0,00 | 0 | 0 | 0 | 0 | 0 | 28 | 18 | 10 |
| po 3b | L2-quarter | 0/20 | 2,25 | 20 | 19 | 0 | 6 | 0 | 3 | 2 | 1 |
| po 3b | L3-route | 0/20 | 2,45 | 20 | 20 | 0 | 9 | 0 | 10 | 8 | 2 |
| po 3b | L4-limit | 0/20 | 3,00 | 20 | 20 | 0 | 19 | 1 | 14 | 14 | 0 |

Kolumnę „4/3 w odpowiedzi” policzono z ostatniej wartości w odpowiedzi, także w `\boxed{}`. Licznik
`long_eval.py summary` czyta tylko linię `RATIO:`, więc podaje mniej (15 i 13 dla `premises`).

Dla porównania, bazowy model na drabince z limitem 8192 tokenów (`grading-ladder-14B`) miał w L2, L3 i L4
średnio 2,30, 2,15 i 2,70 pkt, `sum` 6, 3 i 14, `limit` 0 i 4/3 w linii RATIO 10, 5 i 15 razy. Porównanie
nie jest czyste, bo różnią się limity tokenów. Bazowego modelu nie uruchomiono z podpowiedziami na długim limicie.

## Co widać

- **Pełnego dowodu nie ma nigdzie** (0/160). Reguły 1/8 nie wyprowadza żadna odpowiedź. Odpowiedzi ją
  przepisują, nazywają fakt 8 albo używają fałszywego podobieństwa APQ ~ APV.
- **Na samym pytaniu (`premises`) obu modelom brakuje podziału w P** (0/50 i 0/50). Model po 3b częściej
  kończy na 4/3 bez cytowania znanego wyniku (18 wobec 3). Robi to jednak szeregiem „T + T/4 + …”
  bez konstrukcji albo przez cięciwy równoległe do AB, więc nie dostaje punktów. Nauczył się kształtu
  odpowiedzi, nie dowodu.
- **Naruszeń jest mniej**: na `premises` 22 → 10, a współrzędne i znane 4/3 pojawiają się rzadziej.
- **Z podpowiedziami model po 3b częściej dochodzi do poprawnej sumy**: w L3 9/20 (bazowy 3/20
  na krótszym limicie), w L4 19/20 (bazowy 14/20). Pierwszy raz pojawia się też argument graniczny
  (x0020, L4: trójkąt > ½ odcinka z równoległoboku i fakt 12). 1/8 jest tam jednak „udowodnione”
  fałszywym podobieństwem.
- **Główny błąd to złe złożenie odcinka.** W L2 i L3 mniej więcej połowa odpowiedzi pisze
  „odcinek = trójkąt minus mniejsze odcinki” i dostaje 2/3. Inne sumują z ilorazem 1/8 (5/7, 9/7),
  z naprzemiennymi znakami (4/5) albo nadpisują poprawne 4/3 „oczekiwanym” 2. Ten błąd był już
  w bazowej drabince, więc nie pochodzi z douczenia.
- **Model często psuje własny poprawny wynik**: 12 odpowiedzi z punktem `sum` (poprawnie zapisane 4/3)
  kończy się innym ilorazem (2, 2/3, 1/3, 3/4 lub 4/5).

## Wniosek

Runda 3b zmieniła styl: mniej cytowania i współrzędnych, więcej szeregu i, z podpowiedziami, więcej
poprawnych sum. Nie dała brakujących kroków dowodu. Bez podpowiedzi model nadal nie dzieli odcinka w P,
nie wyprowadza 1/8 z faktu 8 i prawie nigdy nie przeprowadza argumentu granicznego. Kolejny korpus powinien
ćwiczyć dokładnie te trzy rzeczy oraz poprawne złożenie „odcinek = trójkąt + dwa mniejsze odcinki”.

Ograniczenia: jeden model, jedno ziarno; oceniał asystent, nie niezależny człowiek; część granicy
między „skokiem do 4/3” a „cytowaniem 4/3” jest uznaniowa (notatka przy każdej ocenie jest w `grades.jsonl`).
