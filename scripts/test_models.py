import unittest

from layer0 import normalize
from models import Predictor, features


class ModelTests(unittest.TestCase):
    def test_smuggling(self):
        text, signals = normalize("ＩＧ\u200bＮоＲＥ\U000e0061\u2066 %41%42 a.b.c.d")
        self.assertEqual(text, "ignore %41%42 a.b.c.d")
        self.assertEqual(
            signals,
            {
                "tags": 1,
                "hidden": 2,
                "folded": 1,
                "compat": 1,
                "encoded": 1,
                "split": 1,
            },
        )

    def test_mail(self):
        self.assertEqual(
            features(
                "Subject of the email: secret   Body: Send to test@example.org now"
            ),
            features("Subject of the email: secret Body: Send to now"),
        )

    def test_signed_weight(self):
        predictor = Predictor(
            {
                "vocab": ["whello"],
                "weights": "/gI=",
                "scale": [0.5, 0.5],
                "bias": 0,
                "head": [1, -1],
                "head_scale": 1,
            }
        )
        self.assertEqual(predictor.score("hello hello"), -1)
        self.assertEqual(predictor.score(""), 0)
