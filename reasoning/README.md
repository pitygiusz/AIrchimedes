# Test bazowy modeli z rozumowaniem

Mierzy, czy niezmieniony model Qwen3 potrafi znaleźć i udowodnić stosunek pola odcinka paraboli
do pola trójkąta ABP, a potem douczanie LoRA wybranych modeli (plan i komendy w `FINETUNE.md`).

| Plik | Rola |
|---|---|
| `protocol.json` | wersja 2: trzy warianty pytania, limity tokenów, losowanie, punktacja, reguła decyzji. Jego SHA-256 trafia do każdego przebiegu; nie zmieniać. |
| `run_reasoning.py` | Mac (MLX): `download`, `speed`, `run`; dla wszystkich wyników `sheet` (arkusz ocen w ciemno) i `summary` |
| `run_gpu.py` | NVIDIA (vLLM): `download`, `check`, `run`; ten sam protokół, opis w `GPU.md` |
| `diagnostic/` | 80 zadań w 4 poziomach, `diagnose.py run MODEL`. Tylko pomiar, nigdy trening. |
| `results/` | przebiegi z Maca, np. `Qwen3-0.6B-seed1` (etapy 1–2, przerwany przed etapem 3) |
| `results-gpu/` | przebiegi z GPU (A40) i arkusze `grading-<model>/` |
| `pilot-v1/` | pilotaż protokołu v1, nieliczony |
| `finetune_lora.py` | `prepare` (Mac: mieszanka v3 + próbka v2 bez metadanych, kontrola przecieku), `train`, `merge` (GPU) |
| `corpus-v3/` | korpus v3: ogólne dowody, wyczerpywanie, parabola bez pól; generator, projekt i granica przecieku |
| `FINETUNE.md` | plan douczania 14B (z reguły protokołu) i 8B (dodatkowo), ustalony przed treningiem |
| `finetune/` | `data/` (dane treningowe, `data.json` ze skrótami) i zapisy przebiegów treningu |

Każdy przebieg ma `settings.json` (model, rewizja, skrót protokołu, ziarno), a na GPU także
`environment.json` (karta, wersje). Odpowiedzi są w `knowledge.jsonl`, `free.jsonl` i `premises.jsonl`.

Ocena: `run_reasoning.py sheet --results reasoning/results-gpu --runs <przebieg> --grading grading-<model>`,
wpisanie punktów w `grades.jsonl`, potem `summary` z tymi samymi opcjami.

## Wyniki testu bazowego (premises, seed 1)

| Model | Pełne dowody | Średnia pkt | Klasa |
|---|---|---|---|
| Qwen3-0.6B | 0/50 | 0,00 | nie umie |
| Qwen3-1.7B | 0/50 | 0,00 | nie umie |
| Qwen3-4B | 0/50 | 0,00 | nie umie |
| Qwen3-8B | 0/50 | 0,00 | nie umie |
| Qwen3-14B | 0/50 | 0,14 | nie umie |

Szczegóły i wariant free: `results-gpu/grading-<model>/README.md`. 8B i 14B uruchomiono tym
samym protokołem, choć `protocol.json` wymienia tylko 0.6B–4B; pliku celowo nie zmieniano.
