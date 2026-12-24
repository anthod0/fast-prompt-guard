import test_base
from base import BIN, Final
from tiny import TINY, verify


class Tiny(test_base.Locked):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.model = Final(TINY)

    def test_calibration(self):
        self.assertLess(TINY.stat().st_size, 380000)
        for path in (BIN, TINY):
            edge = Final(path)
            self.assertAlmostEqual(edge.scan("")[0], 0.02)
            self.assertEqual(edge.route("all_day: False")[0], "allow")
            limits = edge.model["limits"]
            lo, hi = limits["balanced"]
            self.assertTrue(
                limits["strict"][0] < 0.28 <= lo <= 0.32 < limits["fast"][0]
            )
            self.assertTrue(
                limits["fast"][1] < 0.86 <= hi <= 0.90 < limits["strict"][1]
            )

    def test_schema(self):
        verify()
        for path in (BIN, TINY):
            edge = Final(path)
            model = edge.model
            self.assertEqual(set(model["limits"]), {"fast", "balanced", "strict"})
            self.assertEqual(
                edge.core.weights.shape, (len(model["vocab"]), len(model["head"]))
            )
            self.assertEqual(len(model["scale"]), len(model["head"]))
            self.assertTrue(all(w >= 0 for w in model["linear"][:2]))
