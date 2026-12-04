"""`scripts/portfolio.py`: Papertrade's chain reads as `portfolio/v1`, with no network."""
import contextlib
import io
import json
import time
import unittest

import fakes
from fakes import OWNER, pt

import portfolio  # noqa: E402


def run(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = portfolio.main(list(argv))
    return code, json.loads(out.getvalue())


class Portfolio(unittest.TestCase):
    def setUp(self):
        self.env = fakes.Env()
        self.net = self.env.net

    def tearDown(self):
        self.env.close()

    def test_equity_is_cash_margin_and_pnl_never_notional(self):
        self.net.balance = 80 * fakes.WAD
        # A $2,000 BTC long with $20 at 100x, entered at 99,500: +$10.05 at the 100,000 mid.
        self.net.positions[7] = (0, 995000, 20 * fakes.WAD, 100, int(time.time()), True)
        self.net.pending_deposit = 4.0
        code, out = run("--walletid", "w1", "--address", OWNER)
        self.assertEqual(code, 0)
        self.assertEqual(out["status"], "done")
        data = out["data"]
        self.assertEqual(data["currency"], "USD")
        self.assertAlmostEqual(data["valueUsd"], 80 + 20 + 10.05 + 4, places=2)
        self.assertEqual(data["availableUsd"], 80.0)
        self.assertIsNone(data["orders"])
        row = data["positions"][0]
        self.assertEqual(row["id"], "7")
        self.assertEqual(row["side"], "long")
        self.assertEqual(row["unit"], "BTC")
        self.assertEqual(row["valueUsd"], 2000.0)
        self.assertEqual(row["pnlUsd"], 10.05)
        self.assertIn({"label": "Leverage", "value": "100x"}, row["details"])
        self.assertRegex(data["asOf"], r"Z$")

    def test_a_wiped_position_counts_no_less_than_zero(self):
        self.net.balance = 0
        # Entered at 102,000 at 100x: the 100,000 mid is -1.96%, past the whole margin.
        self.net.positions[8] = (0, 1020000, 10 * fakes.WAD, 100, int(time.time()), True)
        data = run("--address", OWNER)[1]["data"]
        self.assertEqual(data["valueUsd"], 0)

    def test_never_used_wallet_is_not_used(self):
        self.env.close()
        self.env = fakes.Env(net=fakes.FakeNet(balance_usd=0, funded=False))
        self.assertEqual(run("--address", OWNER)[1], {"ok": True, "status": "not_used"})

    def test_emptied_wallet_reads_zero_not_unused(self):
        self.net.balance = 0
        out = run("--address", OWNER)[1]
        self.assertEqual(out["status"], "done")
        self.assertEqual(out["data"]["valueUsd"], 0)

    def test_balances_only(self):
        out = run("balances", "--address", OWNER)[1]
        self.assertEqual(out["data"], {"valueUsd": 100.0, "availableUsd": 100.0})

    def test_venue_down_is_an_error_envelope(self):
        def down(url, body=None, headers=None, timeout=None):
            raise pt.Refused("cannot reach rpc.hyperliquid.xyz (timed out); nothing is known")
        pt._http = down
        code, out = run("--address", OWNER)
        self.assertEqual(code, 0)
        self.assertIs(out["ok"], False)
        self.assertEqual(out["error"]["code"], "VENUE_DOWN")

    def test_bad_address(self):
        out = run("--address", "nope")[1]
        self.assertEqual(out["error"]["code"], "BAD_ARGS")

    def test_reads_neither_vault_nor_butler(self):
        def refuse(*a, **k):
            raise AssertionError("the portfolio script touched the vault or a Butler command")
        pt._vault = refuse
        pt._butler = refuse
        self.assertEqual(run("--address", OWNER)[1]["status"], "done")


if __name__ == "__main__":
    unittest.main()
