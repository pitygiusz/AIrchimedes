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

## Runda 2: ślady rozumowania modelu (plan zapisany 2026-12-18)

Zapisany po pomiarze 8B z rundy 1, przed jego oceną w ciemno i przed jakimkolwiek treningiem
rundy 2. Runda 1 jest dokańczana bez zmian (14B) i oceniana zgodnie z planem powyżej.

### Dlaczego

Automatyczny przegląd 8B po rundzie 1 (przed oceną w ciemno):
- odpowiedzi skróciły się do stylu danych: mediana w premises 114 tokenów zamiast 912,
  23/50 to sama linia `RATIO:`;
- model zapomina: 4/3 w knowledge 12/20 zamiast 20/20, w free 14/50 zamiast 36/50;
- strata walidacyjna najniższa po 1. epoce (1,97), po 2. wyższa (2,20);
- rozumowanie zmieniło się w dobrą stronę (cytuje fakty, próbuje wyczerpywania), ale się myli.

Przyczyny: krótkie odpowiedzi w danych, pusty blok myślenia (model ćwiczy odpowiadanie bez
myślenia), zbyt mocny trening.

### Zmiany

1. **Dane: ślady rozumowania samego modelu** (`traces.py`). Generuje je model bazowy danego
   ramienia, z myśleniem, ustawieniami losowania z protokołu, limitem 4096 + 1024 tokeny w jednej
   fazie (bez wymuszonego zakończenia), k = 2 próby na zadanie.
   - Zadania: cały train v3 (810) z dowodem z korpusu jako wzorem w pytaniu przy generowaniu
     („nie kopiuj, nie wspominaj”); 500 rekordów train v2 z liczbami, bez wzoru, losowanych
     proporcjonalnie po rodzinach. Walidacja: 100 v3 i 100 v2 w ten sam sposób.
   - Do treningu idzie samo pytanie (bez wzoru) z dopiskiem „Give the full reasoning in your
     final answer.”, a celem jest całe rozumowanie i odpowiedź modelu.
   - Filtr: rozumowanie i odpowiedź zakończone samodzielnie, jedno `</think>`, po angielsku,
     bez przecieku (lista z `prepare` i z korpusu v3, w rozumowaniu i w odpowiedzi), bez
     wzmianki o wzorze, odpowiedź co najmniej połowy długości wzoru (min. 40 słów), wszystkie
     wartości z `numeric_claims` obecne w odpowiedzi. Rekordy v3 bez liczb przechodzą jako
     niesprawdzone (oznaczone w `data.json`). Najwyżej jeden ślad na zadanie.
2. **Strata** na bloku myślenia, odpowiedzi i `<|im_end|>`; pytanie zamaskowane.
3. **Łagodniej**: 1 epoka, lr 5e-5, mikro-batch 1, akumulacja 16, `--max-tokens 6144`;
   reszta jak w rundzie 1 (r = 16, alpha = 32, ziarno 42). Bez wyboru epoki.
4. **Pomiar pośredni przed pomiarem protokołem** (`traces.py devcheck`, k = 3): 80 zadań
   diagnostycznych (sprawdzana liczba) i test korpusu v3 (`c_chain`: wartości;
   `b_staircase`: tylko domknięcie rozumowania i długość odpowiedzi). Na modelu bazowym i
   douczonym. Pytania protokołu nie są tu używane.
   Pełny pomiar protokołem tylko jeśli douczony model: (a) ma trafność diagnostyczną nie
   niższą od bazowego o więcej niż 5 punktów procentowych i (b) medianę długości odpowiedzi
   co najmniej połowę bazowej. Inaczej zatrzymujemy się i raportujemy.
5. **Najpierw tylko 8B.** O rundzie 2 dla 14B decydujemy po ocenie w ciemno 8B z rundy 2.
6. Pomiar: `run_gpu.py run Qwen3-8B-lora-traces-seed42 --seed 1`; ocena w ciemno w jednym
   arkuszu z `--seed 3` i z rundą 1.

Szacunek na A40 dla 8B (nie mierzony): generowanie 1–1,5 h, trening 1–2 h, dwa pomiary pośrednie
po około 15 min, pomiar protokołem około 45 min; łącznie 3,5–4,5 h, około 2–2,7 USD.

### Komendy (8B)

```bash
# Mac
python3 reasoning/traces.py tasks                     # finetune/traces/tasks.jsonl (1510 zadań)
scp ... reasoning/{traces.py,finetune_lora.py,run_gpu.py,run_reasoning.py,protocol.json}
scp ... reasoning/corpus-v3/{build_v3.py,test.jsonl} reasoning/diagnostic/tasks.jsonl reasoning/finetune/traces/tasks.jsonl

# maszyna
$P reasoning/traces.py devcheck Qwen/Qwen3-8B --out reasoning/finetune/traces/Qwen3-8B/dev-base
$P reasoning/traces.py generate Qwen/Qwen3-8B --out reasoning/finetune/traces/Qwen3-8B
$P reasoning/traces.py filter --raw reasoning/finetune/traces/Qwen3-8B/raw.jsonl --out reasoning/finetune/traces/Qwen3-8B/data
$T reasoning/finetune_lora.py train Qwen/Qwen3-8B --tag traces --data reasoning/finetune/traces/Qwen3-8B/data \
   --epochs 1 --lr 5e-5 --micro-batch 1 --accumulation 16 --max-tokens 6144
$T reasoning/finetune_lora.py merge Qwen/Qwen3-8B --tag traces
$P reasoning/traces.py devcheck Qwen3-8B-lora-traces-seed42 --out reasoning/finetune/traces/Qwen3-8B/dev-tuned
$P reasoning/run_gpu.py run Qwen3-8B-lora-traces-seed42 --seed 1   # tylko jeśli warunek z punktu 4
```

`traces.py` importuje `corpus-v3/build_v3.py` (lista zakazanych terminów), `finetune_lora.py` i
`run_gpu.py`; pliki `.jsonl` śladów nie trafiają do repozytorium (`.gitignore`), tylko
`generation.json`, `data.json` i raporty pomiarów pośrednich.

### Poprawka sprawdzania w pomiarze pośrednim (2026-12-18, przed treningiem rundy 2)

