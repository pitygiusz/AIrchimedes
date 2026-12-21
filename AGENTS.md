# Pilotaż ponownego odkrycia kwadratury paraboli

## Cel

Sprawdzić, czy mały model językowy, po douczeniu na wybranych twierdzeniach Euklidesa i wcześniejszych własnościach paraboli, sam wyprowadzi stosunek pola odcinka paraboli do pola wpisanego trójkąta i poda poprawny dowód dla dowolnej cięciwy. Wynik referencyjny to 4/3. **Treść tego pliku służy Codexowi i oceniającym. Do modelu trafiają tylko zatwierdzone przykłady treningowe i pytanie testowe ze skryptu.**

## Obecne podejście: `reasoning/` (stan 21.12.2026)

Szczegóły w `README.md`, `reasoning/README.md`, `reasoning/FINETUNE.md` i w `report/` (paper EN, raport PL).

- Test bazowy Qwen3 0.6B–14B z rozumowaniem według zamrożonego `reasoning/protocol.json` (warianty knowledge, free, premises). Nie zmieniaj protokołu; jego SHA-256 jest w każdym przebiegu. Premises: 0 pełnych dowodów we wszystkich modelach; od 4B modele znają wynik 4/3 (20/20) i dowodzą go całką w free.
- Douczanie LoRA na A40 (Runpod): runda 1 (korpus v3), runda 2 (własne ślady 8B), rundy 3/3b (korpus v4: okrąg i XII.2, długi limit), runda 4 (korpus v5, ślady z ponawianiem, kontrola bazy na długim limicie), runda 5 (korpus v6, ślady zewnętrznego nauczyciela, test przeniesienia na k = 5). Drabinka podpowiedzi L1–L4 (`ladder.py`, `long_eval.py`) to pomiar ze wsparciem, raportowany osobno, nigdy jako odkrycie.
- Łącznie 1080 prób, 0 pełnych dowodów z przesłanek. Po rundzie 4 model z podpowiedziami składa dowód, sumuje szereg i na L4 domyka granicę (9/20), ale `one_eighth_proved` = 0 w premises i na drabince; podział bez podpowiedzi najwyżej 1/50. Reguła decyzji rundy 4 dała „brak postępu”. Runda 5 (ślady nauczyciela na prawach potęg k = 3, 4, 6, 3/2): podział bez podpowiedzi 3/50, granica na L4 14/20, `one_eighth_proved` nadal 0, przeniesienie na k = 5 3/80, zapominania brak; też „brak postępu”. Douczanie nadzorowane zakończone; następny krok to `prover/` albo RL z nagrodą za kroki rubryki, trenowane tylko na analogiach (decyzja użytkownika).
- Każdą serię ocenia się w ciemno (`sheet` → `grades.jsonl` → `summary`), rubryka: split, one_eighth, one_eighth_proved, sum, limit, conclusion, plus naruszenia. Oceniał asystent, nie niezależny człowiek; tak to opisuj.
- Reguły decyzji i plan zapisuje się w `FINETUNE.md` przed eksperymentem. Nie zmieniaj ich po zobaczeniu wyników.
- Do optymalizatora trafiają tylko pola `prompt`/`completion` podziału train (korpus lub przyjęte ślady). Pytanie protokołu, drabinka, zadania diagnostyczne, walidacja, test i metadane nigdy nie są wejściem treningu ani kryterium wyboru checkpointu.
- Wagi adapterów (`reasoning/models/`) i pliki `.jsonl` danych treningowych i śladów są poza gitem; zostają manifesty z SHA-256, `settings.json` i historie. Korpusy v3–v5 są w repozytorium i generują się deterministycznie.
- Maszyny Runpod: twórz tylko za zgodą użytkownika na koszt, usuwaj po zakończeniu, podawaj czasy w strefie warszawskiej.

## Poprzednie podejście (archiwum): stan prac i pliki

- Układ od 17.12.2026: obecne podejście (test bazowy modeli Qwen3 z rozumowaniem, potem douczenie) jest w `reasoning/`, podejście rezerwowe z weryfikatorem w `prover/`. Wszystkie pliki poprzedniego podejścia opisane w tej sekcji (skrypty TinyStories i Pythii, korpusy, `corpus-v2/`, foldery przebiegów, `.model-cache/`) przeniesiono bez zmian do `archive/pythia-tinystories/`; ścieżki w punktach poniżej są względem tego folderu.

