# Korpus v4

Okrąg i Euklides XII.2: ten sam łańcuch kroków co w pytaniu premises, na figurze znanej przed
Archimedesem. Projekt, decyzja o granicy przecieku i ograniczenia: `DESIGN.md`.
Generator: `build_v4.py` (deterministyczny, ziarno 42). Testy:
`python3 -m unittest reasoning/test_corpus_v4.py`.

| Podział | Rekordy | Rodziny |
|---|---:|---|
| train | 540 | 10 rodzin po 54 (A: 2, B: 2, C: 2, D: 1, E z listą faktów: 3) |
| validation | 100 | `v_diameter`, `v_semicircles` |
| test | 100 | `t_trapezoid`, `t_ring` |

Mediana odpowiedzi w treningu: 212 słów (zakres 117–316).

## Kontrole (wszystkie przechodzą)

- zakazane terminy v3 bez „XII.2”, plus „parabola”, „parabolic”; dodatkowo w testach „pyramid”,
  „prism”, „quarter”, „eighth”, „archimedes”: 0 trafień; zdania pytań protokołu i zadań
  diagnostycznych: 0 trafień;
- deklaracje liczbowe przeliczone na dokładnych ułamkach; żaden stosunek ani jego odwrotność
  nie jest zakazaną wartością;
- w każdej rodzinie z cięciwami półcięciwa do kwadratu równa się iloczynowi odcinków średnicy;
- w rodzinach z listą faktów cytowane są dokładnie fakty z listy;
- dowody XII.2 mają oba przypadki i zakończenie „neither less nor greater”;
- unikalne identyfikatory i pytania, rodziny rozłączne między podziałami, pliki zgodne z
  `manifest.json`, generator odtwarza pliki bajt w bajt.

Tylko `prompt` i `completion` mogą trafić do modelu; walidacja i test nigdy do optymalizatora.
W rundzie 3 korpus nie jest uczony wprost: rekordy treningowe są zadaniami, do których model
pisze własne rozumowania (`traces.py tasks --recipe round3`).