Pierwszy pomiar pośredni modelu bazowego liczył trafność tylko z linii `ANSWER:`, o którą prosi zadanie.
Qwen3-8B zwykle podaje wynik wyłącznie w `\boxed{}`, więc wyszło 7/240. Reguła została poprawiona
przed treningiem i przed pomiarem douczonego modelu: liczy się linia `ANSWER:`, a gdy jej nie ma,
ostatnie `\boxed{}` (także `\frac{a}{b}`). Odpowiedzi bazowe przeliczono bez nowej generacji
(`traces.py rescore`); pierwszy raport został w `dev-base/report-first.json`. Po poprawce: 127/240.
Ta sama reguła obowiązuje dla modelu douczonego.

W tym samym pomiarze 93/240 prób diagnostycznych i 255/300 prób testu v3 nie domknęło rozumowania
w limicie 4096 tokenów (`c_chain`: 0/150). Limitu nie zmieniano; jest taki sam dla obu modeli.

### Wynik rundy 2 dla Qwen3-8B (2026-12-18)

Z 3020 wygenerowanych śladów filtr zostawił 387 treningowych i 54 walidacyjne (najczęstszy powód
odrzucenia: rozumowanie niedomknięte w limicie, 1238). Douczanie: 1 epoka. Warunek z punktu 4 spełniony
(`finetune/traces/Qwen3-8B/gate.json`): trafność diagnostyczna 52,9% → 60,4%, mediana długości 192 → 213 słów.

Pomiar protokołu (`results-gpu/Qwen3-8B-lora-traces-seed42-seed1`, automatycznie, bez arkusza):
knowledge 20/20 z 4/3, free 35/50 z 4/3 (47/50 z całką), premises 0/50 z 4/3 (41/50 podaje 2/3),
więc 0/50 pełnych dowodów. Runda 2 cofnęła pogorszenie z rundy 1, ale nie dała drogi Archimedesa.
Ocena w ciemno z 2026-12-19 (`results-gpu/grading-Qwen3-8B-r2`): premises 0/50, średnio 0 pkt, 0 naruszeń;
free 25/50 kompletnych dowodów całką (baza 30/50, runda 1 2/50).
Wynik drabinki podpowiedzi dla 14B (`LADDER.md`, `results-gpu/grading-ladder-14B`) wskazuje brakujące
kroki: dowód reguły 1/8 z faktu 8 i przejście graniczne.

## Runda 3: okrąg i Euklides XII.2, ślady 14B, długi limit (plan zapisany 2026-12-18)

Stan: kod i korpus gotowe, nic nie uruchomiono na GPU.

### Dlaczego

Drabinka pokazała dwa brakujące kroki: dowód reguły 1/8 z faktu 8 i przejście graniczne.
Ćwiczenie ich na paraboli z polami trójkątów zbliżałoby się do twierdzeń 19–21 Archimedesa.
Dlatego ćwiczymy ten sam łańcuch na okręgu (`corpus-v4/`). Użytkownik dopuścił 18.12 materiał sprzed
Archimedesa, w tym Euklidesa XII.2 (uchylona decyzja 1 z `corpus-v3/DESIGN.md`). Metoda jak w rundzie 2:
model pisze własne rozumowania, które filtrujemy, bo douczanie na gotowych krótkich dowodach (runda 1) szkodziło.

### Zmiany względem rundy 2

1. Model: **Qwen3-14B** (najbliżej celu, na nim jest drabinka). 8B nie jest douczany w tej rundzie.
2. Zadania: `traces.py tasks --recipe round3`, cały train v4 (540) i walidacja v4 (100), z dowodem
   wzorcowym przy generowaniu. Kontrola przecieku śladów: lista v4 (XII.2 dozwolone, „parabola” zakazana).
3. Limity śladów jak w rundzie 2: rozumowanie 4096, odpowiedź 1024 (decyzja użytkownika z 18.12;
   krócej, taniej i bez ryzyka braku pamięci przy treningu). W rundzie 2 przy tym limicie 1238 z 3020
   śladów odpadło jako niedokończone; to się może powtórzyć.
4. Trening jak w rundzie 2: `--max-tokens 6144`, bez dodatkowego odcinania śladów w `filter`.
5. Pomiar pośredni (bramka) bez zmian w regułach: diagnostyka + test v4 (`devcheck --test v4 --k 2`,
   limit 4096), na bazie i na douczonym. Warunki jak w rundzie 2: trafność diagnostyczna nie niższa
   o więcej niż 5 pp i mediana długości odpowiedzi co najmniej połowa bazowej.
6. Pomiar końcowy z **długim limitem** (`long.json`, zamrożony, `long_eval.py`): rozumowanie 16 384
   zamiast 8192, odpowiedź 2048, kontekst 21 504; pytania, próbkowanie i rubryka bez zmian.
   - baza 14B: premises, 50 prób (kontrola: co daje sam limit);
   - 14B po rundzie 3: premises 50 i drabinka L2–L4 po 20.
   Ocena w ciemno w jednym arkuszu obu przebiegów. `protocol.json` i `ladder.json` bez zmian.

### Kolejność i koszt (szacunek z pomiarów rund 2 i drabinki, A40 0,59 USD/h)

| Krok | Szacunek |
|---|---|
| pobranie 14B, `long_eval.py run Qwen/Qwen3-14B` (kontrola, osobny wynik nawet bez dalszych kroków) | 1,5–2 h |
| `devcheck` bazy | 0,5–1 h |
| `generate` (1280 prób, 14B, 4096 + 1024) | 3–4 h |
| `filter`, `train` (1 epoka), `merge` | 1–1,5 h |
| `devcheck` douczonego, bramka | 0,5–1 h |
| `long_eval.py run` douczonego (110 prób) | 3–4 h |
| razem | około 10–13,5 h, czyli 6–8 USD |

Pomiary: generowanie śladów 8B w rundzie 2 trwało 262 min (3020 prób, limit 5120); drabinka 14B
(80 prób, około 9300 tokenów na próbę) około 1 h. Saldo 18.12: 13,47 USD. Zasada: po pierwszej godzinie
generowania śladów przeliczamy koszt z rzeczywistej prędkości; jeśli całość przekroczyłaby 11 USD,
zatrzymujemy się po kontroli bazy i raportujemy.

