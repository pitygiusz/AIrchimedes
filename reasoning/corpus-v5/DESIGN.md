# Korpus v5: następny trójkąt w odcinku koła

Stan: projekt z 2026-12-19, poprawiony tego samego dnia po ocenie w ciemno rundy 3b
(`results-gpu/grading-long-14B`) i rundy 2 (`results-gpu/grading-Qwen3-8B-r2`). Generator zbudowany
(`build_v5.py`, testy `test_corpus_v5.py`); odstępstwa od projektu w sekcji „Co zbudowano”,
rozszerzenie do 13 rodzin w sekcji „Rozszerzenie po przeglądzie wyników”.
Służy jako źródło zadań do rundy 4 (ślady rozumowania Qwen3-14B, jak w rundzie 3b). Plan eksperymentu:
`FINETUNE.md`, sekcja „Runda 4”.

## Po co

Ocena w ciemno 160 odpowiedzi rundy 3b pokazała, czego model się nauczył, a czego nie:
- **Nauczył się kształtu odpowiedzi.** W premises 18/50 odpowiedzi kończy na 4/3 bez cytowania (baza 3/50),
  ale przez zapis szeregu T(1 + 1/4 + …) z założonym ilorazem albo krojenie odcinka cięciwami
  równoległymi; żadna nie dzieli odcinka w P, więc 0 punktów. Automatyczne liczniki („szereg w 37–42/50”)
  mierzyły właśnie ten kształt, nie dowód.
- **Reguły 1/8 nie wyprowadził nikt** (0/160, wcześniej 0/80 na drabince bazy). To główna luka.
- **Granica:** pierwszy raz w projekcie (1/20 na L4), na wzór XII.2 z v4.
- **Dwa uporczywe błędy**, obecne już w bazie i w rundzie 2:
  1. odejmowanie zamiast dodawania („odcinek = trójkąt − mniejsze odcinki”, wynik 2/3) w ok. połowie L2/L3;
  2. nadpisywanie własnego wyniku „oczekiwaną” wartością: 12 poprawnych sum 4/3 zamienionych na inną
     wartość w 3b, a w rundzie 2 kilka rachunków (0, 1/2, 1/3, 1) zamienionych na „znane” 2/3.

v4 ćwiczyło na okręgu półcięciwy, odcinki średnicy i trójkąt większy od połowy odcinka. Nie miało kroku
„trójkąt w mniejszym odcinku : trójkąt w dużym odcinku” ani ćwiczeń na oba błędy. v5 dodaje ten krok
na okręgu, gdzie wynik zależy od odcinka i nigdy nie jest stały, oraz dwie rodziny na błędy.

| Krok u Archimedesa (parabola) | Odpowiednik w v5 (okrąg) |
|---|---|
| Q: punkt łuku AP ze styczną równoległą do AP | Q: środek łuku AP (średnica przez Q jest prostopadła do AP i ją połowi) |
| fakt 8 daje strzałkę QY nad AP równą PV/4 | strzałka QY z promienia i półcięciwy (III.3, kwadrat półcięciwy = iloczyn odcinków średnicy, I.47) |
| trójkąt AQP : APB = QY·AP : PV·AB = 1/8 | ten sam rachunek pól, wynik zależny od odcinka |
| dwa nowe trójkąty razem: 1/4; kolejne pokolenia | dwa razy więcej trójkątów w każdym pokoleniu, suma skończona |

## Granica przecieku (do decyzji)

Zostaje wszystko z v4: brak słowa „parabola”, zakazane terminy, zakaz wartości 1/4, 3/4, 1/8, 3/8,
4/3, 4, 8, 1/16, 16 i ich odwrotności w każdym stosunku, piramidy wyłączone.

Nowe ryzyko: v5 to konstrukcja z twierdzeń 19–21 przeniesiona na okrąg. Model zobaczy całą drogę
(nowy trójkąt → strzałka → stosunek pól), a do samodzielnego wykonania zostanie mu:
- zauważenie, że na paraboli fakt 8 daje strzałkę dokładnie 1/4 (dzięki faktom 6 i 2),
- wniosek 1/8, stała proporcja w każdym pokoleniu i suma nieskończonego szeregu,
- przejście graniczne (już ćwiczone w v4).

To kolejny krok w stronę słabszej wersji „odkrycia”, opisanej w v4. Dodatkowe zabezpieczenia:
1. **Bez płytkich odcinków.** Dla bardzo płaskiego łuku okrąg wygląda jak parabola i stosunek
   dąży do 1/8. Generator przyjmuje tylko konfiguracje ze stosunkiem nowego trójkąta do starego
   ≥ 0,17 (zwykle 0,17–0,9). Model nie zobaczy więc liczb bliskich 0,125.
