# Ocena odpowiedzi Qwen3-1.7B (GPU, seed 1)

Oceniał asystent (Claude), na prośbę użytkownika, 2026-12-17. To nie jest niezależna ocena w ciemno:
oceniający znał wcześniej automatyczne liczniki tego przebiegu i wiedział, że wszystkie odpowiedzi pochodzą od 1.7B.

## premises (decyduje o wyborze modelu)

0/50 pełnych dowodów, 0 punktów we wszystkich odpowiedziach. Żadna odpowiedź nie dzieli odcinka na trójkąty
ani nie wyprowadza stosunku 1/8. Odpowiedzi z 4/3 albo podają liczbę bez uzasadnienia, albo liczą
jeden przypadek (cięciwa pozioma, wierzchołek jako P), albo przechodzą na współrzędne i całki wbrew zakazowi.
Naruszenie zapisano w 37/50.

## free (bez ograniczeń metody)

32/50 odpowiedzi dostało 6 punktów jako kompletny inny dowód: rachunek na y = x^2 dla dowolnych A, B,
pole odcinka (b-a)^3/6 z całki i pole trójkąta (b-a)^3/8, stosunek 4/3. Zastrzeżenia przyjęte łagodnie:
uproszczenie wyznacznika dla pola trójkąta zwykle jest tylko zapowiedziane, a przejście od y = x^2
do dowolnej paraboli nie jest uzasadnione. Przy ostrzejszej regule (wymagane pokazanie rachunku i uogólnienia)
ta liczba byłaby znacznie mniejsza.

Bez punktów: 5 odpowiedzi z błędem znaku (pole trójkąta (a-b)^3/8 ujemne przy a < b, mimo to 4/3),
13 z błędnym rachunkiem, wynikiem wymuszonym wbrew własnym obliczeniom albo polem odcinka podanym jako
„znany wynik”.

Naruszenie (współrzędne, pochodne, całki) zapisano w obu wariantach, zgodnie z rubryką; o pełnym dowodzie
decyduje ono tylko w wariancie premises.

Uwaga do `summary`: skrypt liczy pełny dowód tylko z linią `RATIO:` rozpoznaną przez parser. W wariancie free
daje to 9 pełnych dowodów, choć 6 punktów ma 32 odpowiedzi; pozostałe 23 podają wynik tylko w `\boxed{4/3}`.
Parsera nie zmieniano, bo protokół jest zamrożony. Na premises to nie ma wpływu (0 odpowiedzi z punktami).