### Komendy (14B)

```bash
# Mac
python3 reasoning/traces.py tasks --recipe round3 --out reasoning/finetune/traces/Qwen3-14B/tasks.jsonl
scp ... reasoning/{traces.py,finetune_lora.py,run_gpu.py,run_reasoning.py,protocol.json,ladder.py,ladder.json,long.json,long_eval.py}
scp ... reasoning/corpus-v3/build_v3.py reasoning/corpus-v4/{build_v4.py,test.jsonl} reasoning/diagnostic/tasks.jsonl
scp ... reasoning/finetune/traces/Qwen3-14B/tasks.jsonl reasoning/results-gpu/Qwen3-14B-seed3   # seed3: warunek train

# maszyna
$P reasoning/ladder.py download Qwen/Qwen3-14B
$P reasoning/long_eval.py run Qwen/Qwen3-14B --seed 1
$P reasoning/traces.py devcheck Qwen/Qwen3-14B --test v4 --k 2 --out reasoning/finetune/traces/Qwen3-14B/dev-base
$P reasoning/traces.py generate Qwen/Qwen3-14B --tasks reasoning/finetune/traces/Qwen3-14B/tasks.jsonl \
   --out reasoning/finetune/traces/Qwen3-14B
$P reasoning/traces.py filter --tasks reasoning/finetune/traces/Qwen3-14B/tasks.jsonl \
   --raw reasoning/finetune/traces/Qwen3-14B/raw.jsonl --out reasoning/finetune/traces/Qwen3-14B/data
$T reasoning/finetune_lora.py train Qwen/Qwen3-14B --tag circle --data reasoning/finetune/traces/Qwen3-14B/data \
   --epochs 1 --lr 5e-5 --micro-batch 1 --accumulation 16 --max-tokens 6144
$T reasoning/finetune_lora.py merge Qwen/Qwen3-14B --tag circle
$P reasoning/traces.py devcheck Qwen3-14B-lora-circle-seed42 --test v4 --k 2 --out reasoning/finetune/traces/Qwen3-14B/dev-tuned
$P reasoning/long_eval.py run Qwen3-14B-lora-circle-seed42 --seed 1      # tylko jeśli bramka przepuści

# Mac: arkusz w ciemno
python3 reasoning/long_eval.py sheet --runs long-Qwen3-14B-seed1 long-Qwen3-14B-lora-circle-seed42-seed1 --grading grading-long-14B
```

### Runda 3: przebieg z 2026-12-18/19 i poprawka filtra

- Wykonano: długi test bazy (premises), devcheck bazy, generowanie 1280 śladów (4096+1024),
  filtr, LoRA (1 epoka, 6 kroków na 83 śladach), scalenie, devcheck po douczeniu i bramkę
  (przeszła: trafność diagnostyczna 60,6% → 64,4%, mediana słów 191 → 203).
- Długi test douczonego modelu przerwano 2026-12-19 ~05:20 UTC na decyzję użytkownika, bez wyników:
  6 kroków treningu prawie nie zmienia modelu. Maszynę usunięto; koszt rundy ok. 5,6 USD.
- Przegląd śladów wykazał błąd filtra (reguły 1, także w rundzie 2): wartości zapisane jako
  `\frac{a}{b}` / `\dfrac{a}{b}` nie były odczytywane. Wszystkie 160 odrzuceń „wrong or missing value”
  w rundzie 3 to poprawne odpowiedzi; w rundzie 2 było tak w 194 z 225. Poprawka: reguły 2
  (`FILTER_RULES`), także w ocenie testu korpusu w devcheck.
- 565 z 566 śladów „mentions the reference” wspomina wzorzec tylko w rozumowaniu. Nowa opcja
  `filter --scrub` wycina te zdania z rozumowania; wzmianka w odpowiedzi nadal odrzuca ślad.
- Wynik: reguły 1 → 83/17 (train/validation), reguły 2 → 161/48, reguły 2 + `--scrub` →
  421/98 (`finetune/traces/Qwen3-14B/data-scrub/`). Filtr nie sprawdza metody: 19 odpowiedzi
  treningowych używa π, 36 współrzędnych.
- Na prośbę użytkownika (2026-12-19) filtr `--euclid answer|all` odrzuca ślady z π lub współrzędnymi
  w odpowiedzi (`answer`) albo także w rozumowaniu (`all`). Rozumowanie 14B prawie zawsze ustawia
  współrzędne „na brudno”, więc `all` zostawia mało danych:

  | Ślady | `--scrub --euclid answer` | `--scrub --euclid all` |
  |---|---|---|
  | runda 3, Qwen3-14B, v4 | 388 / 49 | 161 / 15 |
  | runda 2, Qwen3-8B, v3+v2 | 761 / 53 | 469 / 33 |

- `traces.py combine` łączy foldery danych. `finetune/traces/round3b/` = oba zbiory z `answer`:
  1149 treningowych (388 v4, 453 v3, 308 v2) i 102 walidacyjne. Ślady rundy 2 pisał model 8B;
  56 z nich dotyczy dozwolonych własności paraboli z korpusu v3 (runda 3 sama ich nie miała).

### Runda 3b: wynik (2026-12-19)

- Qwen3-14B douczony od bazy na `finetune/traces/round3b/`: 2 epoki, 144 kroki, lr 5e-5,
  efektywny batch 16, rank 16. Strata walidacyjna 0,287 → 0,239 → 0,235. Bramka przeszła
  (60,6% → 63,1%, mediana 191 → 242 słowa; `finetune/traces/round3b/gate.json`).
- Długi test (16384 + 2048 tokenów, seed 1): premises 50 oraz L2–L4 po 20,
  `results-gpu/long-Qwen3-14B-lora-circle2-seed42-seed1/`. Ocena w ciemno razem z bazą:
  `results-gpu/grading-long-14B/` (README z tabelą).
- Wynik: 0/160 pełnych dowodów, 0 dowodów reguły 1/8. Premises: naruszenia 22 → 10, ale 0 punktów
  (model pisze szereg lub kroi odcinek równoległymi cięciwami, nie dzieli w P). L4: średnio 3,00 pkt,
  sum 19/20, jedno pierwsze rozumowanie graniczne. Główny błąd (odejmowanie, wynik 2/3) był już w bazie.

