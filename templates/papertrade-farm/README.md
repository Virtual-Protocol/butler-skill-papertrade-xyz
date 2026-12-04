Farms PAPER on Papertrade from the duty's own wallet. PAPER is minted when a position closes at a
loss, so the duty holds a long and a short of the same size on one market at once: one leg's loss
is the other's gain, and a cycle costs only what Papertrade keeps back from the winning leg. It
needs the `papertrade-xyz` skill installed: it runs that skill's helper from `PAPERTRADE_SCRIPTS`.

```text
ready (deposit once → credit → register the session key) → open a long + a short → price moves ±MOVE_PCT → close both → note the cycle → again
```

It checks once a minute. Setup starts when the program does, the moment the owner approves the
funding card, not on the first tick.

- **Ready.** The helper's `ready` moves `DEPOSIT_USD` (two legs' margin plus the budget by default)
  from the wallet's funding-card USDC on Base to its Papertrade deposit address once, waits for the
  credit, then has the duty wallet register Butler's session key (opens and closes only; no card in
  a duty filed with `"autoExecute": true`). Butler always asks the owner to approve the deposit,
  because it sends to Papertrade's deposit address, not the duty's own wallet: the status reads
  `deposit_card` until they do, and it is the last card.
- **Cycles.** Opens both legs when both sides have room under Papertrade's open-interest cap, the
  tighter side first; closes both once the price is `MOVE_PCT` from their average entry, or the
  rest at once when one leg is wiped out. Each closed cycle lands in the duty's thread with its
  PnL and PAPER, with no push.
- **PAPER** is minted to the duty's wallet. Deleting the duty brings the USDC home and leaves the
  PAPER in that wallet; filed on the owner's main wallet instead, it lands with their other PAPER.

| Setting | Meaning |
| --- | --- |
| `PAPERTRADE_SCRIPTS` | full path of the skill's `scripts` folder, as `echo` prints it in the chat; never `~` |
| `MARKET` | `BTC` or `ETH` |
| `MARGIN_USD` | margin per leg in USD; a cycle holds twice this |
| `LEVERAGE` | each leg's leverage; the losing leg is wiped out at about (100 / LEVERAGE)% |
| `MOVE_PCT` | the price move in percent, either way from the legs' average entry, that closes both |
| `BUDGET_USD` | what the closed cycles may lose in all; the farm stops once that is spent |
| `DEPOSIT_USD` | optional; what to move into Papertrade once; `2 × MARGIN_USD + BUDGET_USD` by default |
| `STOP` | `true` ends the farm after closing its legs; set it with a settings update, never by pausing |

The funding card (`fundUsdc`) is `farm-quote`'s `farmNeedsUsd` plus 2 USDC: the bridge's fee and
Papertrade's one-time 1 USDC to open the deposit address.

## When it stops

- The closed cycles have lost `BUDGET_USD`. It checks between cycles, so the last cycle can take
  it a little past; a wiped-out leg, up to that leg's margin past.
- A cycle no longer fits in `availableUsd` (twice `MARGIN_USD`).
- The price moved 1% or more inside a minute: it closes every farm leg first.
- Papertrade opened only part of a cycle three times in a row.
- `STOP` is set: it closes every leg it opened, waits out Papertrade's queue, then ends.

## What it will not do

- **Touch a position it did not open.** Only legs it opened on `MARKET` at `LEVERAGE`.
- **Open into a full side.** It opens only when both legs fit, and otherwise waits with one note.
- **Give up on a close.** A refused close is sent again every minute, with one note after five.
- **Trade without a usable key.** A key due to renew still trades while `ready` registers it again;
  an unusable one gets one note and no request until it is registered.
- **Pick its own settings.** Every figure comes from the settings; there is no default.
