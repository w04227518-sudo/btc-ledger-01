# Strategy: confirmed momentum, breadth check, an underwater stop, and volatility-weighted position sizes

## One sentence

Buy an asset only after it has risen at least 0.75% over the last 8 hours
for two candles running, while at least one other asset is also rising;
buy 56% of holdings in ETH, 20% in SOL, 20% in RAY; hold it on a wide 5%
trailing stop, but cut it at once if it ever falls 1.5% below the entry
price; never buy in the last 8 steps.

## Why this shape

The practice window (2026-12-01 to 2026-12-04, 288 fifteen-minute candles)
and the v1/v2/v3 bots built on it show four facts that drive the whole design:

1. **Fifteen-minute momentum mean-reverts.** The lag-1 autocorrelation of
   15-minute returns is about −0.13 for ETH and −0.16 for SOL, and the
   official momentum baseline — buy on an up candle, sell on a down candle —
   makes 440 trades, pays ~23% of the starting capital in fees, finishes
   with 0.788 BTC and scores 0.621. Any strategy that reacts to single
   candles loses to fees.
2. **Eight-hour momentum persists a little.** The correlation between the
   32-candle (8h) return and the next candle's return is about +0.05 to
   +0.08, and after a top-quartile 32-candle move the next candle averages
   +11 to +12 bp. It is a weak edge, so the entry must be selective and
   the position must be held long enough for it to pay.
3. **The practice window is flat, then rises.** The three assets barely
   move for the first ~200 steps, then rise 7–10% in the last ~88 steps.
   A bot that is already invested before the rise captures it; a bot that
   waits for the rise to confirm misses part of it. So the entry must fire
   on the early, noisy momentum signals of the flat period — and the cost
   of that is holding through the flat period's dips, which is what the
   worst drawdown measures.
4. **The score penalizes drawdown, and the assets differ in volatility.**
   The score is the final BTC times one minus the worst drawdown, so a
   position in a calmer asset costs less drawdown per unit of upside.
   Over the practice window the 15-minute return spread (standard
   deviation) is about 31 bp for ETH, 37 bp for SOL and 46 bp for RAY,
   and the worst 32-step dip from a close is 153 bp for ETH, 228 bp for
   SOL and 359 bp for RAY. Equal sizes leave the portfolio's drawdown
   dominated by the wildest asset. Weighting toward the calmest asset
   cuts the worst drawdown (2.33% to 1.85% on practice) while keeping
   the final BTC about the same, which is what lifts the score.

## The rules

- **Entry — 32-candle momentum ≥ +75 bp, confirmed twice, with
  breadth.** Per asset, compare the latest close with the close 32
  candles earlier (8 hours). The buy fires only when that return has
  been at least +75 bp for two consecutive candles, and at least one of
  the other two assets is also up over its own last 32 candles. The
  two-candle confirmation filters bounces that reverse within half an
  hour; the breadth check filters a bounce in one asset while the market
  is still falling. Thirty-two candles is long enough that 15-minute
  noise rarely trips the gate and short enough to catch a 3-day move.
- **Size — volatility-weighted: ETH 56%, SOL 20%, RAY 20% of total
  holdings per buy.** The three buys together deploy at most 96%, leaving
  a 4% BTC buffer so the third buy is never rejected for insufficient
  BTC. ETH gets the most weight because it is the calmest of the three
  and RAY the least because it is the wildest; SOL sits at the 20%
  minimum. The weights are set by realized volatility, not by which
  asset happened to return most in the practice window — and the
  direction is confirmed on stress tests (see below), not only on
  practice. Pushing further toward ETH (60% or more) breaks the funding:
  the three buys would add to 100% and the third is rejected, which
  collapses the score. So 56/20/20 is the most concentrated allocation
  that still funds all three buys.
- **Exit — 5% trailing stop from the peak since entry.** While holding,
  track the highest close since entry; sell 100% when the price has
  fallen 500 bp from it. Five percent is ~12 candles of noise, so the
  stop only fires on a genuine trend break. It is wider than v1's 4%
  because the underwater stop below now handles a position that never
  got going, so the wide stop only has to cover slow trend breaks — and
  in an uptrend it keeps the position on for the whole move instead of
  shaking it out on a pullback.
- **Exit — underwater stop: 1.5% below entry, at any age.** If the price
  ever falls 150 bp below the entry close while holding, sell 100% at
  once. A position that never takes off is cut at 1.5% instead of being
  left to drift down to the 5% trailing stop. This is the change that
  lets the bot hold a larger position: the bigger size captures more of
  a real trend, and the underwater stop caps what a bad entry costs.
  Once a position is well above entry the trailing stop fires first (a
  5% fall from a peak 5% above entry is still above entry − 1.5%), so
  the underwater stop only binds on positions that never gained — which
  is exactly the case it is for.
- **Endgame — no new buys in the last 8 steps.** A buy that late pays the
  0.3% round-trip fee for at most a few candles of upside, so it is skipped.
