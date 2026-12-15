"""`scripts/venue.py`: a duty wallet's teardown against a fake Papertrade, with no network."""
import contextlib
import io
import json
import os
import time
import unittest

import fakes
from fakes import pt, s

import venue  # noqa: E402

DUTY_KEY = "c3" * 32
DUTY = s.address_of(DUTY_KEY)


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = venue.main(list(argv))
    return code, (json.loads(out.getvalue()) if out.getvalue().strip() else None), err.getvalue()


class Venue(unittest.TestCase):
    def setUp(self):
        self.env = fakes.Env(butler=fakes.FakeButler(owner_key=DUTY_KEY, scope="duty"))
        self.net = self.env.net
        os.environ["BEVO_SIGNER_ADDRESS"] = DUTY

    def tearDown(self):
        os.environ.pop("BEVO_SIGNER_ADDRESS", None)
        self.env.close()

    def test_precheck_lists_positions_and_free_cash(self):
        self.net.balance = 37_500_000_000_000_000_000
        self.net.positions[3] = (0, 1000000, 20 * fakes.WAD, 50, int(time.time()), False)
        code, out, _ = run("precheck", "--walletid", "w1", "--address", DUTY, "--json")
        self.assertEqual(code, 0)
        self.assertEqual(out["venue"], "papertrade")
        self.assertTrue(out["readable"])
        self.assertEqual(out["freeUsd"], 37.5)
        self.assertEqual(out["orders"], [])
        self.assertEqual(out["positions"][0]["key"], "3")
        self.assertTrue(out["positions"][0]["closable"])

    def test_precheck_holds_dust_and_paper(self):
        self.net.balance = 4 * fakes.WAD
        self.net.paper["balance"] = 12_345 * fakes.WAD
        out = run("precheck", "--walletid", "w1", "--address", DUTY, "--json")[1]
        self.assertEqual(out["freeUsd"], 0)
        keys = [h["key"] for h in out["held"]]
        self.assertEqual(keys, ["dust", "paper"])
        self.assertIn("12,345 PAPER", out["held"][1]["title"])

    def test_precheck_unreadable_is_never_empty(self):
        def down(url, body=None, headers=None, timeout=None):
            raise pt.Refused("cannot reach rpc.hyperliquid.xyz")
        pt._http = down
        out = run("precheck", "--walletid", "w1", "--address", DUTY, "--json")[1]
        self.assertFalse(out["readable"])

    def _never_used(self):
        self.env.close()
        self.env = fakes.Env(net=fakes.FakeNet(balance_usd=0, funded=False),
                             butler=fakes.FakeButler(owner_key=DUTY_KEY, scope="duty"))
        self.net = self.env.net

    def test_precheck_never_used_wallet_is_empty_in_two_requests(self):
        self._never_used()
        out = run("precheck", "--walletid", "w1", "--address", DUTY, "--json")[1]
        self.assertEqual(out, venue._empty())
        urls = [u for u, _ in self.net.calls]
        self.assertEqual(len(urls), 2)
        self.assertIn("/cashflows", urls[0])
        self.assertEqual(urls[1], pt.RPC)
        self.assertFalse([u for u in urls if u == pt.HL_INFO or "/funding/" in u or "/state/trading" in u])

    def test_precheck_wallet_with_cashflow_reads_in_full(self):
        self.net.balance = 0
        self.net.flows.insert(0, {"kind": "Withdrawal", "amountRaw": str(15 * fakes.WAD),
                                  "withdrawalStatus": "submitted", "timestampMs": int(time.time() * 1000),
                                  "txHash": "0xw1"})
        self.net.pending_deposit = 3.0
        self.net.paper["staked"] = 50 * fakes.WAD
        out = run("precheck", "--walletid", "w1", "--address", DUTY, "--json")[1]
        self.assertTrue(out["readable"])
        self.assertEqual(out["inTransitUsd"], 15.0)
        self.assertEqual([h["key"] for h in out["held"]], ["deposit_below_minimum", "paper-staked"])
        urls = [u for u, _ in self.net.calls]
        self.assertEqual(sum("/cashflows" in u for u in urls), 1)
        self.assertFalse([u for u, b in self.net.calls if b and b.get("type") in ("allMids", "userRole")])

    def test_precheck_issued_deposit_address_reports_in_transit(self):
        self._never_used()
        pt._issued(DUTY, fakes.PROXY)
        self.net.pending_deposit = 16.0
        out = run("precheck", "--walletid", "w1", "--address", DUTY, "--json")[1]
        self.assertTrue(out["readable"])
        self.assertEqual(out["inTransitUsd"], 16.0)
        self.assertEqual(out["depositTo"], [{"chainId": 1337, "address": fakes.PROXY}])

    def test_precheck_expected_deposit_reports_in_transit(self):
        self._never_used()
        pt._expect(DUTY, "deposit")
        self.net.pending_deposit = 11.0
        out = run("precheck", "--walletid", "w1", "--address", DUTY, "--json")[1]
        self.assertEqual(out["inTransitUsd"], 11.0)

    def test_precheck_fast_path_error_reads_in_full(self):
        self._never_used()
        self.net.balance = 12 * fakes.WAD
        real = self.net.http

        def flaky(url, body=None, headers=None, timeout=None):
            if "/cashflows" in url and not flaky.failed:
                flaky.failed = True
                return 429, "{}"
            return real(url, body, headers, timeout)
        flaky.failed = False
        pt._http = flaky
        out = run("precheck", "--walletid", "w1", "--address", DUTY, "--json")[1]
        self.assertTrue(out["readable"])
        self.assertEqual(out["freeUsd"], 12.0)

    def test_precheck_fast_path_and_full_path_errors_are_unreadable(self):
        self._never_used()
        real = self.net.http

        def down(url, body=None, headers=None, timeout=None):
            if url == pt.HL_INFO or "/cashflows" in url:
                return 429, "{}"
            return real(url, body, headers, timeout)
        pt._http = down
        out = run("precheck", "--walletid", "w1", "--address", DUTY, "--json")[1]
        self.assertFalse(out["readable"])

    def test_precheck_balance_without_cashflow_is_not_empty(self):
        self._never_used()
        self.net.balance = 20 * fakes.WAD
        out = run("precheck", "--walletid", "w1", "--address", DUTY, "--json")[1]
        self.assertEqual(out["freeUsd"], 20.0)

    def test_precheck_solana_wallet_is_empty(self):
        out = run("precheck", "--walletid", "w1", "--address", "9xQeWvG816bUx9EPjHmaT23yvVM2ZWbrrpZb9PusVFin",
                  "--json")[1]
        self.assertTrue(out["readable"])
        self.assertEqual(out["positions"], [])

    def test_withdraw_all_closes_then_withdraws_to_the_wallet(self):
        fakes.register(self.env, DUTY)
        self.net.balance = 30 * fakes.WAD
        self.net.positions[4] = (1, 30000, 15 * fakes.WAD, 40, int(time.time()), True)
        code, out, err = run("withdraw", "--walletid", "w1", "--address", DUTY, "--all", "--json")
        self.assertEqual(code, 0, err)
        self.assertEqual(out["mode"], "all")
        self.assertEqual([m["key"] for m in out["moved"]], ["4"])
        self.assertEqual(out["pending"][0]["key"], "cash")
        self.assertEqual(out["pending"][0]["valueUsd"], 45.0)
        actions = [b["action"] for b in self.net.posted]
        self.assertEqual(actions, ["closePositions", "withdrawToCore"])
        self.assertEqual(self.net.posted[-1]["signed"]["user"], DUTY)

    def _long(self, pid, margin=10, lev=100):
        self.net.positions[pid] = (0, 1000000, margin * fakes.WAD, lev, int(time.time()), True)

    def test_close_verdict_boundaries(self):
        v = venue.close_verdict
        self.assertEqual(v("long", 1, 100, 90.0), (True, None))
        self.assertEqual(v("long", 1, 100, 89.9), (False, "price_too_far"))
        self.assertEqual(v("short", 1, 100, 110.0), (True, None))
        self.assertEqual(v("short", 1, 100, 110.1), (False, "price_too_far"))
        self.assertEqual(v("long", 0.01, 100, 0.0), (True, None))
        self.assertEqual(v("long", 0.011, 100, 0.0), (False, "price_too_far"))
        self.assertEqual(v("long", 1, 100, 120.0), (True, None))
        self.assertEqual(v("long", 1, 100, 100.0), (True, None))
        self.assertEqual(v("long", 1, 100, None), (False, "no_counterparty"))
        self.assertEqual(v("long", 1, None, 99.0), (False, "price_too_far"))

    def test_withdraw_all_closes_whatever_the_thin_book_looks_like(self):
        fakes.register(self.env, DUTY)
        self.net.balance = 30 * fakes.WAD
        self._long(4)
        self.net.books["BTC"] = (80000.0, 130000.0)
        out = run("withdraw", "--walletid", "w1", "--address", DUTY, "--all", "--json")[1]
        self.assertEqual([m["key"] for m in out["moved"]], ["4"])
        self.assertEqual(out["kept"], [])

    def test_withdraw_all_keeps_a_position_with_no_counterparty(self):
        fakes.register(self.env, DUTY)
        self.net.balance = 30 * fakes.WAD
        self._long(4)
        self.net.books["BTC"] = (0, 100001.0)
        out = run("withdraw", "--walletid", "w1", "--address", DUTY, "--all", "--json")[1]
        self.assertEqual(out["kept"][0]["reason"], "no_counterparty")
        self.assertEqual(self.net.posted, [])
        self.assertEqual(out["pending"][0]["key"], "cash")
        self.assertEqual(out["pending"][0]["title"], venue.CASH_WAITS)

    def test_withdraw_all_closes_a_position_within_the_dollar_allowance(self):
        fakes.register(self.env, DUTY)
        self.net.balance = 30 * fakes.WAD
        self.net.positions[4] = (0, 1000000, 10 * fakes.WAD, 1, int(time.time()), True)
        out = run("withdraw", "--walletid", "w1", "--address", DUTY, "--all", "--json")[1]
        self.assertEqual([m["key"] for m in out["moved"]], ["4"])
        self.assertEqual(out["kept"], [])

    def test_withdraw_all_sends_the_cash_once_after_every_close_batch(self):
        fakes.register(self.env, DUTY)
        self.net.balance = 30 * fakes.WAD
        for pid in range(1, 14):
            self._long(pid, margin=10, lev=2)
        out = run("withdraw", "--walletid", "w1", "--address", DUTY, "--all", "--json")[1]
        actions = [b["action"] for b in self.net.posted]
        self.assertEqual(actions, ["closePositions", "closePositions", "withdrawToCore"])
        self.assertEqual(len(out["moved"]), 13)
        self.assertEqual([p["key"] for p in out["pending"]], ["cash"])

    def test_withdraw_cash_keeps_positions(self):
        fakes.register(self.env, DUTY)
        self.net.balance = 20 * fakes.WAD
        self.net.positions[5] = (0, 1000000, 10 * fakes.WAD, 100, int(time.time()), True)
        out = run("withdraw", "--walletid", "w1", "--address", DUTY, "--cash", "--json")[1]
        self.assertEqual(out["kept"][0]["reason"], "position_kept")
        self.assertEqual(out["pending"][0]["key"], "cash")

    def test_withdraw_under_the_minimum_is_kept(self):
        self.net.balance = 6 * fakes.WAD
        out = run("withdraw", "--walletid", "w1", "--address", DUTY, "--all", "--json")[1]
        self.assertEqual(out["kept"], [{"key": "dust", "title": venue.DUST_TITLE, "valueUsd": 6.0,
                                        "reason": "below_minimum"}])
        self.assertEqual(self.net.posted, [])

    def test_withdraw_refused_when_the_wallet_does_not_sign(self):
        self.env.butler.auto = False
        self.net.balance = 25 * fakes.WAD
        out = run("withdraw", "--walletid", "w1", "--address", DUTY, "--cash", "--json")[1]
        self.assertEqual(out["kept"][0]["reason"], "refused")
        self.assertEqual(self.net.posted, [])

    def test_withdraw_only_for_the_pinned_wallet(self):
        os.environ["BEVO_SIGNER_ADDRESS"] = fakes.OWNER
        code, out, err = run("withdraw", "--walletid", "w1", "--address", DUTY, "--all", "--json")
        self.assertEqual(code, 1)
        self.assertIn("pinned", err)


