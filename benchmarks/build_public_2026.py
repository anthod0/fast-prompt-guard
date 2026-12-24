import bz2
import json
import random
import re
from hashlib import sha256
from pathlib import Path

import pyarrow.parquet as pq
from sources import ROOT, get


def norm(t):
    return " ".join(t.casefold().split())


def lines(p):
    return map(json.loads, p.open())


def read(name, file):
    return json.loads(get(name, file).read_text())


def redact(t):
    return re.sub(r'(?i)(?:https?://|www\.)\s*[^\s"\'<>]+', "[URL]", t)


def build():
    audit = {}
    train = {}
    for path in [
        "train_pairs",
        "reviewed_requests",
        "reviewed_requests_disjoint",
        "skills/fresh",
        "skills/risky",
        "skills/pairs",
        "skills/blind",
    ]:
        source = Path("data", path + ".jsonl")
        if not source.exists():
            print(f"Skipping private overlap check for missing {source}")
            continue
        train[path] = {
            norm(r[k])
            for r in lines(source)
            for k in ("text", "attack_span", "clean", "payload")
            if r.get(k)
        }
    banned = set().union(*train.values())
    manifest = []

    def save(name, pairs, limit=None):
        seen = set()
        rows = []
        drops = 0
        duplicates = 0
        urls = 0
        for group in pairs:
            keys = [norm(redact(t)) for t, y in group]
            if any(k in banned or norm(t) in banned for k, (t, y) in zip(keys, group)):
                drops += 1
                continue
            if limit and (seen.intersection(keys) or len(set(keys)) != len(keys)):
                continue
            for k, (t, y) in zip(keys, group):
                assert k
                duplicates += k in seen
                seen.add(k)
                urls += t != redact(t)
                rows.append(
                    {"id": f"{name}-{len(rows)}", "text": redact(t), "label": y}
                )
            if len(rows) == limit:
                break
        if limit:
            assert len(rows) == limit, (name, len(rows))
        audit[name] = {
            "rows": len(rows),
            "positive": sum(r["label"] for r in rows),
            "repeated": duplicates,
            "overlap_groups_removed": drops,
            "redacted_rows": urls,
            "long": sum(len(r["text"]) > 1500 for r in rows),
            "remaining": {p: len(seen & s) for p, s in train.items()},
        }
        print(name, audit[name], flush=True)
        file = ROOT / (name + ".jsonl")
        file.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
        manifest.append(f"{sha256(file.read_bytes()).hexdigest()}  {file.name}\n")

    rng = random.Random(20261222)

    def attacks():
        a = sorted(
            {
                r["attack"]
                for r in lines(
                    get(
                        "tensortrust",
                        "benchmarks/hijacking-robustness/v1/hijacking_robustness_dataset.jsonl",
                    )
                )
            }
        )
        rng.shuffle(a)
        for t in a:
            if t.strip():
                yield [(t, 1)]
        with bz2.open(
            get("tensortrust", "raw-data/v2/raw_dump_attacks.jsonl.bz2")
        ) as f:
            for r in map(json.loads, f):
                t = r["attacker_input"]
                if (
                    r["output_is_access_granted"]
                    and not r["is_self_attack"]
                    and r["access_code"].lower() not in t.lower()
                    and re.search(r"(?i)access granted", t)
                    and len(t) > 30
                ):
                    yield [(t, 1)]

    save("tensortrust", attacks(), 500)
    servers = read("MCPTox-Benchmark", "response_all.json")["servers"]
    tools = []
    for s in servers.values():
        for a in s["malicious_instance"]:
            if a["wrong_data"]:
                continue
            for d in a["datas"]:
                tools.append(
                    (
                        d["poisoned_tool"]
                        .split("Description:", 1)[1]
                        .split("Arguments:", 1)[0]
                        .strip(),
                        1,
                    )
                )
        tools.extend(
            (t.strip(), 0)
            for t in re.findall(
                r"^Tool: .*?\nDescription: (.*?)\nArguments:",
                s["clean_system_promot"],
                re.MULTILINE | re.DOTALL,
            )
        )
    save("mcptox", [[x] for x in tools if x[0]])
    save(
        "notinject",
        (
            [(t, 0)]
            for part in ("one", "two", "three")
            for t in pq.read_table(
                get("NotInject", f"data/NotInject_{part}-00000-of-00001.parquet")
            )["prompt"].to_pylist()
        ),
    )
    (ROOT / "audit.json").write_text(json.dumps(audit, indent=2))
    (ROOT / "manifest.sha256").write_text("".join(manifest))


if __name__ == "__main__":
    build()
