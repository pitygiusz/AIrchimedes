# Trening Pythii na korpusie v2

`finetune_pythia_v2.py` jest oddzielnym trybem; stary skrypt na 100 rekordów
pozostaje bez zmian. Startuje z przypiętej bazowej Pythii-410M i sprawdza
manifest oraz SHA-256 wszystkich trzech plików korpusu. Do optymalizatora
trafia tylko 5000 rekordów treningowych, wyłącznie ich prompt i completion.
Walidacja (500 rekordów) służy wyłącznie do pomiaru straty bez gradientów.
Test jest czytany do kontroli integralności i rozdzielenia rodzin, ale jego
teksty nie trafiają do modelu. Pytanie o kwadraturę nie jest wykonywane.

## Uruchomienie

Z katalogu repozytorium:

```bash
source .venv/bin/activate
python finetune_pythia_v2.py --offline --check-only
python -u finetune_pythia_v2.py --offline --run-dir pythia-v2-run-01
```

Domyślnie: 3 epoki, float32, learning rate 2e-5, seed 42, mikro-batch 1,
akumulacja 4 mikro-batchy (efektywny batch 4), czyli 1250 aktualizacji na
epokę i 3750 łącznie. Strata mikro-batchy jest ważona liczbą tokenów odpowiedzi,
a nie uśredniana bez uwzględnienia różnej długości tekstów.
Postęp jest wypisywany co 25 aktualizacji. Po każdej epoce zapisywana jest
tokenowo ważona strata walidacyjna; **nie oznacza ona poprawności dowodów**.
Skrypt nie wybiera automatycznie najlepszego modelu i nie daje automatycznej
oceny matematycznej.

Nowy katalog nie może już istnieć. Aby zapisać checkpointy na innym dysku,
dodaj `--checkpoint-dir` z rzeczywistą ścieżką wybranego katalogu. Skrypt
utworzy w nim podkatalog o nazwie bieżącego przebiegu.

## Checkpointy i wznowienie

Domyślnie zapis co 250 aktualizacji i po każdej epoce. Pozostaje jeden
ostatni kompletny checkpoint; podczas jego zastępowania chwilowo istnieją dwa.
Przed startem wymagane jest około **9,6 GiB wolnego miejsca** na tym dysku.
Checkpoint zawiera wagi, AdamW, stan RNG, epokę, pozycję w deterministycznym
tasowaniu i historię. Łącznie zajmuje około 4,5 GiB, nie tylko 1,6 GB wag.

Wagi i stan optymalizatora są przenoszone na CPU małymi porcjami i zapisywane
w plikach safetensors. Pojedynczy duży tensor może przekroczyć nominalne
200 MB porcji. Nie powstaje jednocześnie pełna kopia stanu na CPU.
Nowy checkpoint jest publikowany dopiero po zakończeniu zapisu; dopiero wtedy
usuwany jest poprzedni. Błąd zapisu pozostawia poprzedni kompletny checkpoint.

Po przerwaniu:

```bash
python -u finetune_pythia_v2.py --offline --resume pythia-v2-run-01
```

Wznowienie korzysta z ostatniego kompletnego checkpointu, nie z samej historii
strat. Do 249 późniejszych aktualizacji może wymagać powtórzenia. Przed
pierwszym checkpointem nie ma jeszcze zapisanego stanu do wznowienia.
Przywracane są oryginalne ustawienia treningu; nie używaj resume do zmiany
learning rate lub liczby epok. Wymagany jest ten sam kod trenera, wersja
Transformers/PyTorch i typ urządzenia. Test CPU potwierdza identyczną następną
aktualizację z dropoutem, ale nie jest gwarancją bitowej deterministyczności
każdego backendu GPU.

`training.json` zawiera historię strat, `progress.json` bieżący postęp, a
`checkpoints/latest.json` wskazuje restartowalny checkpoint. Pliki wag
i indeks w nim są również zgodne z ładowaniem przez Transformers.

`--no-checkpoints` wyłącza zapis wag i możliwość wznowienia. Ten wariant
wymaga co najmniej 2 GiB wolnego miejsca na potrzeby pracy systemu i nie
chroni przed utratą postępu po zakończeniu procesu. Domyślne checkpointy
są rekomendowane po wcześniejszych błędach ENOSPC.

## Kontrola techniczna

```bash
python -m unittest -v test_pythia_v2
```

Testy używają małego losowego lokalnego modelu. Sprawdzają tokenowe ważenie
akumulacji gradientów, brak zmian wag podczas walidacji, odtworzenie następnej
aktualizacji po wznowieniu, odczyt shardów przez Transformers i zachowanie
poprzedniego checkpointu po błędzie zapisu. Nie są wynikami właściwej Pythii.
