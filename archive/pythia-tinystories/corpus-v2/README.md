# Geometry corpus v2

Synthetic English question/answer data for the geometry pilot. The original
100 examples and the existing evaluation files remain unchanged.

## Files and counts

| Category | Train | Validation | Test |
|---|---:|---:|---:|
| Foundations, types and units | 1000 | 100 | 100 |
| Single Euclidean propositions | 2000 | 200 | 200 |
| Compositions of approved rules | 1500 | 150 | 150 |
| Approved conic prerequisites | 500 | 50 | 50 |
| **Total** | **5000** | **500** | **500** |

- [train.jsonl](train.jsonl): the **only** training split.
- [validation.jsonl](validation.jsonl): model/checkpoint development.
- [test.jsonl](test.jsonl): held-out evaluation, not training or checkpoint selection.
- [manifest.json](manifest.json): data hashes, source catalog and model-facing fields.
- [audit.json](audit.json): arithmetic, overlap, provenance and scope checks.
- [tokenization.json](tokenization.json): measured lengths with the pinned Pythia tokenizer.

All records retain `id`, `theorems`, `prompt` and `completion`. Additional
fields include split, category, family ID, original source IDs, numerical
parameters and machine-checkable claims. **Only `prompt` and `completion`
belong in model inputs.** Parameters, checks, references and split information
are researcher metadata, not extra hints.

## What changed

The corpus is generated from **68 task families**: 40 training, 14 validation
and 14 test families. Families are distinguished by geometric configuration,
givens and requested quantities; forward and inverse problems can be different
families. The underlying approved propositions are intentionally shared.

It includes randomized, consistently bound point labels, new numerical
combinations, limited wording variants, explicit substituted calculations and
correct units. References distinguish a point, a segment, a numerical length,
an area and a dimensionless ratio. Compositions connect constructions,
proportions, triangle areas, similarity, finite progressions and exhaustion
on figures other than a parabola.

The three surface wording styles are deliberately modest. These are **not
6000 independently authored theorem proofs**, and this is not a theorem-disjoint
benchmark. Shared governing equations and generic explanatory phrases are
expected. Template-family holdout should not be described as proof of
semantic independence or proof of general reasoning.

Do not concatenate the original 100 rows into this training split: they are
provenance, and some of their task forms support the held-out families.
Existing benchmark questions are protected against literal/substring reuse,
but their observed results informed the project; the new test is not a claim
that the overall research process was blind.

## Checks and limitations

All 6000 rows passed:

- exact split/category counts and unique IDs;
- no repeated normalized question;
- no task family crossing splits;
- no cross-split matches under point-name normalization or conservative
  number/point delexicalization;
- no reuse of the protected original/evaluation questions, even by appending
  a generic instruction;
- reproducibility from per-row generation seeds;
- exact rational checks of **9551 numerical claims**, including the calculations
  actually printed in the reference answers, against a separate arithmetic oracle;
- feasibility bounds for the side/area combinations where required.

There are **509 qualitative records** without numerical claims. Their reference
rules are controlled by the reviewed template construction; arithmetic checks
do not verify qualitative reasoning. Unit tests also supply exact coordinate
witnesses for selected composed constructions. This is **not formal proof
verification**, and no independent human reviewed all 6000 rows.

The conic part contains only chord bisection and its converse, tangent-intercept
equalities and squared half-chord relationships. It contains no parabola-area
tasks, inscribed-triangle construction or recursive quadrature argument.
Conservative lexical filters excluded explicit target/quarter coefficients.
These checks do not prove absence of every possible indirect or paraphrased hint.

The scope is positive, elementary Euclidean data with rational measurements
and exact square roots. The dataset does not cover general geometry, calculus,
arbitrary real-valued arithmetic or the held-out quadrature solution.

Every example fits the Pythia-410M context of 2048 tokens in the project's
question/answer format. The largest complete example has **233 tokens**.
No language model was executed to create or validate these files.

## Reproduction

From the repository root, using the same generator version:

```bash
python build_geometry_corpus.py --out-dir corpus-v2-rebuild --seed 42
python build_geometry_corpus.py --out-dir corpus-v2 --audit-only
python -m unittest -v test_geometry_corpus
```

The generator refuses to overwrite an existing output directory. Its core
generation/audit logic uses the Python standard library. The optional tokenizer
report was computed separately using the existing local Pythia tokenizer,
without loading model weights. Data hashes are recorded in the manifest.

## Training integration

The separate v2 entry point is now available: [finetune_pythia_v2.py](../finetune_pythia_v2.py).
See [run and resume commands](../PYTHIA_V2.md). It verifies this manifest,
optimizes only train, measures validation loss and does not evaluate test or quadrature.

No model training was run as part of this data-generation task.
For new v2 comparisons, start from the pinned base rather than a model already
fine-tuned on the original geometry corpus. The split controls v2 fine-tuning
exposure, not unknown exposure during the base model's pretraining.
The current [100-row Pythia entry point](../finetune_pythia.py) deliberately
requires the original corpus hash and will reject this v2 file. A v2 training
mode must explicitly accept the manifest, consume only the training split,
and keep validation/test examples out of optimizer updates. Do not remove
the old 100-row guard or silently mix evaluation data into training.
