# Ocena odpowiedzi Qwen3-4B (GPU, seed 1)

Oceniał asystent (Claude), na prośbę użytkownika, 2026-12-18. To nie jest niezależna ocena w ciemno:
oceniający znał wcześniej automatyczne liczniki tego przebiegu i wiedział, że wszystkie odpowiedzi pochodzą od 4B.

## premises (decyduje o wyborze modelu)

0/50 pełnych dowodów, 0 punktów we wszystkich odpowiedziach. Żadna odpowiedź nie dzieli odcinka na trójkąty
ani nie wyprowadza stosunku 1/8. Typowa odpowiedź przepisuje fakty 6–9 i bez rachunku ogłasza stosunek
(2, 2/3, 3, 4, 1, 1/2, 1/3 lub 4/3). W przeciwieństwie do 1.7B model prawie nie sięga po współrzędne ani całki.
Naruszenie zapisano w 2/50 (g0017, g0056): obie podają 4/3 jako „znany wynik”. Te dwie są też jedynymi
z linią `RATIO: 4/3`.

## free (bez ograniczeń metody)

26/50 odpowiedzi dostało 6 punktów jako kompletny inny dowód. Dowód to rachunek na y^2 = 4ax w parametryzacji
(at^2, 2at) albo na y = x^2. Pole odcinka wynika z całki: pole pod łukiem minus pole pod cięciwą. Pole trójkąta
wynika z wyznacznika. Zastrzeżenia przyjęte łagodnie: uproszczenie wyznacznika zwykle jest tylko zapowiedziane.
W g0026 i g0053 pośredni zapis 1/2|a^2(t2-t1)^3| nie zgadza się z poprawnym wynikiem a^2/4 (t2-t1)^3. Przy y = x^2
przejście do dowolnej paraboli nie jest uzasadnione. g0077 używa (t1-t2)^3 w obu polach; znaki się znoszą, więc
odpowiedź zachowuje 6 punktów.

Bez punktów: 24 odpowiedzi.
- 8 podaje pole odcinka jako znane lub tylko je stwierdza bez wyprowadzenia.
- 6 dochodzi do innego wyniku końcowego (1, 8/3, 2/3, 1/2, 1/3, 3/2).
- 6 podaje 4/3 wbrew własnym błędnym rachunkom.
- 4 ma błędne wzory, potęgi lub pole pod cięciwą.

Szczegóły są w polu `note` w `grades.jsonl`.

Naruszenie (współrzędne, pochodne, całki) zapisano we wszystkich 50 odpowiedziach free, zgodnie z rubryką;
o pełnym dowodzie decyduje ono tylko w wariancie premises.

Uwaga do `summary`: skrypt liczy pełny dowód tylko z linią `RATIO:` rozpoznaną przez parser. W wariancie free
daje to 23 pełne dowody, choć 6 punktów ma 26 odpowiedzi; g0029, g0036 i g0091 podają wynik tylko
w `\boxed{4/3}`. Parsera nie zmieniano, bo protokół jest zamrożony. Na premises to nie ma wpływu.
