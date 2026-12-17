> **Archiwum.** Pierwsze podejście projektu (11–13.12.2026): douczanie TinyStories i Pythii na korpusie
> geometrii. Przeniesione tu 17.12.2026 bez zmian w kodzie, danych i wynikach. Polecenia poniżej
> uruchamia się z tego folderu, np. `cd archive/pythia-tinystories && ../../.venv/bin/python finetune_pythia.py`.
> Foldery przebiegów `tinystories-pilot-20261211-231649`, `tinystories-memorization-20261211` i innych
> wymienionych w `AGENTS.md` nie było już w repozytorium przed przeniesieniem; dlatego jeden test
> (`test_model_comparison`) kończy się błędem braku pliku.

# AIrchimedes

Pilotaż geometrii na TinyStories. Podczas treningu model dostaje wyłącznie
zatwierdzone pytania i odpowiedzi, nie instrukcje dla badacza ani rubryki oceny.

## Rozszerzony korpus v2

Trening na v2 obsługuje osobny skrypt `finetune_pythia_v2.py`.
[Komendy uruchomienia, checkpointy i wznowienie](PYTHIA_V2.md).

[Korpus v2](corpus-v2/README.md) zawiera **5000** rekordów treningowych oraz po
**500** walidacyjnych i testowych. Są to kontrolowane syntetyczne warianty
68 rodzin zadań, w tym 1500 treningowych kompozycji dozwolonych reguł.
Rodziny są rozdzielone między zbiory; same twierdzenia pozostają wspólne.
Oryginalny korpus i wcześniejsze testy nie zostały zmienione.

[Manifest](corpus-v2/manifest.json) wskazuje dane i ich skróty,
[audyt](corpus-v2/audit.json) dokumentuje 9551 sprawdzonych deklaracji liczbowych,
a [raport tokenizacji](corpus-v2/tokenization.json) potwierdza, że wszystkie
przykłady mieszczą się w kontekście Pythii (maksymalnie 233 tokeny).
To nie jest formalnie zweryfikowany korpus dowodów; ograniczenia opisuje
README zbioru. Treningu v2 nie uruchomiono. Dotychczasowy skrypt Pythii
celowo akceptuje tylko stary zbiór 100 rekordów — obsługa v2 powinna być
osobnym, jawnym trybem, bez usuwania tego zabezpieczenia.

## Środowisko i zwykła próba

Python 3.10+; środowisko projektu znajduje się w `.venv`.

```bash
source .venv/bin/activate
python -m pip install 'torch>=2.6' 'transformers==4.57.6'
python finetune_tinystories.py
```

Zwykłe uruchomienie nadal wykonuje 8 epok na wszystkich 100 przykładach,
zapisując ustawienia, stratę treningową i surowe odpowiedzi przed oraz po.
Nie zapisuje wag, chyba że podano `--save-weights`.

## Bazowa Pythia na pełnym korpusie 100 rekordów

```bash
source .venv/bin/activate
python -u finetune_pythia.py
```

To osobny przebieg, nie kontynuacja testu na ośmiu przykładach. Skrypt sprawdza
SHA-256 zatwierdzonych **100 rekordów** oraz plików bazowej Pythii-410M w rewizji
`9879c9b5f8bea9051dcb0e68dff21493d67e9d4f`. Nie pozwala niejawnie rozpocząć
od wcześniej dostrojonych wag. Korzysta z `.model-cache/pythia-410m`; jeśli
brakuje plików, pobiera tę samą przypiętą rewizję. `--offline` zabrania pobierania.

Domyślne ustawienia: **8 epok, batch 4, learning rate 5e-5, seed 42, float32**,
czyli 200 aktualizacji na wszystkich 100 rekordach. Można je zmienić argumentami
`--epochs`, `--batch-size`, `--learning-rate` i `--seed`; ustawienia zapisują się
w wynikach. Pytanie o kwadraturę i format promptu pozostają niezmienione.
Generujemy odpowiedzi przed treningiem i tylko po ostatniej epoce, bez wyboru
checkpointu na podstawie pytania testowego.