2. **Bez lematu ogólnego.** Wzór „trójkąt AQP : APB = QY : 2·PV” ma być liczony w każdym
   zadaniu z konkretnych długości, a nie podawany jako twierdzenie o dowolnej krzywej. Zadań
   z abstrakcyjną krzywą typu „QV : QW = VA² : WD²” nie ma. To byłaby parabola pod inną nazwą.
3. **Proporcja kwadratów bez dwójki.** Ćwiczenia „x : y = u² : v², u = k·v ⇒ x = k²·y”
   używają k ≠ 2, bo k = 2 daje parabolową czwórkę.

## Rodziny (projekt)

Liczby są wymierne dzięki parametryzacji tan(θ/8) = p/q: wtedy wszystkie półcięciwy, strzałki
i cięciwy są wymierne, a promień skaluje się do liczb całkowitych.

| Podział | Rodzina | Co ćwiczy |
|---|---|---|
| train | `e_sagitta` | strzałka cięciwy i strzałka cięciwy do środka łuku, z dowodem |
| train | `e_next_triangle` | trójkąt AQP : APB i oba nowe trójkąty razem : APB, krok po kroku: stosunek długości (strzałek) → stosunek pól przy połowie podstawy; odpowiednik `one_eighth_proved` |
| train | `e_generations` | dwa pokolenia trójkątów, suma wielokąta wpisanego : APB; każde pokolenie zabiera ponad połowę reszty (v4) |
| train | `f_compose` | **nowa, na błąd 1:** bilans pól „całość = trójkąt + nowe trójkąty + reszta”, każde pokolenie *dodaje*; równanie na całość przy stałym ilorazie q (q ≠ 1/4, 1/8 i ich krewne) rozwiązane dla skończonej sumy i reszty (IX.35) |
| train | `f_check_claim` | **nowa, na błąd 2:** w poleceniu podana błędna „znana” wartość (np. czyjeś twierdzenie); rachunek ją obala i odpowiedź zostaje przy wyniku rachunku, z jednym zdaniem, skąd różnica |
| train | `f_square_law` | proporcja kwadratów (podobne trójkąty, XII.2), k ≠ 2 |
| train | `f_apex_line` | trójkąt czysty: wierzchołek na prostej równoległej do środkowej, stosunek pól z odcinków (k ≠ 4) |
| train | `restricted_*` (2) | `e_next_triangle`, `e_generations` z listą faktów i cytowaniem |
| validation | `v_third_step`, `v_larger_segment` (zbudowano: `v_from_chord`, `v_larger_segment`) | trzecie pokolenie; odcinek większy od półkola |
| test | `t_unequal`, `t_two_chords` (zbudowano: `t_two_circles`, `t_apex_general`) | Q nie w środku łuku (podany punkt); dwa odcinki o wspólnym końcu |

Wartości w `f_check_claim` (fałszywe „znane” liczby) nie mogą być 4/3, 2/3 ani żadną z zakazanych;
rodzina uczy zaufania do rachunku, nie podpowiada wyniku.

Po 54 rekordy na rodzinę treningową (9 × 54 = 486), po 50 w walidacji i teście. Rundę 4
trenowałbym na v5 razem z danymi z rundy 3b (1149), żeby model nie zapomniał v4.

## Co zbudowano (odstępstwa od projektu)

- Liczby: zamiast tan(θ/8) trójki pitagorejskie (a, b, c), cos AOQ = a/c, R = c²k. Wszystkie długości
  całkowite. Trójka 119-120-169 odpadła (liczby w dowodach rzędu 10¹¹); zostały 3-4-5, 20-21-29,
  48-55-73, 65-72-97 z wagami i limitem k, największa liczba w dowodzie ok. 2·10⁸.
- W treningu tylko odcinki, w których następny trójkąt ma iloraz r ≥ 0,17 (z dala od 1/8 i 1/4).
  Drugie pokolenie w kole ma iloraz zawsze < 0,15, więc `e_generations` liczy na liczbach tylko
  pierwsze pokolenie, a o dalszych mówi ogólnie (każde zabiera ponad połowę reszty).
- `f_compose` daje granice 1 + 2r < odcinek : APB < 1 + 4r (dodawanie, nie odejmowanie);
  `f_check_claim` ma cztery rodzaje fałszywych twierdzeń (wysokości, połowy cięciw, połowa łuku, odejmowanie).
- Walidacja: `v_from_chord`, `v_larger_segment`; test: `t_two_circles`, `t_apex_general`
  (po 100 rekordów zamiast 50).
- Pierwsza wersja: train 486, validation 100, test 100.

## Rozszerzenie po przeglądzie wyników (2026-12-19, decyzja użytkownika)

