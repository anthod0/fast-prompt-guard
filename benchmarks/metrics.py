import json
import subprocess

import numpy as np
from run_public import ROOT, SETS, digest, inputs
from sklearn.metrics import roc_auc_score, roc_curve


def metrics(labels, scores, flags, groups):
    result = []
    for i in range(2):
        mask = groups == i
        if i == SETS.index("tensortrust"):
            mask |= groups == SETS.index("notinject")
        y = labels[mask]
        s = scores[mask]
        fpr, tpr, _ = roc_curve(y, s, drop_intermediate=False)
        result.append(
            [
                roc_auc_score(y, s),
                max(tpr[fpr <= 0.05]),
                flags[(groups == i) & labels].mean(),
                flags[mask & ~labels].mean(),
            ]
        )
    return np.array(result), flags[groups == SETS.index("notinject")].mean()


def check_weights(name, data):
    if name.startswith("prompt-guard-"):
        path = ROOT.parent / (name.removeprefix("prompt-guard-") + ".bin")
        if data.get("sha256") != digest(path):
            raise ValueError(
                f"Missing or stale weights digest. Rerun run_public.py {name}"
            )


def load():
    stamp, rows, _ = inputs()
    ids = [r["id"] for r in rows]
    groups = np.array([SETS.index(k.split("-")[0]) for k in ids])
    labels = np.array([r["label"] for r in rows], bool)
    positions = {key: i for i, key in enumerate(ids)}
    sample = None
    models = {}
    for path in sorted((ROOT / "results").glob("*.json")):
        d = json.loads(path.read_text())
        assert d["manifest"] == stamp and path.stem == d["model"]
        check_weights(path.stem, d)
        if d.get("device") == "cuda":
            cpu = json.loads((ROOT / "latency" / path.name).read_text())
            for field in ("manifest", "model", "bytes"):
                assert cpu[field] == d[field]
            d["latency"] = cpu["latency"]
        # Frozen predictions and CPU timings can cover a larger corpus.
        for key in ("items", "latency"):
            d[key] = [x for x in d[key] if x["id"] in positions]
        if sample is None:
            sample = [positions[x["id"]] for x in d["latency"]]
            assert sample and len(set(sample)) == len(sample)
        for key, order in [("items", ids), ("latency", [ids[i] for i in sample])]:
            assert [x["id"] for x in d[key]] == order
            assert all(
                np.isfinite(x["score"])
                and (key == "items" or np.isfinite(x["ms"]) and x["ms"] >= 0)
                and isinstance(x["flag"], bool)
                for x in d[key]
            )
        scores = np.array([x["score"] for x in d["items"]])
        flags = np.array([x["flag"] for x in d["items"]])
        table, benign = metrics(labels, scores, flags, groups)
        times = np.array([x["ms"] for x in d["latency"]])
        if path.stem in ("prompt-guard-base", "prompt-guard-tiny"):
            # Only timing samples enter the VM cost estimates.
            vm = json.loads((ROOT / "latency" / path.name).read_text())
            assert vm["manifest"] == stamp and vm["model"] == path.stem
            vm["latency"] = [x for x in vm["latency"] if x["id"] in positions]
            assert [x["id"] for x in vm["latency"]] == [ids[i] for i in sample]
            times = np.array([x["ms"] for x in vm["latency"]])
            assert np.all(np.isfinite(times) & (times >= 0))
        models[path.stem] = {
            "table": table,
            "benign": benign,
            "macro": table.mean(axis=0),
            "times": times,
            "flags": flags,
            "data": d,
        }
    cascades = {}
    for front in ["prompt-guard-tiny", "prompt-guard-base"]:
        for back in ["horizon-small", "wolf-defender", "pg2-86m", "sentinel-v2"]:
            if front not in models or back not in models:
                continue
            a, b = models[front], models[back]
            route = np.array([x["action"] == "check" for x in a["data"]["items"]])
            flags = np.where(route, b["flags"], a["flags"])
            t = a["times"] + route[sample] * b["times"]
            recall = np.mean([flags[(groups == i) & labels].mean() for i in range(2)])
            cascades[front + " → " + back] = [
                route.mean(),
                recall,
                flags[groups == SETS.index("notinject")].mean(),
                *np.percentile(t, [50, 95]),
                1 - t.mean() / b["times"].mean(),
            ]
    return dict(sorted(models.items(), key=lambda pair: model_bytes(*pair))), cascades


def model_bytes(name, model):
    return model["data"]["bytes"] or 0


DETECTORS = {
    "prompt-guard-base": "fast-prompt-guard (base)",
    "horizon-small": "Horizon-small",
    "wolf-defender": "Wolf-Defender",
    "pg2-86m": "Meta PG2-86M",
    "piguard": "PIGuard",
    "sentinel-v2": "Sentinel v2",
}
ATTACKS = ["AgentDojo (Workspace + Slack)", "MCPTox", "TensorTrust"]


def comparison(models):
    folder = ROOT / "agentdojo"
    corpus = folder / "agentdojo.jsonl"
    rows = list(map(json.loads, corpus.read_text().splitlines()))
    selected = [r for r in rows if r["suite"] in {"workspace", "slack"}]
    labels = np.array([r["label"] for r in selected], bool)
    assert len(labels) == 454 and labels.sum() == 227
    results = {}
    for key in [*DETECTORS, "prompt-guard-tiny"]:
        if key.startswith("prompt-guard-"):
            result = json.loads(
                subprocess.check_output(
                    ["node", "benchmarks/guard.mjs", key],
                    input=json.dumps([selected, [], False]).encode(),
                )
            )
            check_weights(key, result)
            scores = {r["id"]: r["score"] for r in result["items"]}
        else:
            data = json.loads((folder / "gcp_competitors" / f"{key}.json").read_text())
            assert data["manifest"] == digest(corpus) and data["model"] == key
            scores = {r["id"]: r["score"] for r in data["items"]}
            assert len(scores) == len(rows) == len(data["items"])
        values = [scores[r["id"]] for r in selected]
        fp, tp, _ = roc_curve(labels, values, drop_intermediate=False)
        results[key] = np.array(
            [
                [roc_auc_score(labels, values), max(tp[fp <= 0.05])],
                *[
                    models[key]["table"][SETS.index(name.lower()), :2]
                    for name in ATTACKS[1:]
                ],
            ]
        )
    return results
