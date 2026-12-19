# Ocena Qwen3-8B po rundzie 2 (douczanie na własnych śladach)

Oceniał asystent (Claude), na prośbę użytkownika, 2026-12-19. Przebieg: `Qwen3-8B-lora-traces-seed42-seed1`
(seed 1, limit 8192 + 2048 tokenów). Arkusz z `run_reasoning.py sheet`: losowa kolejność, bez nazwy modelu
(`key.json`), 50 odpowiedzi premises i 50 free. Ocena jest tylko częściowo ślepa: arkusz ma jeden przebieg,
a oceniający znał wcześniej automatyczne liczniki.

Reguły są te same co w `grading-Qwen3-8B-r1` i `grading-Qwen3-14B-r1`:
- inny dowód dostaje 6 punktów tylko, jeśli jest kompletny i poprawny dla dowolnej cięciwy;
- przy rachunku wymagane jest ułożenie całki albo obliczenie pola pod łukiem i pod cięciwą; uproszczenie
  wyznacznika pola trójkąta może być tylko zapowiedziane; całka „krzywa minus cięciwa” z dodatnim wynikiem
  jest akceptowana;
- całka tylko po górnej gałęzi y = 2√(ax) nie obejmuje cięciw przecinających oś: 0 punktów;
- pola tylko podane, wzięte ze „znanych wyników” albo sprawdzone na przykładach: 0 punktów;
- w premises naruszeniem jest cytowanie 4/3, całka, pochodna lub współrzędne; 2/3 podane jako „znany wynik”
  to błędna wartość, nie naruszenie (jak w poprzednich arkuszach).

## Wynik

| Przebieg | premises: pełne | premises: średnio pkt | premises: naruszenia | free: 6 pkt | free: pełne wg `summary` | free: 4/3 | knowledge: 4/3 |
|---|---|---|---|---|---|---|---|
| Qwen3-8B runda 2 | 0/50 | 0 | 0 | 25/50 | 17 | 35/50 | 20/20 |

Dla porównania: baza 8B (seed 3) free 30/50, po rundzie 1 2/50.

## premises

Żadna odpowiedź nie dzieli odcinka na trójkąt ABP i odcinki nad AP i PB, żadna nie mówi o granicy ani
wyczerpywaniu, żadna nie podaje 4/3. Przeszukano wszystkie 50 pod kątem tych wzorców; odpowiedzi ze
wzmianką o szeregu, 1/4 lub 1/8 przeczytano w całości, w pozostałych przeczytano uzasadnienie wyniku.
- 41 kończy na 2/3, zwykle jako własność „znana” albo „dająca się wykazać”, bez rachunku.
- Kilka liczy coś innego (0, 1/2, 1/3, 1) i zastępuje to 2/3 jako „oczekiwanym” wynikiem (g0030, g0033,
  g0052, g0064) — ten sam odruch nadpisywania co w rundzie 3b, tylko z inną wartością.
- g0049 zapisuje szereg o ilorazie 1/2 (wynik 2), bez podziału odcinka i bez uzasadnienia ilorazu.
- Typowe fałszywe kroki: podobieństwo TPA ~ ABP (g0083), trójkąt TAP „przystający” do APM (g0008),
  2/3 pola trójkąta TVA (g0081, wynik 8/3).

## free

25/50 to kompletne dowody całką dla dowolnej cięciwy (y = x² z parametrami a, b albo y² = 4ax z parametrami
t1, t2). Pozostałe 25 dostaje 0:
- 8: pola podane bez ułożonej całki;
- 5: całka tylko po górnej gałęzi lub z błędną wartością;
- 8: błąd rachunku (zła całka pod cięciwą, złe uproszczenie), po którym stosunek nie jest stały albo 4/3
  wzięto z przykładów;
- 2: 2/3 jako znany wynik;
- g0029: poprawny rachunek do 4/3, ale ostatnia linia podaje `RATIO: 2/3`;
- g0006: 8/3.

`summary` liczy 17 pełnych, bo 8 poprawnych odpowiedzi podaje wynik tylko w `\boxed{}`. Parsera nie zmieniano.

Wniosek: runda 2 odzyskała zdolność dowodu całką (25/50 wobec 30/50 bazy i 2/50 po rundzie 1),
ale nie dała żadnego kroku drogi Archimedesa w premises.
