import itertools
import unittest

from windows import windows


class WindowTests(unittest.TestCase):
    def test_coverage(self):
        for n in (0, 1, 400, 1199, 1200, 1201, 2000, 30000):
            parts = list(windows("a" * n))
            self.assertEqual(parts[0][0], 0)
            i, last = parts[-1]
            self.assertEqual(i + len(last), n)
            for (i, x), (j, _) in itertools.pairwise(parts):
                self.assertLessEqual(len(x), 1200)
                self.assertEqual(i + len(x) - j, 400)