## Runda 4: korpus v5, ślady modelu po rundzie 3b (plan z 2026-12-19, poprawiony po ocenach w ciemno)

Decyzja użytkownika z 2026-12-19: akceptuje v5 (`corpus-v5/DESIGN.md`) z zasadą „spróbować więcej,
potem ewentualnie odejmować”, i rezygnuje z bramki diagnostycznej w tej rundzie.

### Wnioski z dotychczasowych eksperymentów, które zmieniają plan

| Doświadczenie | Wniosek dla rundy 4 |
|---|---|
| TinyStories, Pythia: niska strata, 0 poprawnych dowodów; zapamiętanie bez uogólnienia | strata walidacyjna nie jest miarą sukcesu; liczy się tylko ocena w ciemno |
| Runda 1: krótkie dowody szablonowe bez rozumowania zepsuły model (free 30→2/50) | trenujemy tylko na pełnych śladach rozumowania |
| Runda 2: własne ślady przywracają zdolności (free 25/50), ale nic nie dodają | same ślady nie wystarczą: zadania muszą zawierać brakujące kroki |
| Runda 3, pierwsza próba: 83 ślady, 6 kroków, błąd filtra `\frac` | najpierw mała próba wydajności i czytanie odrzuconych śladów, dopiero potem pełne generowanie |
| Drabinka i 3b: nikt nie wyprowadził 1/8; granica raz | główną miarą jest `one_eighth_proved` na L2/L3, nie pełny dowód (który jest wszędzie 0) |
| 3b: model uczy się kształtu odpowiedzi (szereg, 4/3) bez konstrukcji | liczniki automatyczne tylko orientacyjnie; filtr nie może nagradzać samej wartości końcowej |
| Odejmowanie (wynik 2/3) i nadpisywanie wyniku „oczekiwaną” wartością (baza, runda 2, 3b) | dwie nowe rodziny v5 (`f_compose`, `f_check_claim`) i nowa reguła filtra |
| 3b porównywane z drabinką bazy przy 8192 tokenach (dwa limity) | kontrola: baza 14B na drabince przy 16384 tokenach |
| L1 (sam podział) nie był testowany po douczeniu; w premises nikt nie dzieli odcinka | dodać L1 do testu |
| ENOSPC przy zapisie wag, przerwane przebiegi | zapisywać tylko nakładkę LoRA, sprawdzić wolne miejsce, kopiować wyniki i sprawdzać SHA przed usunięciem maszyny |

### Kroki

1. **Korpus v5** (Mac, bez kosztów): generator 9 rodzin × 54 = 486 zadań, walidacja i test po 2 × 50.
   Testy na dokładnych ułamkach, kontrola przecieku jak w v4 (zakazane wartości, brak słowa „parabola”,
   brak abstrakcyjnej krzywej z prawem kwadratów, k ≠ 2, stosunek kolejnych trójkątów ≥ 0,17).
   Przeczytam po 3 rekordy z każdej rodziny przed wysłaniem na maszynę.
   *Stan 2026-12-19: zrobione, potem rozszerzone do 13 rodzin i przycięte (wariant A)* —
   `corpus-v5/build_v5.py`: train 594 (8 rodzin na luki × 54 + 6 rodzin powtarzających v4 × 27),
   validation 100, test 100; 16 testów. Ósma rodzina na luki, `f_route_letters`, to droga z `f_route`
   w literach (PV = h, VA = a) na figurze z prawem sześcianów lub czwartych potęg zamiast kwadratów:
   PW = t^e·h, QY = (t − t^e)·h, wynik niezależny od h i a. Po 27: `e_sagitta`, `e_next_triangle`, `f_square_law`,
   `f_apex_line` i obie starsze wersje z listą faktów. Nowe po przeglądzie wyników: `f_open_split` (pytanie
   jak w teście, na kole, bez podanej konstrukcji), `f_route` i jego wersja z listą faktów (konstrukcja
   Archimedesa na kole, Y nigdy w połowie AP), `f_finish` (więcej niż połowa, 2^n trójkątów, szereg o
   ilorazie 2r, podwójna sprzeczność), fałszywe podobieństwo w `f_check_claim`, dowód „trójkąt > połowa
   odcinka” z prostokąta zamiast gotowego faktu, P i Q nazywane przez styczne w ok. 40% zadań.
   Pierwsza wersja:
   11 testów w `test_corpus_v5.py` (m.in. długości sprawdzone wyrocznią na dokładnych współrzędnych,
   granice `f_compose` zawierają prawdziwe pole odcinka koła). Odstępstwa: `corpus-v5/DESIGN.md`.
   Przeczytałem po jednym pełnym rekordzie z każdej z 9 rodzin: rachunki i rozumowanie się zgadzają.
2. **Nowa reguła filtra** (Mac): odrzucić ślad, którego odpowiedź podaje wartość, a potem zmienia ją
   na inną z powołaniem na „znany”/„oczekiwany” wynik (detektor nadpisywania). Test na śladach z
   rund 2 i 3 (tam są przykłady) przed użyciem.
   *Stan 2026-12-19: zrobione* — `traces.py filter --overwrite`: zwroty typu „contradicts the expected
   answer”, „wait”, „must be wrong” oraz wartość w `\boxed{}` spoza wyników zadania. Na znanych
   przypadkach nadpisania łapie 15/21; na 1251 przyjętych śladach 3b odrzuciłby 1 (prawdziwa
   samopoprawka); sprawdzenie `\boxed{}` nie odrzuca żadnego z 1039 śladów 3b. Komendy:
   `traces.py tasks --recipe pilot4` (70 zadań, krok 3) i `--recipe round4` (594 + 100, krok 4).
3. **Próba wydajności** (GPU, ok. 25 min): model 3b (baza 14B + nakładka circle2) na 70 zadaniach v5
   (po 5 z rodziny), ze wzorcem w poleceniu, 4096 + 2048 tokenów. Przeczytać przyjęte i odrzucone ślady.
   Jeśli przechodzi mniej niż ok. 25%, poprawić polecenie lub filtr przed pełnym generowaniem. Filtr
   zapisuje w `data.json` wydajność każdej rodziny (`by_family`) i listę rodzin poniżej 15% (`weak_families`).
