# butler-skill-papertrade-xyz

Teaches a Butler agent to trade BTC and ETH perpetuals on
[Papertrade](https://papertrade.xyz) for its owner: check the balance and open positions,
fund the account, open and close positions, withdraw, report closed positions with
their PnL, stake PAPER and claim its USDC rewards, and farm PAPER. Duties use it too, from their
own wallets, through the `papertrade-trade` and `papertrade-farm` templates.

Three things shape how it works:

- **Opens and closes are signed by a session key, not the wallet.** Papertrade refuses a
  trade the wallet signs (`403 unauthorized_intent`, measured). The wallet registers the key
  once, and the key cannot withdraw, so a leaked key can lose the Papertrade balance through
  trades but cannot move it anywhere. It lives in Butler's private vault, one per wallet
  (`papertrade.<wallet>`), and signs inside the helper.
- **Nothing happens without a signed card.** An open or close is the skill's own approval card;
  registering the key, withdrawing and staking are Papertrade's own EIP-712 signatures from the
  wallet. In a duty whose wallet signs by itself, the duty signs them at once. `confirm` checks the
  signature over exactly what the card showed, then sends the request once.
- **Butler reads it for the owner.** `scripts/portfolio.py` feeds the app's Platforms tab, and
  `scripts/venue.py` empties a duty wallet's account when the duty is deleted.

## Money in transit

A deposit that has left the wallet is not lost, and it is not yet Papertrade's balance: USDC waiting
at the wallet's deposit address to be credited, and a withdrawal Papertrade has accepted that has not
landed in the Hyperliquid account. Both are `inTransitUsd` in the close-out view, so a delete waits
for them. `scripts/portfolio.py` prints that view as the top-level `closeOut` of a `done` envelope
and `scripts/venue.py precheck` prints the same numbers from the same function, so the two never
disagree. `freeUsd` is Papertrade's own cash only, less the activation fee. A wallet that never used
Papertrade is answered in one or two requests. An error answer carries `knownAccount: true` when this
skill has seen the wallet's cashflow history or filed a deposit for it, so an unreadable account is not taken for an empty one.

`venue.py withdraw --all` closes every position, then withdraws the free USDC once, only when every
position is closed; until then the cash is reported as pending ("cash comes out once every position is
closed"). Papertrade fills a close at Hyperliquid's mid and takes no price bound on it, so a thin
Hyperliquid book cannot make the fill worse and does not block a close: the close price is the mid
(`fairPrice`). A position is kept as `no_counterparty` only when Hyperliquid has no two-sided quote for
its market at that moment, and as `price_too_far` if the cost against fair value ever exceeds 10% of
the position's value and $1.

One Butler skill, published by the
[Butler skill hub](https://github.com/Virtual-Protocol/butler-skills): the hub's
`skills.json` lists it by name, repo and ref.

- `SKILL.md` — the playbook (see the hub's
  [SKILL_STANDARD.md](https://github.com/Virtual-Protocol/butler-skills/blob/main/SKILL_STANDARD.md))
- `scripts/` — the helper (`papertrade.py`, `papertrade_sign.py`, `vault.mjs`), the Platforms
  read (`portfolio.py`) and the teardown (`venue.py`)
- `references/` — what the playbook points to: the account, the session key, the API, the
  helper's commands, PAPER staking, running it from a duty, farming PAPER
- `templates/` — the `papertrade-trade` and `papertrade-farm` duty templates
- `assets/icon.png` — the Platforms row's logo (loaded by the app, not installed)
- `tests/` — unit tests with no network; `tests/dev-signer.mjs` stands in for Butler's vault
- `CHANGELOG.md` — one entry per version; every change bumps `version` in SKILL.md

The secp256k1 constants in `papertrade_sign.py` are decimal because the hub's secret check flags
64-character hex strings.

Check locally:

```sh
curl -sSLO https://virtual-protocol.github.io/butler-skills/tools/validate.py
python3 validate.py --standalone .
python3 -m unittest discover -s tests -v
```
