# BTC Ledger bot v4: confirmed momentum, breadth check, an underwater
# stop, and volatility-weighted position sizes.
#
# What it does, per asset (ETH, SOL, RAY quoted in BTC):
#   - It waits until the asset has risen at least 75 bp over the last
#     32 candles (8 hours) AND that rise has held for a second straight
#     candle, AND at least one of the other two assets is also up over
#     its own last 32 candles. Only then does it buy.
#   - How much it buys depends on the asset: ETH 56% of holdings, SOL
#     20%, RAY 20%. The three buys together deploy at most 96%, leaving
#     a 4% BTC buffer so no buy is ever rejected for insufficient BTC.
#     The sizes are set by realized volatility — ETH is the least
#     volatile of the three and RAY the most — because the score is the
#     final BTC times one minus the worst drawdown, so a position in a
#     calmer asset costs less drawdown per unit of upside. Weighting
#     toward the calmer asset cuts the worst drawdown (2.33% to 1.85%
#     on the practice window) while keeping the final BTC about the
#     same, which is what lifts the score.
#   - While it holds, it sells everything if the price falls 5% from its
#     peak since entry. It also sells everything if the price ever falls
#     1.5% below the entry price, however long it has held: a position
#     that never takes off is cut early instead of being left to drift
#     down to the wide stop.
#   - It never buys in the last 8 steps: a buy that late pays the 0.3%
#     round-trip fee for at most a few candles of upside.
#
# Why this shape (see STRATEGY.md for the evidence):
#   - Fifteen-minute returns mean-revert, so single-candle signals churn
#     on fees. An 8-hour move is the shortest horizon with a real edge.
#   - A dead-cat bounce in a downtrend can push one asset's 8-hour
#     return above the threshold. Requiring the move to persist for two
#     candles and to be shared by another asset filters most bounces.
#   - The underwater stop is what lets the bot hold a large position.
#     A 56% ETH buy captures more of a real trend than an equal 32%,
#     but a larger position also loses more when the entry was wrong.
#     Cutting any position that falls 1.5% below its entry — at any age,
#     not just in the first eight candles — caps the cost of a bad entry
#     at 1.5% instead of letting it ride to the 5% trailing stop, so the
#     bigger size does not cost more in a downtrend or a crash.
#   - A 5% trailing stop is wide enough that ordinary noise never trips
#     it in an uptrend, so positions stay on for the whole move. It only
#     has to cover slow trend breaks, because the underwater stop
#     handles a position that never got going.
#   - The sizes are the whole v4 change. Equal 32% sizes leave the
#     portfolio's drawdown dominated by the most volatile asset (RAY,
#     whose 15-minute returns are about 45% wider than ETH's). Moving
#     weight from RAY to ETH cuts the drawdown without giving up the
#     trend: ETH still rises with the market, and the three buys still
#     deploy 96% of holdings.
#
# The bot is fully causal (it only ever reads candles it has already
# seen), deterministic (integer arithmetic only, no randomness, no clock,
# no I/O besides stdin/stdout), and stdlib only. It answers every input
# line with exactly one JSON decision line and exits when stdin closes.
#
# Protocol (agent-fun/btc-ledger/v1):
#   In:  {"asset":"ETH","t":<close ms>,"open":"...","high":"...","low":"...","close":"...","volume":"0"}
#        Prices are decimal integer strings in pBTC (10^-12 BTC) per whole unit.
#   Out: {"action":"hold"} | {"action":"buy","pct":N} | {"action":"sell","pct":N}  (N whole, 20..100)
#
# What the bot tracks, per asset:
#   - closes: the closes it has seen (for the 32-candle momentum).
#   - held: whether it holds the asset. An order decided on a line fills
#     at the open of the asset's NEXT candle, so when the next line for
#     the asset arrives exactly one step later (t == decided_t + STEP_MS)
#     the pending order filled; when the next line is later (the asset
#     had no candle at the next step) the order was rejected and the
#     position is unchanged (a rejected buy leaves it not holding, a
#     rejected sell leaves it still holding).
#   - peak: the highest close since entry, for the trailing stop.
#   - entry: the close on the candle the buy filled on.
#   - above: how many consecutive candles the momentum has been at or
#     above the entry threshold, for the two-candle confirmation.
# It never needs its BTC balance: the replay sizes every order from total
# holdings; the bot only chooses the percent.

import json
import sys

STEP_MS = 15 * 60_000  # one candle

MOM_N = 32         # momentum lookback, candles (8 hours)
MOM_THR_BP = 75    # enter when the N-candle return is at least +75 bp
CONFIRM = 2        # the return must be at or above the threshold this many
                   # consecutive candles before the buy fires
STOP_BP = 500      # trailing stop: exit when price falls 500 bp from peak
UNDER_BP = 150     # underwater stop: exit when price falls 150 bp below
                   # entry, at any age while holding (a position that
                   # never takes off is cut at 1.5% instead of riding
                   # down to the wide trailing stop)
