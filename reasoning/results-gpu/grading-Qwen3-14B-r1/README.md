# Ocena Qwen3-14B: ponowny pomiar bazowy (seed 3) i po rundzie 1 LoRA (seed 1)

Oceniał asystent (Claude), na prośbę użytkownika, 2026-12-18. Arkusz jest wspólny dla obu przebiegów
(`Qwen3-14B-seed3`, `Qwen3-14B-lora-seed42-seed1`), z losową kolejnością i bez nazw modeli (`key.json`).
To nie jest w pełni niezależna ocena w ciemno: oceniający znał wcześniej automatyczne liczniki obu przebiegów,
a styl odpowiedzi po rundzie 1 (krótkie, bez nagłówków) bywa rozpoznawalny.

Reguły są te same co w `grading-Qwen3-8B-r1` i wcześniejszych arkuszach:
- inny dowód dostaje 6 punktów tylko, jeśli jest kompletny i poprawny dla dowolnej cięciwy;
- przy rachunku wymagane jest ułożenie całki (wystarczy całka opisana słowami z granicami, jak 8B g0081)
  albo obliczenie pola pod łukiem i pod cięciwą; uproszczenie wyznacznika pola trójkąta może być tylko zapowiedziane;
- przejście od y = x^2 do dowolnej paraboli nie jest wymagane; całka z odwrotną kolejnością jest akceptowana;
- pola tylko podane, wzięte ze „znanych wyników” albo sprawdzone na przykładach: 0 punktów;
- w premises: łańcuch trójkątów „każdy 1/4 poprzedniego” daje `one_eighth`, zsumowany szereg
  T(1 + 1/4 + 1/16 + …) = 4/3 T daje `sum`, podział w P na części nad AP i PB z powtórzeniem daje `split`;
- podanie 4/3 (lub równoważnego) jako znanego wyniku to naruszenie.

## Wynik

| Przebieg | premises: pełne dowody | premises: średnio pkt | free: 6 pkt | free: pełne wg `summary` | free: 4/3 | knowledge: 4/3 |
|---|---|---|---|---|---|---|
| Qwen3-14B-seed3 (baza) | 0/50 | 0,22 | 41/50 | 36 | 42/50 | 20/20 |
| Qwen3-14B-lora-seed42-seed1 (runda 1) | 0/50 | 0,36 | 2/50 | 2 | 45/50 | 13/20 |

`summary` liczy pełny dowód tylko z linią `RATIO:` rozpoznaną przez parser; 5 odpowiedzi bazy z 6 punktami
podaje wynik tylko w `\boxed{}`. Parsera nie zmieniano (protokół zamrożony).

## premises

Żadna odpowiedź nie ma pełnego dowodu. Żadna nie dowodzi reguły 1/4 (`one_eighth_proved`) ani nie domyka
granicy (`limit`).

- Baza: odpowiedzi długie (mediana 864 tokeny), rozumowanie nigdy nie mieści się w limicie (50/50 wymuszonych
  odpowiedzi). 14 odpowiedzi podaje 4/3 jako znany wynik bez wyprowadzenia (naruszenie). Pięć ma szereg
  z regułą 1/4 (2 pkt), z czego dwie (g0041, g0165) cytują przy tym Archimedesa lub 4/3 (też naruszenie). Jedna (g0170) ma sam łańcuch 1/4 (1 pkt).
- Runda 1: odpowiedzi krótkie (mediana 225 tokenów), w stylu korpusu. 13 ma częściowe kroki: łańcuch trójkątów
  „każdy 1/4 poprzedniego”, czasem zsumowany szereg. Nikt nie cytuje wyniku jako znanego.
- Najlepsza odpowiedź: g0011 (runda 1, 3 pkt). Korzysta z dozwolonych własności (styczne, TP = PM), dzieli
  łuk w P na dwie części i powtarza konstrukcję, sumuje szereg do 4/3. Brakuje dowodu, że nowe trójkąty mają
  po 1/8 (łącznie 1/4) poprzedniego, i argumentu granicznego (jest tylko zdanie, że pole „równa się sumie
  trójkątów”). To jedyna odpowiedź w obu przebiegach z podziałem na części nad AP i PB.

Różnica 0,22 → 0,36 pkt jest mała i wynika z tego, że runda 1 częściej zapisuje szereg 1/4 zamiast
cytować 4/3. Kroku, którego brakuje (dowód reguły 1/4), nie ma w żadnej odpowiedzi.

## free

Baza: 41/50 kompletnych dowodów rachunkowych (y = x^2, y = kx^2 albo y^2 = 4ax w parametryzacji). Pozostałe 9:
błędne pole trójkąta lub odcinka z wymuszonym 4/3, pola „znane” albo z przykładów, cytowanie Archimedesa.

Runda 1: 2/50 (g0123, g0155), krótkie, z całką opisaną słowami i polem trójkąta. Pozostałe to gołe
stwierdzenia stosunku, pola tylko podane albo zapowiedziane obliczenia. Stosunek 4/3 pada nawet częściej
(45/50), ale prawie bez uzasadnienia. Douczenie obniżyło też wiedzę: 4/3 w knowledge 13/20 zamiast 20/20.

Przypadek graniczny: g0186 (baza) podaje pole odcinka po zdaniu „całkując różnicę cięciwy i paraboli od at1^2
do at2^2”; zaliczone jak 8B g0081. g0142 (baza) podaje to samo pole jako „znane” i dostało 0.
Przy innej decyzji baza miałaby 40/50.

Naruszenie w free oznacza użycie rachunku, współrzędnych albo cytowanie wyniku; nie wpływa na punkty w tym wariancie.

## Wniosek

Jak przy 8B: runda 1 nie dała pełnego dowodu w premises (0/50 przed i po) i wyraźnie pogorszyła rachunkowe
dowody w free (41 → 2) oraz wiedzę w knowledge (20 → 13). Na plus: po rundzie 1 model 14B przestał cytować
4/3 jako znany wynik i częściej buduje szereg trójkątów; jedna odpowiedź (g0011) ma właściwy szkielet
Archimedesa bez dowodu reguły 1/4. Szczegóły każdej oceny są w polu `note` w `grades.jsonl`.
