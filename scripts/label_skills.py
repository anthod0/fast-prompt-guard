import json
import subprocess
from concurrent.futures import ThreadPoolExecutor

from collect_skills import ROOT
from label_client import FLAGS, fetch, request
from rubric import digest, rows, samples

CACHE = ROOT / "receipts"


def passages(r):
    t = r["text"]
    for i in range(0, len(t), 1100):
        yield t[i : i + 1100]


def label(t):
    path = CACHE / (digest(json.dumps(request(t), sort_keys=True)) + ".json")
    if path.exists() and not path.stat().st_size:
        return None
    try:
        r, _ = fetch(t, CACHE, 1_500_000_000)
        c = r["choices"][0]
        a = json.loads(c["message"]["content"])
        if c["finish_reason"] == "stop" and all(a[f] in [0, 1] for f in FLAGS):
            if a.get("uncertain", True):
                return None
            return [f for f in FLAGS if a[f]]
    except (KeyError, ValueError, subprocess.CalledProcessError):
        # Failed submissions retain their full reservation and terminal cache entry.
        return None


def training_samples():
    return [r for r in samples() if r["owner"] and not r["test"]]


if __name__ == "__main__":
    import sys

    CACHE.mkdir(exist_ok=True)
    items = (
        [r["text"] for r in training_samples()]
        if "train" in sys.argv
        else [t for r in rows(ROOT / "fresh.jsonl") for t in passages(r)]
    )
    with ThreadPoolExecutor(8) as pool:
        out = list(pool.map(label, dict.fromkeys(items)))
    print(len(out), out.count(None), out.count([]))