BUY_PCT = {        # percent of total holdings per buy, by asset.
                   # Weighted by realized volatility: ETH is the calmest
                   # of the three and RAY the wildest, so ETH gets the
                   # most weight and RAY the least. The three sizes add
                   # to 96%, leaving a 4% BTC buffer so the third buy is
                   # never rejected for insufficient BTC.
    "ETH": 56,
    "SOL": 20,
    "RAY": 20,
}
LATE_STEP = 281    # no new buys once this many distinct steps have been seen
                   # (steps are counted 1-based, so this is the last 8)

HOLD = {"action": "hold"}


class View:
    __slots__ = ("closes", "held", "pending", "peak", "entry", "above")

    def __init__(self):
        self.closes = []   # closes seen, ints (pBTC per unit)
        self.held = False
        self.pending = None  # (side, t) of the order decided on the last line
        self.peak = 0      # highest close since entry
        self.entry = 0     # close on the candle the buy filled on
        self.above = 0     # consecutive candles at or above the threshold


def read_candle(line):
    """A candle tuple (asset, t, close), or None when the line is not one.
    Never raises."""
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
    if not (isinstance(close, str) and close.isascii() and close.isdigit()
            and len(close) <= 20):
        return None
    return asset, t, int(close)


def momentum_bp(closes, n):
    """The n-candle return in basis points, integer exact."""
    return (closes[-1] * 10000) // closes[-1 - n] - 10000


def breadth_ok(views, asset):
    """True when at least one other asset is up over its own last MOM_N
    candles. The other assets' closes are as of their latest line seen so
    far (the current step for assets already answered this step, the
    previous step for the rest), which keeps the check causal."""
    for other, view in views.items():
        if other == asset:
            continue
        oc = view.closes
        if len(oc) > MOM_N and momentum_bp(oc, MOM_N) >= 0:
            return True
    return False


def decide(views, step, parsed):
    """The decision for one parsed candle line (or None for an unreadable one).
    `step` is the count of distinct step times seen so far (1-based)."""
    if parsed is None:
        return HOLD
    asset, t, close_px = parsed

    view = views.get(asset)
    if view is None:
        view = views[asset] = View()

    # Settle the order decided on this asset's previous line. It filled at
    # this candle's open only when this is the very next step; otherwise it
    # was rejected and the position is unchanged.
    pending = view.pending
    if pending is not None:
        side, decided_t = pending
        if t == decided_t + STEP_MS:
            if side == "buy":
                view.held = True
                view.peak = close_px
                view.entry = close_px
            else:
                view.held = False
        else:
            view.held = (side == "sell")
            # A rejected buy leaves the confirmation counter spent: the
            # bot must see the momentum hold for two fresh candles
            # before it tries to buy again, instead of firing at once
            # on a stale count.
            if side == "buy":
                view.above = 0
        view.pending = None

    view.closes.append(close_px)
    closes = view.closes

    if view.held:
        if close_px > view.peak:
            view.peak = close_px
        # A position that never took off: cut it at 1.5% below entry
        # instead of letting it drift down to the wide trailing stop.
        # This fires at any age, so it also catches a position that
        # rose a little and then gave it all back. Once the position
        # is well above entry the trailing stop below fires first.
        # Either exit also resets the confirmation count, so a later
        # re-entry needs two fresh candles at or above the threshold
        # instead of firing at once on a stale count left over from
        # before the position was held.
        if (view.entry - close_px) * 10000 // view.entry >= UNDER_BP:
            view.pending = ("sell", t)
            view.held = False
            view.above = 0
            return {"action": "sell", "pct": 100}
        if (view.peak - close_px) * 10000 // view.peak >= STOP_BP:
            view.pending = ("sell", t)
            view.held = False
            view.above = 0
            return {"action": "sell", "pct": 100}
        return HOLD

    # Not holding: the entry gate.
    if step >= LATE_STEP:
        return HOLD
    if len(closes) <= MOM_N:
        return HOLD
    if momentum_bp(closes, MOM_N) < MOM_THR_BP:
        view.above = 0
        return HOLD
    view.above += 1
    if view.above < CONFIRM:
        return HOLD
    if not breadth_ok(views, asset):
        return HOLD
    view.pending = ("buy", t)
    view.held = True
    view.peak = close_px
    view.entry = close_px
    return {"action": "buy", "pct": BUY_PCT[asset]}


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
        parsed = read_candle(raw.decode("utf-8", errors="replace").rstrip("\r\n"))
        # A new step starts when the close time advances; the lines of one step
        # share a t and arrive in the order ETH, SOL, RAY.
        if parsed is not None and parsed[1] != last_t:
            last_t = parsed[1]
            step += 1
        out.write(json.dumps(decide(views, step, parsed), separators=(",", ":")) + "\n")
        out.flush()


main()