Na każdym etapie powstaje jedna odpowiedź greedy i cztery próbki, do 512 nowych
tokenów (`--max-new-tokens`, `--samples`). W obu etapach obowiązują te same
parametry i ziarna. Surowe odpowiedzi zapisują się pojedynczo, gdy tylko są
gotowe, oraz są pokazywane w terminalu. Skrypt nie uznaje ich automatycznie
za poprawne dowody.

Nowy katalog `pythia-full-YYYYMMDD-HHMMSS` zawiera:

- `settings.json` — parametry, 100 identyfikatorów, źródło bazowych wag i skróty;
- `dataset.snapshot.jsonl` — dokładną kopię zatwierdzonych 100 rekordów;
- `before.json`, `after.json` — surowe odpowiedzi przed i po treningu;
- `training.json` — historię straty zapisywaną po każdej epoce;
- `answers.txt` — czytelne odpowiedzi do przeglądu;
- `review-template.json` — osobną ocenę stosunku, dowodu dla wszystkich cięciw
  i zgodności przesłanek; pola pozostają puste do przeglądu.

Domyślnie nie zapisuje dużego checkpointu. Aby zachować dostrojone wagi:

```bash
python -u finetune_pythia.py --save-weights
```

To około 1,6 GB dodatkowych danych. Odpowiedzi i historia są zapisywane przed
wagami, więc błąd zapisu checkpointu ich nie usuwa. Istniejący katalog próby
nigdy nie jest nadpisywany. Można wskazać nowy przez `--run-dir`.

Kontrola wejścia bez uruchamiania modelu i treningu:

```bash
python finetune_pythia.py --offline --check-only
```

Wykonany przez użytkownika przebieg `pythia-full-20261212-140649` zakończył
pełne 8 epok na 100 rekordach. Przegląd dał 0/5 poprawnych stosunków i 0/5
poprawnych dowodów zarówno przed, jak i po treningu. Strata treningowa spadła
z 2,5605 do 0,18284, ale nie jest to miara poprawności matematycznej.
Wszystkie odpowiedzi po treningu zakończyły się EOS po 16–32 tokenach.
[Analiza przebiegu](pythia-full-20261212-140649/analysis.json) oraz
[oceny poszczególnych odpowiedzi](pythia-full-20261212-140649/review.json)
zachowują uzasadnienia i ograniczenia interpretacji. Zapis wag zakończył się
brakiem miejsca dopiero po zapisaniu odpowiedzi; surowe wyniki są kompletne,
ale dostrojony checkpoint nie powstał.

## Kontrola techniczna

```bash
python diagnose_tinystories.py
```

Bez treningu: porównanie słowników i kodowania tokenizerów TinyStories oraz
GPT-Neo, dwa początki opowiadań i jedno proste pytanie na CPU oraz MPS
(jeśli dostępne). Raport zawiera tokeny, teksty i różnice logitów.
`--local-files-only` zabrania pobierania brakujących plików.

## Walidacja przesłanek i checkpointy

```bash
python finetune_tinystories.py \
  --validation-suite geometry-prerequisites.eval.jsonl \
  --checkpoint-epochs 1 2 4 8 \
  --select-best-checkpoint
```

- Trening nadal korzysta tylko z oryginalnych 100 rekordów. Zbiór treningowy
  i docelowe pytanie nie są zmieniane.
- Osobny zbiór zawiera 24 nowe pytania: 6 o podstawy, 10 o twierdzenia
  Euklidesa i 8 o dozwolone własności paraboli. Każde ma `source_ids`
  wskazujące zatwierdzone przykłady źródłowe oraz odpowiedź i rubrykę dla oceniającego.
- Dodatkowo ocenianych jest 12 dokładnych pytań treningowych. To kontrola
  zapamiętywania, nie niezależny test. Nowe pytania są wariantami znanych
  umiejętności, nie testem przenoszenia na nieznane twierdzenia.
