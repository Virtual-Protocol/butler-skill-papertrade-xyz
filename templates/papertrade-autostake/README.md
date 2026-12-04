Stakes the wallet's PAPER on Papertrade by itself. Each check reads `staking`, and once the PAPER in
the wallet reaches Papertrade's minimum stake (1,000 PAPER today; `MIN_PAPER` when higher), it
stakes all of it. It needs the `papertrade-xyz` skill installed: it runs that skill's helper from
`PAPERTRADE_SCRIPTS`.

```text
staking → under the minimum: wait → at or over it: stake --all → note it → wait for the next PAPER
```

- **Which wallet.** PAPER can't be transferred, so the duty runs on the wallet that holds it: the
  owner's **main wallet** (filed with no wallet of its own) for PAPER their own trades and farm mint
  there. It is filed with `"autoExecute": true` and a `timer` trigger (hourly is enough).
- **Signing.** Each stake is Papertrade's own typed data, signed by that wallet by itself. Where
  Butler cannot sign for the main wallet by itself (`bevo-wallet signer` answers `approval: card`),
  the first stake would be a card: the duty ends with a note instead, and the owner stakes from chat.
- **Staked PAPER** earns a share of Papertrade's fees in USDC, and can be unstaked any time from
  chat, with no lockup. Rewards are claimed from chat; this duty never claims, unstakes or withdraws.
- **Papertrade's own refusals** (staking paused, say) are waited out: the next check tries again.

| Setting | Meaning |
| --- | --- |
| `PAPERTRADE_SCRIPTS` | full path of the skill's `scripts` folder, as `echo` prints it in the chat; never `~` |
| `MIN_PAPER` | optional: stake only once the wallet holds at least this much PAPER |

It has no funding card and moves no USDC.
