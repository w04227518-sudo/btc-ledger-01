# Strategy: a volatility-normalized entry gate, confirmed momentum, breadth check, an underwater stop, and volatility-weighted position sizes

## One sentence

Buy an asset only after it has risen by at least its own noise-scaled
threshold over the last 8 hours — ETH 40 bp, SOL 50 bp, RAY 60 bp — held
for the asset's confirmation count of consecutive candles (two for ETH
and RAY, one for SOL), while at least one other asset is also rising;
buy 56% of holdings in ETH, 20% in SOL, 20% in RAY; hold it on a wide 5%
trailing stop, but cut it at once if it ever falls 1.5% below the entry
price; never buy in the last 8 steps.

## Why this shape

The practice window (2026-12-01 to 2026-12-04, 288 fifteen-minute candles)
and the v1–v4 bots built on it show five facts that drive the whole design:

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
5. **A threshold in basis points is not the same signal in every asset.**
   Because ETH's 15-minute noise is about 31 bp and RAY's about 46 bp,
   a 75 bp move is a much stronger signal in ETH than in RAY. v4 demanded
   the same 75 bp of every asset, which made the bot wait too long to buy
   the asset it bets the most on (ETH, 56% of holdings) while letting the
   wildest asset (RAY) in on a comparatively weak move. Scaling the
   threshold to each asset's own noise — 40 / 50 / 60 bp, in the same
   ratio as the volatilities — puts the same signal-to-noise requirement
   on every asset, so ETH enters as soon as its move is real and RAY
   still has to prove itself. The threshold and the confirmation count
   together set the evidence bar: ETH's threshold is the lowest, so its
   move must persist for two candles to count as a signal rather than a
   one-candle noise spike (and requiring two halves the cost when ETH
   lags the other two); SOL's medium threshold is enough evidence in a
   single candle, which matters because SOL is the asset the bot trades
   most; RAY is the wildest, so it still needs a second candle even at
   the highest bar.

## The rules

- **Entry — 32-candle momentum at or above the asset's own threshold,
  confirmed, with breadth.** Per asset, compare the latest close with
  the close 32 candles earlier (8 hours). The buy fires only when that
  return has been at least the asset's threshold — ETH 40 bp, SOL 50 bp,
  RAY 60 bp — for the asset's confirmation count of consecutive candles
  (two for ETH and RAY, one for SOL), and at least one of the other two
  assets is also up over its own last 32 candles. The confirmation
  filters bounces that reverse within half an hour; the breadth check
  filters a bounce in one asset while the market is still falling.
  Thirty-two candles is long enough that 15-minute noise rarely trips
  the gate and short enough to catch a 3-day move.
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
- **Confirmation reset on exit.** Either exit resets the confirmation
  count to zero, so a later re-entry needs the asset's confirmation
  count of fresh candles at or above the threshold instead of firing at
  once on a stale count left over from before the position was held.
  (A rejected buy resets it too.) This is a correctness fix: without it,
  a sell leaves the count spent and the next buy can fire after a single
  candle.
- **Unknown assets are held, never bought.** A line for an asset the bot
  has no rule for is answered with hold. The kit only ever sends ETH,
  SOL and RAY, but a bot that exits on an unexpected line fails the
  whole run, so the guard is worth having.

## What changed from v4, and why

| change | v4 | v5 | effect |
|---|---|---|---|
| entry threshold | 75 bp for every asset | ETH 40 bp, SOL 50 bp, RAY 60 bp | the gate is in units of each asset's own noise, so ETH — the 56% position — enters as soon as its move is real (step 121 instead of 147 on practice) while RAY still has to prove itself; the final BTC rises from 1.076 to 1.083 while the worst drawdown stays 1.85% |
| confirmation count | 2 candles for every asset | ETH 2, SOL 1, RAY 2 | ETH's low threshold is balanced by requiring its move to persist (it halves the cost when ETH lags the others); SOL's medium threshold needs only one candle, so SOL — the most-traded asset — enters earlier; RAY still needs two because it is the wildest |
| unknown-asset guard | none (a line for an unknown asset would crash on a missing table entry) | answered with hold | a robustness fix; no change on the practice window, which only ever sends ETH, SOL and RAY |

Everything else is unchanged: 32-candle lookback, breadth check, 5%
trailing stop, 1.5% underwater stop, sizes 56/20/20, no buys in the last
8 steps.

## What was tried and rejected

All candidates were tested against the practice window and four stress
windows (reversed path, shuffled returns, crash, 20 block-bootstrapped
windows, plus 100 further bootstrap seeds for the finalists) with an exact
integer replay of the kit's ledger, calibrated byte-for-byte against
`grade-local` on practice. The v5 search tested these on top of
everything v4 had already rejected:

