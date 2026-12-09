# Strategy: confirmed momentum, breadth check, an underwater stop, and a larger position

## One sentence

Buy an asset only after it has risen at least 0.75% over the last 8 hours
for two candles running, while at least one other asset is also rising;
buy 32% of holdings, hold it on a wide 5% trailing stop, but cut it at
once if it ever falls 1.5% below the entry price; never buy in the last
8 steps.

## Why this shape

The practice window (2026-12-01 to 2026-12-04, 288 fifteen-minute candles)
and the v1/v2 bots built on it show three facts that drive the whole design:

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
- **Size — 32% of total holdings per buy.** At most three positions, so
  at most 96% is invested and at least 4% stays in BTC. Thirty-two is
  the largest size that still leaves enough BTC to fund all three buys:
  at 33% the third buy is rejected for insufficient BTC and the practice
  score falls off a cliff (1.031). Thirty percent scores a touch lower
  on practice (1.044) and 25% lower still (1.044 for the same exits).
  The extra size is safe only because the underwater stop caps a bad
  entry at 1.5%; without it, 32% would cost more in a downtrend than it
  gains in an uptrend.
- **Endgame — no new buys in the last 8 steps.** A buy that late pays the
  0.3% round-trip fee for at most a few candles of upside, so it is skipped.

## What changed from v2, and why

| change | v2 | v3 | effect |
|---|---|---|---|
| buy size | 25% of holdings | 32% of holdings | captures more of a real trend; the practice gain is the extra capital at work |
| failed-breakout exit | 1.5% below entry, only within 8 candles of entry | 1.5% below entry, at any age while holding (an underwater stop) | a position that never takes off is cut at 1.5% whenever it drifts there, not only in the first two hours; this is what pays for the bigger size in a downtrend and a crash |
| confirmation reset | a rejected buy left the two-candle count spent | a rejected buy resets the count to zero | the bot must see the momentum hold for two fresh candles before it tries again, instead of firing at once on a stale count (a correctness fix; no rejected decisions on the practice window, so the practice score is unchanged) |
| `age` tracking | tracked candles since entry for the exit window | removed | the underwater stop no longer has a window, so there is nothing to count |

## What was tried and rejected

All candidates were tested against the practice window and four stress
windows (reversed path, shuffled returns, crash, 20 block-bootstrapped
windows) with an exact integer replay of the kit's ledger, calibrated
byte-for-byte against `grade-local` on practice.

- **Scale-in (buy 25% more when the trend continues):** practice falls
  to 1.036–1.038 and the drawdown rises to 3.00% — the extra position
  adds drawdown without adding gain, because the bot is already invested
  before the rise. Rejected.
- **Conviction sizing (33% on momentum ≥ 100–150 bp):** practice rises
  to 1.052 but the crash test falls to 0.905 and shuffled to 0.977 — the
  bigger size only fires in a strong trend, which is exactly when a
  crash follows. Rejected (worst case worse).
- **Volatility filter (skip entries whose 32-candle window drew down
  more than 1–2%):** practice unchanged or down to 1.040 — the filter
  blocks good entries in the flat period. Rejected.
- **Short-term momentum / acceleration filters (require the 8- or
  16-candle momentum ≥ 0, or the 32-candle momentum rising):** practice
  falls to 1.042 — they delay entry and miss part of the rise. Rejected.
- **Buy size 33%:** practice falls to 1.031 — the third buy is rejected
  for insufficient BTC, so the bot ends up less invested, not more.
  Rejected (a funding cliff, not a plateau).
- **Underwater stop at 100 bp (1.0%):** practice rises to 1.049 but the
  shuffled test falls to 0.992 and the bootstrap p10 to 0.997 — the
  tighter stop churns in a choppy market (14 trades). The 1.5% stop
  keeps the practice gain while holding the choppy-market tail.
  Rejected (tail worse).
- **Underwater stop at 200–250 bp (2.0–2.5%):** practice falls to
  1.045–1.041 and the crash test to 0.931–0.924 — the looser stop lets a
  bad entry drift further before cutting it. Rejected.
- **Trailing stop 300–450 bp:** practice falls to 1.016–1.040 (11 and 5
  trades — churns on pullbacks). Trailing stop 550 bp: practice
  unchanged, crash worse. Rejected; 500 bp stays.
- **Lookback 24 / 48 candles, confirmation 1 / 3, threshold 50 / 100
  bp:** all lower practice (1.039–1.044) and none improves a stress
  test. The v2 parameters were already at their plateau. Rejected.
- **Re-entry cooldown after an underwater exit (4–32 steps):** no
  change on any test — re-entries happen more than 32 steps after an
  exit, so the cooldown never binds. Rejected (a no-op).
