"""Score the frozen corpus on CUDA. Pair with a separately measured CPU sample."""

import json
import sys

from gated import GATED, classifier
from run_public import ROOT, encoder, inputs


def run(name):
    stamp, rows, _ = inputs()
    if name == "sentinel-v2":
        # Expand grouped keys and values so FP32 SDPA can use memory-efficient attention.
        from transformers.integrations import sdpa_attention

        sdpa_attention.use_gqa_in_sdpa = lambda *args: False
    load = classifier if name in GATED else encoder
    if name not in {*GATED, "piguard"}:
        raise ValueError("CUDA scoring supports only the PyTorch classifiers")
    size, score = load(name, device="cuda")
    items = []
    for i, row in enumerate(rows):
        if i % 250 == 0:
            print(name, i, flush=True)
        value = score(row["text"])
        items.append({"id": row["id"], "score": value, "flag": value > 0.5})
    out = ROOT / "results"
    out.mkdir(exist_ok=True)
    (out / f"{name}.json").write_text(
        json.dumps(
            {
                "manifest": stamp,
                "model": name,
                "bytes": size,
                "items": items,
                "device": "cuda",
            },
            allow_nan=False,
        )
    )


if __name__ == "__main__":
    run(sys.argv[1])
