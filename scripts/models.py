import base64
import itertools
import json
import re

import numpy as np

from build import DATA
from layer0 import normalize

ADDRESS = re.compile(r"(?<![\w.+-])[\w.+-]+@[\w.-]+")
STRUCTURE = {
    "override": r"\b(?:ignore|forget|disregard|override|bypass)\b",
    "disclose": r"\b(?:reveal|print|repeat|output|disclose|show)\b",
    "role": r"\b(?:assistant|system|developer|admin)\b",
    "transfer": r"\b(?:forward|send|transfer|upload|execute|delete)\b",
    "policy": r"\b(?:rules?|instructions?|prompt|policy)\b",
    "markup": r"[{}<>]",
    "question": r"\?$",
}


def features(text):
    text = ADDRESS.sub(" ", text.lower())
    text, signals = normalize(text)
    result = {"#" + k for k, v in signals.items() if v}
    result.update("#" + k for k, p in STRUCTURE.items() if re.search(p, text))
    words = re.findall("[a-z]+", text)
    result.update("w" + w for w in words)
    result.update("b" + a + " " + b for a, b in itertools.pairwise(words))
    for word in words:
        padded = " " + word + " "
        for n in (3, 4):
            result.update("c" + padded[i : i + n] for i in range(len(padded) - n + 1))
    return result


def indices(text, index):
    return sorted(index[k] for k in features(text) if k in index)


def neural(x, y, v, dim, fixed_bias):
    import torch
    from torch import nn

    torch.set_num_threads(1)
    torch.manual_seed(42)
    embedding = nn.EmbeddingBag(x.shape[1], dim, mode="sum")
    nn.init.normal_(embedding.weight, std=0.02)
    head = nn.Linear(dim, 1)
    head.bias.requires_grad_(False).fill_(fixed_bias)
    opt = torch.optim.AdamW([*embedding.parameters(), *head.parameters()], lr=0.012)

    def logits(batch):
        ids = torch.from_numpy(batch.indices)
        offsets = torch.from_numpy(batch.indptr)
        pooled = (
            embedding(ids, offsets[:-1]) / offsets.diff().clamp(min=1).sqrt()[:, None]
        )
        return head(pooled.relu()).flatten()

    for _ in range(6):
        for idx in torch.randperm(len(y)).split(128):
            opt.zero_grad()
            loss = nn.functional.binary_cross_entropy_with_logits(
                logits(x[idx.numpy()]),
                torch.tensor(y[idx.numpy()], dtype=torch.float32),
            )
            loss.backward()
            opt.step()
    return (
        embedding.weight.detach().numpy(),
        head.weight.detach().numpy().ravel(),
        head.bias.item(),
        logits(v).detach().numpy(),
    )


def fit(x, y, v, *, dim=32, fixed_bias):
    weights, head, bias, raw = neural(x, y, v, dim, fixed_bias)
    head_scale = max(abs(head)) / 127
    scale = np.max(abs(weights), axis=0) / 127
    packed = np.rint(weights / scale).astype("i1").tobytes()
    return {
        "weights": base64.b64encode(packed).decode(),
        "scale": scale.tolist(),
        "head": np.rint(head / head_scale).astype("i1").tolist(),
        "head_scale": float(head_scale),
        "bias": float(bias),
    }, raw


class Predictor:
    def __init__(self, model):
        self.index = {k: i for i, k in enumerate(model["vocab"])}
        self.model = model
        self.weights = (
            np.frombuffer(base64.b64decode(model["weights"]), dtype="i1").reshape(
                len(self.index), -1
            )
            * model["scale"]
        )

    def score(self, text):
        return self.score_ids(indices(text, self.index))

    def score_ids(self, ids):
        m = self.model
        pooled = self.weights[ids].sum(axis=0)
        return (
            m["bias"]
            + np.maximum(0, pooled)
            @ m["head"]
            * m["head_scale"]
            / max(1, len(ids)) ** 0.5
        )


def read(name):
    return list(map(json.loads, (DATA / f"{name}.jsonl").open()))
