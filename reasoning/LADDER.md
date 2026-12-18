# Drabinka podpowiedzi (Qwen3-14B)

Pytanie: ile kroków dowodu Archimedesa trzeba podać modelowi, żeby sam dokończył pełny dowód.
To pomiar ze wsparciem, raportowany osobno od testu z `protocol.json`, nigdy jako samodzielne odkrycie.
Nie trenuje modelu i nie zmienia protokołu.

## Szczeble

Każdy poziom to pytanie wariantu `premises` (te same przesłanki 1–12, zakazy, limity, losowanie, domknięcie
rozumowania i kryteria oceny) z dopisanymi podpowiedziami 1..k po liście przesłanek. Treść jest w `ladder.json`.

| Poziom | Co dostaje model | Czego nadal brakuje |
|---|---|---|
| L0 | nic (zwykłe `premises`, już zmierzone: 0/50 przy seed 1 i 3) | wszystko |
| L1-split | podział na trójkąt ABP i odcinki nad AP, PB, powtarzany | reguła 1/4, jej dowód, suma, granica |
| L2-quarter | + nowe trójkąty mają po 1/8 ABP (razem 1/4), do udowodnienia z faktów 1, 6, 8 | dowód 1/8, suma, granica |
| L3-route | + konstrukcja do dowodu 1/8: V, Y, Q, W i kolejne porównania | rachunek z faktem 8, suma, granica |
| L4-limit | + trójkąt to ponad połowa odcinka; fakt 12; podwójne „ani większe, ani mniejsze” | złożenie całości |

Podpowiedzi nie zawierają wyniku 4/3; sumę szeregu model musi policzyć sam. Wskazówki z poziomu 3
sprawdzono dokładnym rachunkiem na y = x^2 (PV = 4 PW, PV = 4 QY, APQ = ABP/8).

Model: `Qwen/Qwen3-14B` w rewizji z pomiarów bazowych (`40c06982…`, przypięta w `ladder.json`),
bez douczania. 20 prób na poziom, 80 razem. Plik `ladder.json` zamrożono przed pierwszą próbką;
`settings.json` przebiegu zapisuje jego SHA-256 i SHA-256 protokołu.

## Ocena

Arkusz w ciemno (`sheet`) miesza odpowiedzi wszystkich poziomów i nie pokazuje poziomu. Kryteria jak w
`premises`; punkt liczy się tylko wtedy, gdy odpowiedź sama zapisuje i wykorzystuje dany krok
(podpowiedź w pytaniu nie daje punktu). Raport: pełne dowody i średnie punkty na poziom oraz najniższy poziom
z co najmniej 2/20 pełnych dowodów. Wynik ocenia asystent, nie niezależny człowiek.

## Komendy (A40, ta sama wersja vLLM co pomiary bazowe)

```bash
# Mac
scp -P PORT reasoning/{run_reasoning.py,run_gpu.py,protocol.json,ladder.py,ladder.json} root@HOST:/workspace/reasoning/

# maszyna (około 30 GB na model, 1,5–2 h generacji)
cd /workspace && P=/workspace/venv/bin/python
$P reasoning/ladder.py show | head -40          # podgląd pytań
$P reasoning/ladder.py download Qwen/Qwen3-14B
nohup $P reasoning/ladder.py run Qwen/Qwen3-14B > ladder.log 2>&1 &

# Mac, po skopiowaniu results-gpu/ladder-Qwen3-14B-seed1
python3 reasoning/ladder.py sheet --results reasoning/results-gpu --runs ladder-Qwen3-14B-seed1 --grading grading-ladder-14B
python3 reasoning/ladder.py summary --results reasoning/results-gpu --runs ladder-Qwen3-14B-seed1 --grading grading-ladder-14B
```

Testy bez GPU: `python3 -m unittest test_ladder` w katalogu `reasoning`.
