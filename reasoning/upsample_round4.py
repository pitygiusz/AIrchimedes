"""Round 4: repeat the accepted traces of the three weakest v5 families in a combined data folder.

After three generation rounds only a handful of tasks in f_route, f_route_letters and f_apex_line had an
accepted trace (the model mostly used coordinates or ran out of tokens). On 2026-12-20 the user chose to
give those traces three times the weight: each one appears three times in train.jsonl, the copies with
ids ending in -copy1 and -copy2 (finetune_lora.py needs unique ids). Validation is untouched.

data.json gets the new train count and SHA-256 (so finetune_lora.load_data accepts the file) and an
"upsample" record with the families, the factor and the repeated ids. Run once, after `traces.py combine`:

    python3 reasoning/upsample_round4.py reasoning/finetune/traces/round4/data
"""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

FAMILIES = ("f_route", "f_route_letters", "f_apex_line")
FACTOR = 3
PATTERN = re.compile(r"^v5-train-(" + "|".join(FAMILIES) + r")-[0-9a-f]+$")


def upsample(data, factor=FACTOR):
    path = data / "train.jsonl"
    record = json.loads((data / "data.json").read_text())
    if "upsample" in record:
        sys.exit(f"{data} is already upsampled.")
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    picked = [r for r in rows if PATTERN.match(r["id"])]
    extra = [dict(r, id=f'{r["id"]}-copy{i}') for r in picked for i in range(1, factor)]
    rows = sorted(rows + extra, key=lambda r: r["id"])
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    record["files"]["train.jsonl"] = {"records": len(rows), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
    record["upsample"] = {"families": list(FAMILIES), "factor": factor, "ids": [r["id"] for r in picked],
                          "added": len(extra),
                          "why": "few accepted traces in these families; user chose x3 on 2026-12-20"}
    (data / "data.json").write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n")
    return {"picked": len(picked), "added": len(extra), "train": len(rows)}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("data", type=Path, help="combined data folder (train.jsonl, validation.jsonl, data.json)")
    print(json.dumps(upsample(parser.parse_args().data)))


if __name__ == "__main__":
    main()