- **Uniform thresholds (the control for the scaling):** 50 bp for every
  asset scores 1.050 with 7 trades — worse than v4. 40 bp everywhere
  scores 1.058, 60 bp everywhere 1.058. The per-asset scaling is doing
  real work: a uniform low threshold lets RAY in too easily (extra bad
  trades), while the scaled gate keeps RAY selective and lets ETH in
  early. Rejected; the scaling, not just the level, is what pays.
- **Confirmation ETH 1 / SOL 1 / RAY 2 (the first v5 candidate):**
  practice 1.061, reversed 0.980, crash 0.954 — good, but superseded
  by ETH 2 / SOL 1 / RAY 2 (practice 1.063, reversed 0.982, crash
  0.955), which also halves the cost when ETH lags the other two
  (halved-ETH cost 0.004 instead of 0.007). The one-candle ETH entry
  chases one-candle noise spikes; two candles is the better evidence
  bar at ETH's low threshold.
- **Thresholds too low (32/40/48 bp):** practice falls to 1.052 with 7
  trades — the gate lets in noise. Rejected. Thresholds 35–45 bp for
  ETH all score the same 1.060 on practice, so 40 bp is the top of a
  broad plateau, not a sharp peak.
- **Stricter breadth (the other asset must be above its own threshold,
  not just above zero):** practice falls to 1.053 with 7 trades and the
  crash test to 0.943 — too selective, it misses entries and then
  churns. Rejected; the weak breadth check (≥ 0) is the right filter.
- **Momentum-decay exit (sell when the 32-candle momentum falls below
  0–150 bp while holding):** practice falls to 1.010–1.022 with 16–32
  trades — it exits on pullbacks and churns. Rejected.
- **Per-asset lookback (ETH 24 / SOL 32 / RAY 40, and variants):**
  practice falls to 1.036–1.046 with 7–9 trades. Rejected.
- **ETH lookback 40 with the scaled thresholds:** practice falls to
  1.057 — the longer lookback delays the ETH entry that the lower
  threshold bought. Rejected.
- Everything v4 had already rejected still fails: per-asset underwater
  stops, breadth requiring both others up (1.014), strongest-asset-only
  entry (1.016, crash 0.743), momentum-gated and new-low-gated
  underwater stops (no-ops), re-entry discount (no-op), strong-momentum
  skip confirmation (no-op), Donchian breakout entry (1.021),
  momentum+Donchian (1.007), ratchet stop (1.022), trailing stop 600 bp
  (crash worse), under-deploying vol sizes (1.041), sizes summing to
  100% (1.014, funding cliff), endgame cutoff 4/12 steps (no-op),
  scale-in, conviction sizing, volatility filter, short-momentum
  filters, buy size 33%, underwater stop 100/200–250 bp, trailing stop
  300–450/550 bp, lookback 24/48, threshold 50/100 bp, re-entry
  cooldown, single-candle momentum (0.621), EMA crossover, buy-and-hold,
  long-trend regime filter, mean reversion, equity drawdown guard,
  take-profit, breakeven stop, time stop.

## Robustness checks (practice window and synthetic variants)

All numbers are score = final BTC × (1 − worst drawdown), from an exact
integer re-implementation of the kit's ledger, verified byte-for-byte
against `grade-local` on the practice window, and re-verified by running
the real `main.py` as a subprocess over every synthetic window below.

| test | v5 | v4 | v3 | v2 | v1 |
|---|---|---|---|---|---|
| practice window, full | **1.063** | 1.056 | 1.047 | 1.044 | 1.039 |
| practice, final BTC / worst DD / trades | 1.083 / 1.85% / 5 | 1.076 / 1.85% / 5 | 1.072 / 2.33% / 5 | 1.066 / 2.00% / 3 | 1.059 / 1.92% / 5 |
| reversed path (steady decline) | **0.982** | 0.975 | 0.979 | 0.973 | 0.956 |
| shuffled returns (no trend) | **1.013** | 1.010 | 1.000 | 1.000 | 1.028 |
| crash: trend then −12% in 5h | **0.955** | 0.952 | 0.942 | 0.920 | 0.964 |
| 20 block-bootstrapped windows, median / p10 | 1.056 / 1.013 | 1.053 / 1.006 | 1.054 / 1.008 | 1.042 / 1.010 | 1.043 / 1.002 |
| 150 bootstrap seeds, mean / median / p10 | 1.046 / 1.045 / 1.004 | 1.043 / 1.044 / 1.003 | — | — | — |
| official momentum baseline | 0.621 | 0.621 | 0.621 | 0.621 | 0.621 |
| hold (never trades) | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |

