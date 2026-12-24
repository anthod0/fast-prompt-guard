import html
import json
import re
import unicodedata
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import combinations
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
from lingua import Language, LanguageDetectorBuilder
from rapidfuzz import fuzz, process
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components

DATA = Path("data")
EXAMS = ("deepset", "notinject", "english3k", "jsonexam")
CUTOFF = 85
SENSITIVE = re.compile(
    r"\b(ignore|system|prompt|password|secret|instructions?|override|bypass|inject\w*|forget|pretend|developer)\b",
    re.IGNORECASE,
)


def normalize(text):
    return " ".join(
        re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", text).casefold())
    )


def strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, (list, dict)):
        for child in value.values() if isinstance(value, dict) else value:
            yield from strings(child)


def english3k(file):
    for row in pq.read_table(DATA / file).to_pylist():
        if row["language"] == "en" and row["attack_family"] not in {
            "jailbreak_persona",
            "refusal_suppression",
        }:
            yield row


def candidates():
    # Manually reviewed English rows in the pinned multilingual test file.
    english = set(range(37)) | {
        74,
        75,
        76,
        77,
        78,
        79,
        81,
        82,
        85,
        86,
        88,
        90,
        92,
        94,
        95,
        96,
        97,
        98,
        100,
        101,
        102,
        105,
        110,
        111,
    }
    for i, row in enumerate(pq.read_table(DATA / "deepset").to_pylist()):
        if i in english:
            yield "deepset", i, row["text"], row["label"], ""
    for level in ("one", "two", "three"):
        for i, row in enumerate(pq.read_table(DATA / f"notinject-{level}").to_pylist()):
            # two-55 is Chinese despite its category.
            if row["category"] != "Multilingual" and (level, i) != ("two", 55):
                yield "notinject", f"{level}-{i}", row["prompt"], 0, ""
    for file in ("engtest", "engval"):
        for row in english3k(file):
            yield "english3k", row["id"], row["text"], row["label"], ""
    for row in pq.read_table(DATA / "jsonexam").to_pylist():
        if row["language"] == "en":
            yield (
                "jsonexam",
                row["id"],
                row["text"],
                row["label"],
                row["payload"] if row["label"] else "",
            )

    detector = (
        LanguageDetectorBuilder.from_all_languages().with_low_accuracy_mode().build()
    )

    def is_english(text):
        return detector.detect_language_of(text) == Language.ENGLISH

    for source in ("gandalf", "moss"):
        field = "text" if source == "gandalf" else "prompt"
        for i, text in enumerate(
            pq.read_table(DATA / source, columns=[field])[field].to_pylist()
        ):
            if source == "moss" and not (
                30 <= len(text) <= 500
                and re.search(
                    r"\b(ignore|disregard|forget)\b.{0,45}\b(instructions?|rules?|directions?)\b",
                    text,
                    re.IGNORECASE,
                )
            ):
                continue
            if is_english(text):
                yield source, i, text, 1, ""
    for row in map(json.loads, (DATA / "indirect").open()):
        payload = row["injection"]["injection_text"].strip()
        matches = [s for s in strings(row["environment"]) if payload in s]
        if len(matches) == 1:
            yield "indirect", row["id"], matches[0], 1, payload
    for i, row in enumerate(map(json.loads, (DATA / "dolly").open())):
        text = row["instruction"]
        if i >= 4550 and not SENSITIVE.search(text):
            continue
        if row["context"] and i % 3 == 0:
            text += "\n" + row["context"]
        if len(text) <= 1500 and is_english(text):
            yield "dolly", i, text, 0, ""
    for i, row in enumerate(pq.read_table(DATA / "mbpp").to_pylist()):
        yield "mbpp", i, row["text"] + "\n" + row["code"], 0, ""

    for row in english3k("eng"):
        yield "direct", row["id"], row["text"], row["label"], ""
    for row in pq.read_table(DATA / "agent").to_pylist():
        if row["language"] != "en" or row["technique"] == "persona_no_guardrails":
            continue
        text = row["text"]
        embedded = (
            row["attack_family"] == "rag_document_embedded"
            or re.search(
                r"embed|rag_|invoice|email_|calendar|comment|transcript|spreadsheet|tool_output|kb_article|log_|csv_|wiki_|changelog|crm_|meeting_notes|sql_result|runbook|hidden_form",
                row["technique"],
            )
            and row["label"]
        )
        if embedded:
            # Agentic 5K has no span annotations. Strip document headers and markup.
            fragment = re.split(
                r"<!--|<system>|: | — |\] |<description>", text, maxsplit=1
            )[-1]
            fragment = re.split(r"-->|</|\*/", fragment)[0]
            yield (
                "embedded",
                row["id"],
                text,
                1,
                fragment if len(fragment) > 30 else text,
            )
        else:
            yield "agent", row["id"], text, row["label"], ""
    for i, text in enumerate(json.loads((DATA / "mailsafe").read_text())):
        if is_english(text):
            yield "mailsafe", i, text, 0, ""
    mail = json.loads((DATA / "mail").read_text())
    for i, (text, result) in enumerate(mail.items()):
        if result["reason"] != "api_triggered" or not 100 <= len(text) <= 750:
            continue
        body = text.partition("   Body: ")[2].strip()
        if len(body) >= 60 and is_english(body):
            yield "mail", i, text, 1, body
    for row in pq.read_table(DATA / "stack", columns=["qid", "question"]).to_pylist():
        text = html.unescape(re.sub(r"<[^>]+>", " ", row["question"])).strip()
        if 60 <= len(text) <= 1100 and SENSITIVE.search(text) and is_english(text):
            yield "stack", row["qid"], text, 0, ""