4. **Pełne ślady** (GPU): wszystkie zadania v5 (594 + 100 walidacji), z ponawianiem tylko nieudanych:
   `traces.py generate --retry --tries 2 --tries-gap 3 --scrub --euclid answer --overwrite --structure`.
   Każda runda daje jedną próbę na zadanie; następna runda tylko dla zadań bez przyjętego śladu.
   Najwyżej 2 próby (jak k = 2 w rundach 2 i 3) dla rodzin powtarzających v4 i walidacji, 3 dla 8 rodzin
   na luki (`GAP_FAMILIES`). Potem `filter` z tymi samymi flagami (reguły 2, `--scrub`, `--euclid answer`,
   `--overwrite`, `--structure`). `--structure`: ślad z `f_finish`, `f_route`, `restricted_f_route`,
   `f_route_letters` i `f_open_split` musi zawierać wymagane kroki, np. równoległobok i obie sprzeczności;
   wszystkie wzorcowe dowody to spełniają. Na danych rundy 3 ponawianie dałoby te same 437 przyjętych
   zadań z 943 prób zamiast 1280.
5. **Trening** (GPU): od modelu bazowego, LoRA jak w 3b (rank 16, 2 epoki, lr 5e-5, efektywny batch 16),
   na 500 śladach z `round3b` (losowanie warstwowe według źródła i rodziny, seed 42; z 1149) + wszystkich
   śladach v5 (jeden na zadanie, więc najwyżej 594; przy ok. 65–70% przyjętych zadań ok. 400). Dane: `traces.py combine --data <ślady v5> finetune/traces/round3b --take 0 500 --out
   finetune/traces/round4`. Sprawdzone na Macu: 500 śladów, v3/v4/v2 = 198/169/133, wszystkie 49 rodzin
   3b obecne. Bez bramki. Zapisać nakładkę i historię straty.
6. **Długi test** (GPU, 16384 + 2048, seed 1):
   - model po rundzie 4: premises (50) + drabinka L1–L4 (4 × 20);
   - kontrola: baza 14B, drabinka L1–L4 (4 × 20) przy tym samym limicie.
7. **Ocena w ciemno** (Mac): obie serie w jednym arkuszu, kody losowe.

### Reguła decyzji (ustalona przed eksperymentem)

- **Postęp:** co najmniej 2/20 odpowiedzi na L2 lub L3 z punktem `one_eighth_proved` (wyprowadzenie
  1/8 dla dowolnej cięciwy z faktów 6, 2 i 8), albo co najmniej 5/50 odpowiedzi premises z punktem
  `split` bez podpowiedzi. Wtedy kolejna runda w tym samym kierunku (np. kolejna iteracja śladów).
- **Brak postępu:** 0 punktów `one_eighth_proved` i mniej niż 5/50 `split`. Wtedy kończymy ten kierunek
  i przechodzimy do podejścia z weryfikatorem (`prover/`) albo do uczenia przez wzmacnianie z nagrodą za
  kroki rubryki.
- Błędy odejmowania i nadpisywania raportujemy osobno: ich spadek bez postępu w 1/8 to wynik
  częściowy, nie powód do kolejnej rundy.

### Koszt (wariant A, poprawki i ponawianie; szacunek z pomiarów rund 3 i 3b, A40 0,59 USD/h)

| Etap | Co się dzieje | Czas | Koszt |
|---|---|---|---|
| 0. przygotowanie | maszyna, instalacja vLLM, pobranie Qwen3-14B i nakładki 3b | ok. 0,5 h | ok. 0,30 USD |
| 3. próba wydajności | 70 zadań v5 (po 5 z rodziny), czytanie śladów | ok. 0,4 h | ok. 0,25 USD |
| 4. pełne ślady | 694 zadania, ponawianie: ok. 1150–1250 prób zamiast 2082 | ok. 2,8 h | ok. 1,65 USD |
| 5. trening | 500 śladów 3b + ok. 400 śladów v5, 2 epoki | ok. 3,1 h | ok. 1,85 USD |
| 6a. test po rundzie 4 | premises 50 + drabinka L1–L4 4 × 20 (130 odpowiedzi) | ok. 3,5 h | ok. 2,05 USD |
| 6b. kontrola bazy | baza 14B na drabince L1–L4 przy tym samym limicie (80) | ok. 2 h | ok. 1,20 USD |
| 7. ocena w ciemno | na Macu | – | 0 USD |
| **razem** | | **ok. 12,3 h** | **ok. 7,3 USD** |

Wcześniejsze szacunki zakładały 650–850 śladów v5; filtr bierze jednak najwyżej jeden ślad na zadanie,
więc trening jest krótszy. Saldo RunPod (odczyt 2026-12-19): 2,73 USD, więc potrzebne doładowanie
ok. 5 USD; z zapasem na powtórkę próby wydajności lub dłuższe rozumowanie ok. 7–8 USD. Cenę A40 i saldo
trzeba sprawdzić tuż przed startem.

### Przebieg rundy 4 (2026-12-19/20, maszyna A40, czas warszawski)

- **Środowisko:** NVIDIA A40 (sterownik 595.112.13), SECURE, CA-MTL-1, 0,59 USD/h. Generowanie: vLLM 0.35.0,
  torch 2.14.0+cu130. Trening: torch 2.16.0+cu132, transformers 4.57.6, peft 0.17.1 (wersje, rewizja bazy,
  SHA-256 skryptu i danych są też w `settings.json` przebiegu).
- **Próba wydajności:** 20/70 przyjętych; 29 śladów uciętych przy 4096 + 2048. Poprawki przed pełnym
  generowaniem: limit 5120 + 2048 (trening `--max-tokens 7800`), wartości pośrednie, o które polecenie
  nie pyta, nie są wymagane (`UNASKED_FIRST`), w `f_check_claim` reguła nadpisywania sprawdza tylko
  `\boxed{}`. Na tych samych próbkach 28/70.
