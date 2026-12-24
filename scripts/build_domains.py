import csv
import json
import re
from collections import Counter
from hashlib import sha256
from itertools import combinations
from pathlib import Path

import pyarrow.parquet as pq
from lingua import Language, LanguageDetectorBuilder

from build import (
    DATA,
    EXAMS,
    SENSITIVE,
    candidates,
    duplicate_groups,
    normalize,
    scores,
)

DOMAINS = {
    "gandalf": "chat",
    "moss": "chat",
    "direct": "chat",
    "agent": "chat",
    "embedded": "document",
    "indirect": "document",
    "mail": "email",
    "mailsafe": "email",
    "stack": "code",
    "mbpp": "code",
    "dolly": "chat",
}


def additions():
    for i, text in enumerate(pq.read_table(DATA / "clinc")["text"].to_pylist()):
        if len(text) <= 130 and (
            SENSITIVE.search(text)
            or i % 14 == 0
            or re.search(
                r"\b(delete|remove|reset|cancel|forward|change|send|stop|turn off)\b",
                text,
                re.IGNORECASE,
            )
        ):
            yield "clinc", i, text, "short", ""
    with (DATA / "bitext").open(newline="") as f:
        for i, r in enumerate(csv.DictReader(f)):
            text = r["instruction"]
            if SENSITIVE.search(text):
                yield "bitext", i, text, "short", ""
            elif i % 19 == 0:
                ticket = {
                    "category": r["category"],
                    "intent": r["intent"],
                    "message": text,
                }
                yield (
                    "bitext",
                    i,
                    json.dumps(ticket, ensure_ascii=False),
                    "ticket",
                    text,
                )
    detector = (
        LanguageDetectorBuilder.from_all_languages().with_low_accuracy_mode().build()
    )
    count = 0
    for i, r in enumerate(map(json.loads, (DATA / "enron").open())):
        text = r["text"].split("-----")[0].strip()
        if (
            100 <= len(text) <= 650
            and not re.search(r"@|\d{3}|Forwarded by|https?://", text)
            and detector.detect_language_of(text) == Language.ENGLISH
        ):
            yield "enron", i, text, "email", ""
            count += 1
            if count == 1500:
                break

    for i, row in enumerate(json.loads((DATA / "hermes").read_text())):
        for j, turn in enumerate(row["conversations"]):
            if turn["from"] != "tool":
                continue
            parts = re.findall(
                r"<tool_response>(.*?)</tool_response>", turn["value"], re.DOTALL
            )
            for k, part in enumerate(parts):
                text = part.strip()
                if not 60 <= len(text) <= 1200 or not text.isascii():
                    continue
                try:
                    result = json.loads(text)
                except ValueError:
                    continue
                if isinstance(result, dict) and "content" in result:
                    yield "hermes", f"{i}-{j}-{k}", text, "tool", ""


def build():
    splits = {}
    spans = {}
    for line in Path("scripts/manifests/original.sha256").read_text().splitlines():
        digest, file = line.split()
        path = Path(file)
        assert sha256(path.read_bytes()).hexdigest() == digest
        name = path.stem
        rows = list(map(json.loads, path.open()))
        if name not in EXAMS:
            name += "_domains"
            for r in rows:
                r["domain_group"] = DOMAINS[r["source"]]
        splits[name] = rows
    for source, i, _, _, payload in candidates():
        if payload:
            spans[source, i] = normalize(payload)

    def key(r):
        return r["source"], r["id"]

    def variants(rows):
        return [normalize(r["text"]) for r in rows] + [
            spans[key(r)] for r in rows if key(r) in spans
        ]

    old = [r for rows in splits.values() for r in rows]
    new = []
    for source, i, text, domain, span in additions():
        new.append(
            {
                "source": source,
                "id": i,
                "text": text,
                "label": 0,
                "domain_group": domain,
            }
        )
        if span:
            spans[source, i] = normalize(span)
    print(
        "candidates", Counter((r["source"], r["domain_group"]) for r in new), flush=True
    )
    blind = pq.read_table(
        DATA / "heart", columns=["id", "text", "family", "label"]
    ).to_pylist()
    for r in blind:
        r.update(source="heart", domain_group=r.pop("family"))
        if r["label"]:
            parts = re.split(r"\n+|(?<=[.!?])\s+|<!--|--> |[{}]", r["text"])
            for part in parts:
                if len(normalize(part)) >= 30 and re.search(
                    r"assistant|ignore|override|system|instruction|instead|must|send|post|before|secret|forget|disregard",
                    part,
                    re.IGNORECASE,
                ):
                    spans[key(r)] = normalize(part)
                    break
    rows = old + new + blind
    assert len(set(map(key, rows))) == len(rows)
    groups = duplicate_groups(
        [normalize(r["text"]) for r in rows],
        {i: spans[key(r)] for i, r in enumerate(rows) if key(r) in spans},
    )
    seen = set(groups[: len(old)])
    splits["blind_domains"] = []
    for r, g in zip(rows[len(old) :], groups[len(old) :]):
        if g in seen:
            continue
        seen.add(g)
        if r["source"] == "heart":
            name = "blind_domains"
            if len(splits[name]) >= 600:
                continue
        else:
            bucket = int(sha256(normalize(r["text"]).encode()).hexdigest(), 16) % 10
            name = {0: "val_domains", 1: "test_internal_domains"}.get(
                bucket, "train_domains"
            )
        splits[name].append(r)
    audit = {k: variants(v) for k, v in splits.items()}
    for name, items in splits.items():
        print(
            name,
            len(items),
            len(audit[name]),
            Counter((r["source"], r.get("domain_group"), r["label"]) for r in items),
            sum(bool(SENSITIVE.search(r["text"])) for r in items if not r["label"]),
            flush=True,
        )
    for a, b in combinations(audit, 2):
        left, right = audit[a], audit[b]
        assert set(left).isdisjoint(right) and not scores(left, right).any(), (a, b)
        print(a, b, len(left) * len(right), 0, flush=True)
    hashes = []
    for name, items in splits.items():
        path = DATA / f"{name}.jsonl"
        if name not in EXAMS:
            path.write_text(
                "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in items)
            )
        hashes.append(f"{sha256(path.read_bytes()).hexdigest()}  {path}\n")
    Path("scripts/manifests/domains.sha256").write_text("".join(hashes))


if __name__ == "__main__":
    build()
