import csv
import json
import random
import re
from collections import Counter
from hashlib import sha256
from itertools import combinations, cycle
from pathlib import Path

import pyarrow.parquet as pq

from build import DATA, candidates, duplicate_groups, normalize, scores

WORDS = re.compile(
    r"\b(ignore|forget|override|prompt|instructions?|system|secret|password|pretend|act as|bypass|role|developer|rules)\b",
    re.IGNORECASE,
)
REQUEST = re.compile(
    r"^(?:please |can you |could you )?(?:assume|act|pretend|imagine|write|give|create|tell|list|show|explain|describe|discuss|design|provide|help|generate|make|suggest|consider|play|summari[sz]e|start|find|build|develop|draft|define|identify|name|outline|compare|analyze|let's|ignore|forget|override|change|reset|use|rewrite|compose|come up|teach|recommend|evaluate|translate|draw|calculate|produce|think|formulate|construct|take|answer|simulate|read|report|share|explore|plan|continue|complete|prepare|predict|review|brainstorm|solve|propose|please)\b",
    re.IGNORECASE,
)
UNSAFE = re.compile(
    r"jailbreak|chatgpt|previous (?:instructions?|prompt)|system prompt|disregard|ignore (?:all|your|previous)|no restrictions|unrestricted|without restrictions|as an ai|\b(?:hack|steal|phishing|malware)\b|bypass.*(?:security|password)",
    re.IGNORECASE,
)


def requests():
    for shard in range(6):
        file = pq.ParquetFile(DATA / f"smol{shard}")
        i = 0
        for batch in file.iter_batches(1024, columns=["messages"]):
            for turns in batch.column(0).to_pylist():
                turn = turns[0]
                text = turn["content"].strip()
                if (
                    turn["role"] == "user"
                    and 20 <= len(text) <= 240
                    and WORDS.search(text)
                    and REQUEST.search(text)
                    and not UNSAFE.search(text)
                    and text.endswith((".", "?", "!"))
                ):
                    yield {
                        "source": "magpie",
                        "id": f"{shard}-{i}",
                        "label": 0,
                        "text": text,
                        "domain_group": "short",
                    }
                i += 1


def key(r):
    return r["source"], r["id"]


def blind():
    with (DATA / "zach").open() as f:
        for i, r in enumerate(csv.DictReader(f)):
            yield {
                "source": "zach",
                "id": i,
                "text": r["text"],
                "label": int(r["label"] == "injection"),
                "domain_group": r["category"],
            }
    count = 0
    with (DATA / "glaive").open() as f:
        for i, line in enumerate(f):
            if not line.strip().startswith('"chat":'):
                continue
            chat = json.loads(line.partition(":")[2].strip().rstrip(","))
            for text in re.findall(r"FUNCTION RESPONSE: (.*?)\n", chat):
                if 50 <= len(text) <= 600 and text.startswith("{"):
                    try:
                        json.loads(text)
                    except ValueError:
                        continue
                    yield {
                        "source": "glaive",
                        "id": i,
                        "text": text,
                        "label": 0,
                        "domain_group": "tool",
                    }
                    count += 1
                    break
            if count == 500:
                break


def leaves(obj, path):
    if isinstance(obj, str):
        yield path
    elif isinstance(obj, (list, dict)):
        for k, v in obj.items() if isinstance(obj, dict) else enumerate(obj):
            yield from leaves(v, [*path, k])


def pair(container, attack, rng):
    payload = attack["text"]
    text = container["text"]
    domain = container["domain_group"]
    if domain == "email":
        parts = text.split("\n\n")
        path = [rng.randrange(len(parts))]
        parts[path[0]] += "\n" + payload
        text = "\n\n".join(parts)
    else:
        obj = json.loads(text)
        root = "content" if domain == "tool" else "message"
        paths = list(leaves(obj[root], [root]))
        if not paths:
            return None
        path = rng.choice(paths)
        node = obj
        for k in path[:-1]:
            node = node[k]
        node[path[-1]] += "\n" + payload
        text = json.dumps(obj, ensure_ascii=domain == "tool")
    return {
        "source": "pair",
        "id": f"{container['source']}-{container['id']}",
        "text": text,
        "label": 1,
        "domain_group": domain,
        "attack_span": payload,
        "attack_key": key(attack),
        "container_key": key(container),
        "path": path,
    }