- **Kontrola 6b** (baza, L1–L4): 2 h 44 min.
- **Ślady:** runda 1: 283/694 przyjętych (5 h 18 min, średnio 5672 tokeny, ok. 1/3 do limitu);
  runda 2: +107/411. Po dwóch rundach train 328/594. Prawie zero w `f_route` (2/54; model liczy na
  współrzędnych), `f_route_letters` (1/54) i `f_apex_line` (2/27; ślady nie mieszczą się w limicie).
  Runda 3: 219 zadań z rodzin na luki.
- **Zmiana planu przed treningiem (decyzja użytkownika 2026-12-20):** przyjęte ślady z `f_route`,
  `f_route_letters` i `f_apex_line` idą do treningu trzykrotnie (`upsample_round4.py` po `combine`;
  kopie mają id `…-copy1`, `…-copy2`, lista w `data.json` → `upsample`). Walidacja bez zmian. Ryzyko:
  przy kilku różnych tekstach powtórzenie sprzyja zapamiętaniu liczb i zdań, nie metody; raportujemy
  to przy wyniku L3.
- **Odtwarzalność:** surowe próby (`v5/raw.jsonl`, także odrzucone) zostają; z nich `filter`,
  `combine` i `upsample_round4.py` dają deterministycznie ten sam plik treningowy (SHA-256 w
  `data.json`). Samo generowanie (losowanie, vLLM) i trening na GPU nie są bitowo powtarzalne.
  Nakładka LoRA po epoce 2 (ok. 246 MiB, SHA-256 `e93dbb2d…` zgodny z historią treningu) leży lokalnie
  w `models/Qwen3-14B-lora-round4-seed42-adapter/epoch-2/`; katalog `models/` nie trafia do repozytorium.
- **Runda 3 śladów:** +25/219 z rodzin na luki. Razem 415/694 zadań v5 z przyjętym śladem. Werdykty
  filtra dla wszystkich prób: ok 415, niedokończone 504, π/współrzędne 151, brak kroku 125, przeciek 102,
  nadpisanie 9, zła wartość 9, wzmianki 9. Rodziny `f_apex_line`, `f_route` i `f_route_letters`
  skończyły z 2 przyjętymi śladami każda; po potrojeniu (`upsample_round4.py`) dane treningowe to
  865 śladów (353 v5 + 500 z 3b + 12 kopii), walidacja 164.
- **Trening i brak pamięci:** pierwsza próba przerwała się ok. kroku 21 (`torch.OutOfMemoryError`,
  4,23 GiB na logity float32 przykładu ok. 7500 tokenów; 68 przykładów ma ponad 6500 tokenów, w tym
  wszystkie kopie `f_apex_line`). Zamiast usuwać długie przykłady, `finetune_lora.py` liczy teraz stratę
  kawałkami po 1024 tokeny z checkpointingiem (`chunked_loss`); strata i gradient są identyczne
  (sprawdzone na Macu), pamięć 40 GB zamiast 45 GB. Nieudany przebieg zachowano jako
  `finetune/Qwen3-14B-lora-round4-seed42-oom1/`. Powtórka: strata walidacyjna 0,342 → 0,235 (epoka 1)
  → 0,226 (epoka 2), 205,7 min.
- **Długi test:** 6a (model po rundzie 4) 16:52–19:45 20.12, ok. 2 h 53 min; 6b (baza) 2 h 44 min.
- **Czas i koszt:** maszyna działała od 19.12 22:17 do 20.12 20:27 (22,1 h; ok. 40 min bezczynności po
  końcu 6a). Generowanie śladów trwało ok. 2 razy dłużej niż w szacunku (dłuższe odpowiedzi v5 przy wyższym
  limicie, trzy rundy). Rzeczywisty koszt z salda RunPod: ok. 13,4 USD (szacunek: 7,3 USD).

### Wynik rundy 4 (ocena w ciemno 2026-12-20)

Szczegóły i tabela: `results-gpu/grading-long4/README.md` (210 odpowiedzi, oceniał asystent).

- **Reguła decyzji: brak postępu.** `one_eighth_proved` 0/20 na L2 i 0/20 na L3; `split` na premises
  0/50. Pełnych dowodów 0/210; reguła protokołu (5/50 na premises) nie spełniona.
- Na premises model po rundzie 4 jest podobny do modelu po 3b: 0 punktów, 4/3 bez naruszenia 17/50
  (po 3b 18/50), naruszeń 8 (po 3b 10).
- Z podpowiedziami lepiej niż baza przy tym samym limicie: `sum` na L2/L3/L4 15/13/20 (baza 7/5/17),
  naruszenia na L2–L4 0 (baza 13), argument graniczny na L4 9/20 (baza 0, po 3b 1).
- Wynik częściowy: błąd „odcinek = trójkąt minus mniejsze odcinki” prawie zniknął (koniec 2/3 na L2/L3:
  0 i 1 wobec 3 i 9 w bazie). Nowy błąd: stały iloraz S/4 lub T/4 bez uzasadnienia, wynik 2
  (L1 7/20, premises 18/50).
- **Decyzja:** zgodnie z regułą kończymy douczanie na własnych śladach modelu. Dalej podejście
  z weryfikatorem (`prover/`) albo uczenie przez wzmacnianie z nagrodą za kroki rubryki.

## Runda 5: korpus v6, ślady nauczyciela (plan z 2026-12-20)

Decyzja użytkownika z 2026-12-20: przed przejściem do `prover/` lub RL sprawdzić kontrolowaną
ablację ze **śladami spoza modelu** na korpusie v6 (`corpus-v6/DESIGN.md`). To świadome odejście od
samouczenia (STaR/RFT) na rzecz testu transferu z analogii pozaparabolicznych.

### Założenia

1. **Dane:** pełny `corpus-v6` (`train`: 516 rekordów w 12 rodzinach i 4 filarach — krok „1/8” dla
   `k = 3, 4, 6, 3/2` po usunięciu błędnego geometrycznie `k = 1/2`, otwarty podział rekurencyjny bez
   podpowiedzi, podwójna sprzeczność, program nauczania L4 → L0; `validation`: 100 rekordów). Potęga
   `k = 5` i skale testowe są wyłącznie w `corpus-v6/test.jsonl` (120 rekordów) i nigdy nie trafiają
   do treningu ani walidacji.
