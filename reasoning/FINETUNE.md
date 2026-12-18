# Douczanie LoRA: plan i komendy

Plan zapisany 2026-12-18, przed jakimkolwiek treningiem i przed pomiarami `--seed 3`.
Zmieniony tego samego dnia, nadal przed treningiem: dane to mieszanka korpusu v3 i próbki v2
(sekcja „Dane i format”), bo sam v2 ćwiczy fakty tylko na krótkich rachunkach liczbowych.

## Które modele i dlaczego

Test bazowy (`results-gpu/grading-*`) w wariancie premises:

| Model | Pełne dowody | Średnia pkt | Odpowiedzi z 4/3 | Klasa |
|---|---|---|---|---|
| Qwen3-4B | 0/50 | 0,00 | 2 | nie umie |
| Qwen3-8B | 0/50 | 0,00 | 3 | nie umie |
| Qwen3-14B | 0/50 | 0,14 | 19 | nie umie |

- **Qwen3-14B – model główny.** Reguła `selected_for_finetuning` z `protocol.json`: największy
  testowany model, który nie umie, z preferencją średniej powyżej 0. Reguły nie zmieniamy.
- **Qwen3-8B – model dodatkowy**, dodany po zobaczeniu wyników testu bazowego (co tu jawnie
  zaznaczamy). Uzasadnienie: średnia 0 i rzadko podaje 4/3, więc sukces 8B trudniej przypisać
  znajomości wyniku z pretreningu. 8B trenujemy pierwszy; jest też sprawdzeniem całej ścieżki.
- 14B już zna wynik (19/50 odpowiedzi podaje 4/3, trzy zapisują szereg z ilorazem 1/4), ale
  żadna odpowiedź nie dowodzi kroku 1/8 ani przejścia do granicy. Sukces 14B należy opisywać
  jako nauczenie dowodu znanego modelowi wyniku, nie jako ponowne odkrycie.
- Większe modele (Qwen3-32B) nie są częścią tego planu.

## Kolejność

1. `prepare` na Macu (zrobione: `finetune/data/data.json`, mieszanka v3 + v2).
2. Ponowny pomiar przed treningiem: `run_gpu.py run Qwen/Qwen3-8B --seed 3` i to samo dla 14B.
   `train` odmawia bez tego pomiaru.
3. Trening 8B, scalenie, `run_gpu.py check` na scalonym modelu: rozumowanie musi się kończyć
   (`finished reasoning`) i mieć sensowną długość. Jeśli model przestał myśleć, zatrzymujemy się
   i zmieniamy format, zanim cokolwiek zmierzymy.
4. Pomiar 8B po treningu: `run_gpu.py run Qwen3-8B-lora-seed42 --seed 1`.
5. To samo dla 14B (kroki 3–4).
6. Ocena w ciemno: odpowiedzi sprzed treningu (`--seed 3`) i po treningu danego modelu w jednym
   arkuszu (`sheet --runs A B`), żeby oceniający nie wiedział, które są które. Ta sama rubryka.

Wszystkie ustawienia są wspólne dla obu modeli. Jedno ziarno treningu (42), bez wybierania
epoki po wynikach: mierzymy adapter z ostatniej epoki. Strata walidacyjna jest zapisywana, ale
nie służy do wyboru.

## Jak czytać wynik (ustalone z góry)

Klasyfikacja po treningu tą samą regułą `decision` (premises; co najmniej 5/50 = umie,
2–4 = 50 kolejnych prób z `--seed 2`).

- Umieją oba: douczenie wystarcza już przy 8B.
- Umie tylko 14B: potrzebna skala albo wcześniejsza znajomość wyniku; nie rozstrzygamy, które.
- Nie umie żaden: problem w korpusie lub sposobie douczania (np. brak śladów rozumowania),
  nie dowód, że modele tej wielkości nie mogą się nauczyć.
- Umie tylko 8B: zapisać i sprawdzić, nie interpretować bez powtórzenia.

## Dane i format

- **Trening: 2310 rekordów.** Cały `train.jsonl` korpusu v3 (810, ogólne dowody na literach,
  wyczerpywanie, parabola tylko długości i kierunki; `corpus-v3/README.md`) i 1500 z 5000
  rekordów `train.jsonl` korpusu v2, losowanych w każdej z 40 rodzin proporcjonalnie do jej
  rozmiaru (25–50 na rodzinę, ziarno 42). Próbka v2 utrzymuje krótkie ćwiczenia faktów, ale
  nie dominuje stylu. Używane są tylko pola `prompt` i `completion`.
