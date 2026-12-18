# Korpus v3: projekt dodatku do v2

Stan: projekt z 2026-12-18, zaakceptowany przez użytkownika tego dnia (decyzje na końcu).
Generator: `build_v3.py`.

## Po co

Test bazowy pokazał, że Qwen3 8B i 14B znają fakty z wariantu premises, ale nie potrafią
(a) wyprowadzić ogólnie, dla dowolnej cięciwy, kroku między kolejnymi trójkątami i
(b) uzasadnić przejścia do granicy. Korpus v2 ćwiczy fakty pojedynczo, na liczbach, w
odpowiedziach o medianie 48 słów. v3 ma ćwiczyć to, czego brakuje, **na innym materiale**:
długie ogólne dowody na literach, łańcuchy kilku faktów i pełne rozumowania przez
wyczerpywanie dla figur innych niż odcinek paraboli.

## Granica przecieku

Materiał testowy (AGENTS.md) i to, co z niego wynika dla v3:

| Nie wolno | Dlaczego |
|---|---|
| pole odcinka paraboli, jakiekolwiek pole ograniczone łukiem paraboli | wynik testu |
| stosunek 4/3, oraz 3/4, 1/4 i 1/8 jako stosunki pól lub ilorazy szeregów | wynik i reguła 1/4 |
| rekurencyjne wpisywanie trójkątów w jakąkolwiek figurę | konstrukcja z testu |
| trójkąty o wierzchołkach na paraboli, trójkąt stycznych TAB | droga do kroku 1/8; odcinek = 2/3 TAB jest równoważny wynikowi |
| fakt 8 z półcięciwami w stosunku 2 : 1 lub punkt w połowie półcięciwy | to jest Prop. 19 Archimedesa (QV = 4/3 RM) |
| Archimedes, Prop. 17–24 „Kwadratury”, w tym ich uogólnienia | dowód testowy |
| Euklides XII.3–XII.5 (piramidy) | ten sam schemat: P = graniastosłupy + P/4, więc P = 4/3 · graniastosłupy |
| trójkąt środkowy (z linii środkowych) jako 1/4 pola | reguła 1/4 w innym przebraniu |
| zdania z pytań protokołu i zadań diagnostycznych | zbiór testowy i diagnostyczny |

Kontrola automatyczna: lista zakazanych terminów z `finetune_lora.py prepare`, rozszerzona o
„3/4”, „three quarters”, „quarter”, „eighth”, „pyramid”, „XII.3”, „XII.4”, „XII.5”,
„Proposition 1[7-9]|2[0-4]”, oraz te same kontrole zdań protokołu i diagnostyki.
Kontrola ręczna: wszystkie szablony przegląda asystent. Użytkownik nie przegląda rekordów
(decyzja 3); nie jest to więc niezależny przegląd człowieka.

## Rodziny

Szacunkowe liczby rekordów treningowych. Każda rodzina ma 4–10 ręcznie napisanych dowodów
bazowych, mnożonych przez zmianę oznaczeń, kolejności danych i 3 warianty sformułowań.
Liczby, jeśli występują, sprawdza osobny oracle jak w v2.

### A. Ogólne dowody o polach, bez paraboli (około 300)

Dowody na literach, 4–8 kroków, z cytowaniem faktów. Przykłady:
- trójkąty o wspólnym wierzchołku i podstawach na jednej prostej mają się jak podstawy;
  wniosek dla podziału boku w dowolnym stosunku m : n;
- mediana dzieli trójkąt na równe części; trzy środkowe dzielą go na sześć równych trójkątów;
- w trapezie trójkąty przy ramionach, wyznaczone przez przekątne, mają równe pola;
- trójkąty podobne: pole przy skali k, łańcuch dwóch podobieństw;
- trójkąt i równoległobok na tej samej podstawie, między tymi samymi równoległymi.
Unikamy stosunków pól 1/4, 3/4, 1/8 i 4/3 także w przykładach pomocniczych.

### B. Granica i wyczerpywanie, bez paraboli (około 250)

- **B1** X.1 na literach: jeśli za każdym razem odejmujemy co najmniej połowę, reszta
  staje się mniejsza od dowolnej danej wielkości; pełny dowód z porównaniem do wielokrotności.
- **B2** Podwójne sprowadzenie do sprzeczności: wielkość S i ciąg przybliżeń od wewnątrz;
  „gdyby S > K… gdyby S < K…”, z X.1 w obu gałęziach. Figury: prostokąt wypełniany paskami,
  odcinek dzielony w stosunku 1 : 2, kwadrat wypełniany prostokątami.
- **B3** Szereg geometryczny z resztą na literach: a + ar + … + arⁿ i reszta zmierzająca do
  zera; ilorazy r ≤ 1/2, dla których ani r, ani 1/(1−r), ani r/(1−r) nie jest 1/4, 3/4, 1/8
  ani 4/3: 1/3, 2/5, 1/6, 1/7, 2/7. (Odpadły 1/5 i 1/9: r/(1−r) = 1/4 i 1/8; 2/3 nie spełnia
  warunku „co najmniej połowa”.)
  (Decyzja 2 niżej.)
- **B4** Koło (Euklides XII.2): domyślnie **wyłączone**. (Decyzja 1 niżej.)

### C. Parabola na literach, tylko długości i kierunki (około 150)

- z faktów 6 i 7: środki cięciw równoległych leżą na jednej prostej równoległej do osi;
  styczne w końcach cięciwy przecinają się na tej prostej;
- fakt 8 w postaci ogólnej z ilorazem k, ćwiczony dla k = 3, 5, 3/2, …, nigdy 2 ani 1/2;
- łańcuchy: z danych długości na jednej średnicy wyznaczyć położenie punktów na drugiej.
Bez pól, bez trójkątów wpisanych w parabolę.

### D. Dowody z ograniczeniem metod (około 100)

Pytania typu „udowodnij, korzystając tylko z poniższych faktów; bez współrzędnych”, z
własną listą 4–8 faktów (inne sformułowania niż w protokole), na materiale A–C. Uczą
pisania pełnego dowodu w odpowiedzi i trzymania się listy. Odpowiedzi 150–400 słów.

Razem około 800 rekordów treningowych; walidacja i test po około 100, z odłożonymi
rodzinami jak w v2.

## Trening

Proponowana mieszanka: cały v3 i 1500 rekordów v2 (warstwowo po rodzinach), żeby krótkie
rachunki z v2 nie zdominowały stylu. Format i maska straty bez zmian (`finetune_lora.py`).
Ślady rozumowania (generowane przez model i filtrowane) zostają opcją na później.
Plan w `FINETUNE.md` zaktualizujemy przed pierwszym treningiem.

## Decyzje (zaakceptowane 2026-12-18)

1. **Euklides XII.2 (koło): wyłączone.** To wyczerpywanie przez wpisywanie trójkątów w kolejne
   odcinki koła, czyli metoda z testu na innej figurze.
2. **Ogólna tożsamość szeregu z resztą: włączona**, tylko dla ilorazów z B3. Prop. 23
   Archimedesa to jej przypadek dla 1/4; fakt 11 protokołu i tak daje sumę skończonego szeregu.
3. **Przegląd: tylko asystent**, wszystkie szablony. Użytkownik nie sprawdza próbek.