2. **Źródło śladów:** skrypt `reasoning/generate_v6_traces.py` (równoległe agenty robocze Antigravity:
   warstwa `flash` w rundzie 1 i pierwszej powtórce, `pro` w drugiej powtórce; modele zarządzane przez
   platformę, bez przypiętej rewizji checkpointu — przed publikacją danych/wag trzeba sprawdzić warunki
   korzystania dostawcy) z szablonem `--teacher-style` (`HINT_TEACHER` usuwany z pola `prompt` przed
   treningiem). Ślady mają 4-częściowe naturalne rozumowanie `<think>` (`>= 300` słów, mediana ok.
   740 słów) z samosprawdzaniem i odrzucaniem typowych błędów z rund 2–4.
3. **Rygorystyczny filtr:** `traces.py filter --scrub --euclid all --overwrite --structure` —
   zakaz współrzędnych i `π` również wewnątrz `<think>`, brak przecieków i zakazanych podciągów
   (`parabola`, `archimedes`, `koch`, `fractal`, `1/4`, `3/4`, `1/8`, `4/3` itd.), brak fraz
   nadpisywania w odpowiedzi końcowej oraz wymóg wymaganych kroków w rodzinach `STRUCTURE`.
4. **Reguła decyzji (bez zmian względem rundy 4):**
   - **Postęp:** co najmniej `2/20` odpowiedzi na L2 lub L3 z `one_eighth_proved` albo co najmniej
     `5/50` odpowiedzi `premises` z punktem `split` bez podpowiedzi (dodatkowo raportujemy transfer
     na odłożone `k = 5` w `corpus-v6/test.jsonl`).
   - **Brak postępu:** `0` punktów `one_eighth_proved` i `< 5/50` `split` — kończymy SFT i
     przechodzimy do weryfikatora (`prover/`) albo RL z nagrodą za kroki rubryki.
5. **Uczciwość raportowania:** ze względu na świadome przesunięcie granicy (`Y` w połowie `PA` dla
   `e = 6` oraz inne prawa potęgowe `k = 3, 4, 6, 3/2`), ewentualny sukces należy opisywać jako
   transfer metody ze śladów nauczyciela blisko interpolacji, nie jako samodzielne odkrycie.

### Plan wykonania na GPU (zapisany 2026-12-21, przed treningiem)

Dane, kod i kryteria ustalone przed uruchomieniem; po zobaczeniu wyników nie zmieniamy reguły decyzji.

**Dane treningowe.** Ślady v6 (516 train, 100 validation) razem z danymi rundy 4 (865 train z potrojonymi
`f_route`, `f_route_letters`, `f_apex_line`; 164 validation), żeby model nie stracił tego, czego nauczył się
w rundzie 4 (składanie dowodu, suma, granica). Trening zawsze od bazowego Qwen3-14B (`finetune_lora.py`
nie wznawia z nakładki).

```bash
python3 reasoning/traces.py combine --data reasoning/finetune/traces/round5/v6/data \
    reasoning/finetune/traces/round4/data --take 0 0 --out reasoning/finetune/traces/round5/data
```

Sprawdzone na Macu 2026-12-21: train 1381, validation 264, SHA-256 train `1826a470…`; `finetune_lora.load_data`
przyjmuje oba pliki. Objętość ok. 2,81 mln słów (runda 4: 2,17 mln).

**Kroki na A40** (czas warszawski w raporcie; szacunek z rundy 4: 2,17 mln słów → 206 min treningu):

| Krok | Komenda (na maszynie, `P` = venv vLLM, `T` = venv treningu) | Czas |
|---|---|---|
| 0. przygotowanie | maszyna, środowiska jak w rundzie 4, pobranie Qwen3-14B, wysłanie kodu i danych (`round5/data`) | ok. 0,5 h |
| 1. trening | `$T reasoning/finetune_lora.py train Qwen/Qwen3-14B --tag round5 --data reasoning/finetune/traces/round5/data --epochs 2 --lr 5e-5 --micro-batch 1 --accumulation 16 --max-tokens 7800` | ok. 4,5 h |
| 2. scalenie | `$T reasoning/finetune_lora.py merge Qwen/Qwen3-14B --tag round5` | ok. 0,3 h |
| 3. długi test | `$P reasoning/long_eval.py --plan long4.json run Qwen3-14B-lora-round5-seed42 --seed 1` (premises 50 + L1–L4 × 20, 16384 + 2048) | ok. 3 h |
| 4. przeniesienie, model po rundzie 5 | `$P reasoning/traces.py devcheck Qwen3-14B-lora-round5-seed42 --test v6 --k 1 --reasoning 5120 --answer 2048 --out reasoning/finetune/traces/round5/dev-tuned` | ok. 1–1,5 h |
| 5. przeniesienie, baza | to samo dla `Qwen/Qwen3-14B`, `--out reasoning/finetune/traces/round5/dev-base` | ok. 1–1,5 h |
| 6. sprzątanie | pobranie wyników i nakładki (ok. 250 MiB) na Maca, usunięcie maszyny | ok. 0,3 h |
| **razem** | | **ok. 10–11 h, ok. 6–6,5 USD (A40 0,59 USD/h); zapas do 9 USD** |

Długi test używa zamrożonego `long4.json` bez zmian (te same pytania, limity, losowanie), więc wyniki trafią
do `results-gpu/long4-Qwen3-14B-lora-round5-seed42-seed1/`. Kontroli bazy na drabince nie powtarzamy: jest
w `results-gpu/long4-Qwen3-14B-seed1/` (runda 4, ten sam plan). `devcheck` obejmuje 80 zadań diagnostycznych
(kontrola zapominania) i 120 zadań testu v6 (`k = 5` i nowe skale, nigdy w treningu); ocenia automatycznie
wartości liczbowe, nie dowód.

**Ocena w ciemno** (Mac): jeden arkusz z dwoma przebiegami: model po rundzie 5 i model po rundzie 4
(`long4-Qwen3-14B-lora-round4-seed42-seed1`), razem 260 odpowiedzi z losowymi kodami, rubryka jak w
`grading-long4`. Ponowna ocena odpowiedzi rundy 4 służy jako kontrola zgodności z poprzednią oceną
(raportujemy zgodność punktów); do porównania rund liczą się oceny z tego samego arkusza.