- **Walidacja: 600 rekordów** (100 z v3 i 500 z v2), tylko do straty, bez gradientów.
  Zbiory testowe obu korpusów, zadania diagnostyczne, pytania protokołu i dowód referencyjny
  nigdy nie są wejściem modelu.
- `prepare` sprawdza oba korpusy z ich manifestami, podział i unikalność identyfikatorów,
  zakazane terminy (4/3, 1/4, 1/8, parabolic segment, quadrature, Archimedes i warianty) oraz
  zdania pytań protokołu i zadań diagnostycznych – w całych zbiorach treningowych i
  walidacyjnych, także poza próbką. Wynik: 0 trafień. v3 przeszedł też dodatkowe kontrole
  generatora (`corpus-v3/DESIGN.md`).
- Każdy przykład to tura czatu Qwen3 z pustym blokiem myślenia
  (`<think>\n\n</think>\n\n`), dokładnie tak, jak szablon modelu zapisuje odpowiedź bez
  myślenia. Strata obejmuje tylko `completion` i `<|im_end|>`; pytanie i pusty blok są
  zamaskowane. Prefiks pytania jest identyczny z tym, który `run_gpu.py` podaje przy pomiarze.
- Ryzyko: dane nie mają śladów rozumowania, więc model może słabiej łączyć nową wiedzę ze swoim
  myśleniem. Alternatywa na później: ślady rozumowania wygenerowane przez sam model i
  odfiltrowane automatycznie po liczbach (`numeric_claims`).
- Rozmiar z tokenizerem Qwen3: 465 497 tokenów na epokę, z czego 289 334 to cele; najdłuższy
  przykład 661 tokenów.

## Ustawienia domyślne

LoRA r = 16, alpha = 32, dropout 0,05, na `q,k,v,o,gate,up,down_proj`; 2 epoki; AdamW, lr 1e-4,
bez weight decay, 3% rozgrzewki, potem liniowy spadek; mikro-batch 8, akumulacja 2 (290 kroków);
przycinanie gradientu 1,0; bf16, gradient checkpointing; ziarno 42.

Szacunek na A40 (nie mierzony): 14B około 45–60 min treningu, 8B około 30 min; scalenie
kilkanaście minut. Do tego pomiary: 14B ok. 92 min, 8B ok. 43 min na przebieg.

## Komendy

```bash
# Mac: dane (bez metadanych) i kod na maszynę
python3 reasoning/finetune_lora.py prepare
scp -P PORT reasoning/{run_reasoning.py,run_gpu.py,finetune_lora.py,protocol.json} root@HOST:/workspace/reasoning/
scp -P PORT -r reasoning/finetune/data root@HOST:/workspace/reasoning/finetune/

# maszyna (środowisko jak w GPU.md, do tego peft)
uv pip install --python $P "transformers==4.57.6" "peft==0.17.1"
$P reasoning/run_gpu.py download Qwen/Qwen3-8B
$P reasoning/run_gpu.py run Qwen/Qwen3-8B --seed 3
$P reasoning/finetune_lora.py train Qwen/Qwen3-8B
$P reasoning/finetune_lora.py merge Qwen/Qwen3-8B
$P reasoning/run_gpu.py check Qwen3-8B-lora-seed42
$P reasoning/run_gpu.py run Qwen3-8B-lora-seed42 --seed 1

# Mac: wyniki
scp -r -P PORT root@HOST:/workspace/reasoning/{results-gpu,finetune} reasoning/
```

`train` zapisuje `finetune/<model>-lora-seed42/settings.json` i `history.jsonl` (repozytorium),
a adaptery po każdej epoce w `$AIRCHIMEDES_MODELS/<model>-lora-seed42-adapter/` (poza repo).
`merge` zapisuje pełny model w `$AIRCHIMEDES_MODELS/<model>-lora-seed42/` z `complete.json`,
w którym rewizja to `<rewizja bazy>+adapter-sha256:<skrót>`; trafia ona do `settings.json`
pomiaru. Gotowego przebiegu `train` nie da się nadpisać.

Testy: `AIRCHIMEDES_TOKENIZER=<katalog tokenizera Qwen3> .venv/bin/python -m unittest reasoning/test_finetune_lora.py`
(z małym losowym Qwen3 na CPU; bez zmiennej część testów jest pomijana).
