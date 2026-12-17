# AIrchimedes

Czy model językowy, który nie umie udowodnić twierdzenia Archimedesa o polu odcinka paraboli
(4/3 pola wpisanego trójkąta), nauczy się tego po douczeniu na wcześniejszej wiedzy: *Elementach*
Euklidesa i własnościach paraboli znanych przed Archimedesem?

## Obecne podejście

1. **Test bazowy** ([reasoning/](reasoning/)): kolejne modele Qwen3 z trybem rozumowania dostają to samo
   pytanie w trzech wariantach (wiedza, dowód dowolną metodą, dowód tylko z 12 podanych faktów).
   Protokół i próg decyzji są zamrożone w [reasoning/protocol.json](reasoning/protocol.json).
2. **Wybór modelu**: największy przetestowany model, który *nie potrafi* (najwyżej 1 pełny dowód na 50
   w wariancie z 12 faktami).
3. **Douczenie** (LoRA, jeszcze nie zaczęte) na korpusie wcześniejszej wiedzy, z kontrolą na
   niezwiązanym materiale, i ponowny pomiar tym samym protokołem.

Rezerwowe podejście, model plus weryfikator dowodów, jest w [prover/](prover/).

## Stan (17.12.2026)

| Model | Pełne dowody, wariant z 12 faktami | Wynik |
|---|---|---|
| Qwen3-0.6B | 0/50 (średnio 0 z 6 punktów) | nie potrafi |
| Qwen3-1.7B, Qwen3-4B | test w toku | |

Oceny wystawił asystent, nie niezależny oceniający; szczegóły w
[reasoning/results-gpu/grading-Qwen3-0.6B/](reasoning/results-gpu/grading-Qwen3-0.6B/).

## Układ repozytorium

```
reasoning/            test bazowy modeli z rozumowaniem (obecny etap)
  protocol.json       pytania, limity, punktacja, reguła decyzji (zamrożone)
  run_reasoning.py    Mac, MLX; także arkusz ocen (sheet) i podsumowanie (summary)
  run_gpu.py, GPU.md  karta NVIDIA, vLLM (Runpod)
  diagnostic/         80 zadań w 4 poziomach trudności, tylko do pomiaru
  results/            wyniki z Maca
  results-gpu/        wyniki z GPU i arkusze ocen
  pilot-v1/           pilotaż protokołu v1, nieliczony
prover/               podejście rezerwowe: reguły, weryfikator, dowód referencyjny
archive/              poprzednie podejście (TinyStories, Pythia, korpus v2), bez zmian
AGENTS.md             zasady dla agentów i oceniających, w tym kontrola przecieku
```

## Zasady

- Do modelu trafiają tylko zatwierdzone przykłady treningowe i pytania testowe; dowód referencyjny
  ([prover/proofs/quadrature.prf](prover/proofs/quadrature.prf)), zadania diagnostyczne, walidacja
  i test nigdy nie są danymi treningowymi.
- Surowe odpowiedzi zostają zapisane, także nieudane. Wyniki z różnych maszyn nie są łączone w jedną próbę.
- Pełna lista zakazanych treści treningowych jest w [AGENTS.md](AGENTS.md).

## Uruchomienie

```bash
python3 -m unittest discover -s reasoning      # testy, bez modelu
python3 -m unittest discover -s prover
python3 reasoning/run_reasoning.py summary --results reasoning/results-gpu
```

Test na GPU: [reasoning/GPU.md](reasoning/GPU.md). Na Macu: środowisko `.venv-mlx` i modele na dysku
zewnętrznym (`run_reasoning.py download|run`).