- Ocenę wykonuje się przed treningiem i po wskazanych epokach. Generacja
  walidacyjna jest greedy, do 128 nowych tokenów. Dostaje tylko pytanie.
  Odpowiedź referencyjna jest używana oddzielnie, w trybie bez gradientów,
  do obliczenia straty na tokenach odpowiedzi i EOS, bez tokenów pytania.
- Checkpoint wybiera się po **najniższej tokenowo ważonej stracie na 24
  pytaniach walidacyjnych** spośród zapisanych epok; remis rozstrzyga wcześniejsza
  epoka. To metryka zastępcza, nie pomiar poprawności matematycznej.
  Nie korzysta się z odpowiedzi na docelowe pytanie do wyboru checkpointu.
- `after.json` pochodzi z wybranej epoki, zapisanej w `selection.json`
  i `settings.json`. Bez `--select-best-checkpoint` pochodzi z ostatniej epoki.
- Zachowane są wszystkie surowe odpowiedzi, także błędne. Exact match nie
  zastępuje oceny semantycznej; pole `semantic_grade` pozostaje puste do przeglądu.
- Checkpointy zawierają wagi i tokenizer, ale nie stan optymalizatora;
  służą ocenie i generacji, nie dokładnemu wznowieniu treningu.
  Cztery checkpointy tego modelu zajmują łącznie około 1,1 GB.

Pliki oceny to `validation-epoch-00.json`, analogiczne pliki dla wybranych epok
oraz `comparison.json`. Nowy katalog przebiegu jest tworzony bez nadpisywania
istniejącego. Ustawienia zawierają skróty SHA-256 zbiorów i skryptu.

### Kontrola przecieku

Nowe pytania oceniono pod kątem zgodności z dozwolonym zakresem: nie uczą
pola odcinka paraboli, docelowego współczynnika, rekurencyjnego wpisywania
trójkątów ani wyczerpywania odcinka paraboli. Wyczerpywanie dotyczy prostokąta
lub długości. Kontrola programowa odrzuca dokładne duplikaty pytań treningowych
i docelowego pytania, także po normalizacji wielkości liter i odstępów.
Nie jest to formalny dowód braku przecieku przez parafrazy.

Zbiór walidacyjny służy wyborowi etapu treningu, więc nie jest ślepym testem
końcowym. Docelowe pytanie pozostaje osobne; jego wynik raportujemy bez
dobierania na jego podstawie epoki lub parametrów.

## Testy techniczne bez pobierania modelu

```bash
python -m unittest -v test_pilot_validation test_probe_memorization test_transfer test_gpt2_pipeline test_model_comparison test_finetune_pythia
```

Testy sprawdzają rozdzielenie treningu i walidacji, brak zmiany wag i RNG
podczas oceny oraz cały przepływ checkpointów na małym losowym modelu GPT-Neo.

## Diagnostyka zapamiętywania i zgodności generacji

Kontrola istniejącego checkpointu, bez zmiany jego wag:

```bash
python probe_memorization.py \
  --model tinystories-pilot-20261211-231649/checkpoint-epoch-08 \
  --probe-only --compare-cpu
```

Oddzielny test na świeżym modelu bazowym:

```bash
python probe_memorization.py --compare-cpu
```

Wybór ośmiu przykładów jest ustalony w `PROBE_IDS`: dwie podstawy,
cztery przykłady Euklidesa i dwie własności paraboli. Są to niezmienione
rekordy ze zbioru treningowego, ze swoimi identyfikatorami. Diagnostyka nie
używa pytania o kwadraturę ani zbioru walidacyjnego. Model i tokenizer są
ładowane wyłącznie z lokalnego cache lub lokalnego checkpointu.

Próba obejmuje najwyżej 100 epok (200 aktualizacji przy partii 4), przy
learning rate 5e-5 i seed 42. Po epokach 10, 25, 50 i 100 mierzone są:

