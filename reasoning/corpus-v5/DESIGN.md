# Korpus v5: następny trójkąt w odcinku koła

Stan: projekt z 2026-12-19, **czeka na akceptację użytkownika**. Generatora jeszcze nie ma.
Służy jako źródło zadań do rundy 4 (ślady rozumowania Qwen3-14B, jak w rundzie 3b).

## Po co

Długi test po rundzie 3b (`results-gpu/long-Qwen3-14B-lora-circle2-seed42-seed1`, premises, 50 prób,
liczone automatycznie, bez oceny na ślepo) pokazał, że model przejął schemat dowodu:
ćwierć/szereg 1 + 1/4 + … w 37–42/50 odpowiedziach (baza: 10–14), współrzędne 8 (baza: 20).
Iloraz 1/4 jest jednak zawsze **założony** („przyjmijmy, że każdy kolejny obszar to 1/4”).
Krok 1/8 pojawia się raz. Brakuje punktu rubryki `one_eighth_proved`: wyprowadzenia, ile jest
nowy trójkąt w mniejszym odcinku w stosunku do poprzedniego.

v4 ćwiczyło na okręgu półcięciwy, odcinki średnicy i trójkąt większy od połowy odcinka.
Nie miało jednak kroku „trójkąt w mniejszym odcinku : trójkąt w dużym odcinku”. v5 dodaje ten
krok na okręgu, gdzie wynik zależy od odcinka i nigdy nie jest stały.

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
| train | `e_next_triangle` | trójkąt AQP : APB i oba nowe trójkąty razem : APB, krok po kroku |
| train | `e_generations` | dwa pokolenia trójkątów, suma wielokąta wpisanego : APB; każde pokolenie zabiera ponad połowę reszty (v4) |
| train | `f_square_law` | proporcja kwadratów (podobne trójkąty, XII.2), k ≠ 2 |
| train | `f_apex_line` | trójkąt czysty: wierzchołek na prostej równoległej do środkowej, stosunek pól z odcinków (k ≠ 4) |
| train | `restricted_*` (2) | `e_next_triangle`, `e_generations` z listą faktów i cytowaniem |
| validation | `v_third_step`, `v_larger_segment` | trzecie pokolenie; odcinek większy od półkola |
| test | `t_unequal`, `t_two_chords` | Q nie w środku łuku (podany punkt); dwa odcinki o wspólnym końcu |

Po 54 rekordy na rodzinę treningową (7 × 54 = 378), po 50 w walidacji i teście. Rundę 4
trenowałbym na v5 razem z danymi z rundy 3b (1149), żeby model nie zapomniał v4.

## Ograniczenia

- Ta sama słabość szablonów co w v3/v4: rodzina to jeden dowód z innymi liczbami i literami.
- Okrąg i parabola różnią się tym, że w kole proporcja zależy od odcinka. Model musi sam
  zauważyć, że w paraboli jest stała. Nie wiadomo, czy uogólni.
- Dowody przejrzy asystent; liczby sprawdzi test na dokładnych ułamkach.
