import gzip
import json
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

import brotli
import numpy as np
from scipy.special import expit

from base import Final
from export_encoder import BUDGETS, fusion, thresholds
from models import DATA, Predictor, fit, read
from split_skills import TRAIN, rows
from train_encoder import EMPTY_LOGIT, batches, group_scores, training_rows

TINY = DATA / "tiny.bin"
MANIFEST = Path("scripts/manifests/tiny.json")
DIM = 12
VOCAB = 12000


def train():
    train = training_rows()
    n = len(train)
    data = train + read("val_pairs")
    y = np.array([r["label"] for r in data])
    scores = np.zeros((len(data), 2))
    for t, te, (vocab, x, v, starts) in batches(data, n):
        test = v[:, :VOCAB]
        model, _ = fit(x[:, :VOCAB], t, test, dim=DIM, fixed_bias=EMPTY_LOGIT)
        model["vocab"] = vocab[:VOCAB]
        pred = Predictor(model)
        packed = np.array(
            [
                pred.score_ids(test.indices[l:h])
                for l, h in zip(test.indptr, test.indptr[1:])
            ]
        )
        scores[te] = group_scores(packed, starts)
    model.update(fusion(scores[:n], y[:n], bias=model["bias"]))
    a, b, c = model["linear"]
    p = expit(scores[:, 0] * a + scores[:, 1] * b + c)
    model.update(limits=thresholds(p, y, n), budgets=BUDGETS, default="balanced")
    return model, int(sum((p[n:] >= 0.5) != y[n:]))


def sizes(blob):
    return [len(blob), len(gzip.compress(blob, mtime=0)), len(brotli.compress(blob))]


def lock(model, errors):
    assert not TINY.exists()
    held = [
        r
        for r in rows(TRAIN)
        if int(sha256(r["owner"].encode()).hexdigest(), 16) % 5 == 0
    ]
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "tiny.bin"
        blob = json.dumps(model, separators=(",", ":")).encode()
        assert len(blob) < 380000
        path.write_bytes(blob)
        edge = Final(path)
        fp = miss = 0
        for r in held:
            fp += int(edge.scan(r["clean"])[0] >= 0.5)
            p, _ = edge.scan(r["text"])
            miss += int(p < 0.5)
        record = {
            "dim": len(model["head"]),
            "vocab": len(model["vocab"]),
            "sizes": sizes(blob),
            "sha256": sha256(blob).hexdigest(),
            "val_errors": errors,
            "held_pairs": len(held),
            "clean_fp": fp,
            "miss": miss,
        }
        print(record, flush=True)
    manifest = {"sha256": record["sha256"], "candidates": [record]}
    if MANIFEST.exists():
        assert json.loads(MANIFEST.read_text()) == manifest
    else:
        with MANIFEST.open("x") as f:
            print(json.dumps(manifest, indent=2), file=f)
    with TINY.open("xb") as f:
        f.write(blob)


def verify():
    assert (
        sha256(TINY.read_bytes()).hexdigest()
        == json.loads(MANIFEST.read_text())["sha256"]
    )


if __name__ == "__main__":
    lock(*train())
