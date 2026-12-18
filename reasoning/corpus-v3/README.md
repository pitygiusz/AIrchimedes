# Korpus v3

Dodatek do korpusu v2 z ogólnymi, wieloetapowymi dowodami. Projekt i granica przecieku:
`DESIGN.md`. Generator: `build_v3.py` (deterministyczny, ziarno 42). Testy:
`python3 -m unittest reasoning/test_corpus_v3.py`.

| Podział | Rekordy | Rodziny | Tokeny Qwen3 (cele) | Najdłuższy |
|---|---:|---|---:|---:|
| train | 810 | 15 rodzin po 54 rekordy (A: 5, B: 3, C: 3, D: 4) | 264 060 (177 008) | 661 |
| validation | 100 | `a_trapezoid`, `c_converse` | 17 721 (11 428) | 191 |
| test | 100 | `b_staircase`, `c_chain` | 31 495 (21 768) | 417 |

Mediana odpowiedzi w treningu: 127 słów (v2: 48), zakres 88–245.

Rodziny treningowe: podział boku m : n, sześć trójkątów z median, trójkąt i równoległobok,
łańcuch podobieństw, cewiana z punktem podziału (A); dowód X.1, pełne wyczerpywanie z
szeregiem o ilorazie 1/3, 2/5, 1/6, 1/7 lub 2/7, tożsamość szeregu z resztą (B); środki
cięciw równoległych, przecięcie stycznych na średnicy, kwadraty półcięciw (C); cztery z nich
z numerowaną listą faktów i cytowaniem (D).

## Kontrole (wszystkie przechodzą)

- zakazane terminy z `finetune_lora.py` i z `DESIGN.md`, wzorce Prop. 17–24, zdania pytań
  protokołu i zadań diagnostycznych: 0 trafień;
- rodziny paraboli bez słów „area” i „triangle”, pozostałe bez „parabola”;
- 914 deklaracji liczbowych przeliczonych na dokładnych ułamkach; żaden stosunek nie jest
  1/4, 3/4, 1/8, 3/8, 4/3, 4, 8, 1/16 ani 16 (długości i sumy mogą przyjmować dowolne wartości);
- w rodzinie D cytowane są dokładnie fakty z listy;
- unikalne identyfikatory i pytania, rodziny rozłączne między podziałami, pliki zgodne z
  `manifest.json`, generator odtwarza pliki bajt w bajt.

## Ograniczenia

- To szablony: każda rodzina to jeden dowód z losowymi oznaczeniami, liczbami i trzema
  zakończeniami pytania. Nie są to 810 niezależnych dowodów.
- Dowody nie są formalnie weryfikowane. Szablony przejrzał asystent; człowiek ich nie
  sprawdzał (decyzja użytkownika z 2026-12-18).
- Walidacja i test mają po dwie rodziny, więc mierzą przeniesienie wąsko.
- Rodzina D ma odpowiedzi 117–245 słów, krótsze niż 150–400 zakładane w projekcie.
- Tylko `prompt` i `completion` mogą trafić do modelu; walidacja i test nigdy do optymalizatora.
- Do treningu trafia przez `finetune_lora.py prepare`: cały v3 i 1500 rekordów v2 (`FINETUNE.md`).