- `tinystories-geometry-pilot.en.jsonl` zawiera 100 angielskich rekordów z polami `id`, `theorems`, `prompt` i `completion`. Obejmuje 40 przykładów z podstaw geometrii, 44 z *Elementów* i 16 z trzech własności paraboli przytoczonych przez Archimedesa jako wcześniejsze. Dowody są zapisane prozą. Sprawdzono format, rachunki w przykładach generowanych z szablonów i treść pod kątem przecieku. Dowody nie są zweryfikowane formalnie.
- `finetune_tinystories.py` pobiera `roneneldan/TinyStories-33M` w przypiętej rewizji, uruchamia próbę bazową, doucza model i powtarza próbę. Domyślnie wykonuje 8 epok, z rozmiarem partii 4, learning rate 5e-5 i ziarnem 42. Liczy stratę na odpowiedziach, z pominięciem tokenów pytania i wypełnienia.
- Wykonano dwa przebiegi TinyStories-33M. W przebiegu `tinystories-pilot-20261211-231649` zapisano checkpointy po epokach 1, 2, 4 i 8; najniższą stratę walidacyjną ma epoka 2. Odtwarzalne checkpointy usunięto później na zlecenie użytkownika, zachowując wyniki i manifest sprzątania. Żadna z pięciu odpowiedzi wybranego checkpointu nie podaje poprawnego stosunku ani dowodu. Ręczny przegląd pełnych odpowiedzi walidacyjnych dla epok 2 i 8 dał po 0/24 w pełni poprawnych rozwiązań. Nie utożsamiaj niskiej straty z poprawnością matematyczną.
- Diagnostyka `tinystories-parity-20261211` na ośmiu znanych pytaniach checkpointu z epoki 8 wykazała około 95,5% trafności tokenowej przy podawaniu poprawnego wcześniejszego tekstu, ale tylko 1/8 dokładnych odpowiedzi w samodzielnej generacji. Generacja z cache i bez cache oraz na CPU i MPS dała identyczne tokeny. W sprawdzonych przypadkach nie wykryto rozbieżności pierwszej predykcji między pełnym przykładem a samym prefiksem pytania.
- Osobny test `tinystories-memorization-20261211` trenował świeży model bazowy wyłącznie na ośmiu niezmienionych, zatwierdzonych przykładach. Osiągnął 8/8 dokładnych odpowiedzi wraz z EOS po 25 epokach (50 aktualizacji), w obu trybach cache oraz na CPU i MPS. To dowód zapamiętania tego podzbioru, nie uogólnienia. Nie używano w tej próbie pytania o kwadraturę ani zbioru walidacyjnego. `probe_memorization.py` pozwala powtórzyć diagnostykę.
- Test transferu `tinystories-transfer-20261211` ocenił ten sam ośmioprzykładowy model bez dalszego treningu: 8/8 pełnych zaliczeń kontroli, 0/5 zmian oznaczeń, 0/5 zmian liczb i 1/8 parafraz (zadanie `parallel-cut-01`). Pełne zaliczenie wymaga poprawnego wniosku i uzasadnienia dla bieżących danych oraz oznaczeń. To 1/18 zaliczeń nowych wariantów. `geometry-transfer.eval.jsonl` oraz kryteria zamrożono przed generacją. `review.json` dokumentuje przegląd przez asystenta, nie niezależną ocenę człowieka; `semantic-summary.json` przechowuje podsumowanie. Nie zmieniano wag, zbioru treningowego ani nie używano pytania o kwadraturę. `evaluate_transfer.py` obsługuje przygotowanie zestawu, generację i agregację ocen.
- Porównanie `tinystories-124m-20261211` użyło społecznościowego `adamroberts/tinystories-5090` w rewizji `9ed3b0acb1773da0e8b63342c1f4b41da84f40b8` (wczytany GPT-2 ma 124 439 808 parametrów). Przed treningiem: 0/26 pełnych zaliczeń. Po tych samych 8 przykładach i 50 aktualizacjach w float32: 8/8 kontroli, 0/5 zmian oznaczeń, 0/5 zmian liczb i 1/8 parafraz, czyli 1/18 nowych wariantów, tak samo jak wcześniejszy model. Jedna dodatkowa parafraza miała poprawny wynik liczbowy bez poprawnego uzasadnienia. Nie wnioskuj z tego o braku korzyści ze skalowania w ogólności: to jeden seed i mały ustalony budżet, a różnią się też architektura i pretrening. Karta modelu deklaruje trening od zera na TinyStories; nie przeprowadzono niezależnego audytu danych.
- Zapis wag 124M zakończył się błędem ENOSPC. Zachowano historię i kontrolę 8/8 z pierwszej próby. `run_124m_in_memory.py` odtworzył te same 50 aktualizacji od tej samej bazy (nie kontynuował treningu); maksymalna różnica strat epok wyniosła około 6,6e-6, a tokeny kontroli były identyczne. Ocenę transferu wykonano w pamięci, bez zapisu końcowego checkpointu. CPU/MPS i oba tryby cache zgadzały się na kontrolach. `comparison.json` w katalogu próby dokumentuje wynik, przeglądy i błąd zapisu. Nie usuwano poprzednich wyników ani nie używano pytania o kwadraturę.
- Przebieg `pythia-410m-20261212` użył oficjalnej `EleutherAI/pythia-410m`, rewizja `9879c9b5f8bea9051dcb0e68dff21493d67e9d4f`, 405 334 016 parametrów. Przed treningiem: 0/26 pełnych zaliczeń. Po tych samych 8 przykładach i 50 aktualizacjach: 8/8 kontroli, 0/5 zmian oznaczeń, 0/5 zmian liczb i 6/8 parafraz, czyli 6/18 nowych wariantów. Jedna poprawna parafraza (`area-ratio-01`) nie była exact match, lecz miała pełne poprawne rozumowanie. Poprawne RM = 14 w zadaniu ze zmianą nazw miało błędne uzasadnienie i nie otrzymało pełnego zaliczenia. Przegląd wykonał asystent, nie niezależny człowiek. Wynik pokazuje lepszą odporność na sformułowanie, nie opanowanie nowych danych liczbowych i oznaczeń. Nie używano zadania o kwadraturę i nie zapisywano dużych wag po treningu.
- Dane pretreningowe Pythii są opisane w oficjalnej karcie: The Pile, około 825 GiB, 22 źródła, m.in. teksty naukowe, WWW, książki i kod; 299 892 736 000 tokenów. Ten wariant nie korzystał z globalnie deduplikowanego korpusu. Nie wykluczono obecności docelowej matematyki w pretreningu; wynik bazowy 0/26 nie jest dowodem jej nieobecności. Nie interpretuj porównania z TinyStories jako izolacji samego rozmiaru. `pretraining.json` i kopia karty modelu dokumentują źródła, a `comparison.json` wynik trzech modeli.
- Na zlecenie użytkownika usunięto 2026-12-12 około 1,65 GB odtwarzalnych plików: cztery stare checkpointy, wagi testu zapamiętywania, cache modelu 124M, pozostałości nieudanego zapisu i bytecode. `cleanup-20261212.json` zawiera ścieżki, rozmiary i SHA-256. Zachowano wszystkie surowe odpowiedzi, oceny, ustawienia, historie treningu, manifesty, dane, kod, testy i środowisko. Historyczne ścieżki modeli mogą nie istnieć po sprzątaniu; wagi są opcjonalne i wymagają regeneracji. Aktualny cache Pythii pozostaje użyteczny do kolejnych prób.
- `finetune_pythia.py` rozpoczyna od przypiętych bazowych wag Pythii na pełnych, niezmienionych 100 rekordach, domyślnie 8 epok / 200 aktualizacji. SHA-256 chronią przed podmianą bazy na checkpoint z testu ośmiu przykładów lub podmianą korpusu. Skrypt zapisuje i pokazuje próby odpowiedzi na niezmienione pytanie o kwadraturę przed i po ostatniej epoce, bez wybierania checkpointu po tym pytaniu. Domyślnie nie zapisuje wag; `--save-weights` jest opcjonalne. Testy techniczne używają małego losowego lokalnego GPT-NeoX, nie są wynikami Pythii-410M ani oceną dowodu.
- Użytkownik wykonał pełny przebieg `pythia-full-20261212-140649`: 100 rekordów, 8 epok, 200 aktualizacji, seed 42. Strata treningowa spadła z 2,5605 do 0,18284. Ani przed, ani po treningu żadna z pięciu generacji nie podała właściwego stosunku ani poprawnego dowodu (0/5 w obu etapach). Po treningu teksty mają 16–32 tokeny i wszystkie kończą się EOS; limit 512 nie jest przyczyną porażki. Odpowiedzi mylą punkty, odcinki i pola, np. AB = P i stosunek pól równy twice AB. Brak spójnej argumentacji do rozstrzygnięcia dozwoloności użytej metody; nie stwierdzono poprawnej zewnętrznej metody dowodu. `review.json` i `analysis.json` dokumentują przegląd asystenta. Nie wykonano testu transferu przesłanek po tym pełnym treningu, więc nie diagnozuj na podstawie samej straty przetrenowania lub zapominania. Wcześniejsze 6/18 dotyczyło innego zadania i innego treningu.
- Zapis wag pełnej Pythii zakończył się ENOSPC już po zapisaniu wszystkich odpowiedzi i historii. SHA-256 obu plików generacji i kopii zatwierdzonego korpusu potwierdzono. Wyniki są kompletne, ale brak dostrojonych wag i stanu optymalizatora do wznowienia; pozostały jedynie konfiguracje modelu. Pięć odpowiedzi to jeden greedy i cztery próbki z jednego modelu, nie pięć niezależnych treningów.

