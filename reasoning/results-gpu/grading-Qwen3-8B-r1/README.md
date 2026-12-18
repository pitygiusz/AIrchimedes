# Ocena Qwen3-8B: ponowny pomiar bazowy (seed 3) i po rundzie 1 LoRA (seed 1)

Oceniał asystent (Claude), na prośbę użytkownika, 2026-12-18. Arkusz jest wspólny dla obu przebiegów
(`Qwen3-8B-seed3`, `Qwen3-8B-lora-seed42-seed1`), z losową kolejnością i bez nazw modeli (`key.json`).
To nie jest w pełni niezależna ocena w ciemno: oceniający znał wcześniej automatyczne liczniki obu przebiegów,
a styl odpowiedzi po rundzie 1 (krótkie, bez nagłówków) bywa rozpoznawalny.

Reguły są te same co w `grading-Qwen3-8B`, `grading-Qwen3-4B` i `grading-Qwen3-14B`:
- inny dowód dostaje 6 punktów tylko, jeśli jest kompletny i poprawny dla dowolnej cięciwy;
- przy rachunku wymagane jest ułożenie całki albo obliczenie pola pod łukiem i pod cięciwą; uproszczenie
  wyznacznika pola trójkąta może być tylko zapowiedziane;
- przejście od y = x^2 do dowolnej paraboli nie jest wymagane;
- całka z odwrotną kolejnością (krzywa minus cięciwa) z dodatnim wynikiem jest akceptowana, jak wcześniej;
- pola tylko podane, wzięte ze „znanych wyników” albo sprawdzone na przykładach: 0 punktów.

## Wynik

| Przebieg | premises: pełne dowody | premises: średnio pkt | free: 6 pkt | free: pełne wg `summary` | free: 4/3 | knowledge: 4/3 |
|---|---|---|---|---|---|---|
| Qwen3-8B-seed3 (baza) | 0/50 | 0 | 30/50 | 22 | 36/50 | 20/20 |
| Qwen3-8B-lora-seed42-seed1 (runda 1) | 0/50 | 0 | 2/50 | 2 | 14/50 | 12/20 |

`summary` liczy pełny dowód tylko z linią `RATIO:` rozpoznaną przez parser; 8 odpowiedzi bazy z 6 punktami
podaje wynik tylko w `\boxed{}`. Parsera nie zmieniano (protokół zamrożony).

## premises

Żadna odpowiedź w obu przebiegach nie dzieli odcinka na trójkąt ABP i odcinki nad AP i PB (sprawdzone
przeszukaniem wszystkich 100 odpowiedzi pod kątem cięciw AP, PB i mniejszych odcinków; kandydatów
z wyczerpywaniem, szeregiem, 1/4, 4/3 i „powtarzaniem” przeczytano w całości). 0 punktów we wszystkich.

- Baza: odpowiedzi długie (mediana 912 tokenów), najczęściej 2/3 jako „znany wynik”. Jedna (g0159) podaje 4/3
  jako znaną własność bez wyprowadzenia: zapisana jako naruszenie.
- Runda 1: odpowiedzi krótkie, w stylu korpusu; wiele to sama linia `RATIO:`. Kilka próbuje wyczerpywania lub
  dzielenia na połowy (g0133, g0164, g0167, g0173, g0199), ale dzieli cięciwę AB w punkcie V zamiast budować
  trójkąty nad AP i PB, a stosunki 1/3, 1/2, 2/3 są wymuszone. To potwierdza automatyczny przegląd: runda 1
  zmieniła styl, nie dała poprawnego rozumowania.

## free

Baza: 30/50 kompletnych dowodów rachunkowych (y = x^2 albo y^2 = 4ax w parametryzacji). Pozostałe 20:
inny wynik niż 4/3, pola tylko podane lub z przykładów, błędne pole trójkąta z wymuszonym 4/3.

Runda 1: 2/50 (g0079, g0081), krótkie, ale z ułożoną całką i polem trójkąta. Większość odpowiedzi to
gołe stwierdzenia stosunku albo inny wynik (2/3, 1/3, 1/2). Douczenie obniżyło też wiedzę: 4/3 w knowledge
12/20 zamiast 20/20.

Przypadek graniczny: g0146 (baza) całkuje górną gałąź y = 2√(ax), co nie obejmuje cięciw przecinających oś;
oceniony na 0 jako dowód nie dla dowolnej cięciwy. Przy innej decyzji baza miałaby 31/50.

Naruszenie w free oznacza użycie rachunku, współrzędnych albo cytowanie wyniku; nie wpływa na punkty w tym wariancie.

## Wniosek

Runda 1 nie dała ani jednego pełnego dowodu w premises (0/50 przed i po) i wyraźnie pogorszyła model w
wariantach free i knowledge. Szczegóły każdej oceny są w polu `note` w `grades.jsonl`.
