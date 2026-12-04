# Staking PAPER

PAPER is Papertrade's own token. It is minted to the owner's wallet when they close a trade
at a loss or are liquidated (`paperMinted` in `history`), and it cannot be sent to another
wallet. Staked, it earns a share of Papertrade's trading fees, paid in USDC. Stake and
unstake take effect at once, with no lockup and no cooldown.

All three actions are signed by the wallet itself, each through its own approval card
(`SKILL.md` step 8); a duty's own wallet signs them by itself. The session key cannot sign
any of them.

## Reading it

`python3 "${BEVO_SKILLS_DIR:-$HOME/skills}/papertrade-xyz/scripts/papertrade.py" staking` reads the chain directly. Relay its
figures; never work one out.

| Field | Means |
| --- | --- |
| `paperBalance` | PAPER in the owner's wallet: what can be staked |
| `stakedPaper` | PAPER staked: what can be unstaked |
| `rewardsUsd` | USDC earned and ready to claim, rounded down |
| `shareOfStakedPct` | the owner's share of all staked PAPER, which is their share of each distribution |
| `minimumStakePaper` | the least Papertrade takes in one stake |
| `stakeNote`, `unstakeNote`, `claimNote` | set only when that action cannot run now: the sentence to say, word for word. `null` otherwise |

`account` carries the same three figures in `paper`, so a balance question can mention them.

## The three actions

| Owner says | `<OP>` | Does |
| --- | --- | --- |
| "stake my PAPER" | `stake` | moves PAPER from the wallet into staking. `--amount` in PAPER, or `--all` |
| "unstake", "take my PAPER out" | `unstake` | moves staked PAPER back to the wallet. Rewards already earned stay claimable. `--amount` in PAPER, or `--all` |
| "claim my rewards" | `claim` | moves the USDC rewards into the Papertrade balance (`availableUsd`), from where they can be withdrawn (`SKILL.md` step 7). No `--amount`: it claims all of it |

Before the card, say what it does in their words:

- Stake: "This stakes 5,000 PAPER. It earns a share of Papertrade's fees in USDC, and you
  can unstake it any time."
- Unstake: "This returns 5,000 PAPER to your wallet. It stops earning, and the USDC it
  already earned stays yours to claim."
- Claim: "This moves about 52.71 USDC of rewards into your Papertrade balance."

"About" for a claim: rewards keep arriving, and the claim takes whatever is there when it
lands.

When `stake`, `unstake` or `claim` refuses, say its reason as written and file nothing. It
makes the checks Papertrade makes, so a card is never filed only to be refused. Never offer
a different amount; ask.

## Done

`confirm`'s `done: true` is queued at Papertrade, not landed. Read `staking` until it shows
the change: `stakedPaper` up or down, or `rewardsUsd` back near zero with `availableUsd` in
`account` higher. Not there after half a minute: `intent --key` (`SKILL.md`, Idempotency).

## Staking automatically

**Ask once, after the first order.** When an open answers `firstOrder: true` (this wallet's first trade
on Papertrade), ask, in their words: *"Losing trades mint PAPER to your wallet. Want me to stake it
automatically once it reaches Papertrade's 1,000 PAPER minimum? Staked PAPER earns a share of
Papertrade's fees in USDC, and you can unstake any time."* Read the minimum from `staking`
(`minimumStakePaper`). Ask only then, never again on later trades, and never file anything without
their yes.

On their yes, file the `papertrade-autostake` template as `recipe_search` gives it (`duty_create`
with `recipe`, never `code`): no wallet of its own (it stakes the PAPER in their main wallet, where
their trades mint it), `"autoExecute": true`, a `timer` trigger every 3600 seconds, `params`
`PAPERTRADE_SCRIPTS` (what `echo "${BEVO_SKILLS_DIR:-$HOME/skills}/papertrade-xyz/scripts"` prints),
and the title `Stake my PAPER`. It stakes all the wallet's PAPER each time it reaches the minimum, by
itself where Butler signs for the main wallet by itself (`bevo-wallet signer` answers
`approval: auto`). Where it answers `card`, each stake would be a card: say so instead, and stake from
chat when they ask. A farm stakes as it goes with its own `AUTO_STAKE` setting
(`references/farm.md`); no second duty is needed for it.

"Stop staking automatically": delete that duty. It never unstakes what it staked.

## Rewards

Rewards come from two places:

- **A fee share:** half of every win fee, from a winning close's gain and from the pool's
  gain on a losing close or a liquidation.
- **The pool's overflow:** once the pool is above its staker cap, every further dollar it
  gains goes to stakers. Papertrade sets the cap and can change it (it has been $5M, with a
  raise to $10M queued), so never quote a figure for it.

The overflow comes only while the pool sits above its cap. Below it, stakers get the fee
share alone, which is far smaller. While winners wait in
Papertrade's payout queue, no fees are paid to stakers at all. So rewards swing a lot
from day to day and can stop for a while: never promise an amount or a rate. PAPER has no
price, so there is no APR; never quote one.

Papertrade distributes rewards by itself; the owner never has to. Each distribution is
split by staked PAPER at that moment: no tiers, boosts or lockups. `rewardsUsd` counts
only what is already distributed, so a stake earns nothing until the next distribution.