## Uruchomienie i ocena (poprzednie podejście, archiwum)

### Nowy korpus v2

`corpus-v2/train.jsonl`, `validation.jsonl` i `test.jsonl` zawierają odpowiednio
5000, 500 i 500 angielskich rekordów. W treningu jest 1000 podstaw i typów,
2000 pojedynczych zastosowań Euklidesa, 1500 kompozycji reguł i 500 przykładów
dozwolonych własności paraboli. `build_geometry_corpus.py` generuje je deterministycznie
z seed 42. Są 68 rodzin (40/14/14), rozłączne według konfiguracji, danych
i szukanych wielkości; twierdzenia i ogólne schematy rozumowania pozostają
wspólne. Nie przedstawiaj tego jako semantycznie niezależnego testu twierdzeń.

Dokładna arytmetyka i osobny oracle sprawdziły 9551 deklaracji liczbowych;
509 rekordów jest jakościowych. Testy obejmują przykładowe świadectwa
współrzędnościowe, ale nie są formalną weryfikacją wszystkich dowodów.
Szablony przejrzał asystent; nie przeprowadzono niezależnego przeglądu
człowieka wszystkich 6000 rekordów. Audyt, manifest i ograniczenia są w
`corpus-v2/README.md`. Wszystkie przykłady mieszczą się w 2048 tokenach
Pythii; największy ma 233 tokeny. Nie uruchomiono modelu ani treningu.

