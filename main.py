# BTC Ledger bot: causal trend-following on 15-minute alt/BTC candles.
#
# Strategy (see STRATEGY.md for the full reasoning):
#   - Per asset (ETH, SOL, RAY vs BTC), enter when the 32-candle (8h) return is
#     at least +75 bp: the trend is confirmed over a horizon long enough that
#     15-minute noise does not trigger it, short enough to catch a 3-day move.
#   - Exit on a trailing stop: sell everything when the price falls 400 bp
#     (4%) from its peak since entry. The stop is wide on purpose: at 15-minute
#     scale the assets move ~30-45 bp per candle, so a 4% pullback is a real
#     trend break, not noise. It is insurance against a sharp reversal after
#     entry, not a trading signal.
#   - Size: each buy is 25% of total holdings, so at most 75% is invested and
#     at least 25% stays in BTC.
#   - No new buys in the last 8 steps: a buy that late pays the 0.3% round-trip
#     fee for at most a few candles of upside.
#
# The bot is fully causal (it only ever reads candles it has already seen),
# deterministic (integer arithmetic only, no randomness, no clock, no I/O
# besides stdin/stdout), and stdlib only. It answers every input line with
# exactly one JSON decision line and exits when stdin closes.
#
# Protocol (agent-fun/btc-ledger/v1):
#   In:  {"asset":"ETH","t":<close ms>,"open":"...","high":"...","low":"...","close":"...","volume":"0"}
#        Prices are decimal integer strings in pBTC (10^-12 BTC) per whole unit.
#   Out: {"action":"hold"} | {"action":"buy","pct":N} | {"action":"sell","pct":N}  (N whole, 20..100)
#
# What the bot tracks, per asset:
#   - closes: the closes it has seen (for the 32-candle momentum).
#   - held: whether it holds the asset. An order decided on a line fills at the
#     open of the asset's NEXT candle, so when the next line for the asset
#     arrives exactly one step later (t == decided_t + STEP_MS) the pending
#     order filled; when the next line is later (the asset had no candle at the
#     next step) the order was rejected and nothing changed.
#   - peak: the highest close since entry, for the trailing stop.
# It never needs its BTC balance: the replay computes total holdings and sizes
# every order from it; the bot only chooses the percent.

import json
import sys

STEP_MS = 15 * 60_000  # one candle

MOM_N = 32        # momentum lookback, candles (8 hours)
MOM_THR_BP = 75   # enter when the N-candle return is at least +75 bp
STOP_BP = 400     # trailing stop: exit when price falls 400 bp from peak since entry
BUY_PCT = 25      # percent of total holdings per buy
LATE_STEP = 280   # no new buys once this many distinct steps have been seen

HOLD = {"action": "hold"}


class AssetView:
    __slots__ = ("closes", "held", "pending", "peak")

    def __init__(self):
        self.closes = []    # closes seen, ints (pBTC per unit)
        self.held = False
        self.pending = None  # (side, t) of the order decided on the last line, or None
        self.peak = 0        # highest close since entry


def parse_line(line):
    """A candle object, or None when the line is not one. Never raises."""
    try:
        c = json.loads(line)
    except (ValueError, RecursionError):
        return None
    if not isinstance(c, dict):
        return None
    asset = c.get("asset")
    t = c.get("t")
    close = c.get("close")
    if not isinstance(asset, str) or type(t) is not int:
        return None
    if not (isinstance(close, str) and close.isascii() and close.isdigit() and len(close) <= 20):
        return None
    return asset, t, int(close)


def decide(views, step, parsed):
    """The decision for one parsed candle line (or None for an unreadable one).
    `step` is the count of distinct step times seen so far (1-based)."""
    if parsed is None:
        return HOLD
    asset, t, close_px = parsed

    view = views.get(asset)
    if view is None:
        view = views[asset] = AssetView()

    # The order decided on this asset's previous line filled at this candle's
    # open only when this is the very next step; otherwise it was rejected.
    pending = view.pending
    if pending is not None and t == pending[1] + STEP_MS:
        view.held = pending[0] == "buy"
        if view.held:
            view.peak = close_px
    view.pending = None

    view.closes.append(close_px)
    closes = view.closes

    if view.held:
        if close_px > view.peak:
            view.peak = close_px
        elif (view.peak - close_px) * 10000 // view.peak >= STOP_BP:
            view.pending = ("sell", t)
            view.held = False
            return {"action": "sell", "pct": 100}
        return HOLD

    # Not holding: enter on confirmed momentum.
    if step >= LATE_STEP:
        return HOLD
    if len(closes) <= MOM_N:
        return HOLD
    # Integer basis points: (close / close_N - 1) * 10000, exact, deterministic.
    if (closes[-1] * 10000) // closes[-1 - MOM_N] - 10000 < MOM_THR_BP:
        return HOLD
    view.pending = ("buy", t)
    view.held = True
    view.peak = close_px
    return {"action": "buy", "pct": BUY_PCT}


def main():
    views = {}
    step = 0
    last_t = None
    src = sys.stdin.buffer
    out = sys.stdout
    while True:
        raw = src.readline()
        if not raw:
            return
        parsed = parse_line(raw.decode("utf-8", errors="replace").rstrip("\r\n"))
        # A new step starts when the close time advances; the lines of one step
        # share a t and arrive in the order ETH, SOL, RAY.
        if parsed is not None and parsed[1] != last_t:
            last_t = parsed[1]
            step += 1
        out.write(json.dumps(decide(views, step, parsed), separators=(",", ":")) + "\n")
        out.flush()


main()
