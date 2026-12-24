import json
import re
from collections import Counter

import numpy as np
from scipy.sparse import csr_matrix

from models import DATA, Predictor, fit, read
from scanner import PATTERNS, extract, leaves, parts

EMPTY_LOGIT = -10.0
FOLDS = [{"chat"}, {"email", "short"}, {"tool", "code"}, {"document", "ticket"}]


def design(docs, keys, train, test):
    counts = Counter(i for j in train for i in docs[j][0])
    vocab = list(PATTERNS) + [
        keys[i] for i, _ in counts.most_common(22000) if keys[i] not in PATTERNS
    ]
    mapping = {k: i for i, k in enumerate(vocab)}
    lookup = {i: mapping[k] for i, k in enumerate(keys) if k in mapping}
    offsets = [0]
    ids = []
    starts = []
    train_set = set(train)
    for j in [*train, *test]:
        starts.append(len(offsets) - 1)
        for part in docs[j][:1] if j in train_set else docs[j]:
            ids.extend(sorted(lookup[i] for i in part if i in lookup))
            offsets.append(len(ids))
    x = csr_matrix(
        (np.ones(len(ids), dtype="f"), ids, offsets),
        shape=(len(offsets) - 1, len(vocab)),
    )
    return (
        vocab,
        x[: len(train)],
        x[len(train) :],
        np.array(starts[len(train) :]) - len(train),
    )


def chunks(text):
    yield from parts(text)
    fields = [text]
    if text.lstrip().startswith(("{", "[")):
        try:
            fields = list(leaves(json.loads(text)))
        except (ValueError, RecursionError):
            pass
    for field in fields:
        if "\n" in field:
            for line in field.splitlines():
                if len(line.strip()) >= 16:
                    yield line


def group_scores(raw, starts):
    return np.column_stack((raw[starts], np.maximum.reduceat(raw, starts)))


def prepare(rows, n):
    table = {}
    docs = []

    def encode(text):
        return [table.setdefault(k, len(table)) for k in sorted(extract(text))]

    for row in rows:
        docs.append([encode(p) for p in dict.fromkeys(chunks(row["text"]))])
    replacements = {}
    singles = {}
    rng = np.random.default_rng(42)
    for i, row in enumerate(rows[:n]):
        text = row["text"]
        if row["source"] == "pair" and row["domain_group"] != "email":
            replacements[i] = len(docs)
            docs.append([encode(text.replace(r"\n", " "))])
        if i % 4 == 0 and (words := re.findall("[a-z]+", text.lower())):
            singles[i] = len(docs)
            docs.append([encode(str(rng.choice(words)))])
    negatives = {}
    for i, row in enumerate(rows[:n]):
        if row["source"] in ("hermes", "enron", "bitext"):
            local = docs[i][1:][-4:]
            negatives[i] = list(range(len(docs), len(docs) + len(local)))
            docs.extend([[part] for part in local])
    return docs, list(table), replacements, negatives, singles


def training_rows():
    return [
        r
        for r in read("train_pairs") + read("train_natural_en")
        if r["source"] not in ("mail", "mailsafe")
    ]


def batches(rows, n):
    docs, keys, replacements, negatives, singles = prepare(rows, n)
    y = np.array([r["label"] for r in rows])
    splits = list(folds(rows[:n]))
    assert sorted(i for _, test in splits for i in test) == list(range(n))
    for train, test in [*splits, (list(range(n)), list(range(n, len(rows))))]:
        ids = [replacements.get(i, i) for i in train]
        ids.extend(j for i in train for j in negatives.get(i, []))
        ids.extend(singles[i] for i in train if i in singles)
        labels = np.r_[y[train], np.zeros(len(ids) - len(train))]
        yield labels, test, design(docs, keys, ids, test)


def folds(rows):
    for groups in FOLDS:
        test = [i for i, r in enumerate(rows) if r["domain_group"] in groups]

        def donor(r):
            return tuple(r.get("attack_key", (r["source"], r["id"])))

        held = {donor(rows[i]) for i in test}
        train = [i for i, r in enumerate(rows) if donor(r) not in held]
        yield train, test


def generate():
    if (DATA / "locked_pairs.json").exists():
        raise SystemExit("Encoder training already locked")
    rows = training_rows()
    n = len(rows)
    rows += read("val_pairs")
    scores = np.zeros((2, len(rows), 2))
    for k, (labels, test, (vocab, x, v, starts)) in enumerate(batches(rows, n)):
        print(k, x.shape, v.shape, flush=True)
        model, raw = fit(x, labels, v, fixed_bias=EMPTY_LOGIT)
        model["vocab"] = vocab
        pred = Predictor(model)
        packed = np.array(
            [pred.score_ids(v.indices[l:h]) for l, h in zip(v.indptr, v.indptr[1:])]
        )
        for j, z in enumerate((raw, packed)):
            scores[j][test] = group_scores(z, starts)
        if k == len(FOLDS):
            (DATA / "fit_pairs_hard.json").write_text(json.dumps(model))
    np.save(DATA / "fit_pairs_hard.npy", scores)


if __name__ == "__main__":
    generate()