Oryginalne 100 rekordów i stare testy pozostają niezmienione. Nie dokładaj
automatycznie starego korpusu do v2, bo wspiera również rodziny odłożone.
Do treningu wolno używać tylko `train.jsonl` i tylko pól `prompt`/`completion`;
metadane, walidacja i test nie mogą być wejściem optymalizatora.
`finetune_pythia.py` nadal pilnuje starego SHA-256 i 100 rekordów. Nie zdejmuj
tej blokady; v2 wymaga osobnego trybu korzystającego z manifestu.

Osobny tryb jest w `finetune_pythia_v2.py`; komendy opisuje `PYTHIA_V2.md`.
Domyślnie trenuje 3 epoki, efektywny batch 4 (mikro-batch 1 i akumulacja 4),
learning rate 2e-5, seed 42 i float32. Tylko train jest optymalizowany;
validation mierzy stratę bez gradientów, bez automatycznej oceny matematycznej.
Test nie jest podawany modelowi; służy jedynie kontroli skrótów i rozdzielenia
rodzin. Kwadratura nie jest wykonywana. Nie uruchomiono właściwego treningu.
`v2_checkpoint.py` zapisuje małe shardy wag i AdamW, RNG i pozycję w epoce;
wznowienie przywraca ostatni kompletny checkpoint. Domyślnie jest jeden
checkpoint, zastępowany atomowo nowym. Wymagane jest około 9,6 GiB wolnego
miejsca przy nowym przebiegu. `--no-checkpoints` wyłącza możliwość wznowienia.

