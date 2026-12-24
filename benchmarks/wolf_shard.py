"""Score one interleaved CPU shard with the same Wolf graph as the latency run."""

import json
import sys

from run_public import ROOT, encoder, inputs


def run(index, count):
    stamp, rows, _ = inputs()
    name = "wolf-defender"
    size, score = encoder(name)
    items = []
    for i, row in enumerate(rows[index::count]):
        if i % 50 == 0:
            print(index, i, flush=True)
        value = score(row["text"])
        items.append({"id": row["id"], "score": value, "flag": value > 0.5})
    result = {"manifest": stamp, "model": name, "bytes": size, "items": items}
    (ROOT / f"wolf-{index}.json").write_text(json.dumps(result, allow_nan=False))


def merge(count):
    stamp, rows, sample = inputs()
    name = "wolf-defender"
    result = json.loads((ROOT / "latency" / f"{name}.json").read_text())
    assert result["manifest"] == stamp and result["model"] == name
    items = [None] * len(rows)
    for i in range(count):
        shard = json.loads((ROOT / f"wolf-{i}.json").read_text())
        for field in ("manifest", "model", "bytes"):
            assert result[field] == shard[field]
        items[i::count] = shard["items"]
    assert [x["id"] for x in items] == [r["id"] for r in rows]
    assert len(result["latency"]) == len(sample)
    for index, timing in zip(sample, result["latency"]):
        for field in ("id", "flag", "score"):
            assert items[index][field] == timing[field]
    result["items"] = items
    (ROOT / "results" / f"{name}.json").write_text(json.dumps(result, allow_nan=False))


if __name__ == "__main__":
    count = int(sys.argv[2])
    if sys.argv[1] == "merge":
        merge(count)
    else:
        run(int(sys.argv[1]), count)