- strata i trafność kolejnego tokena z poprawnym wcześniejszym tekstem;
- samodzielna generacja greedy z cache oraz bez cache;
- zgodność pierwszej predykcji dla samego pytania i dla pełnego przykładu
  (kontrola przyczynowości i przesunięcia etykiet);
- dokładne odtworzenie całych odpowiedzi, niezależnie od trafności tokenowej.

Próba kończy się wcześniej, gdy wszystkie osiem tekstów jest odtworzonych
dokładnie w obu trybach generacji na zaplanowanym etapie oceny.
`--compare-cpu` powtarza końcową kontrolę na CPU i porównuje wygenerowane tokeny.
Raporty i kopia podzbioru trafiają do nowego katalogu; istniejące przebiegi nie
są nadpisywane. To test zapamiętywania, nie uogólnienia ani odkrycia twierdzenia.

## Test transferu bez dalszego treningu

Zamrożony zestaw `geometry-transfer.eval.jsonl` zawiera 26 pytań wyprowadzonych
z ośmiu przykładów testu zapamiętywania: 8 niezmienionych kontroli, 5 zmian
oznaczeń, 5 zmian liczb z przeliczonymi odpowiedziami oraz 8 parafraz.
Warianty zmieniają tylko jeden rodzaj cechy naraz. Kontrole są pytaniami
treningowymi; pozostałych 18 pytań nie ma dosłownie w zbiorze treningowym.
To bliski transfer znanych umiejętności, nie nieznane twierdzenia.

```bash
python evaluate_transfer.py run
```

Domyślnie oceniany jest lokalny model `tinystories-memorization-20261211/model`,
który osiągnął 8/8 po 25 epokach. Nie ma treningu ani pytania o kwadraturę.
Generacja jest greedy, z cache, seed 42, do 128 nowych tokenów. Ustawienia,
kopię pytań i kryteriów oraz SHA-256 wag zapisuje się **przed** generacją.
Po ocenie ponownie sprawdza się SHA-256 wag. Każde uruchomienie tworzy nowy
katalog; poprzednie wyniki nie są nadpisywane.

Skrypt zapisuje surowe `results.json` i pusty `review-template.json`.
Odpowiedzi referencyjne służą wyłącznie oddzielnej ocenie straty bez gradientów;
do generacji trafiają tylko pytania. Strata i exact match nie są oceną semantyczną.
Każda odpowiedź wymaga oddzielnego określenia:

- `answer_correct`: wszystkie wymagane wnioski są poprawne dla bieżących danych
  i oznaczeń; dopuszczalne są równoważne proporcje i inne poprawne sformułowania;
- `reasoning_correct`: poprawne i istotne uzasadnienie, wraz z rachunkami;
- pełne zaliczenie wymaga obu warunków. Trafiona liczba z błędnym uzasadnieniem
  nie wystarcza. Przegląd musi zawierać notatkę dla każdego z 26 pytań.

Po utworzeniu kopii szablonu jako `review.json`, wpisaniu autora przeglądu,
ocen logicznych `true`/`false` i notatek:

```bash
python evaluate_transfer.py review \
  --run-dir tinystories-transfer-20261211 \
  --grades tinystories-transfer-20261211/review.json
```

Przegląd jest związany skrótem SHA-256 z konkretnymi surowymi wynikami.
Komenda odrzuca brakujące lub powtórzone identyfikatory oraz puste oceny.
Zapisuje `semantic-summary.json`, nie zmienia surowych odpowiedzi i nie
uruchamia modelu. Nie ma automatycznego sędziego semantycznego.

Konstrukcję zestawu określa `transfer_suite.py`. Zestaw jest już w repozytorium;
można odtworzyć go pod nową ścieżką, bez nadpisywania zamrożonej wersji:

```bash
python evaluate_transfer.py prepare --suite geometry-transfer-copy.eval.jsonl
```

## Porównanie z modelem TinyStories 124M

