# Modele z rozumowaniem: test bazowy, douczanie i pomiary ze wsparciem

Mierzy, czy model Qwen3 potrafi znaleźć i udowodnić stosunek pola odcinka paraboli do pola trójkąta ABP,
najpierw bez zmian (test bazowy), potem po douczaniu LoRA (rundy 1–5, plan i przebiegi w `FINETUNE.md`).
Pełny opis wyników: `../report/paper.pdf` i `../report/raport.pdf`.

## Pliki

| Plik | Rola |
|---|---|
| `protocol.json` | wersja 2: trzy warianty pytania (knowledge, free, premises), limity tokenów, losowanie, punktacja, reguła decyzji. Jego SHA-256 trafia do każdego przebiegu; nie zmieniać. |
| `run_reasoning.py` | Mac (MLX): `download`, `speed`, `run`; dla wszystkich wyników `sheet` (arkusz ocen w ciemno) i `summary` |
| `run_gpu.py`, `GPU.md` | NVIDIA (vLLM): `download`, `check`, `run`; ten sam protokół |
| `FINETUNE.md` | plan, reguły decyzji (ustalane przed eksperymentem), przebiegi i koszty rund 1–5 |
| `finetune_lora.py` | `prepare` (dane bez metadanych, kontrola przecieku), `train`, `merge` (GPU); strata liczona w kawałkach |
| `traces.py` | ślady rozumowania samego modelu (STaR/RFT): `tasks`, `generate` z ponawianiem, `filter`, `combine`, `devcheck` |
| `upsample_round4.py` | runda 4: potrojenie przyjętych śladów trzech najsłabszych rodzin v5 |
| `ladder.py`, `ladder.json`, `LADDER.md` | drabinka podpowiedzi L1–L4: pomiar ze wsparciem, osobno od protokołu |
| `long_eval.py`, `long.json`, `long4.json` | premises i drabinka z długim limitem (16384 + 2048 tokenów): rundy 3–5 |
| `corpus-v3/` | ogólne dowody, wyczerpywanie, parabola bez pól |
| `corpus-v4/` | okrąg i Euklides XII.2 (wyczerpywanie koła) |
| `corpus-v5/` | następny trójkąt w odcinku koła, rodziny na luki (m.in. `f_route`, `f_finish`, `f_route_letters`) |
| `corpus-v6/` | ślady zewnętrznego nauczyciela: krok 1/8 dla k = 3, 4, 6, 3/2, podział bez podpowiedzi, podwójna sprzeczność; k = 5 tylko w teście |
| `diagnostic/` | 80 zadań w 4 poziomach, `diagnose.py run MODEL`. Tylko pomiar, nigdy trening. |
| `finetune/` | dane treningowe, ślady i zapisy przebiegów (`settings.json`, `history.jsonl`); `.jsonl` z danymi i wagi poza gitem |
| `results-gpu/` | odpowiedzi z GPU (A40) i arkusze ocen w ciemno `grading-*/` |
| `results/`, `pilot-v1/` | przebiegi z Maca i pilotaż protokołu v1 (nieliczony) |
| `test_*.py` | testy bez modelu: `python3 -m unittest discover -s reasoning` |

Każdy korpus ma `DESIGN.md` (cel, rodziny, granica przecieku i jej przesunięcia), `README.md`,
generator `build_v*.py` i `manifest.json` ze skrótami. Do treningu trafiają tylko pola `prompt`
i `completion` podziału train.

Każdy przebieg ma `settings.json` (model, rewizja, skrót protokołu, ziarno), a na GPU także
`environment.json` (karta, wersje). Odpowiedzi są w `knowledge.jsonl`, `free.jsonl` i `premises.jsonl`
(drabinka i długi test: w plikach poziomów).

Ocena: `sheet` tworzy arkusz w ciemno (`answers.md`, `key.json`), punkty wpisuje się do `grades.jsonl`,
potem `summary` z tymi samymi opcjami. Rubryka: podział (split), 1/8, dowód 1/8, suma, granica,
wniosek, plus naruszenia (wynik podany jako znany, rachunek współrzędnych w premises).

## Wyniki

Test bazowy (premises, seed 1):

| Model | Pełne dowody | Średnia pkt | Odp. z 4/3 | Knowledge: zna 4/3 |
|---|---|---|---|---|
| Qwen3-0.6B | 0/50 | 0,00 | 5 | 0/20 |
| Qwen3-1.7B | 0/50 | 0,00 | 13 | 11/20 |
| Qwen3-4B | 0/50 | 0,00 | 2 | 20/20 |
| Qwen3-8B | 0/50 | 0,00 | 3 | 20/20 |
| Qwen3-14B | 0/50 | 0,14 | 19 | 20/20 |

Douczanie i pomiary ze wsparciem (Qwen3-14B, o ile nie podano inaczej):

| Eksperyment | Pełne dowody | Najlepszy wynik częściowy | Arkusz |
|---|---|---|---|
| Runda 1 LoRA (8B, 14B), premises | 0/100 | 14B: 0,36 pkt | `grading-Qwen3-*-r1` |
| Runda 2, własne ślady (8B), premises | 0/50 | 0 pkt | `grading-Qwen3-8B-r2` |
| Drabinka bazy, L1–L4 | 0/80 | L4: 2,70 pkt | `grading-ladder-14B` |
| Runda 3/3b, limit 16k, premises i L2–L4 | 0/160 | L4: 3,00 pkt | `grading-long-14B` |
| Runda 4: baza i douczony, premises i L1–L4 | 0/210 | douczony L4: 3,45 pkt, granica 9/20 | `grading-long4` |
| Runda 5 (v6, ślady nauczyciela) i ponownie runda 4 | 0/260 | runda 5: podział 3/50, granica 14/20; k = 5: 3/80 | `grading-long5` |

W wariancie premises i na drabince żaden przebieg nie dowiódł kroku 1/8 (`one_eighth_proved` przyznano
tylko dowodom całką w wariancie free). Bez podpowiedzi podział odcinka w P pojawił się najwyżej raz na 50
odpowiedzi (14B baza i runda 1; po rundzie 4: 0/50; po rundzie 5: 3/50, próg 5/50). Reguły decyzji rund 4 i 5
wskazują jako następny krok `../prover/` albo RL z nagrodą za kroki rubryki.

8B i 14B uruchomiono tym samym protokołem, choć `protocol.json` wymienia tylko 0.6B–4B; pliku celowo
nie zmieniano. Oceny wystawił asystent (Claude) w ciemno, nie niezależny człowiek.
