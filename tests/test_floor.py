"""Estimating where the seller's price will stop, from how their concessions shrink."""

import contextlib
import io
import os
import tempfile
import unittest

from haggle_agent.__main__ import main
from haggle_agent.live import likely_floor


class FloorTests(unittest.TestCase):
    def test_geometric_drops(self):
        self.assertEqual(likely_floor([1150, 1100, 1075]), 1050)  # drops 50, 25: halving, so 25 more to go
        self.assertEqual(likely_floor([1000, 900, 870]), round(870 - 30 * 0.3 / 0.7, 2))

    def test_not_enough_or_no_pattern(self):
        self.assertIsNone(likely_floor([1150, 1100]))
        self.assertIsNone(likely_floor([1150, 1100, 1040]))  # drops growing: no floor in sight
        self.assertEqual(likely_floor([1150, 1100, 1100]), 1100)  # stopped moving

    def test_cli_shows_it_only_while_open(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "s.json")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                main(["start", "--list", "1200", "--target", "900", "--walkaway", "1000", "--session", path])
                for m in ("can do 1150", "ok 1100", "1075 then"):
                    main(["seller", m, "--session", path])
            self.assertIn("seller's likely floor: about $1,050 (above your walk-away: expect to walk)", out.getvalue())


if __name__ == "__main__":
    unittest.main()