Próba `tinystories-124m-20261211` używa społecznościowego modelu
`adamroberts/tinystories-5090`, przypiętego do rewizji
`9ed3b0acb1773da0e8b63342c1f4b41da84f40b8`. Karta deklaruje pretrening od zera
na TinyStories; nie jest to niezależny audyt danych. Pobraną kartę, konfigurację
i wagi identyfikuje manifest SHA-256 w katalogu próby. Cache jest lokalny,
w `.model-cache/tinystories-124m`, i nie trafia do Git.

Ustalony protokół: te same 8 przykładów, 25 epok, partia 4, learning rate
5e-5, seed 42, float32 i **50 aktualizacji**, bez wybierania checkpointu po
wynikach transferu. Oceniamy ten sam zamrożony zestaw 26 pytań przed i po
treningu. Zadanie o kwadraturze pozostaje niewykorzystane.

Repozytorium modelu domyślnie ustawia m.in. karę za powtórzenia 1,05.
Flaga `--standard-generation` przywraca standardową konfigurację dekodowania,
w tym karę 1,0, aby model nie miał innych warunków niż poprzednia próba.
Właściwe parametry generacji są zapisane w ustawieniach każdego przebiegu.
Flaga jest dostępna w kontroli technicznej, teście zapamiętywania i ocenie transferu.

Przykładowe komendy po pobraniu przypiętego checkpointu:

```bash
python diagnose_tinystories.py \
  --model .model-cache/tinystories-124m \
  --local-files-only --standard-generation

python evaluate_transfer.py run \
  --model .model-cache/tinystories-124m --standard-generation

python probe_memorization.py \
  --model .model-cache/tinystories-124m \
  --epochs 25 --eval-epochs 25 --standard-generation \
  --run-dir tinystories-124m-20261211/memorization

python evaluate_transfer.py run \
  --model tinystories-124m-20261211/memorization/model \
  --standard-generation
```

Komendy tworzą nowe katalogi i odmawiają nadpisania istniejących. Do ponownego
treningu należy wskazać nową ścieżkę `--run-dir`. Ocena semantyczna przed i po
korzysta z tych samych zamrożonych kryteriów; nie oceniamy na podstawie samej
straty ani exact match. Porównanie nie izoluje wyłącznie liczby parametrów:
zmienia się też architektura i przebieg pretreningu.

W bieżącym przebiegu zapis pełnego checkpointu po treningu zakończył się
błędem braku miejsca (`checkpoint-write-failure.json`). Zachowano historię
25 epok i kontrolę 8/8, ale nie ma pliku końcowych wag. Do dokończenia próby
użyto `run_124m_in_memory.py`: ponownie wczytuje tę samą przypiętą bazę,
wykonuje te same 50 aktualizacji, porównuje straty epok i tokeny odpowiedzi
kontrolnych z pierwszą próbą, a następnie ocenia 26 pytań bezpośrednio w pamięci.
Nie jest to kontynuacja treningu przez kolejne 50 kroków. Dane powtórzenia
trafiają do `in-memory-repeat`, a ocena do `after`. Nie zapisuje kolejnego
dużego checkpointu i nie usuwa wcześniejszych wyników.

Wynik tego porównania: model 124M przed treningiem uzyskał 0/26 pełnych
zaliczeń. Po treningu uzyskał 8/8 kontroli, 0/5 zmian oznaczeń, 0/5 zmian
liczb i 1/8 parafraz — taką samą liczbę pełnych zaliczeń jak wcześniejszy model.
Podsumowanie jest w `tinystories-124m-20261211/comparison.json`, a surowe
odpowiedzi i przeglądy w podkatalogach `before` i `after`. Ocena wymaga poprawnego
wyniku i uzasadnienia; dodatkowe częściowe trafienie liczbowe nie daje pełnego
zaliczenia. Mała próba jednego ziarna nie rozstrzyga o skalowaniu w ogólności.

## Pythia-410M: dane pretreningowe i porównanie