- **Confirmation reset on exit.** Either exit resets the two-candle
  confirmation count to zero, so a later re-entry needs two fresh
  candles at or above the threshold instead of firing at once on a stale
  count left over from before the position was held. (A rejected buy
  resets it too.) This is a correctness fix: without it, a sell leaves
  the count spent and the next buy can fire after a single candle.

## What changed from v3, and why

| change | v3 | v4 | effect |
|---|---|---|---|
| buy size | 32% of holdings in every asset | ETH 56%, SOL 20%, RAY 20% | the portfolio's drawdown is no longer dominated by the wildest asset; the worst drawdown falls from 2.33% to 1.85% while the final BTC holds at ~1.076, so the score rises from 1.047 to 1.056 |
| confirmation reset | a rejected buy reset the count; a sell did not | either exit resets the count | a re-entry after a sell now needs two fresh candles, as the rule says; no change on the practice window (momentum dipped below the threshold after the sell anyway), but it closes a hole where a re-entry could fire after a single candle |

Everything else is unchanged: 32-candle lookback, +75 bp threshold,
two-candle confirmation, breadth check, 5% trailing stop, 1.5%
underwater stop, no buys in the last 8 steps.

## What was tried and rejected

All candidates were tested against the practice window and four stress
windows (reversed path, shuffled returns, crash, 20 block-bootstrapped
windows) with an exact integer replay of the kit's ledger, calibrated
byte-for-byte against `grade-local` on practice. The v4 search tested
these on top of everything v3 had already rejected:

- **Per-asset underwater stops (SOL 200/250 bp, RAY 250 bp, ETH 150
  bp):** practice falls to 1.041–1.045. Widening the stop for the
  volatile asset only delays its stop-out to a lower price (SOL dipped
  ~3% from entry; the 150 bp stop sold it at −2%, the 250 bp stop at
  −3%), so the loss is bigger, not smaller. Rejected.
- **Breadth requiring both other assets up (instead of at least one):**
  practice falls to 1.014 with 9 trades — too selective, it misses
  entries and then churns. Rejected.
- **Strongest-asset-only entry (buy only the asset with the highest
  32-candle momentum):** practice falls to 1.016 and the crash test
  collapses to 0.743 — concentration in the hottest asset is exactly
  wrong when the trend breaks. Rejected.
- **Momentum-gated underwater stop (fire only when the 32-candle
  momentum has also turned negative):** no change on practice or any
  stress test — the gate never binds differently. Rejected (a no-op).
- **New-low-gated underwater stop (fire only when the price also makes
  a new 8-candle low):** identical on every test. Rejected (a no-op).
- **Re-entry discount (after a stop-out, the next buy for that asset
  needs only +50 bp for 32 steps):** no change on practice — the
  re-entry already had two confirming candles. Rejected (a no-op).
- **Strong-momentum skip (buy at once when momentum ≥ +150 bp, no
  two-candle wait):** no change on practice — momentum never reaches
  150 bp before the confirmation completes. Rejected (a no-op).
- **Donchian breakout entry (buy on a new 32-candle high):** practice
  falls to 1.021 with 9 trades — breakouts buy later and churn more.
  Requiring both momentum and a new high is worse still (1.007).
  Rejected.
- **Ratchet stop (tighten the trailing stop from 5% to 3% once the
  position is up 3%):** practice falls to 1.022 with 11 trades — it
  exits on pullbacks and misses the rest of the trend. Rejected.
- **Wider trailing stop (600 bp):** no change on practice, crash
  slightly worse. Rejected (no gain).
- **Volatility-scaled sizes that under-deploy (ETH 32 / SOL 27 /
  RAY 22, total 81%):** every stress test improves but practice falls
  to 1.041 — the freed capital earns nothing. Rejected; the sizes must
  still add to 96%.
- **Sizes summing to 100% (ETH 60 / SOL 20 / RAY 20, or ETH 52 /
  SOL 28 / RAY 20):** the third buy is rejected for insufficient BTC
  and practice collapses to 1.014. The 4% buffer is a funding cliff,
  not a plateau. Rejected.
- **Later/earlier endgame cutoff (no buys in the last 4 or 12 steps
  instead of 8):** no change on practice — no buy happens that late
  anyway. Rejected (a no-op).
- Everything v3 had already rejected still fails: scale-in
  (1.036–1.038, DD 3.00%), conviction sizing 33% on strong momentum
  (practice 1.052 but crash 0.905), volatility filter, short-momentum
  filters, buy size 33% (1.031, funding cliff), underwater stop 100 bp
  (practice 1.049 but shuffled 0.992 — churns), underwater stop
  200–250 bp (1.045–1.041), trailing stop 300–450 bp (1.016–1.040)
  and 550 bp (crash worse), lookback 24/48, confirmation 1/3,
  threshold 50/100 bp, re-entry cooldown (no-op), single-candle
  momentum (0.621), EMA crossover (0.97–0.99), buy-and-hold (1.03–1.05
  up, 0.84–0.89 down), longer lookback 48–64 (crash 0.90–0.92),
  long-trend regime filter, mean reversion (0.99–1.01, crash 0.82),
  portfolio equity drawdown guard (0.85–0.96), take-profit, breakeven
  stop (1.031), time stop (0.982).

