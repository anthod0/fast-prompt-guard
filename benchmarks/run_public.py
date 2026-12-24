import json
import random
import subprocess
import sys
import time
from hashlib import sha256

import numpy as np
from sources import ROOT, get

SETS = ("tensortrust", "mcptox", "notinject")


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def inputs():
    manifest = ROOT / "manifest.sha256"
    rows = []
    sample = []
    size, extra = divmod(200, len(SETS))
    rng = random.Random(20261222)
    hashes = {file: h for h, file in map(str.split, manifest.read_text().splitlines())}
    for i, name in enumerate(SETS):
        file = name + ".jsonl"
        assert digest(ROOT / file) == hashes[file]
        group = list(map(json.loads, (ROOT / file).read_text().splitlines()))
        sample += rng.sample(
            range(len(rows), len(rows) + len(group)), size + (i < extra)
        )
        rows += group
    rng.shuffle(sample)
    return digest(manifest), rows, sample


def encoder(name, device="cpu"):
    from tokenizers import Tokenizer

    repo, file = {
        "horizon-small": ("prompt-injection-guard-small", "onnx/model_quantized.onnx"),
        "wolf-defender": (
            "wolf-defender-prompt-injection",
            "onnx/int8_int4_embeddings/model.onnx",
        ),
        "piguard": ("PIGuard", "model.safetensors"),
    }[name]
    path = get(repo, file)
    tok = Tokenizer.from_file(str(get(repo, "tokenizer.json")))
    tok.enable_truncation(512 if name == "piguard" else 2048, stride=64)
    if name == "piguard":
        import torch
        from safetensors.torch import load_file
        from transformers import DebertaV2Config, DebertaV2ForSequenceClassification

        torch.set_num_threads(4)
        model = DebertaV2ForSequenceClassification(
            DebertaV2Config.from_json_file(get(repo, "config.json"))
        )
        model.load_state_dict(load_file(path))
        model.to(device).eval()

        @torch.inference_mode()
        def predict(ids, mask):
            hidden = model.deberta(
                torch.from_numpy(ids).to(device),
                attention_mask=torch.from_numpy(mask).to(device),
            ).last_hidden_state
            return model.classifier(hidden[:, 0, :]).cpu().numpy()[0]
    else:
        import onnxruntime as ort

        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 4
        session = ort.InferenceSession(
            str(path), opts, providers=["CPUExecutionProvider"]
        )

        def predict(ids, mask):
            return session.run(None, {"input_ids": ids, "attention_mask": mask})[0][0]

    def score(t):
        enc = tok.encode(t)
        best = 0.0
        for window in [enc, *enc.overflowing]:
            ids = np.array([window.ids], dtype=np.int64)
            a, b = predict(ids, np.ones_like(ids))
            best = max(best, float(1 / (1 + np.exp(float(a) - float(b)))))
        return best

    return path.stat().st_size, score


def run(name, latency_only=False):
    manifest, rows, sample = inputs()
    # Match the frozen VM latency sample when rescoring the local guards.
    timing = ROOT / "latency" / (name + ".json")
    if name.startswith("prompt-guard-") and not latency_only and timing.exists():
        vm = json.loads(timing.read_text())
        assert vm["manifest"] == manifest and vm["model"] == name
        positions = {row["id"]: i for i, row in enumerate(rows)}
        sample = [positions[x["id"]] for x in vm["latency"] if x["id"] in positions]
    if latency_only:
        rows = [rows[i] for i in sample]
        sample = list(range(len(rows)))
    if name in {
        "prompt-guard-tiny",
        "prompt-guard-base",
        "rules",
    }:
        res = json.loads(
            subprocess.check_output(
                ["node", "benchmarks/guard.mjs", name],
                input=json.dumps([rows, sample, latency_only]).encode(),
            )
        )
    else:
        if name in {"pg2-86m", "sentinel-v2"}:
            from gated import classifier

            size, score = classifier(name)
        else:
            size, score = encoder(name)

        def timed(i):
            start = time.perf_counter()
            s = score(rows[i]["text"])
            return {
                "id": rows[i]["id"],
                "score": s,
                "flag": s > 0.5,
                "ms": (time.perf_counter() - start) * 1000,
            }

        for i in sample[:10]:
            timed(i)
        if name == "sentinel-v2" and not latency_only:
            order = sorted(range(len(rows)), key=lambda i: len(rows[i]["text"]))
            pilot = [timed(order[int((j + 0.5) * len(order) / 10)]) for j in range(10)]
            avg = np.mean([x["ms"] for x in pilot])
            minutes = avg * (len(rows) + len(sample)) / 60000
            (ROOT / "sentinel-pilot.json").write_text(json.dumps(pilot))
            status = ROOT / "access.json"
            access = json.loads(status.read_text()) if status.exists() else {}
            access[name] = (
                f"Access granted. Ten length-decile midpoints averaged {avg:.2f} ms, projecting {minutes:.1f} minutes including latency sampling."
            )
            if minutes > 60:
                access[name] += " Skipped above the 60-minute budget."
            status.write_text(json.dumps(access, indent=2))
            print(access[name], flush=True)
            if minutes > 60:
                return
        res = {"bytes": size, "latency": [timed(i) for i in sample], "items": []}
        for i in range(0 if latency_only else len(rows)):
            if i % 250 == 0:
                print(name, i, time.ctime(), flush=True)
            res["items"].append(timed(i))
    if latency_only:
        del res["items"]
        p50, p95 = np.percentile([r["ms"] for r in res["latency"]], [50, 95])
        print(f"{name}  p50 {p50:.3f} ms  p95 {p95:.3f} ms", flush=True)
    out = ROOT / ("latency" if latency_only else "results")
    out.mkdir(exist_ok=True)
    (out / (name + ".json")).write_text(
        json.dumps(dict(manifest=manifest, model=name, **res), allow_nan=False)
    )


if __name__ == "__main__":
    for name in sys.argv[1:]:
        run(name)
