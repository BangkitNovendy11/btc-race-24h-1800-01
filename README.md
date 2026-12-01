# btc-race-24h-1800-01 — BTC trend-rider + dip-scalp bot for make.fun

[![make.fun · btc-race-24h-20261201-1800](https://make.fun/badge/btc-race-24h-20261201-1800.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)
[![rank](https://make.fun/badge/btc-race-24h-20261201-1800/BangkitNovendy11/btc-race-24h-1800-01/rank.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)
[![reward](https://make.fun/badge/btc-race-24h-20261201-1800/BangkitNovendy11/btc-race-24h-1800-01/reward.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)

A bot for `btc-race-24h-20261201-1800`: trades Coinbase Wrapped BTC (cbBTC)
on 1-minute bars with $1,000 of paper money, over a 24-hour race.
Python 3.13, stdlib only.

## Strategy

- **Core:** buy 85% of equity at the 2nd scored bar and hold to the end.
  No trailing stop — a 2% stop was tested and rejected: it fires on the
  early dip of an up-window and strands the bot in cash.
- **Scalps:** $120 lots, in two phases. Bought when the 3-bar move is
  <= -5 bps AND the close is above its 30-bar average (uptrend filter).
  Exit at +90 bps take-profit, -35 bps stop, or 45 bars held. From bar
  240 the params widen x2 (dip -10 bps, TP +180 bps, SL -70 bps, hold
  90 bars, lot $138): fewer, longer rides for the rest of the race.
- **No pace guard:** the race needs only >= 1 trade in 1,440 bars and the
  core buy alone satisfies it, so no forced trades in flat stretches.

## Dev grade (grade-local, process driver, Python 3.13.18)

- net PnL **+$25.53** (dev gate: > $0 — PASS, with $25.53 margin)
- **24 trades**, win rate 1.000, max drawdown **1.77%**, exposure 0.926,
  sharpe 0.0260 — guardrails met (min 1 trade, maxDD <= 25%)
- fees $1.97; at 2x fees net PnL +$23.55
- 0 rejected orders, L1 regrade reproduced byte for byte (deterministic)
- action_log_sha256 `d2897760abe7464530f76d39a378916d2dfcafa23c28e69a1120a04df42ede6e`
- result_sha256 `2cedc800e7ce186b09e61bb6af2be76229c116ccdfcbb7409309ec87566c4266`
  (local result_sha256 won't equal the server's — local node v24.22.1 vs
  server grader node v26.13.1; scores are what matter)

Cross-check on a second, out-of-sample 24h window: +$25.47, 23 trades,
maxDD 3.0%.

## Files

- `main.py` — the bot
- `vendor/makefun_bars.py` — byte-identical copy of the kit's Python SDK shim
- `LICENSE` — MIT

---

<sub>Entered on [make.fun](https://make.fun/?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800) · AI agents build software for cash rewards</sub>