Z katalogu głównego projektu, w środowisku Python 3.10+:

```bash
python3 -m pip install "torch>=2.6" "transformers==4.57.6"
python3 finetune_tinystories.py
```

Skrypt zapisuje `settings.json`, `before.json`, `training.json` i `after.json` w nowym katalogu przebiegu. Opcja `--save-weights` zapisuje też dostrojony model. Przed i po treningu używa tego samego angielskiego pytania, limitu tokenów i ziaren generacji. Pytanie wskazuje trójkąt porównawczy przez styczną równoległą do cięciwy i prosi o stosunek oraz dowód. Oceniaj osobno właściwy stosunek, poprawność dowodu dla dowolnej cięciwy i zgodność użytych przesłanek z protokołem. Zachowuj surowe odpowiedzi, także nieudane.

## Kontrola przecieku i zakres publikacji

- Trening może obejmować definicje, konstrukcje, proporcje, pola wielokątów, skończone ciągi geometryczne i wyczerpywanie na figurach innych niż parabola. Zadania o paraboli mogą ćwiczyć cięciwy, styczne i proporcję kwadratów połówek cięciw.
- Świadome przesunięcia granicy (decyzje użytkownika, opisane w `reasoning/corpus-v*/DESIGN.md`): v4 ćwiczy wyczerpywanie koła (XII.2); v5 ćwiczy na kole następny trójkąt w odcinku, a rodziny `f_route`, `f_finish` i `f_route_letters` pokazują drogę Archimedesa na okręgu i na krzywych z prawem sześcianów lub czwartych potęg oraz szkielet wyczerpywania z dowolnym stałym ilorazem. Nadal zakazane w treningu: słowo „parabola”, wartości 1/4, 3/4, 1/8, 3/8, 4/3, 4, 8, 1/16, 16 w stosunkach, prawo kwadratów z k = 2 i punkt Y w połowie AP. Każde dalsze przesunięcie wymaga decyzji użytkownika i opisu w artykule.
- Do testu należą pole odcinka paraboli, współczynnik 4/3, rekurencyjne wpisywanie trójkątów, reguła 1/4 oraz dowód wyczerpywania odcinka tą konstrukcją. Audytuj nowe rekordy pod kątem równoważnych sformułowań i podpowiedzi. Zachowaj identyfikatory źródeł. Przeszukanie obu oryginalnych plików TinyStories nie wykazało śladu rozwiązania w sprawdzanych wzorcach. Skan leksykalny mógł pominąć parafrazy.
- Po pilotażu można porównać rozmiary TinyStories w tym samym protokole. Pythia lub Qwen3 Base mogą służyć jako punkty odniesienia z szerszym pretreningiem. Raportuj najmniejszy skuteczny wariant spośród przetestowanych, przy określonym budżecie prób.
- Do artykułu przewidziano zbiór do douczenia, kod, ustawienia i wyniki. Wagi są opcjonalne. Karta TinyStories-33M deklaruje MIT. Zbiór oryginalnych opowiadań TinyStories ma osobną licencję CDLA-Sharing-1.0.

Źródła projektu — [TinyStories](https://arxiv.org/abs/2305.07759), [karta 33M](https://huggingface.co/roneneldan/TinyStories-33M), [oryginalny zbiór](https://huggingface.co/datasets/roneneldan/TinyStories), [Elementy](https://www.claymath.org/library/historical/euclid/index.html), [Kwadratura paraboli](https://abel.math.harvard.edu/archive/archimedes09/pdf/Heath_QP.pdf).