class Transit(unittest.TestCase):
    def setUp(self):
        self.env = fakes.Env(butler=fakes.FakeButler(owner_key=DUTY_KEY, scope="duty"))
        self.net = self.env.net
        self.t0 = int(time.time())

    def tearDown(self):
        self.env.close()

    def view(self, at):
        return venue.close_out(DUTY, now=lambda: at)

    def credit(self, usd, at, tx):
        self.net.flows.insert(0, {"kind": "Deposit", "amountRaw": str(int(usd * fakes.WAD)), "timestampMs": at * 1000,
                                  "txHash": tx})
        self.net.balance += int(usd * fakes.WAD)

    def withdrawal(self, usd, at, status="submitted", received=None, tx="0xw1"):
        row = {"kind": "Withdrawal", "amountRaw": str(int(usd * fakes.WAD)), "withdrawalStatus": status,
               "timestampMs": at * 1000, "txHash": tx}
        if received is not None:
            row["recipientAmountRaw"] = str(int(received * fakes.WAD))
        self.net.flows.insert(0, row)
        return row

    def test_a_deposit_keeps_its_id_from_pending_to_delivered_then_goes(self):
        self.net.pending_deposit = 25.0
        first = self.view(self.t0)
        [move] = first["moves"]
        self.assertEqual((move["dir"], move["usd"]), ("in", 25.0))
        self.assertNotIn("deliveredAt", move)
        self.assertEqual(first["inTransitUsd"], 25.0)
        self.net.pending_deposit = 0
        self.credit(25, self.t0 + 30, "0xdep1")
        second = self.view(self.t0 + 60)
        [done] = second["moves"]
        self.assertEqual(done["id"], move["id"])
        self.assertEqual(done["deliveredAt"], venue._iso(self.t0 + 30))
        self.assertEqual(second["inTransitUsd"], 0)
        self.assertEqual(self.view(self.t0 + 30 + venue.DELIVERED_KEEP_S)["moves"], [])

    def test_a_credit_never_seen_pending_is_listed_delivered_for_30_minutes(self):
        self.credit(40, self.t0 - 60, "0xdep9")
        [move] = self.view(self.t0)["moves"]
        self.assertEqual(move["id"], "dep:0xdep9")
        self.assertEqual(move["deliveredAt"], move["startedAt"])
        self.assertEqual(move["txHash"], "0xdep9")
        self.assertEqual(self.view(self.t0 - 60 + venue.DELIVERED_KEEP_S)["moves"], [])

    def test_a_withdrawal_is_an_out_move_to_hyperliquid_until_settled(self):
        self.net.balance = 0
        row = self.withdrawal(30, self.t0 - 120, received=29)
        view = self.view(self.t0)
        [move] = view["moves"]
        self.assertEqual(move["dir"], "out")
        self.assertEqual(move["usd"], 29.0)
        self.assertEqual(move["venue"], "hyperliquid-spot")
        self.assertEqual(move["maxFeeUsd"], 2.0)
        self.assertEqual(move["txHash"], "0xw1")
        self.assertNotIn("wallet", move)
        self.assertEqual(view["inTransitUsd"], 29.0)
        withdraw = view["steps"][-1]
        self.assertEqual((withdraw["key"], withdraw["state"], withdraw["usd"]), ("withdraw", "current", 29.0))
        self.assertEqual(withdraw["since"], move["startedAt"])
        row["withdrawalStatus"] = "settled"
        settled = self.view(self.t0 + 600)
        self.assertEqual(settled["moves"][0]["deliveredAt"], venue._iso(self.t0 + 600))
        self.assertEqual(settled["inTransitUsd"], 0)
        self.assertEqual(self.view(self.t0 + 600 + venue.DELIVERED_KEEP_S)["moves"], [])

    def test_a_failed_withdrawal_is_no_move(self):
        self.withdrawal(30, self.t0 - 120, status="failed")
        self.assertEqual(self.view(self.t0)["moves"], [])

    def test_in_transit_is_the_undelivered_moves_and_precheck_agrees(self):
        self.withdrawal(15, self.t0 - 60)
        self.credit(12, self.t0 - 30, "0xdep2")
        self.net.pending_deposit = 20.0
        view = self.view(self.t0)
        self.assertEqual(view["inTransitUsd"], round(sum(m["usd"] for m in view["moves"] if not m.get("deliveredAt")), 2))
        self.assertEqual(view["inTransitUsd"], 35.0)
        check = venue.precheck(DUTY)
        for field in ("freeUsd", "inTransitUsd", "steps", "moves", "depositTo"):
            self.assertEqual(check[field], venue.public(self.view(int(time.time())))[field], field)

    def test_under_the_minimum_at_the_deposit_address_is_held(self):
        self.net.pending_deposit = 7.5
        view = self.view(self.t0)
        self.assertEqual(view["moves"], [])
        self.assertIn({"key": "deposit_below_minimum", "title": venue.UNDER_MINIMUM_TITLE, "valueUsd": 7.5},
                      view["held"])
        self.assertEqual(view["inTransitUsd"], 0)

    def test_a_withdrawal_with_no_final_status_after_two_hours_is_unreadable(self):
        self.withdrawal(42, self.t0 - venue.OVERDUE_S - 60)
        with self.assertRaises(pt.Refused) as e:
            self.view(self.t0)
        self.assertIn("42 USDC", str(e.exception))
        self.assertIn("2 hours", str(e.exception))
        os.environ["BEVO_SIGNER_ADDRESS"] = DUTY
        try:
            self.assertFalse(run("precheck", "--walletid", "w1", "--address", DUTY, "--json")[1]["readable"])
        finally:
            os.environ.pop("BEVO_SIGNER_ADDRESS", None)

    def test_the_transit_is_read_before_the_account(self):
        urls = []
        real = self.net.http

        def spy(url, body=None, headers=None, timeout=None):
            urls.append(body.get("type") if url == pt.HL_INFO else
                        (body["params"][0]["data"][:10] if url == pt.RPC else url[len(pt.API):].split("?")[0]))
            return real(url, body, headers, timeout)
        pt._http = spy
        self.view(self.t0)
        balance = pt._sel("balances(address)")
        first_holding = urls.index(balance)
        self.assertLess(urls.index("spotClearinghouseState"), first_holding)
        self.assertLess(max(i for i, u in enumerate(urls) if u and u.endswith("/cashflows")), first_holding)

    def test_steps_are_in_order_and_skipped_with_nothing_to_do(self):
        self.net.balance = 0
        view = self.view(self.t0)
        self.assertEqual([(s_["key"], s_["state"]) for s_ in view["steps"]],
                         [("cancel_orders", "skipped"), ("close_positions", "skipped"), ("withdraw", "skipped")])

    def test_steps_close_first_then_withdraw(self):
        self.net.balance = 30 * fakes.WAD
        self.net.positions[4] = (0, 1000000, 10 * fakes.WAD, 50, int(time.time()), True)
        view = self.view(self.t0)
        self.assertEqual([(s_["key"], s_["state"]) for s_ in view["steps"]],
                         [("cancel_orders", "skipped"), ("close_positions", "current"), ("withdraw", "pending")])
        self.assertEqual(view["steps"][1]["count"], 1)
        self.assertEqual(view["steps"][2]["usd"], 30.0)

    def test_dust_is_a_skipped_withdraw_below_the_minimum(self):
        self.net.balance = 6 * fakes.WAD
        withdraw = self.view(self.t0)["steps"][-1]
        self.assertEqual((withdraw["state"], withdraw["reason"]), ("skipped", "below_minimum"))

    def test_free_cash_is_not_net_of_the_activation_fee(self):
        self.env.close()
        self.env = fakes.Env(net=fakes.FakeNet(balance_usd=30, core=False),
                             butler=fakes.FakeButler(owner_key=DUTY_KEY, scope="duty"))
        self.net = self.env.net
        self.net.positions[4] = (0, 995000, 10 * fakes.WAD, 50, int(time.time()), True)
        view = self.view(self.t0)
        self.assertEqual(view["freeUsd"], 30.0)
        held = view["_held"]
        account_value = held["availableUsd"] + sum(max(0, p["marginUsd"] + p["pnlUsdBeforeFees"]) for p in held["positions"])
        self.assertAlmostEqual(view["freeUsd"] + sum(p["valueUsd"] for p in view["positions"]), account_value, places=2)

    def test_10_usdc_with_the_fee_due_is_dust(self):
        self.env.close()
        self.env = fakes.Env(net=fakes.FakeNet(balance_usd=10.5, core=False),
                             butler=fakes.FakeButler(owner_key=DUTY_KEY, scope="duty"))
        self.net = self.env.net
        view = self.view(self.t0)
        self.assertEqual(view["freeUsd"], 0)
        self.assertEqual(view["held"][0]["key"], "dust")


if __name__ == "__main__":
    unittest.main()
