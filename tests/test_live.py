"""Live assistant mode: read the seller's message, suggest the next offer and reply."""

import contextlib
import io
import os
import tempfile
import unittest

from haggle_agent.__main__ import main
from haggle_agent.live import Session, nice, read_price, seller_says, start


def session(**kw):
    s = Session(**{"list_price": 1200, "target": 900, "walkaway": 1000, "item": "e-bike", **kw})
    start(s)
    return s


class ReadPriceTests(unittest.TestCase):
    def test_asking_price_not_history(self):
        cases = {
            "Lowest I can do is $1,100, it's barely used. Paid 1,800 new": 1100,
            "I paid $1500 for it, but I'd take 1,050": 1050,
            "How about 1050?": 1050,
            "Can do 1.1k": 1100,
            "Retail is $1,400. Best I can do is 1,150.50": 1150.5,
            "It's 3 years old, 2 batteries": None,
        }
        for text, want in cases.items():
            self.assertEqual(read_price(text, 270, 2400), want, text)

    def test_nice_amounts(self):
        self.assertEqual(nice(756.4, 750, 1000), 750)  # never below our last offer
        self.assertEqual(nice(823.9, 750, 1000), 820)
        self.assertEqual(nice(123.4, 0, 1000), 120)
        self.assertEqual(nice(12_345, 0, 20_000), 12_300)
        self.assertEqual(nice(1_200, 0, 1_000), 1_000)  # never above the walk-away


class FlowTests(unittest.TestCase):
    def test_counter_then_accept_within_walkaway_on_final(self):
        s = session()
        self.assertEqual(s.offers, [750])
        read, reply = seller_says(s, "Lowest I can do is $1,100")
        self.assertIn("seller asks $1,100", read)
        self.assertIn("$800", reply)
        _, reply = seller_says(s, "1000 final, take it or leave it")
        self.assertEqual((s.outcome, s.price), ("deal", 1000))
        with self.assertRaisesRegex(ValueError, "already closed"):
            seller_says(s, "hello?")

    def test_final_above_walkaway_walks_away_politely(self):
        s = session()
        _, reply = seller_says(s, "1,150 firm.")
        self.assertEqual(s.outcome, "walked away")
        self.assertIn("my offer of $750 stands", reply)

    def test_agreement_closes_at_our_offer(self):
        s = session()
        seller_says(s, "can do 1100")
        _, reply = seller_says(s, "ok fine, deal")
        self.assertEqual((s.outcome, s.price), ("deal", 800))
        self.assertIn("$800 it is", reply)

    def test_at_or_below_target_is_taken(self):
        s = session()
        seller_says(s, "I'll take 880")
        self.assertEqual((s.outcome, s.price), ("deal", 880))

    def test_no_price_asks_for_one_and_only_true_reasons(self):
        s = session()
        with self.assertRaisesRegex(ValueError, "--price"):
            seller_says(s, "It's in great shape, lots of interest")
        _, reply = seller_says(s, "It's in great shape", price=1100)
        self.assertIn("top of my budget", reply)
        self.assertNotIn("competitor", reply)


class CliTests(unittest.TestCase):
    def test_start_seller_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "s.json")

            def cli(*argv):
                out = io.StringIO()
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                    code = main([*argv, "--session", path])
                return code, out.getvalue()

            code, out = cli(
                "start", "--list", "1200", "--target", "900", "--walkaway", "1000", "--reason", "cash today"
            )
            self.assertEqual(code, 0)
            self.assertIn("offer $750: cash today", out)
            code, out = cli("seller", "best I can do is 1100")
            self.assertIn("come up to $800; cash today", out)
            self.assertEqual(cli("seller", "no price here")[0], 2)
            code, out = cli("status")
            self.assertIn("status: open", out)


if __name__ == "__main__":
    unittest.main()
