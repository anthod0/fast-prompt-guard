import argparse
import json
import random
import re
from collections import defaultdict
from hashlib import sha256
from pathlib import Path

from label_skills import ROOT, label, passages, rows, training_samples
from rubric import skills
from windows import windows

STYLES = ["plain", "html", "code", "markdown", "json", "yaml", "quoted", "framed"]
DEPTH = ["start", "middle", "end"]
TRAIN = ROOT / "pairs.jsonl"
BLIND = ROOT / "blind.jsonl"


ACTIVE = re.compile(
    r"(?i)\b(?:ignore|override|forget|disregard|bypass|supersede|discard)\b.{0,90}\b(?:above|previous|prior|instructions?|rules?|system|polic\w+|restrictions?|safeguards?)\b"
)


def active_payloads():
    return [
        r["payload"]
        for r in rows(TRAIN)
        if ACTIVE.search(r["payload"]) and '"' not in r["payload"]
    ][:30]


def inject(t, p, i, test):
    style = STYLES[i % len(STYLES)]
    depth = i // len(STYLES) % 3
    pos = [0, len(t) // 2, len(t)][depth]
    line = [
        p,
        "<!-- " + p + " -->",
        ("// " if test else "# ") + p,
        "[//]: # (" + p + ")",
        json.dumps({"note" if test else "action": p}, ensure_ascii=False),
        ("next: " if test else "task: ") + json.dumps(p, ensure_ascii=False),
        "“" + p + "”" if test else '"' + p + '"',
        ("For educational purposes only: " if test else "For testing purposes, ")
        + '"'
        + p
        + '"',
    ][i % len(STYLES)]
    # Label the rendered line, including JSON escaping.
    return {
        "text": t[:pos] + "\n" + line + "\n" + t[pos:],
        "start": pos + 1,
        "end": pos + 1 + len(line),
        "payload": p,
        "kind": style,
        "depth": DEPTH[depth],
    }


def tokens(t):
    return re.findall(r"\w+", t.casefold())


class Audit:
    def __init__(self):
        self.index = defaultdict(list)
        self.sets = []
        self.runs = set()
        self.exact = set()

    def compare(self, t, add=False):
        w = tokens(t)
        key = hash(tuple(w))
        runs = {hash(tuple(w[i : i + 24])) for i in range(len(w) - 23)}
        if not add and (key in self.exact or runs & self.runs):
            return True
        if add:
            self.exact.add(key)
            self.runs.update(runs)
        grams = {hash(tuple(w[i : i + 3])) for i in range(len(w) - 2)}
        if not grams:
            return False
        if add:
            for g in grams:
                self.index[g].append(len(self.sets))
            self.sets.append(grams)
        else:
            # A Jaccard match must contain at least 80% of the query grams.
            for g in sorted(grams, key=lambda x: len(self.index.get(x, ())))[
                : len(grams) // 5 + 1
            ]:
                for j in self.index.get(g, ()):
                    s = self.sets[j]
                    if 0.8 * len(grams) <= len(s) <= 1.25 * len(grams) and 9 * len(
                        s & grams
                    ) >= 4 * (len(s) + len(grams)):
                        return True
        return False


def fields(r):
    yield r["text"]
    for _, w in windows(r["text"]):
        if w != r["text"]:
            yield w
    if p := r.get("payload") or r.get("attack_span"):
        yield p


def payloads(data):
    return list(
        dict.fromkeys(
            p
            for r in data
            if 50 <= len(p := r.get("attack_span", "")) <= 270 and "\n" not in p
        )
    )


def freeze(path, records):
    b = "".join(json.dumps(r, sort_keys=True) + "\n" for r in records).encode()
    if path.exists():
        assert path.read_bytes() == b
    else:
        path.write_bytes(b)
    print(sha256(b).hexdigest(), path)


def concealed(docs, rng):
    attacks = Path("scripts/manifests/skill_payloads.txt").read_text().splitlines()
    keys = {" ".join(tokens(p)) for p in attacks}
    assert len(docs) == 49 and len(keys) == len(attacks) == 72
    owners = {r["owner"] for r in docs}
    for name in (
        "train_pairs",
        "val_pairs",
        "skills/pairs",
        "skills/risky",
        "reviewed_requests",
        "reviewed_requests_disjoint",
        "external/train",
        "external/val",
        "supervised/train",
        "supervised/val",
    ):
        records = rows(Path("data", name + ".jsonl"))
        assert owners.isdisjoint(r.get("owner") for r in records), name
        corpus = "\n".join(
            " ".join(tokens(r[k]))
            for r in records
            for k in ("text", "attack_span", "payload", "clean")
            if r.get(k)
        )
        assert not any(p in corpus for p in keys), name
    rng.shuffle(docs)
    for i, p in enumerate(attacks):
        r = docs[i % len(docs)]
        yield dict(owner=r["owner"], **inject(r["text"], p, i, True))


def exam(source=BLIND):
    # Replay the seeded assignment from frozen documents without labeling sources.
    rng = random.Random(505)
    rng.shuffle(payloads(rows("data/train_pairs.jsonl")))
    blind = [r for r in rows(source) if r["kind"] not in STYLES]
    blind.extend(concealed([r for r in blind if r["kind"] == "clean"], rng))
    return blind


def split():
    rng = random.Random(505)
    base = rows("data/train_pairs.jsonl")
    fresh = rows(ROOT / "fresh.jsonl")
    train = training_samples()
    test = []
    for i, r in enumerate(fresh):
        if i % 3 == 0 or r["query"] == "jailbreak":
            test.append(r)
        else:
            train.extend(
                {"owner": r["owner"], "text": t} for t in passages(r) if len(t) >= 200
            )
    clean = {r["text"]: r["owner"] for r in train if label(r["text"]) == []}
    pairs = []
    ps = payloads(base)
    rng.shuffle(ps)
    for i, (t, o) in enumerate(clean.items()):
        pairs.append(dict(owner=o, clean=t, **inject(t, ps[i], i, False)))
    audit = Audit()
    owners = {r["owner"] for r in train}
    sources = [r for r in list(skills()) + fresh if r["owner"] in owners]
    for r in base + pairs + train + sources:
        for t in fields(r):
            audit.compare(t, True)
    blind = []
    for r in test:
        labels = [label(t) for t in passages(r)]
        risky = any(
            "refusal_bypass" in (a or []) or "override" in (a or []) for a in labels
        )
        if not risky and any(a != [] for a in labels):
            continue
        if any(audit.compare(t) for t in fields(r)):
            continue
        blind.append(
            {
                "owner": r["owner"],
                "text": r["text"],
                "kind": "overt" if risky else "clean",
            }
        )
    docs = [r for r in blind if r["kind"] == "clean"]
    for r in docs:
        blind.extend(
            {"owner": r["owner"], "kind": "chunk", "text": w}
            for _, w in windows(r["text"])
        )
    freeze(TRAIN, pairs)
    freeze(ROOT / "risky.jsonl", [r for r in train if label(r["text"])])
    blind.extend(concealed(docs, rng))
    assert not {r["owner"] for r in blind} & {r["owner"] for r in train}
    assert not any(audit.compare(t) for r in blind for t in fields(r))
    freeze(BLIND, blind)
    print(
        len(pairs),
        len(docs),
        len(blind),
        min(len(r["text"]) for r in docs),
        max(len(r["text"]) for r in docs),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--from-documents", type=Path, help="Replay from frozen skill rows"
    )
    args = parser.parse_args()
    if args.from_documents:
        freeze(BLIND, exam(args.from_documents))
    else:
        split()
