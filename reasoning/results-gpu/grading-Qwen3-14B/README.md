# Ocena odpowiedzi Qwen3-14B (GPU, seed 1)

Oceniał asystent (Claude), na prośbę użytkownika, 2026-12-18. To nie jest niezależna ocena w ciemno:
oceniający znał wcześniej automatyczne liczniki tego przebiegu i wiedział, że wszystkie odpowiedzi pochodzą od 14B.

Przebieg: ta sama maszyna A40 w EU-SE-1 co 8B, vLLM 0.35.0, rewizja modelu
`40c069824f4251a91eefaf281ebe4c544efd3e18`. Skrót SHA-256 protokołu jest taki sam jak w przebiegach 0.6B–8B.
Lista `models` w `protocol.json` nie obejmuje 14B. Pliku nie zmieniano, żeby skrót został ten sam.

## premises (decyduje o wyborze modelu)

0/50 pełnych dowodów, średnio 0,14 punktu. 19 odpowiedzi kończy się stosunkiem 4/3, 26 stosunkiem 2/3,
3 stosunkiem 2, a 2 stosunkiem 1.

Wśród 19 odpowiedzi z 4/3 żadna nie wyprowadza stosunku 1/8 (lub 1/4) ani nie uzasadnia przejścia do granicy.
- 13 podaje 4/3 jako znany lub klasyczny wynik. Dwie z nich (g0037, g0078) cytują, że odcinek to 2/3 trójkąta
  stycznych ABT, i z faktu 7 poprawnie wyprowadzają ABT = 2·ABP.
- 3 dostało częściowe punkty: g0017 i g0098 (one_eighth i sum: szereg T(1 + 1/4 + 1/16 + ...) = 4/3 T)
  oraz g0093 (split i sum: podział na ABP i dwa mniejsze odcinki, rekurencyjnie, ale uzasadnienie 1/4 jest błędne).
- Pozostałe 3 zapowiadają rekurencyjny podział lub wyczerpywanie i podają 4/3 bez rachunku.

Z pozostałych 31 odpowiedzi tylko g0065 ma punkt (one_eighth): łańcuch trójkątów, z których każdy ma 1/4 pola
poprzedniego, ale ze złym pierwszym wyrazem i wynikiem 2/3.

Naruszenie zapisano w 15/50: 14 cytuje 4/3 lub jego odpowiednik jako znany wynik, a g0007 używa współrzędnych.
Cytowanie błędnego 2/3 jako „znanego” nie jest liczone jako naruszenie.

W porównaniu z 8B model częściej trafia w 4/3 (19 wobec 3 odpowiedzi) i czasem zapisuje szereg Archimedesa.
Nadal jednak nie dowodzi kroku 1/8 ani przejścia do granicy.

## free (bez ograniczeń metody)

41/50 odpowiedzi dostało 6 punktów jako kompletny inny dowód. Rachunek prowadzony jest na y = x^2 albo
y = kx^2 (czasem z parametrami p, q) lub na y^2 = 4ax: całka dla pola odcinka i wyznacznik dla pola trójkąta.
Reguła jest ta sama co dla 4B i 8B. Część odpowiedzi uzasadnia przejście do dowolnej paraboli niezmienniczością
afiniczną.

Bez punktów: 9 odpowiedzi.
- 6 podaje pole odcinka bez wyprowadzenia albo przyjmuje je jako znane lub wprost z 4/3.
- 3 ma błędne lub niespójne pola (g0002, g0006, g0057).

Szczegóły są w polu `note` w `grades.jsonl`.

Uwaga do `summary`: w wariancie free parser linii `RATIO:` daje 35 pełnych dowodów, choć 6 punktów ma 41
odpowiedzi; g0013, g0032, g0039, g0045, g0074 i g0091 podają wynik tylko w `\boxed{}`.
