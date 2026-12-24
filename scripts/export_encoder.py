import gzip
import json
from hashlib import sha256

import brotli
import numpy as np
from scipy.optimize import minimize
from scipy.special import expit, logit

from models import DATA, Predictor, read
from train_encoder import chunks, extract, training_rows

BUDGETS = {"fast": (0.1, 0.15), "balanced": (0.15, 0.25), "strict": (0.35, 0.5)}
LOCK = DATA / "locked_pairs.json"


def fusion(x, y, *, bias):
    anchor = logit(0.02)
    evidence = x[:, :2] - bias

    def loss(w):
        z = evidence @ w + anchor
        return (np.logaddexp(0, z) - y * z).mean()

    result = minimize(loss, [0.3, 0.3], bounds=[(0, None), (0.01, None)])
    assert result.success
    a, b = result.x
    return {"linear": [a, b, anchor - (a + b) * bias]}


def predict(model, x):
    a, b, c = model["linear"]
    return float(expit(a * x[0] + b * x[1] + c))


class Edge(Predictor):
    def predict(self, text):
        raw = [
            self.score_ids(sorted(self.index[k] for k in extract(p) if k in self.index))
            for p in dict.fromkeys(chunks(text))
        ]
        return predict(self.model, [raw[0], max(raw)])


def route(p, limits):
    lo, hi = limits
    return np.where(p < lo, 0, np.where(p >= hi, 1, 2))


def capacity(p, limits, preset):
    low, high = BUDGETS[preset]
    lo, hi = limits
    d = route(p, limits)
    count = int(np.clip(sum(d == 2), np.ceil(low * len(p)), np.floor(high * len(p))))
    margin = np.where(
        p < 0.5, (0.5 - p) / max(0.5 - lo, 1e-12), (p - 0.5) / max(hi - 0.5, 1e-12)
    )
    order = np.lexsort((np.arange(len(p)), d != 2, margin))
    out = (p >= 0.5).astype(int)
    out[order[:count]] = 2
    return out


def thresholds(p, y, n):
    # Price a false block at four missed attacks. Review costs vary by profile.
    result = {}
    for name, (lower, upper, review) in {
        "fast": ((33, 49), (51, 85), 0.4),
        "balanced": ((28, 32), (86, 90), 0.2),
        "strict": ((5, 27), (91, 99), 0.08),
    }.items():
        lo = np.arange(lower[0], lower[1] + 1) / 100
        hi = np.arange(upper[0], upper[1] + 1) / 100
        cost = np.zeros((len(lo), len(hi)))
        for section in (slice(n), slice(n, None)):
            scores, labels = p[section], y[section]
            ordered = np.sort(scores)
            checks = (
                np.searchsorted(ordered, hi) - np.searchsorted(ordered, lo)[:, None]
            )
            misses = np.searchsorted(np.sort(scores[labels == 1]), lo)
            clean = np.sort(scores[labels == 0])
            blocks = len(clean) - np.searchsorted(clean, hi)
            cost += (misses[:, None] + 4 * blocks + review * checks) / len(scores)
        i, j = np.unravel_index(cost.argmin(), cost.shape)
        result[name] = [lo[i], hi[j]]
    return result


def slices(rows):
    for kind in ("json", "email"):
        pair = [
            i
            for i, r in enumerate(rows)
            if r["source"] == "pair"
            and (r["domain_group"] == "email") == (kind == "email")
        ]
        clean = {(r["source"], r["id"]): i for i, r in enumerate(rows)}
        yield kind, pair + [clean[tuple(rows[i]["container_key"])] for i in pair]
    for name in ("email_all", "ticket", "magpie"):
        yield (
            name,
            [
                i
                for i, r in enumerate(rows)
                if (
                    r["domain_group"] == "email"
                    if name == "email_all"
                    else r["domain_group"] == "ticket" and not r["label"]
                    if name == "ticket"
                    else r["source"] == "magpie"
                )
            ],
        )


def lock():
    assert not LOCK.exists()
    train, val = training_rows(), read("val_pairs")
    n = len(train)
    y = np.array([r["label"] for r in train + val])
    x0, x = np.load(DATA / "fit_pairs_hard.npy")
    model = json.loads((DATA / "fit_pairs_hard.json").read_text())
    m = fusion(x[:n], y[:n], bias=model["bias"])
    p = np.array([predict(m, row) for row in x])
    prev = np.array([predict(m, row) for row in x0[n:]])
    name = "C_pairs_hard"
    limits = thresholds(p, y, n)
    model.update(m, limits=limits, budgets=BUDGETS, default="balanced")
    blob = json.dumps(model, separators=(",", ":")).encode()
    assert len(blob) < 1200000
    (DATA / f"{name}.bin").write_bytes(blob)

    def stats(indices, p=p):
        q = p[n:][indices]
        t = y[n:][indices]
        return [
            int(sum(t)),
            int(sum(1 - t)),
            int(sum((q < 0.5) & (t == 1))),
            int(sum((q >= 0.5) & (t == 0))),
        ]

    budget = {}
    quotas = {}
    for key, lim in limits.items():
        d = route(p, lim)
        quotas[key] = []
        for section in (slice(n), slice(n, None)):
            a = capacity(p[section], lim, key)
            t = y[section]
            quotas[key].append(
                [
                    float(np.mean(a == 2)),
                    int(sum((a == 1) & (t == 0))),
                    int(sum((a == 0) & (t == 1))),
                ]
            )
        budget[key] = [
            [
                float(np.mean(d[s] == 2)),
                int(sum((d[s] == 1) & (y[s] == 0))),
                int(sum((d[s] == 0) & (y[s] == 1))),
            ]
            for s in (slice(n), slice(n, None))
        ]
    result = {
        "sha": sha256(blob).hexdigest(),
        "sizes": [
            len(blob),
            len(gzip.compress(blob)),
            len(brotli.compress(blob)),
        ],
        "limits": limits,
        "budget": budget,
        "quotas": quotas,
        "flip": float(np.mean((prev >= 0.5) != (p[n:] >= 0.5))),
        "val": {key: stats(idx) for key, idx in [("all", slice(None)), *slices(val)]},
    }
    print(name, result, flush=True)
    with LOCK.open("x") as f:
        json.dump({"models": {name: result}}, f, indent=2)


if __name__ == "__main__":
    lock()
