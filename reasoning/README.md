# Test bazowy modeli z rozumowaniem

Mierzy, czy niezmieniony model Qwen3 potrafi znaleźć i udowodnić stosunek pola odcinka paraboli
do pola trójkąta ABP. Nic tu nie jest trenowane.

| Plik | Rola |
|---|---|
| `protocol.json` | wersja 2: trzy warianty pytania, limity tokenów, losowanie, punktacja, reguła decyzji. Jego SHA-256 trafia do każdego przebiegu; nie zmieniać. |
| `run_reasoning.py` | Mac (MLX): `download`, `speed`, `run`; dla wszystkich wyników `sheet` (arkusz ocen w ciemno) i `summary` |
| `run_gpu.py` | NVIDIA (vLLM): `download`, `check`, `run`; ten sam protokół, opis w `GPU.md` |
| `diagnostic/` | 80 zadań w 4 poziomach, `diagnose.py run MODEL`. Tylko pomiar, nigdy trening. |
| `results/` | przebiegi z Maca, np. `Qwen3-0.6B-seed1` (etapy 1–2, przerwany przed etapem 3) |
| `results-gpu/` | przebiegi z GPU (A40) i arkusze `grading-<model>/` |
| `pilot-v1/` | pilotaż protokołu v1, nieliczony |

Każdy przebieg ma `settings.json` (model, rewizja, skrót protokołu, ziarno), a na GPU także
`environment.json` (karta, wersje). Odpowiedzi są w `knowledge.jsonl`, `free.jsonl` i `premises.jsonl`.

Ocena: `run_reasoning.py sheet --results reasoning/results-gpu --runs <przebieg> --grading grading-<model>`,
wpisanie punktów w `grades.jsonl`, potem `summary` z tymi samymi opcjami.
