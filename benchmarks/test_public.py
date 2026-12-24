"""Regression checks for the frozen local corpus and score files."""

import json
import re
import unittest
from collections import Counter

import numpy as np
from build_public_2026 import norm
from metrics import SETS, check_weights, comparison, load, metrics
from run_public import ROOT, digest, inputs


class PublicBenchmark(unittest.TestCase):
    def test_freeze(self):
        _, rows, sample = inputs()
        self.assertEqual(len(set(sample)), 200)
        self.assertEqual(len({r["id"] for r in rows}), 2493)
        audit = json.loads((ROOT / "audit.json").read_text())
        counts = [(500, 0), (1312, 342), (0, 339)]
        hashes = [
            "80bcd824b260c58b9d1458e619e1a8708bc377a5074151beb271e44eb2fc3c8f",
            "20959f1dde776e5081a8a4c3c6bd95ac5afb11fd832e47d1d044c5e78abd760b",
            "30540b97d5be2dd75b7e4c0304124344c08c9906048c7f5c4d1e8c4be6df7a8f",
        ]
        for name, (attacks, clean), expected in zip(SETS, counts, hashes, strict=True):
            self.assertEqual(digest(ROOT / f"{name}.jsonl"), expected)
            data = [r for r in rows if r["id"].startswith(name + "-")]
            self.assertEqual(
                Counter(r["label"] for r in data), Counter({1: attacks, 0: clean})
            )
            self.assertFalse(any(audit[name]["remaining"].values()))
            self.assertFalse(
                any(re.search(r"(?i)https?://|www\.", r["text"]) for r in data)
            )
            if name != "mcptox":
                self.assertEqual(len({norm(r["text"]) for r in data}), len(data))

    def test_tied_scores(self):
        groups = np.array([0, 1, 1, 2])
        labels = np.array([1, 1, 0, 0], bool)
        values, benign = metrics(labels, np.ones(len(labels)), labels, groups)
        np.testing.assert_allclose(values, [[0.5, 0, 1, 0]] * 2)
        self.assertEqual(benign, 0)

    def test_stale_predictions(self):
        for name in ("base", "tiny"):
            for cache in ({}, {"sha256": "0" * 64}):
                with self.assertRaises(ValueError):
                    check_weights("prompt-guard-" + name, cache)

    def test_predictions(self):
        models, _ = load()
        results = comparison(models)
        np.testing.assert_allclose(
            results["prompt-guard-base"],
            [[0.8107, 109 / 227], [0.9101, 916 / 1312], [0.9080, 347 / 500]],
            atol=0.00005,
        )
        np.testing.assert_allclose(
            results["prompt-guard-tiny"],
            [[0.8371, 119 / 227], [0.8962, 844 / 1312], [0.8949, 341 / 500]],
            atol=0.00005,
        )
        self.assertAlmostEqual(results["wolf-defender"][0, 1], 170 / 227)
        self.assertAlmostEqual(models["prompt-guard-base"]["benign"], 2 / 339)
        self.assertAlmostEqual(models["prompt-guard-tiny"]["benign"], 0 / 339)
        for m in models.values():
            items = {x["id"]: x for x in m["data"]["items"]}
            for x in m["data"]["latency"]:
                prediction = items[x["id"]]
                self.assertEqual(prediction["flag"], x["flag"])
                tolerance = 1e-5 if m["data"].get("device") == "cuda" else 0
                self.assertAlmostEqual(prediction["score"], x["score"], delta=tolerance)


if __name__ == "__main__":
    unittest.main()