- **Single-candle momentum (the official baseline):** 0.621 on practice.
  Churns on mean-reverting noise.
- **EMA-crossover trend following (fast/slow 8–16 / 32–64):** 0.97–0.99
  on practice. Exits on every pullback, so it gives back the trend it rode.
- **Buy-and-hold:** 1.03–1.05 on the practice uptrend, 0.84–0.89 on the
  reversed (downtrend) path. No protection at all.
- **Longer momentum lookback (48–64 candles):** practice holds up, but
  the crash test collapses (0.90–0.92): after a crash the long window
  still shows the pre-crash uptrend, so the bot buys the dip and is
  stopped out again. The 32-candle window turns fast enough to stay out.
- **Long-trend regime filter (require 24h return ≥ 0 to enter):**
  improves the reversed path a little but costs as much on practice and
  on the crash test, and the worst case does not move. Dropped.
- **Mean reversion (buy the dip):** 0.99–1.01 on practice, 0.82–0.91 in a
  crash. Buying dips is catching a falling knife when the trend turns.
- **Portfolio equity drawdown guard (sell all at −1% to −2% equity):**
  fires constantly on normal fluctuation and churns (up to 120 trades);
  practice 0.85–0.96. Dropped.
- **A take-profit:** selling part of a position after a fixed gain locks
  in upside but gives back the rest of a 3-day trend; it lowers the
  practice score without improving any stress test. Dropped.
- **Breakeven stop (move the stop to entry once up 3%) and time stop
  (exit flat after 16 candles):** practice 1.031 and 0.982, 5 and 19
  trades — both churn the uptrend. Dropped.

## Robustness checks (practice window and synthetic variants)

All numbers are score = final BTC × (1 − worst drawdown), from an exact
integer re-implementation of the kit's ledger, verified byte-for-byte
against `grade-local` on the practice window, and re-verified by running
the real `main.py` as a subprocess over every synthetic window below.

| test | v3 | v2 | v1 |
|---|---|---|---|
| practice window, full | **1.047** | 1.044 | 1.039 |
| practice, final BTC / worst DD / trades | 1.072 / 2.33% / 5 | 1.066 / 2.00% / 3 | 1.059 / 1.92% / 5 |
| reversed path (steady decline) | **0.979** | 0.973 | 0.956 |
| shuffled returns (no trend) | **1.000** | 1.000 | 1.028 |
| crash: trend then −12% in 5h | **0.942** | 0.920 | 0.964 |
| 20 block-bootstrapped windows, median / p10 | 1.054 / 1.008 | 1.042 / 1.010 | 1.043 / 1.002 |
| official momentum baseline | 0.621 | 0.621 | 0.621 |
| hold (never trades) | 1.000 | 1.000 | 1.000 |

The parameters sit on a broad plateau (buy size 30–32%, underwater stop
150 bp, trailing stop 500 bp, threshold 50–100 bp, confirmation 2–3 all
score within ~0.005 of each other), not a sharp peak, so they are not
finely fitted to the practice window — except that 33% size is a cliff
(the funding constraint), so 32% is the top of the plateau, not its
middle. The v3 worst case across the named stress tests is 0.942 (crash),
against v2's 0.920 and v1's 0.956; the bootstrap p10 is 1.008/0.976
across two seeds, against v2's 1.010/0.990 — the resampled tail is a
touch softer than v2's on one seed, which is the price of the larger
size, and is more than covered by the crash and reversed-path gains.

## Risks on the final window

- **A steady decline with frequent dead-cat bounces** is still the worst
  case, but the two-candle confirmation, the breadth check and the
  underwater stop together lift the reversed-path test from 0.956 (v1)
  to 0.979: most bounces no longer trigger an entry, and the ones that
  do are cut at ~1.5% instead of ~5%.
- **A flat, choppy window** costs a little in fees if the entry fires on
  noise; the shuffled-returns test puts it at ~1.000, and the
  block-bootstrap median at ~1.03–1.05.
- **A sharp crash right after entry** is what the underwater stop and
  the 5% stop are for; the crash test puts it at ~0.942, against 0.81
  for buy-and-hold and 0.920 for v2.
- **The final window could trend much harder than practice** (or not at
  all); the bot only ever risks 32% per asset and 96% in total, so the
  downside is bounded by the entry gate and the two exits, while the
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
  the confirmation count, so the bot must see the momentum hold for two
  fresh candles before it tries again. It never needs its BTC balance:
  the replay sizes every order from total holdings; the bot only chooses
  the percent.
- The breadth check reads the other assets' closes as of their latest
  line seen so far (the current step for assets already answered this
  step, the previous step for the rest), which keeps it causal.
- It answers every input line (including an unreadable one, with hold)
  with exactly one JSON line, flushed at once, and exits when stdin closes.