Ponowny przegląd ocen rundy 3b i drabinki pokazał cztery luki, których pierwsza wersja nie ćwiczyła:
podział w P bez podpowiedzi (0/50), wyprowadzenie 1/8 z faktu 8 (0/240), argument graniczny (1/160)
i liczenie pokoleń (iloraz 2r, stąd błędne 5/7 i 9/7). Dodano:

| Rodzina | Co ćwiczy |
|---|---|
| `f_open_split` | pytanie jak w teście, na kole: P przez styczną, bez podanej konstrukcji; dowód sam dzieli odcinek w P, wybiera następne trójkąty, daje granice i mówi, jak je zbliżyć |
| `f_route`, `restricted_f_route` | konstrukcja Archimedesa z podpowiedzi L3 na kole: Y na AP z PY : YA ≠ 1 : 1, prosta przez Y równoległa do średnicy daje Q, QW równoległe do AB; WQ z podobnych trójkątów, PW z promienia, QY = PZ − PW, AQP : APB = QY : 2PV |
| `f_finish` | obszar z cięciwą i wypukłym łukiem (nie koło), dany stały iloraz r: trójkąt > połowa z równoległoboku, 2ⁿ trójkątów w kroku n, szereg o ilorazie 2r, podwójna sprzeczność |
| `f_route_letters` | droga z `f_route` w literach (PV = h, VA = a, „dla każdej figury”) na figurze, w której odległości od P rosną jak sześciany lub czwarte potęgi półcięciw (nigdy kwadraty); Y dzieli PA w stosunku ≠ 1 : 1; wynik (t − t^e)/2 nie zależy od h i a. Ćwiczy rachunek w literach, którego test wymaga, a liczby v5 nie dają |
| `f_check_claim`, rodzaj `similar` | fałszywe podobieństwo trójkątów (najczęstszy fałszywy „dowód” 1/8), z podwójną wagą |

Zmiany w starych rodzinach: dowód „trójkąt > połowa odcinka” z prostokąta na cięciwie i stycznej
(fakty `tangent`, `within`, `parallels`) zamiast gotowego faktu; w ok. 40% zadań o kole P i Q są nazwane
przez styczne jak w teście, a dowód zaczyna od pokazania, że to środki łuków.

Granica przecieku przesunięta świadomie (decyzja użytkownika): `f_route` pokazuje drogę z L3 na innej
krzywej, a `f_finish` cały szkielet wyczerpywania z dowolnym stałym ilorazem. Do samodzielnego wykonania
zostają: przeniesienie na parabolę (fakt 8 zamiast prawa koła, Y w połowie AP), wniosek 1/8 i suma 4/3.
Zabezpieczenia:
- `f_route`: 9 konfiguracji z całkowitymi długościami; stosunek różni się o co najmniej 15% od t(1 − t)/2,
  czyli od wartości, jaką dałaby krzywa z faktem 8; Y nigdy w połowie. Stosunki wynoszą 0,144–0,174,
  czyli bliżej 1/8 niż reszta v5 (≥ 0,17).
- `f_finish`: r ≤ 1/4, r poza przedziałem (1/10, 1/6), żaden z r, 2r, 1/(1 − 2r), 2r/(1 − 2r) nie jest
  wartością zakazaną, wynik nigdy nie jest błędną odpowiedzią z ocen (5/7, 9/7, 4/5, 2/3, 2); bez słów
  „parabola”, „curve”, „axis”.
- `f_route_letters` (dodane po drugim przeglądzie, decyzja użytkownika): granica przecieku jeszcze bliżej testu;
  w teście zostaje podstawienie potęgi 2 i połowy (t = 1/2), wniosek 1/8 i suma.
- Wynik: train 594 (wariant A: 8 rodzin na luki po 54, 6 rodzin powtarzających v4 po 27: `e_sagitta`,
  `e_next_triangle`, `f_square_law`, `f_apex_line`, `restricted_e_next_triangle`, `restricted_e_generations`),
  validation 100, test 100; 16 testów (m.in. `f_route` na dokładnych
  współrzędnych, granice `f_open_split` zawierają prawdziwe pole odcinka, wzór szeregu w `f_finish`, `f_route_letters` na wzorcowej figurze y = h (x/a)^e).

## Ograniczenia

- Ta sama słabość szablonów co w v3/v4: rodzina to jeden dowód z innymi liczbami i literami.
- Okrąg i parabola różnią się tym, że w kole proporcja zależy od odcinka. Model musi sam
  zauważyć, że w paraboli jest stała. Nie wiadomo, czy uogólni.
- Dowody przejrzy asystent; liczby sprawdzi test na dokładnych ułamkach.
