"""Stake the wallet's PAPER on Papertrade by itself: each check, once the PAPER in the wallet reaches
Papertrade's minimum stake (or MIN_PAPER, when higher), stake all of it.

PAPER can't be transferred, so this runs on the wallet that holds it: the owner's main wallet when the
owner's own trades and farm mint there. Each stake is Papertrade's own typed data, signed by that wallet
by itself in a duty filed with `"autoExecute": true`; a wallet that does not sign by itself ends the duty
with a note. It never unstakes, claims or moves anything else.

Settings: PAPERTRADE_SCRIPTS, MIN_PAPER.
"""

import json
import math
import os

import bevo

PARAMS = json.loads(os.environ.get("PARAMS") or "{}")

SCRIPTS = str(PARAMS.get("PAPERTRADE_SCRIPTS") or "").rstrip("/")
HELPER = SCRIPTS + "/papertrade.py"
HELPER_TIMEOUT_S = 300
UNCLEAR_LIMIT = 10
UNCLEAR = "no clear answer from the Papertrade helper"


def num(value):
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    return out if math.isfinite(out) else None


MIN_PAPER = num(PARAMS.get("MIN_PAPER"))


def key_for(kind):
    n = int(bevo.state.get("seq") or 0)
    bevo.state["seq"] = n + 1
    return "as:%s:%s:%d" % (bevo.SERVICE_ID, kind, n)


def pt(*args):
    """One helper command -> (answer, None) on exit 0, else (None, why)."""
    r = bevo.run(["python3", HELPER, *[str(a) for a in args]], timeout=HELPER_TIMEOUT_S)
    if r.exit_code == 0 and isinstance(r.raw, dict):
        bevo.state["unclear"] = 0
        return r.raw, None
    if r.exit_code == 1:
        for line in reversed((r.stderr or "").splitlines()):
            if line.startswith("error: "):
                return None, line[len("error: "):].strip()[:300]
    return None, UNCLEAR


def unclear(what, why):
    n = int(bevo.state.get("unclear") or 0) + 1
    bevo.state["unclear"] = n
    bevo.log("%s: %s (%d in a row)" % (what, why, n))
    if n >= UNCLEAR_LIMIT:
        bevo.fail("%s: %s, %d checks in a row" % (what, why, n))
    bevo.status("unclear")


def step():
    if bevo.state.get("finished"):
        return
    if not SCRIPTS or not os.path.isfile(HELPER):
        bevo.state["finished"] = True
        bevo.done("bad_settings", why="the Papertrade helper is not at %s" % (HELPER if SCRIPTS else "PAPERTRADE_SCRIPTS (empty)"))
        return
    st, why = pt("staking")
    if st is None:
        unclear("Papertrade staking", why)
        return
    held = num(st.get("paperBalance")) or 0
    minimum = max(num(st.get("minimumStakePaper")) or 0, MIN_PAPER or 0)
    staked = num(st.get("stakedPaper")) or 0
    if held < max(minimum, 1e-6):
        bevo.status("watching", paper=round(held), minimum=round(minimum), staked=round(staked))
        return
    note = str(st.get("stakeNote") or "")
    if note:
        # Papertrade's own reason it would refuse now (paused, say): wait for the next check.
        bevo.log("not staking: %s" % note)
        bevo.status("waiting", paper=round(held))
        return
    got, why = pt("stake", "--all", "--key", key_for("stake"))
    if got is not None and got.get("needsApproval"):
        bevo.state["finished"] = True
        bevo.done("needs_auto")
        return
    if got is None or not got.get("done"):
        bevo.log("stake: %s" % (why or json.dumps(got)[:200]))
        bevo.status("waiting", paper=round(held))
        return
    bevo.state["staked_total"] = float(bevo.state.get("staked_total") or 0) + held
    bevo.notify("staked", amount=round(held), total=round(staked + held), quiet=True)
    bevo.status("watching", paper=0, minimum=round(minimum), staked=round(staked + held))


step()

for tick in bevo.ticks():
    step()
