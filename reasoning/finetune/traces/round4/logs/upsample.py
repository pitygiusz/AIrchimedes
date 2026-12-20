"""Repeat the accepted round-4 traces of the weakest families (user's decision, 2026-12-20)."""
import hashlib, json, re, sys
from pathlib import Path
data = Path(sys.argv[1]); factor = 3
pat = re.compile(r"^v5-train-(f_route|f_route_letters|f_apex_line)-[0-9a-f]+$")
path = data / "train.jsonl"
rows = [json.loads(l) for l in path.read_text().splitlines()]
picked = [r for r in rows if pat.match(r["id"])]
extra = [dict(r, id=f'{r["id"]}-copy{i}') for r in picked for i in range(1, factor)]
rows = sorted(rows + extra, key=lambda r: r["id"])
path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
rec = json.loads((data / "data.json").read_text())
rec["files"]["train.jsonl"] = {"records": len(rows), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
rec["upsample"] = {"families": ["f_route", "f_route_letters", "f_apex_line"], "factor": factor,
                   "ids": [r["id"] for r in picked], "added": len(extra),
                   "why": "few accepted traces in these families; user chose x3 on 2026-12-20"}
(data / "data.json").write_text(json.dumps(rec, indent=2, ensure_ascii=False) + "\n")
print(json.dumps({"picked": len(picked), "added": len(extra), "train": len(rows)}))
