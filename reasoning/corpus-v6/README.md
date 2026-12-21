# Korpus v6

Deterministyczny korpus zadań i dowodów wzorcowych dla Rundy 5 (zewnętrzne ślady nauczyciela).
Projekt i granica przecieku: [DESIGN.md](DESIGN.md).

## Zawartość

- `train.jsonl`: **516** rekordów (12 rodzin w 4 filarach)
  - Filar 1 (krok „1/8” dla `k ≠ 2`): `g_power_step_letters` (54), `g_power_midpoint` (54, `e = 6`, `Y` w połowie `PA`), `g_power_fractional` (42, wyłącznie wypukłe `k = 3/2`), `restricted_g_power_step` (42), `g_power_pitfall_check` (36)
  - Filar 2 (otwarty podział rekurencyjny): `g_open_koch` (42), `g_open_selfsimilar` (42), `g_open_circle_exhaust` (36)
  - Filar 3 (podwójna sprzeczność): `g_double_reductio` (42)
  - Filar 4 (program nauczania L4 → L0): `g_curr_guided` (36), `g_curr_partial` (36), `g_curr_open` (54)
- `validation.jsonl`: **100** rekordów (`v_power_numeric` 50, `v_curr_three_way` 50)
- `test.jsonl`: **120** rekordów — odłożony test przeniesienia (`t_transfer_k5_letters` 40, `t_transfer_k5_midpoint` 40, `t_transfer_open_exhaust` 40; **`k = 5` występuje wyłącznie tutaj**)
- `manifest.json`: SHA-256 generatora i plików, listy zakazanych terminów i wartości, limity.

## Komendy

```bash
python3 reasoning/corpus-v6/build_v6.py
python3 -m unittest reasoning/test_corpus_v6.py
python3 reasoning/traces.py tasks --recipe round5 --teacher-style --out reasoning/finetune/traces/round5/tasks.jsonl
```

Do treningu trafiają wyłącznie pola `prompt` i `completion` podziału `train` (lub wygenerowane i
przefiltrowane z nich ślady); metadane, walidacja i test nie mogą być wejściem optymalizatora.
