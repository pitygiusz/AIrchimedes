# AIrchimedes

Czy model językowy, który nie umie udowodnić twierdzenia Archimedesa o polu odcinka paraboli
(4/3 pola wpisanego trójkąta), nauczy się tego po douczeniu na wcześniejszej wiedzy: *Elementach*
Euklidesa i własnościach paraboli znanych przed Archimedesem?

Opis całości: artykuł [report/paper.pdf](report/paper.pdf) (EN) i raport [report/raport.pdf](report/raport.pdf) (PL).

## Podejście

1. **Test bazowy** ([reasoning/](reasoning/)): modele Qwen3 z trybem rozumowania (0.6B–14B) dostają to
   samo pytanie w trzech wariantach: wiedza, dowód dowolną metodą (free) i dowód tylko z 12 podanych
   faktów (premises). Protokół jest zamrożony w [reasoning/protocol.json](reasoning/protocol.json).
2. **Douczanie LoRA** (Qwen3-8B i 14B, karta A40 na Runpod) w pięciu rundach: korpus dowodów (runda 1),
   ślady rozumowania samego modelu (runda 2), okrąg i Euklides XII.2 z dłuższym limitem (rundy 3, 3b),
   korpus v5 z ponawianiem prób (runda 4), ślady zewnętrznego nauczyciela na korpusie v6 (runda 5). Plan, reguły decyzji i przebiegi: [reasoning/FINETUNE.md](reasoning/FINETUNE.md).
3. **Drabinka podpowiedzi** (L1–L4): ten sam problem z coraz większą częścią drogi Archimedesa
   w pytaniu, tylko do pomiaru ([reasoning/LADDER.md](reasoning/LADDER.md)).
4. **Ocena w ciemno** każdej serii według rubryki sześciu punktów (podział, 1/8, dowód 1/8, suma,
   granica, wniosek) z regułami naruszeń.

Rezerwowe podejście, model plus weryfikator dowodów, jest w [prover/](prover/).

## Stan (21.12.2026)

**Żaden model nie udowodnił twierdzenia z dozwolonych przesłanek: 0 pełnych dowodów na 1080 prób.**

| Eksperyment | Pełne dowody (premises) | Najlepszy wynik częściowy |
|---|---|---|
| Archiwum: TinyStories, Pythia | 0 | — |
| Qwen3 0.6B–14B, bez douczania (seed 1) | 0/250 | 14B: 0,14 pkt średnio |
| Qwen3-8B i 14B, powtórka bazy (seed 3) | 0/100 | 14B: 0,22 pkt |
| Runda 1 LoRA (8B, 14B) | 0/100 | 14B: 0,36 pkt |
| Runda 2, własne ślady (8B) | 0/50 | 0 pkt |
| Drabinka podpowiedzi (14B, L1–L4) | 0/80 | L4: 2,70 pkt |
| Runda 3: baza 14B, limit 16k | 0/50 | 4/3 w 25/50, w tym 22 z naruszeniem |
| Runda 3b: douczony 14B, premises i L2–L4 | 0/110 | L4: 3,00 pkt |
| Runda 4: baza 14B, L1–L4 | 0/80 | L4: 2,80 pkt |
| Runda 4: douczony 14B, premises i L1–L4 | 0/130 | L4: 3,45 pkt, granica 9/20 |
| Runda 5: ślady nauczyciela (v6), premises i L1–L4 | 0/130 | podział bez podpowiedzi 3/50, granica 14/20 |

Wnioski:
- Modele od 4B wzwyż **znają wynik** (20/20) i dowodzą go całką (free do 41/50), ale nie z przesłanek.
- Po douczaniu model z podpowiedziami składa dowód, sumuje szereg i (na L4) domyka granicę.
  **Nigdy nie wyprowadził kroku 1/8** z przesłanek (Prop. 19–21), a bez podpowiedzi prawie nigdy
  nie dzieli odcinka (najwyżej 3/50, po rundzie 5).
- Runda 5 (ślady zewnętrznego nauczyciela na innych prawach potęg) nie przeniosła kroku 1/8 ani na
  parabolę, ani na odłożone k = 5 (3/80); model uczy się rachunku dla widzianych potęg, nie metody.
- Douczanie nadzorowane kończymy (reguła decyzji rund 4 i 5: brak postępu). Kolejny krok to
  [prover/](prover/) albo RL z nagrodą za kroki, trenowane tylko na analogiach.

Oceny wystawił asystent (Claude) w ciemno, nie niezależny człowiek. Arkusze:
[reasoning/results-gpu/](reasoning/results-gpu/) (`grading-*`).

## Układ repozytorium

```
reasoning/            obecne podejście: test bazowy, douczanie, drabinka, długi test
  protocol.json       pytania, limity, punktacja, reguła decyzji (zamrożone)
  run_reasoning.py    Mac (MLX); arkusz ocen w ciemno (sheet) i podsumowanie (summary)
  run_gpu.py, GPU.md  karta NVIDIA, vLLM (Runpod)
  FINETUNE.md         plan i przebieg rund 1–5, reguły decyzji, koszty
  finetune_lora.py    przygotowanie danych, trening i scalanie LoRA
  traces.py           ślady rozumowania modelu (STaR/RFT) i ich filtr
  ladder.py, long_eval.py   drabinka podpowiedzi i długi test (plany ladder.json, long.json, long4.json)
  corpus-v3/ … v6/  korpusy treningowe z generatorami, projektem i granicą przecieku
  diagnostic/         80 zadań w 4 poziomach, tylko do pomiaru
  finetune/           dane treningowe, ślady i zapisy przebiegów (bez wag)
  results-gpu/        odpowiedzi z GPU i arkusze ocen w ciemno
  results/, pilot-v1/ wyniki z Maca i pilotaż protokołu v1 (nieliczony)
report/               artykuł (paper) i raport (PL), źródła LaTeX i PDF
prover/               podejście rezerwowe: reguły, weryfikator, dowód referencyjny
archive/              poprzednie podejście (TinyStories, Pythia, korpus v2), bez zmian
AGENTS.md             zasady dla agentów i oceniających, w tym kontrola przecieku
```

Wagi adapterów LoRA (`reasoning/models/`) i pliki `.jsonl` z danymi treningowymi i śladami
(`reasoning/finetune/data/`, `reasoning/finetune/traces/`) nie są w repozytorium. Zostają manifesty ze
skrótami SHA-256, ustawienia (`settings.json`) i historie treningu każdego przebiegu. Korpusy v3–v6
są w repozytorium w całości i generują się deterministycznie.

## Zasady

- Do modelu trafiają tylko zatwierdzone przykłady treningowe i pytania testowe. Dowód referencyjny
  ([prover/proofs/quadrature.prf](prover/proofs/quadrature.prf)), zadania diagnostyczne, drabinka,
  walidacja i test nigdy nie są danymi treningowymi.
- Surowe odpowiedzi zostają zapisane, także nieudane. Wyniki z różnych maszyn nie są łączone w jedną próbę.
- Granica przecieku i jej świadome przesunięcia są opisane w [AGENTS.md](AGENTS.md) i w `DESIGN.md` korpusów.

## Uruchomienie

```bash
python3 -m unittest discover -s reasoning      # testy, bez modelu
python3 -m unittest discover -s prover
python3 reasoning/run_reasoning.py summary --results reasoning/results-gpu
```

Test i trening na GPU: [reasoning/GPU.md](reasoning/GPU.md), [reasoning/FINETUNE.md](reasoning/FINETUNE.md).