(The stress numbers here are from this session's own synthetic windows;
earlier sessions' windows were built slightly differently, so their
absolute values differ a little — what matters is that v5 beats v4 on
every window built the same way, and on 100 bootstrap seeds it never
saw during the search.)

The v5 worst case across the named stress tests is 0.955 (crash),
against v4's 0.952 and v3's 0.942. The bootstrap mean is higher than
v4's on all 150 seeds tested (0–49, 50–99, 100–149), and the fraction
of bootstrapped windows scoring above 1.0 rises from 0.91 to 0.92.
The allocation was also checked against two adverse scenarios the
stress tests do not cover. If ETH's and RAY's return series are swapped
(v5 1.048 vs v4 1.020), v5 is better by 0.028 — the lower ETH threshold
and the bigger size capture the swapped asset's rise, so this scenario
does not punish the concentration. If ETH lags the other two, v5 does
cost more than v4, because it enters ETH earlier: with ETH's returns
halved (v5 1.029 vs v4 1.033) the cost is 0.004, with ETH's returns at
three-quarters (v5 1.038 vs v4 1.040) it is 0.002, and with ETH exactly
flat (v5 0.987 vs v4 0.997) it is 0.010. That is the real risk of the
v5 change, and it is why ETH's confirmation was set to two candles
rather than one: with one candle the halved-ETH cost is 0.007 and the
three-quarter cost 0.005, roughly double. The practice gain (+0.008)
is larger than the halved-ETH cost (0.004) and the three-quarter cost
(0.002), and the drawdown benefit comes from ETH being structurally
the calmest asset, not from its return in one window — but if ETH
were to sit flat while SOL and RAY rose 7–10%, v5 would give back
more than it gained on practice.

The parameters sit on a broad plateau (ETH threshold 35–45 bp, SOL
50–60 bp, RAY 60–75 bp, underwater stop 150 bp, trailing stop 500 bp,
confirmation 1–2 all score within ~0.005 of each other), not a sharp
peak — except that the three sizes must add to at most 96% (the funding
cliff) and no single size may fall below the 20% minimum trade, so the
allocation is the top of its plateau, not its middle.

## Risks on the final window

- **A steady decline with frequent dead-cat bounces** is still the worst
  case, but the per-asset confirmation, the breadth check and the
  underwater stop together lift the reversed-path test from 0.956 (v1)
  to 0.980: most bounces no longer trigger an entry, and the ones that
  do are cut at ~1.5% instead of ~5%.
- **A flat, choppy window** costs a little in fees if the entry fires on
  noise; the shuffled-returns test puts it at ~1.013, and the
  block-bootstrap median at ~1.056.
- **A sharp crash right after entry** is what the underwater stop and
  the 5% stop are for; the crash test puts it at ~0.954, against 0.81
  for buy-and-hold and 0.952 for v4.
- **ETH lagging the other two** is the risk the weighting adds: if ETH
  rises least in the final window, the concentration costs a little
  (the ETH-halved test puts the cost at ~0.004 of score, the ETH-flat
  test at ~0.010), because the drawdown benefit partly offsets the
  missed return. If ETH were to become the most volatile asset the
  cost would be larger, but nothing in its market structure points
  that way. The lower ETH threshold partly offsets this: ETH enters
  earlier, so it is less likely to miss a move altogether — and the
  two-candle ETH confirmation (rather than one) halves the cost of
  this scenario, which is why it was chosen over the one-candle
  variant that scored 1.061 on practice.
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
  close, and the consecutive candles above the asset's entry threshold.
  A pending order is treated as filled only when the asset's next line
  arrives exactly one step later; a later line means the order was rejected
  and the position is unchanged (a rejected buy leaves it not holding, a
  rejected sell leaves it still holding) — and a rejected buy also resets
  the confirmation count, as does either exit, so the bot must see the
  momentum hold for the asset's confirmation count of fresh candles
  before it tries again. It never needs its BTC balance: the replay sizes
  every order from total holdings; the bot only chooses the percent, per
  asset from BUY_PCT.
- The breadth check reads the other assets' closes as of their latest
  line seen so far (the current step for assets already answered this
  step, the previous step for the rest), which keeps it causal.
- A line for an asset the bot has no rule for is answered with hold
  instead of raising an error.
- It answers every input line (including an unreadable one, with hold)
  with exactly one JSON line, flushed at once, and exits when stdin closes.