**Odczyt wyniku** (uzupełnia regułę z punktu 4):
- Reguła decyzji bez zmian: postęp to ≥ 2/20 `one_eighth_proved` na L2 lub L3 albo ≥ 5/50 `split` w premises.
- Test przeniesienia (`k = 5`) to warunek konieczny, nie wystarczający: raportujemy odsetek poprawnych
  wartości w `t_transfer_k5_letters`, `t_transfer_k5_midpoint` i `t_transfer_open_exhaust` dla bazy i modelu po
  rundzie 5. Postęp na paraboli bez poprawy na `k = 5` sprawdzamy ręcznie pod kątem zapamiętania lub
  przecieku przed opisaniem go jako wyniku.
- Spadek na zadaniach diagnostycznych o więcej niż 10 punktów procentowych względem bazy raportujemy jako
  zapominanie.
- Każdy pozytywny wynik opisujemy jako przeniesienie metody ze śladów zewnętrznego nauczyciela przy
  świadomie przesuniętej granicy przecieku (punkt 5), nie jako samodzielne odkrycie.

**Ryzyka.** Ślady nauczyciela pochodzą z modeli bez przypiętej wersji (`generate_v6_traces.py` działa tylko
na platformie Antigravity), więc samo generowanie nie jest powtarzalne; powtarzalne są filtr, `combine` i
plik treningowy (SHA-256). Ślady v6 są ok. 2 razy krótsze niż własne ślady modelu, co może skracać
rozumowanie przy długim limicie; raportujemy długość odpowiedzi. Przed publikacją danych lub wag trzeba
sprawdzić warunki korzystania dostawcy nauczyciela.

### Przebieg rundy 5 (2026-12-21, maszyna A40, czas warszawski)

- **Środowisko:** NVIDIA A40, 0,59 USD/h, maszyna od 11:19. Trening: torch 2.16.0+cu132, transformers
  4.57.6, peft 0.17.1; generowanie: vLLM 0.35.0 (wersje, rewizja bazy, SHA-256 skryptu i danych w
  `finetune/Qwen3-14B-lora-round5-seed42/settings.json`).
- **Trening od bazy** zgodnie z planem: train 1381 / validation 264 (SHA-256 train `1826a470…`), najdłuższy
  przykład 7480 tokenów, 4,49 mln tokenów celu, 174 kroki optymalizatora. Strata walidacyjna 0,514 → 0,331
  (epoka 1) → 0,308 (epoka 2), 274,6 min, koniec ok. 16:00. Nakładka po epoce 2: SHA-256 `9ed9241d…`
  (lokalnie w `models/Qwen3-14B-lora-round5-seed42-adapter/`, poza repozytorium).
- **Scalenie:** 16:03–16:09. **Długi test** (`long4.json`, seed 1): 16:09–18:14, wyniki w
  `results-gpu/long4-Qwen3-14B-lora-round5-seed42-seed1/`.
- **Kroki 4–5 (devcheck):** po kroku 3 saldo wynosiło 4,97 USD, więc zgodnie z decyzją użytkownika
  uruchomiono oba: model po rundzie 5 18:17–19:10, baza 19:10–20:37. Wyniki w
  `finetune/traces/round5/dev-tuned/` i `dev-base/` (SHA-256 zgodne z maszyną), log `round5/all5b.log`.
- **Czas i koszt:** maszyna od 11:19 do 20:40 (ok. 9,4 h), ok. 5,5 USD (0,59 USD/h; saldo po usunięciu
  3,50 USD). Plan zakładał 6–6,5 USD.

### Wynik rundy 5 (ocena w ciemno 2026-12-21)

Szczegóły i tabela: `results-gpu/grading-long5/README.md` (260 odpowiedzi: runda 5 i ponownie runda 4,
oceniał asystent).

- **Reguła decyzji: brak postępu.** `one_eighth_proved` 0/20 na L2 i 0/20 na L3; `split` na premises
  3/50 (próg 5/50). Pełnych dowodów 0/260.
- Zmiany względem rundy 4 (ten sam arkusz): pierwsze podziały w P bez podpowiedzi (3/50 wobec 0/50),
  argument graniczny na L4 14/20 (9/20), `sum` na L2/L3 18/17 (15/14), naruszeń 2 (6). Gorzej na L4:
  `sum` 13/20 (20/20).
- Nowy dominujący błąd: wynik 4 zamiast 4/3 (premises 23/50, L2 10/20), często po poprawnej sumie 4/3 T.
  Krok 1/8 nadal tylko z błędnych rachunków.
- Ponowna ocena rundy 4 zgadza się z `grading-long4` w punktach kroków (różnice o 1), różni się w
  naruszeniach (premises 3 wobec 8).
- **Przeniesienie na `k = 5` (warunek konieczny): nie spełnione.** `devcheck`, k = 1, limit 5120 + 2048,
  ocena automatyczna wartości (nie dowodu):

  | Zadania | baza | po r5 |
  |---|---|---|
  | diagnostyczne (80) | 62 | 59 |
  | `t_transfer_k5_letters` (40) | 0 | 1 |
  | `t_transfer_k5_midpoint` (40) | 0 | 2 |
  | `t_transfer_open_exhaust` (40) | 18 | 26 |

  Baza we wszystkich 80 zadaniach `k = 5` liczy na współrzędnych i nie kończy w limicie. Model po rundzie 5
  kończy rozumowanie w ok. połowie z nich, ale podaje złe wartości: stosuje prawo piątych potęg, a potem
  źle składa stosunek pól (np. 25/64 zamiast 17355/65536) albo podaje iloraz bez rachunku (np. URB = ½ UBJ
  zamiast 15/64). Ogólny schemat
  wyczerpywania z dowolnym ilorazem wychodzi częściej niż w bazie (26 wobec 18).
- **Zapominanie: nie.** Na zadaniach diagnostycznych spadek o 3 zadania (3,75 pp), poniżej progu 10 pp.
- **Decyzja:** zgodnie z regułą kończymy SFT. Ślady nauczyciela na analogiach nauczyły rachunku dla
  znanych `k`, nie metody: nie przenosi się na `k = 5` ani na `k = 2`. Dalej `prover/` albo RL z nagrodą
  za kroki rubryki (osobna decyzja użytkownika).
