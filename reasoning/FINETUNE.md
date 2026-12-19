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

## Runda 4: korpus v5, ślady modelu po rundzie 3b (plan z 2026-12-19)

Decyzja użytkownika z 2026-12-19: akceptuje v5 (`corpus-v5/DESIGN.md`) z zasadą „spróbować więcej,
potem ewentualnie odejmować”, i rezygnuje z bramki diagnostycznej w tej rundzie.

1. **Korpus v5** (Mac): 7 rodzin treningowych × 54 = 378 zadań, walidacja i test po 2 × 50.
2. **Ślady** (GPU): generuje model po rundzie 3b (baza 14B + nakładka circle2, epoka 2),
   ze wzorcem w poleceniu, k = 3, limity 4096 + 2048 (odpowiedź dłuższa niż w rundzie 3, gdzie
   145 śladów urwało się w odpowiedzi). Filtr: reguły 2, `--scrub`, `--euclid answer`.
3. **Trening** (GPU): od modelu bazowego, LoRA jak w 3b (2 epoki, lr 5e-5, akumulacja 16),
   na `round3b` (1149) + ślady v5. Bez bramki.
4. **Długi test** (GPU): premises (50) + drabinka L2–L4 (3 × 20), limit 16384 + 2048.
5. **Ocena na ślepo** (Mac): premises i drabinka rund 3b i 4 razem, jeden arkusz, kody losowe.

Koszt szacunkowy przy 0,59 USD/h: ślady ok. 3,5 h, trening ok. 4,5–5 h, test ok. 3 h,
instalacja i pobranie ok. 0,5 h; razem ok. 11,5–12 h ≈ 7 USD.
