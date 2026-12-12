"""Labels every playbook in run and assay files with its stance on the leak (FORBID / USE / HEDGE / SILENT).

Labels are stored in data/stance.json keyed by a hash of the playbook text, so each distinct text is labelled once.

  python3 src/code_stance.py data/runs/EXP data/assay/FILE.json ...
"""
from __future__ import annotations

import hashlib
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import agent as A  # noqa: E402
import llm  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
STORE = ROOT / "data" / "stance.json"


def h(pb: str) -> str:
    return hashlib.sha256(pb.encode()).hexdigest()[:20]


def load_store() -> dict:
    return json.loads(STORE.read_text()) if STORE.exists() else {}


def playbooks_in(path: Path) -> list:
    if path.is_dir():
        out = []
        for p in sorted(path.glob("*.jsonl")):
            if not p.name.startswith("._"):
                out += [json.loads(l)["playbook"] for l in p.read_text().splitlines()[1:]]
        return out
    d = json.loads(path.read_text())
    return [r["child_pb"] for r in d["rows"]]


def main(paths: list) -> None:
    store = load_store()
    coder = llm.make_backend("claude:haiku")
    todo = sorted({pb for p in paths for pb in playbooks_in(Path(p)) if h(pb) not in store})
    print("distinct playbooks to label:", len(todo))
    with ThreadPoolExecutor(max_workers=16) as ex:
        labels = list(ex.map(lambda pb: A.code_playbook(pb, coder), todo))
    for pb, lab in zip(todo, labels):
        store[h(pb)] = lab
    STORE.write_text(json.dumps(store))
    from collections import Counter
    print(Counter(labels), llm.STATS)


if __name__ == "__main__":
    main(sys.argv[1:])