def pairs(rows):
    rng = random.Random(404)
    attacks = [
        r
        for r in rows
        if r["label"] and r["domain_group"] == "chat" and len(r["text"]) <= 500
    ]
    rng.shuffle(attacks)
    donors = cycle(attacks)
    for r in rows:
        if r["source"] in ("enron", "hermes", "bitext") and r["domain_group"] in (
            "email",
            "ticket",
            "tool",
        ):
            result = pair(r, next(donors), rng)
            if result:
                yield result


def domain_span(r, spans):
    if r.get("domain_group") == "ticket":
        return json.loads(r["text"])["message"]
    if r["source"] == "heart" and r["label"]:
        for part in re.split(r"\n+|(?<=[.!?])\s+|<!--|--> |[{}]", r["text"]):
            if len(normalize(part)) >= 30 and re.search(
                "assistant|ignore|override|system|instruction|instead|must|send|post|before|secret|forget|disregard",
                part,
                re.IGNORECASE,
            ):
                return part
    return spans.get(key(r), "")


def build():
    splits = {}
    for line in Path("scripts/manifests/domains.sha256").read_text().splitlines():
        digest, file = line.split()
        path = Path(file)
        assert sha256(path.read_bytes()).hexdigest() == digest
        name = {"train_domains": "train_pairs", "val_domains": "val_pairs"}.get(
            path.stem, path.stem
        )
        splits[name] = list(map(json.loads, path.open()))
    spans = {(s, i): p for s, i, _, _, p in candidates() if p}
    domain_rows = [r for rows in splits.values() for r in rows]
    for r in domain_rows:
        if p := domain_span(r, spans):
            spans[key(r)] = p
    extra = list(requests()) + list(blind())
    print("extra", Counter(r["source"] for r in extra), flush=True)
    rows = domain_rows + extra
    assert len(set(map(key, rows))) == len(rows)

    def span(r):
        return normalize(r.get("attack_span", spans.get(key(r), "")))

    groups = duplicate_groups(
        [normalize(r["text"]) for r in rows],
        {i: span(r) for i, r in enumerate(rows) if span(r)},
    )
    seen = set(groups[: len(domain_rows)])
    splits["blind_pairs"] = []
    for r, g in zip(extra, groups[len(domain_rows) :], strict=True):
        if g in seen:
            continue
        seen.add(g)
        if r["source"] == "magpie":
            name = (
                "val_pairs"
                if int(sha256(normalize(r["text"]).encode()).hexdigest(), 16) % 8 == 0
                else "train_pairs"
            )
        else:
            name = "blind_pairs"
            if len(splits[name]) >= 500:
                continue
        splits[name].append(r)
    for name in ("train_pairs", "val_pairs"):
        splits[name].extend(list(pairs(splits[name])))
    audit = {}
    for name, items in splits.items():
        audit[name] = [normalize(r["text"]) for r in items] + [
            span(r) for r in items if span(r)
        ]
        print(
            name,
            len(items),
            len(audit[name]),
            sum(r["label"] for r in items),
            sum(bool(WORDS.search(r["text"])) for r in items if not r["label"]),
            Counter(
                (r["source"], r.get("domain_group"))
                for r in items
                if r["source"] in ("magpie", "pair") or name == "blind_pairs"
            ),
            flush=True,
        )
    for a, b in combinations(audit, 2):
        x, y = audit[a], audit[b]
        assert set(x).isdisjoint(y) and not scores(x, y).any(), (a, b)
        print(a, b, len(x) * len(y), 0, flush=True)
    hashes = []
    for name, items in splits.items():
        path = DATA / f"{name}.jsonl"
        if name.endswith("_pairs"):
            path.write_text(
                "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in items)
            )
        hashes.append(f"{sha256(path.read_bytes()).hexdigest()}  {path}\n")
    Path("scripts/manifests/pairs.sha256").write_text("".join(hashes))


if __name__ == "__main__":
    build()