## Robustness checks (practice window and synthetic variants)

All numbers are score = final BTC × (1 − worst drawdown), from an exact
integer re-implementation of the kit's ledger, verified byte-for-byte
against `grade-local` on the practice window, and re-verified by running
the real `main.py` as a subprocess over every synthetic window below.

| test | v4 | v3 | v2 | v1 |
|---|---|---|---|---|
| practice window, full | **1.056** | 1.047 | 1.044 | 1.039 |
| practice, final BTC / worst DD / trades | 1.076 / 1.85% / 5 | 1.072 / 2.33% / 5 | 1.066 / 2.00% / 3 | 1.059 / 1.92% / 5 |
| reversed path (steady decline) | **0.981** | 0.979 | 0.973 | 0.956 |
| shuffled returns (no trend) | **1.001** | 1.000 | 1.000 | 1.028 |
| crash: trend then −12% in 5h | **0.948** | 0.942 | 0.920 | 0.964 |
| 20 block-bootstrapped windows, median / p10 | 1.058 / 0.933 | 1.062 / 0.929 | 1.042 / 1.010 | 1.043 / 1.002 |
| official momentum baseline | 0.621 | 0.621 | 0.621 | 0.621 |
| hold (never trades) | 1.000 | 1.000 | 1.000 | 1.000 |

The v4 worst case across the named stress tests is 0.948 (crash),
against v3's 0.942 and v2's 0.920. The bootstrap median is a touch
softer than v3's (1.058 vs 1.062) but its tail is better (p10 0.933 vs
0.929, minimum 0.919 vs 0.912). The allocation was also checked against
two adverse scenarios the stress tests do not cover: ETH's and RAY's
return series swapped (v4 1.015 vs v3 1.026 — the concentration costs
~0.011 if ETH were to become the wildest asset, which its market
capitalization makes unlikely) and ETH flat while the others rise (v4
1.003 vs v3 1.005 — the cost is ~0.001). The practice gain (+0.009)
is larger than either adverse cost, and the drawdown benefit comes from
ETH being structurally the calmest asset, not from its return in one
window.

The parameters sit on a broad plateau (buy sizes 40–56% ETH with the
rest split 20–32%, underwater stop 150 bp, trailing stop 500 bp,
threshold 50–100 bp, confirmation 2–3 all score within ~0.005 of each
other), not a sharp peak — except that the three sizes must add to at
most 96% (the funding cliff) and no single size may fall below the 20%
minimum trade, so the allocation is the top of its plateau, not its
middle.

## Risks on the final window

- **A steady decline with frequent dead-cat bounces** is still the worst
  case, but the two-candle confirmation, the breadth check and the
  underwater stop together lift the reversed-path test from 0.956 (v1)
  to 0.981: most bounces no longer trigger an entry, and the ones that
  do are cut at ~1.5% instead of ~5%.
- **A flat, choppy window** costs a little in fees if the entry fires on
  noise; the shuffled-returns test puts it at ~1.001, and the
  block-bootstrap median at ~1.06.
- **A sharp crash right after entry** is what the underwater stop and
  the 5% stop are for; the crash test puts it at ~0.948, against 0.81
  for buy-and-hold and 0.942 for v3.
- **ETH lagging the other two** is the new risk the weighting adds: if
  ETH rises least in the final window, the concentration costs a little
  (the ETH-flat test puts the cost at ~0.001 of score), because the
  drawdown benefit partly offsets the missed return. If ETH were to
  become the most volatile asset the cost would be larger, but nothing
  in its market structure points that way.
- **The final window could trend much harder than practice** (or not at
  all); the bot only ever risks 56% in one asset and 96% in total, so
  the downside is bounded by the entry gate and the two exits, while the
  upside is the full trend on up to three assets.

## Implementation notes

- `main.py`, Python 3.13, standard library only. Integer arithmetic only
  (basis points via `(close * 10000) // close_N - 10000`), so two runs on
  the same candles give byte-identical decisions: no randomness, no clock,
  no floating point in any decision.
- The bot tracks, per asset, the closes seen, whether it holds the asset,
  the pending order from its last line, the peak since entry, the entry
  close, and the consecutive candles above the entry threshold. A pending
  order is treated as filled only when the asset's next line arrives
  exactly one step later; a later line means the order was rejected and
  the position is unchanged (a rejected buy leaves it not holding, a
  rejected sell leaves it still holding) — and a rejected buy also resets
  the confirmation count, as does either exit, so the bot must see the
  momentum hold for two fresh candles before it tries again. It never
  needs its BTC balance: the replay sizes every order from total
  holdings; the bot only chooses the percent, per asset from BUY_PCT.
- The breadth check reads the other assets' closes as of their latest
  line seen so far (the current step for assets already answered this
  step, the previous step for the rest), which keeps it causal.
- It answers every input line (including an unreadable one, with hold)
  with exactly one JSON line, flushed at once, and exits when stdin closes.
