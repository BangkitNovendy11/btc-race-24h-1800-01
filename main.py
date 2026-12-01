"""btc-race-24h-20261201-1800 — BTC trend-rider + dip-scalp bot (Python 3.13, stdlib only).

Design (tuned on this contest's frozen 24h dev window with an offline
replay that mirrors the protocol's fill model, cross-checked on a second
24h window, then verified with grade-local):

- Core: buy 85% of equity at the 2nd scored bar and hold it to the end.
  No trailing stop: two up-windows in a row (+2.87% and +2.90%) are the
  PnL engine (buy-and-hold makes +$25.39 / +$25.39-ish on them), and a
  2% stop was tested and REJECTED — it fires on the early dip of the
  second window and strands the bot in cash (that window: -$12.87 with
  the stop vs +$22.89 without). A stop only pays on a mirrored
  down-window (-$10.51 vs -$36.32), and a 2% intraday dip before a
  recovery is the common case, so no stop.
- Scalps: $120 lots, in two phases. A lot is bought when the 3-bar
  move is <= -5 bps AND the close is above its 30-bar average
  (uptrend filter: dip-buying in a falling market bled money; the
  filter roughly doubles scalp PnL vs no filter on both windows
  checked). It exits at +90 bps take-profit, -35 bps stop, or 45 bars
  held. At most 4 lots open; cash (15% after the core) is the real
  cap, so effectively one lot at a time. From bar 240 the scalp
  parameters widen x2 (dip -10 bps, TP +180 bps, SL -70 bps, hold 90
  bars, lot $138, max 2 lots): in the opening hours the tight scalps
  catch the early chop, later the bot trades less often and rides
  longer. The widening was grid-checked over cutoffs 120-480 and
  multipliers 1.5-2.5 on both windows — a broad plateau, best at
  240 / x2 (sim +$25.54 / +$25.47) vs constant params (+$18.00 /
  +$20.56); the widened params apply to exits of older lots too.
- No pace guard: this race needs only >= 1 trade in 1,440 bars and the
  core buy alone satisfies it, so no forced trades in flat stretches
  (the guard cost ~$3 per slow window in the 4h design).
- No loss cap on the overlay: an earlier design's cap tripped early
  and silenced the bot for the rest of the run.

This contest's minimum notional is $1 (1,000,000 quote units), not the
$100 of the 4h race, so the $120 lot is far above the minimum and a
sell at the -35 bps stop is still worth ~$119.58 at the latest close.

Lots are reconstructed from fills, never from intentions: a rejected
buy creates no lot; a lot is sold by its filled qty. Orders carry
max_slippage_bps 100; at most a handful of orders per reply.

Determinism: a pure function of the bar stream (closes history, fills,
counters). No clock, no network, no environment, no randomness.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

SYMBOL = "CBBTC"
PRICE_SCALE = 5
QUOTE_PER_USD = 1_000_000

CORE_NUM = 85
CORE_DEN = 100
MAX_SLIPPAGE_BPS = 100
MIN_NOTIONAL = 1_000_000  # $1, this contest's minimum buy

DIP_BPS = 5        # 3-bar move at or below -5 bps triggers a scalp buy
TP_BPS = 90        # take profit
SL_BPS = 35        # stop loss
HOLD_BARS = 45     # max bars a scalp lot is held
LOT_SIZE = 120_000_000  # $120
MAX_LOTS = 4
TREND_BARS = 30    # scalp only when close is above this average
LATE_CUTOFF = 240  # from this scored bar the scalp params widen x2
LATE_MULT = 2


class Bot:
    def __init__(self):
        # Close in USD per scored bar index (appended once per scored batch).
        self.closes = []
        # Active lots: {id, qty, entry_usd, ebar, tag, cost_units}.
        self.lots = []
        # Lots whose sell was sent and whose fill has not arrived yet.
        self.exiting = {}
        self.core = "waiting"  # waiting | pending | held
        self.peak = 0.0
        self.pending_buy = {}  # client_id -> {tag, ebar}
        self.next_n = 1

    def _cid(self, prefix):
        cid = "%s%d" % (prefix, self.next_n)
        self.next_n += 1
        return cid

    def _fold_fills(self, batch):
        for f in batch.get("fills", []):
            cid = f.get("client_id", "")
            if cid.startswith("_"):
                continue  # flatten close: nothing to track
            if f.get("status") != "filled":
                if cid in self.pending_buy:
                    info = self.pending_buy.pop(cid)
                    if info["tag"] == "core":
                        self.core = "waiting"  # retry the core buy next bar
                elif cid in self.exiting:
                    # Sell rejected: the lot is still open.
                    self.lots.append(self.exiting.pop(cid))
                continue
            if f.get("side") == "buy":
                info = self.pending_buy.pop(cid, None)
                if info is None:
                    continue
                self.lots.append({
                    "id": cid,
                    "qty": int(f["qty"]),
                    "entry_usd": int(f["price"]) / 10 ** PRICE_SCALE,
                    "ebar": info["ebar"],
                    "tag": info["tag"],
                    "cost": int(f["notional_quote_units"]),
                })
                if info["tag"] == "core":
                    self.core = "held"
                    # Peak starts at the decision bar's close.
                    self.peak = self.closes[info["ebar"]]
            else:  # sell fill
                lot = self.exiting.pop(cid, None)
                if lot is None:
                    continue

    def on_batch(self, state, batch):
        self._fold_fills(batch)
        if state.warming_up:
            return []
        bars = [b for b in batch.get("bars", []) if b.get("symbol") == SYMBOL]
        if not bars:
            return []
        close_usd = int(bars[0]["c"]) / 10 ** PRICE_SCALE
        self.closes.append(close_usd)
        i = len(self.closes) - 1

        if self.core == "waiting":
            if i == 1:
                notional = min(state.equity * CORE_NUM // CORE_DEN, state.cash)
                if notional >= MIN_NOTIONAL:
                    cid = self._cid("core")
                    self.pending_buy[cid] = {"tag": "core", "ebar": i}
                    self.core = "pending"
                    return [{"side": "buy", "symbol": SYMBOL, "client_id": cid,
                             "notional_quote_units": notional,
                             "max_slippage_bps": MAX_SLIPPAGE_BPS}]
            return []
        if self.core == "pending":
            return []

        # Core is held: track the peak (informational; no stop on the core).
        self.peak = max(self.peak, close_usd)
        c = close_usd
        # Effective scalp params: widen x2 from LATE_CUTOFF (applies to
        # exits of older lots too, exactly as tuned in the simulator).
        dip, tp, sl, hd, sz, ml = DIP_BPS, TP_BPS, SL_BPS, HOLD_BARS, LOT_SIZE, MAX_LOTS
        if i >= LATE_CUTOFF:
            dip, tp, sl = dip * LATE_MULT, tp * LATE_MULT, sl * LATE_MULT
            sz = LOT_SIZE * 115 // 100
            ml = max(2, MAX_LOTS - 2)
            hd = HOLD_BARS * LATE_MULT
        orders = []
        # Exits: reverse lot order, as in the analysis.
        for lot in reversed(list(self.lots)):
            if lot["tag"] != "scalp":
                continue
            chg = (c / lot["entry_usd"] - 1) * 10000
            if chg >= tp or chg <= -sl or (i - lot["ebar"]) >= hd:
                cid = self._cid("x")
                self.exiting[cid] = lot
                self.lots.remove(lot)
                orders.append({"side": "sell", "symbol": SYMBOL, "client_id": cid,
                               "qty": lot["qty"],
                               "max_slippage_bps": MAX_SLIPPAGE_BPS})
        # Entries: dip buy in an uptrend (close above its 30-bar average).
        n_scalp = sum(1 for x in self.lots if x["tag"] == "scalp")
        if n_scalp < ml and i >= 3 and state.cash >= sz:
            move3 = (c / self.closes[i - 3] - 1) * 10000
            trig = move3 <= -dip
            if trig and TREND_BARS > 0:
                w = self.closes[-TREND_BARS:]
                if len(w) < TREND_BARS or c < sum(w) / len(w):
                    trig = False
            if trig:
                cid = self._cid("b")
                self.pending_buy[cid] = {"tag": "scalp", "ebar": i}
                orders.append({"side": "buy", "symbol": SYMBOL, "client_id": cid,
                               "notional_quote_units": sz,
                               "max_slippage_bps": MAX_SLIPPAGE_BPS})
        return orders


makefun_bars.run(Bot().on_batch)