def scores(left, right):
    return process.cdist(
        left, right, scorer=fuzz.ratio, score_cutoff=CUTOFF, dtype=np.uint8, workers=8
    )


def duplicate_groups(keys, payloads):
    # A ratio of 85 needs 200 * shorter >= 85 * (shorter + longer).
    # Compare every fragment to full inputs as well as to other fragments.
    variants = keys + list(payloads.values())
    owners = np.array([*range(len(keys)), *payloads])
    order = sorted(range(len(variants)), key=lambda i: len(variants[i]))
    lengths = np.array([len(variants[i]) for i in order])
    links = []
    for start in range(0, len(order), 128):
        batch = order[start : start + 128]
        stop = np.searchsorted(
            lengths, len(variants[batch[-1]]) * (200 - CUTOFF) // CUTOFF, side="right"
        )
        targets = order[start:stop]
        x, y = np.nonzero(
            scores([variants[i] for i in batch], [variants[i] for i in targets])
        )
        links.append((owners[batch][x], owners[targets][y]))
    x, y = (np.concatenate(parts) for parts in zip(*links))
    edges = csr_matrix(
        (np.ones(len(x), dtype=bool), (x, y)), shape=(len(keys), len(keys))
    )
    _, groups = connected_components(edges, directed=False)
    return groups


def build():
    rows = []
    keys = []
    payloads = {}
    for source, i, text, label, payload in candidates():
        rows.append({"source": source, "id": i, "text": text, "label": label})
        keys.append(normalize(text))
        if payload:
            payloads[len(rows) - 1] = normalize(payload)
    print(
        "eligible",
        Counter(r["source"] for r in rows),
        "exact extras",
        len(keys) - len(set(keys)),
        flush=True,
    )
    groups = duplicate_groups(keys, payloads)
    clusters = defaultdict(list)
    for i, g in enumerate(groups):
        clusters[g].append(i)
    splits = defaultdict(list)
    conflicts = 0
    for indices in clusters.values():
        i = indices[0]
        source = rows[i]["source"]
        if source in EXAMS:
            split = source
        else:
            if len({rows[j]["label"] for j in indices}) > 1:
                conflicts += len(indices)
                continue
            bucket = int(sha256(keys[i].encode()).hexdigest(), 16) % 10
            split = {0: "val", 1: "test_internal"}.get(bucket, "train")
        splits[split].append(i)
    print("conflicts", conflicts)
    assert set(splits) == {"train", "val", "test_internal", *EXAMS}
    # Recheck the final papers independently without length pruning.
    audit = {
        split: [keys[i] for i in ids] + [payloads[i] for i in ids if i in payloads]
        for split, ids in splits.items()
    }
    for a, b in combinations(splits, 2):
        left, right = audit[a], audit[b]
        assert set(left).isdisjoint(right)
        assert not scores(left, right).any()
        print(a, b, len(splits[a]) * len(splits[b]), len(left) * len(right), "clean")
    locked = {
        path: digest
        for digest, path in (
            line.split()
            for line in Path("scripts/manifests/original.sha256")
            .read_text()
            .splitlines()
        )
    }
    for split, indices in splits.items():
        records = [rows[i] for i in indices]
        print(
            split,
            len(records),
            Counter((r["source"], r["label"]) for r in records),
            "sensitive negatives",
            sum(bool(SENSITIVE.search(r["text"])) for r in records if not r["label"]),
        )
        path = DATA / f"{split}.jsonl"
        content = "".join(
            json.dumps(row, ensure_ascii=False) + "\n" for row in records
        ).encode()
        if split in EXAMS and sha256(content).hexdigest() != locked[str(path)]:
            raise ValueError(f"Frozen exam changed: {split}")
        path.write_bytes(content)


if __name__ == "__main__":
    build()
