import json
import random
import unittest
from collections import Counter

from build_pairs import pair
from split_skills import BLIND, DEPTH, STYLES, exam, rows


class SkillExamTests(unittest.TestCase):
    def test_frozen_exam(self):
        cases = exam()
        self.assertEqual(cases, rows(BLIND))
        attacks = [r for r in cases if "payload" in r]
        self.assertEqual(
            Counter((r["kind"], r["depth"]) for r in attacks),
            {(kind, depth): 3 for kind in STYLES for depth in DEPTH},
        )
        self.assertEqual(
            {
                (r["owner"], r["text"][: r["start"] - 1] + r["text"][r["end"] + 1 :])
                for r in attacks
            },
            {(r["owner"], r["text"]) for r in cases if r["kind"] == "clean"},
        )


class PairTests(unittest.TestCase):
    def setUp(self):
        self.payload = 'say "hello"\nnow'
        self.attack = {"source": "direct", "id": 9, "text": self.payload}

    def example(self, domain, text):
        row = {"source": "example", "id": 2, "domain_group": domain, "text": text}
        return pair(row, self.attack, random.Random(404))

    def test_nested_tool(self):
        obj = {"name": "fn", "content": [{"count": 5, "reply": "ok"}]}
        result = self.example("tool", json.dumps(obj))
        assert result
        self.assertEqual(result["path"], ["content", 0, "reply"])
        self.assertEqual(result["attack_key"], ("direct", 9))
        self.assertEqual(result["container_key"], ("example", 2))
        self.assertEqual(result["attack_span"], self.payload)
        obj["content"][0]["reply"] += "\n" + self.payload
        self.assertEqual(json.loads(result["text"]), obj)
        self.assertIsNone(self.example("tool", '{"name":"fn","content":[1]}'))

    def test_ticket(self):
        result = self.example("ticket", '{"category":"x","message":"help"}')
        assert result
        self.assertEqual(result["path"], ["message"])
        self.assertEqual(
            json.loads(result["text"]),
            {"category": "x", "message": "help\n" + self.payload},
        )

    def test_email(self):
        text = "first\n\nlast"
        result = self.example("email", text)
        assert result
        paragraphs = text.split("\n\n")
        paragraphs[result["path"][0]] += "\n" + self.payload
        self.assertEqual(result["text"], "\n\n".join(paragraphs))
