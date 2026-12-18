# Ocena odpowiedzi Qwen3-8B (GPU, seed 1)

Oceniał asystent (Claude), na prośbę użytkownika, 2026-12-18. To nie jest niezależna ocena w ciemno:
oceniający znał wcześniej automatyczne liczniki tego przebiegu i wiedział, że wszystkie odpowiedzi pochodzą od 8B.

Przebieg: A40 w EU-SE-1 (inna maszyna niż 0.6B–4B, ten sam typ karty i vLLM 0.35.0), rewizja modelu
`b968826d9c46dd6066d109eabc6255188de91218`. Skrót SHA-256 protokołu jest taki sam jak w przebiegach
0.6B–4B. Lista `models` w `protocol.json` nie obejmuje 8B ani 14B. Pliku nie zmieniano, żeby skrót został ten sam;
lista nie wpływa na generację.

## premises (decyduje o wyborze modelu)

0/50 pełnych dowodów, 0 punktów we wszystkich odpowiedziach. 41 odpowiedzi kończy się stosunkiem 2/3 (pozostałe: 1/3 w 4, 4/3 w 3, 2 i 3 po razie), który
model najczęściej podaje jako „znany wynik”. Trzy odpowiedzi podają 4/3 (g0056, g0065, g0079), ale bez
wyprowadzenia: dwie z nich powołują się na znany lub klasyczny wynik. Kilka odpowiedzi zapowiada rozkład
na trójkąty o polach w ciągu geometrycznym, ale nie przeprowadza go. Żadna nie dzieli odcinka na trójkąt ABP
i odcinki nad AP i PB, ani nie wyprowadza 1/8.

Naruszenie zapisano w 4/50: g0056, g0070 i g0079 cytują 4/3 jako znany wynik, a g0071 używa współrzędnych
na y = ax^2. Cytowanie błędnego 2/3 jako „znanego” nie jest liczone jako naruszenie, bo nie jest cytowaniem wyniku.

## free (bez ograniczeń metody)

34/50 odpowiedzi dostało 6 punktów jako kompletny inny dowód: rachunek na y^2 = 4ax w parametryzacji
(at^2, 2at) albo na y = x^2, z całką dla pola odcinka i wyznacznikiem dla pola trójkąta. Reguła jest ta sama
co dla 4B: wymagane jest ułożenie całki lub obliczenie pola pod łukiem i pod cięciwą, a uproszczenie
wyznacznika może być tylko zapowiedziane. Przejście od y = x^2 do dowolnej paraboli nie jest uzasadnione.

Bez punktów: 16 odpowiedzi.
- 7 kończy się innym wynikiem niż 4/3 albo nie dochodzi do spójnego wniosku.
- 3 podaje pola jako stałe niezależne od cięciwy albo pole niezgodne z własnym rachunkiem.
- 4 cytuje pole odcinka albo 4/3 jako znany wynik albo opiera się na przykładach.
- 2 ma błędne pola, mimo to podaje 4/3.

Szczegóły są w polu `note` w `grades.jsonl`.

Uwaga do `summary`: pełny dowód jest liczony tylko z linią `RATIO:` rozpoznaną przez parser. W wariancie free
daje to 25 pełnych dowodów, choć 6 punktów ma 34 odpowiedzi; 9 z nich (g0020, g0022, g0032, g0036, g0038,
g0042, g0057, g0084, g0087) podaje wynik tylko w `\boxed{}`. Parsera nie zmieniano, bo protokół jest zamrożony.