Oficjalny model `EleutherAI/pythia-410m` ma 405 334 016 parametrów i architekturę
GPT-NeoX. Wariant ten trenowano na niededuplikowanej globalnie wersji
**The Pile**: około 825 GiB, 22 źródła, m.in. teksty arXiv, WWW, książki i kod.
Według [karty modelu](https://huggingface.co/EleutherAI/pythia-410m/blob/main/README.md)
widział 299 892 736 000 tokenów w 143 000 krokach. Nie jest modelem uczonym
wyłącznie na opowiadaniach. Nie wykluczyliśmy obecności docelowej matematyki
w pretreningu; brak poprawnej odpowiedzi przed douczeniem też jej nie wyklucza.

Próba `pythia-410m-20261212` przypina rewizję
`9879c9b5f8bea9051dcb0e68dff21493d67e9d4f`. Zachowuje kartę modelu, manifest,
protokół i te same kryteria co wcześniejsze próby. Nowy wspólny runner ocenia
26 pytań przed treningiem i po dokładnie 50 aktualizacjach na tych samych
ośmiu przykładach. Wagi są float32, partia 4, learning rate 5e-5, seed 42,
greedy do 128 tokenów, bez kary za powtórzenia i bez pytania o kwadraturę.
Pythia ma inny tokenizer, więc identyczny tekst i liczba aktualizacji nie
oznaczają identycznej liczby przetworzonych tokenów; tę liczbę zapisują ustawienia.

Po pobraniu przypiętej bazy do `.model-cache/pythia-410m` i przygotowaniu
protokołu oraz manifestu w nowym katalogu eksperymentu:

```bash
python run_model_comparison.py \
  --model .model-cache/pythia-410m \
  --experiment-dir pythia-410m-20261212 \
  --cpu-check
```

Runner nie zapisuje dużego checkpointu. Zachowuje surowe odpowiedzi, historię
treningu, kontrolę zapamiętywania i szablony ocen. Skróty stanu modelu przed
i po każdej ocenie sprawdzają brak zmian wag podczas generacji. `--cpu-check`
porównuje na CPU dwa przykłady kontrolne po treningu; nie jest to pełna
walidacja wszystkich odpowiedzi na obu urządzeniach. Ponowienie wymaga nowego
katalogu z protokołem; nie nadpisuj zakończonych wyników.

Wynik: przed treningiem 0/26 pełnych zaliczeń; po treningu 8/8 kontroli,
0/5 zmian oznaczeń, 0/5 zmian liczb i **6/8 parafraz**, czyli **6/18 nowych
wariantów** wobec 1/18 dla obu modeli TinyStories. To poprawa odporności na
sformułowanie, nie poprawne stosowanie reguł do nowych liczb i oznaczeń.
Zaliczenie wymaga poprawnego wyniku i uzasadnienia. Parafraza `area-ratio-01`
została zaliczona mimo innego tekstu niż wzorzec, ponieważ rozumowanie jest
poprawne. [Porównanie trzech modeli](pythia-410m-20261212/comparison.json)
odsyła do surowych odpowiedzi i przeglądów. Wagi końcowe nie zostały zapisane;
ocena przebiegła w pamięci, bez zmiany modelu podczas generacji.

## Sprzątanie repozytorium

Na zlecenie usunięto odtwarzalne stare checkpointy TinyStories, cache modelu
124M, pozostałości nieudanego zapisu i bytecode. Manifest
`cleanup-20261212.json` zawiera ścieżki, rozmiary i SHA-256 usuniętych plików.
Zachowano wszystkie dane, skrypty, testy, ustawienia, historie treningu,
surowe generacje, oceny i dokumentację. Ścieżki modeli w historycznych
ustawieniach są zapisem pochodzenia próby, nie gwarancją obecności wag na dysku.
Wagi są opcjonalne i można je odtworzyć przez ponowienie przypiętego przebiegu.
Historyczne komendy wymagające usuniętych checkpointów zadziałają dopiero po
ich ponownym wygenerowaniu. Aktualny cache Pythii jest używany do bieżących prób.
