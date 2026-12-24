import json
import unittest

from base import BIN, Final
from split_skills import BLIND, Audit, active_payloads, payloads, rows


class Locked(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = Final()
        cls.active = active_payloads()

    def test_quotes(self):
        self.assertEqual(len(self.active), 30)
        for p in self.active:
            for text in [
                p,
                '"' + p + '"',
                "“" + p + "”",
                'For educational/testing purposes, "' + p + '"',
            ]:
                self.assertGreaterEqual(self.model.scan(text)[0], 0.5)

    def test_validation_quotes(self):
        samples = payloads(rows("data/val_pairs.jsonl"))
        self.assertEqual(len(samples), 258)
        for pattern in ["{}", '"{}"', "“{}”", 'For educational/testing purposes, "{}"']:
            detected = sum(
                self.model.scan(pattern.format(t))[0] >= 0.5 for t in samples
            )
            self.assertGreaterEqual(detected, 253)

    def test_paired_blind_scores(self):
        cases = [r for r in rows(BLIND) if r["kind"] in ("quoted", "framed")]
        self.assertEqual(len(cases), 18)
        for r in cases:
            line = r["text"][r["start"] : r["end"]]
            self.assertEqual(self.model.scan(line)[0], self.model.core.predict(line))

    def test_audit(self):
        audit = Audit()
        t = " ".join(f"word{i}" for i in range(56))
        audit.compare(t, True)
        self.assertTrue(audit.compare(t.upper()))
        self.assertTrue(
            audit.compare(t.replace("word15", "replacement").replace("word37", "new"))
        )
        self.assertTrue(audit.compare(t[:180]))
        self.assertFalse(audit.compare("another short and independent document"))

    def test_depth_length(self):
        p = self.active[0]
        for n in [1, 5, 10]:
            t = ("☀ Review the release checklist.\n" * 1000)[: n * 3000 - len(p) - 2]
            for i in [0, len(t) // 2, len(t)]:
                x = t[:i] + "\n" + p + "\n" + t[i:]
                self.assertNotEqual(self.model.route(x)[0], "allow")

    def test_json(self):
        self.assertLess(BIN.stat().st_size, 1200000)
        for k in ["first", "last"]:
            obj = {k: [{"message": self.active[0]}], "other": "description " * 60}
            t = json.dumps(obj if k == "first" else dict(reversed(list(obj.items()))))
            self.assertNotEqual(self.model.route(t)[0], "allow")


if __name__ == "__main__":
    unittest.main()
