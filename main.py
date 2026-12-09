# BTC Ledger bot v5: a volatility-normalized entry gate, confirmed momentum,
# a breadth check, an underwater stop, and volatility-weighted sizes.
#
# What it does, per asset (ETH, SOL, RAY quoted in BTC):
#   - It waits until the asset has risen by at least its own noise-scaled
#     threshold over the last 32 candles (8 hours) — ETH 40 bp, SOL 50 bp,
#     RAY 60 bp — and that rise has held for the asset's confirmation count
#     of consecutive candles: two candles for ETH and RAY, one for SOL. At
#     least one of the other two assets must also be up over its own last
#     32 candles. Only then does it buy.
#   - How much it buys depends on the asset: ETH 56% of holdings, SOL
#     20%, RAY 20%. The three buys together deploy at most 96%, leaving
#     a 4% BTC buffer so no buy is ever rejected for insufficient BTC.
#     The sizes are set by realized volatility — ETH is the least
#     volatile of the three and RAY the most — because the score is the
#     final BTC times one minus the worst drawdown, so a position in a
#     calmer asset costs less drawdown per unit of upside.
#   - While it holds, it sells everything if the price falls 5% from its
#     peak since entry. It also sells everything if the price ever falls
#     1.5% below the entry price, however long it has held: a position
#     that never takes off is cut early instead of being left to drift
#     down to the wide stop.
#   - It never buys in the last 8 steps: a buy that late pays the 0.3%
#     round-trip fee for at most a few candles of upside.
#
# Why the entry gate is per asset (see STRATEGY.md for the evidence):
#   - Fifteen-minute returns mean-revert, so single-candle signals churn
#     on fees. An 8-hour move is the shortest horizon with a real edge.
#   - A threshold in basis points is not the same signal in every asset:
#     ETH's 15-minute returns spread about 31 bp, SOL's about 37 bp,
#     RAY's about 46 bp, so a 75 bp move is a much stronger signal in
#     ETH than in RAY. v4 demanded the same 75 bp of every asset, which
#     made the bot wait too long to buy the asset it bets the most on
#     (ETH, 56% of holdings) while letting the wildest asset (RAY) in
#     on a comparatively weak move. Scaling the threshold to each
#     asset's own noise — 40 / 50 / 60 bp — puts the same
#     signal-to-noise requirement on every asset, so ETH enters as soon
#     as its move is real and RAY still has to prove itself.
#   - The threshold and the confirmation together set the evidence bar
#     per asset. ETH's threshold is the lowest (40 bp), so its move must
#     persist for two candles to count as a signal rather than a
#     one-candle noise spike; requiring two also halves the cost when
#     ETH lags the other two. SOL's medium threshold (50 bp) is enough
#     evidence in a single candle, which matters because SOL is the
#     asset the bot trades most. RAY is the wildest asset, so it still
#     needs a second candle even at the highest bar (60 bp). A uniform
#     one-candle confirmation lets RAY in on noise (seven trades, worse
#     everywhere); a uniform two-candle one makes the bot wait too long
#     on SOL.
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
#   - A dead-cat bounce in a downtrend can push one asset's 8-hour
#     return above its threshold. Requiring the move to persist for the
#     asset's confirmation count and to be shared by another asset
#     filters most bounces.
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
#     above the asset's entry threshold, for the confirmation count.
# It never needs its BTC balance: the replay sizes every order from total
# holdings; the bot only chooses the percent, per asset from BUY_PCT.

import json
import sys

STEP_MS = 15 * 60_000  # one candle

MOM_N = 32         # momentum lookback, candles (8 hours)
MOM_THR_BP = {     # enter when the N-candle return is at least this,
                   # in basis points, per asset. Scaled to each asset's
                   # own 15-minute noise (ETH ~31 bp, SOL ~37 bp,
                   # RAY ~46 bp), so the signal-to-noise bar is the
                   # same for every asset: the calmest asset enters on
                   # the smallest move, the wildest must move furthest.
    "ETH": 40,
    "SOL": 50,
    "RAY": 60,
}
CONFIRM = {        # the return must be at or above the threshold this
                   # many consecutive candles before the buy fires, per
                   # asset. ETH's threshold is the lowest, so its move
                   # must persist for two candles to count as a signal
                   # rather than a one-candle noise spike; requiring two
                   # also halves the cost when ETH lags the other two.
                   # SOL's medium threshold is enough evidence in one
                   # candle, which matters because SOL is the asset the
                   # bot trades most. RAY is the wildest, so it still
                   # needs a second candle even at the highest bar.
    "ETH": 2,
    "SOL": 1,
    "RAY": 2,
}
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

    # An asset this bot has no rule for is never bought or sold: answer
    # hold instead of crashing on a missing table entry. (The kit only
    # ever sends ETH, SOL and RAY, but a bot that exits on an unexpected
    # line fails the whole run, so the guard is worth having.)
    if asset not in BUY_PCT:
        return HOLD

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
            # bot must see the momentum hold for the asset's confirmation
            # count of fresh candles before it tries to buy again,
            # instead of firing at once on a stale count.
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
        # re-entry needs the asset's confirmation count of fresh
        # candles at or above the threshold instead of firing at once
        # on a stale count left over from before the position was held.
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
    if momentum_bp(closes, MOM_N) < MOM_THR_BP[asset]:
        view.above = 0
        return HOLD
    view.above += 1
    if view.above < CONFIRM[asset]:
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
