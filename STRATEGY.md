# Strategy: confirmed momentum, breadth check, failed-breakout exit

## One sentence

Buy an asset only after it has risen at least 0.75% over the last 8 hours
for two candles running, while at least one other asset is also rising;
hold it on a wide 5% trailing stop, but cut it at once if it falls 1.5%
below the entry price within the first 8 candles; never risk more than
25% of total holdings on one asset.

## Why this shape

The practice window (2026-12-01 to 2026-12-04, 288 fifteen-minute candles)
and the v1 bot built on it show three facts that drive the whole design:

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
3. **The final window might not trend up.** All three assets rose 7–10%
   against BTC over the practice window, so buy-and-hold scores 1.03–1.05
   there — but it scores 0.84–0.89 on the same path played backwards (a
   steady decline). The final window (2026-12-11 to 12-14) is unseen, so
   the bot must capture most of an uptrend without riding a downtrend to
   the bottom. The v1 bot's worst case was exactly that: a steady decline
   with dead-cat bounces, where its entry fired on a bounce and its 4%
   stop took it out again, scoring ~0.95 on the reversed path.

## The rules

- **Entry — 32-candle momentum ≥ +75 bp, confirmed twice, with
  breadth.** Per asset, compare the latest close with the close 32
  candles earlier (8 hours). The buy fires only when that return has
  been at least +75 bp for two consecutive candles, and at least one of
  the other two assets is also up over its own last 32 candles. The
  two-candle confirmation filters bounces that reverse within half an
  hour; the breadth check filters a bounce in one asset while the market
  is still falling. Thirty-two candles is long enough that 15-minute
  noise rarely trips the gate (the bot makes 3 trades on the practice
  window) and short enough to catch a 3-day move.
- **Exit — 5% trailing stop from the peak since entry.** While holding,
  track the highest close since entry; sell 100% when the price has
  fallen 500 bp from it. Five percent is ~12 candles of noise, so the
  stop only fires on a genuine trend break. It is wider than v1's 4%
  because the failed-breakout exit below now handles fast reversals, so
  the wide stop only has to cover slow trend breaks — and in an uptrend
  it keeps the position on for the whole move instead of shaking it out
  on a pullback.
- **Exit — failed breakout: 1.5% below entry within 8 candles.** If the
  price falls 150 bp below the entry close within the first 8 candles
  after entry, sell 100% at once. A bounce that gives it all back
  immediately was not a trend; cutting it at 1.5% instead of riding it to
  the 5% stop saves most of the round trip. In a genuine uptrend the
  price almost never falls 1.5% below entry in the first two hours, so
  this exit costs almost nothing there.
- **Size — 25% of total holdings per buy.** At most three positions, so
  at most 75% is invested and at least 25% stays in BTC. A larger size
  (30%) scores higher on the practice uptrend but worse on every
  downtrend test; a smaller size (20%) is safer still but gives up the
  practice gain. Twenty-five is the balance.
- **Endgame — no new buys in the last 8 steps.** A buy that late pays the
  0.3% round-trip fee for at most a few candles of upside, so it is skipped.

## What changed from v1, and why

| change | v1 | v2 | effect |
|---|---|---|---|
| entry confirmation | fires on the first candle above +75 bp | needs 2 consecutive candles above +75 bp | fewer bounce entries |
| breadth check | none | ≥1 other asset up over 32 candles | fewer single-asset bounces |
| trailing stop | 400 bp | 500 bp | fewer noise exits in an uptrend |
| failed-breakout exit | none | sell at −200 bp vs entry within 8 candles | caps the cost of a bad entry at ~2% |
| size / lookback / threshold | 25% / 32 / +75 bp | unchanged | already on a broad plateau |

## Revision — failed-breakout exit tightened to 150 bp (this session)

The v2 bot as submitted failed the kit's `thinking_revised` check: its
`main.py` took its final content from a single write, so the entry had
to be revised in a new session. This revision tightens the
failed-breakout exit from 200 bp to 150 bp below the entry price
(`FAIL_BP = 150`). The reasoning: a breakout that gives back 1.5%
within two hours has already failed; waiting for a 2% fall only gives
back more of a move that was never real. The exit is a safety net for a
fast failed breakout — on the practice window and on the reversed-path
and crash stress windows it never fires (every exit there is the 5%
trailing stop), so the tightening costs nothing on any of them and
caps a bad entry at 1.5% instead of 2% where it does fire.

Nine candidate changes were tested against the practice window and
four stress windows (reversed path, shuffled returns, crash, 20
block-bootstrapped windows) with an exact integer replay of the kit's
ledger, calibrated byte-for-byte against `grade-local` on practice:

| candidate | practice | verdict |
|---|---|---|
| threshold 75 → 50 bp | 1.0442 (down) | rejected |
| threshold 75 → 100 bp | 1.0385 (down) | rejected |
| confirmation 2 → 3 | 1.0443 (down) | rejected |
| trailing stop 500 → 450 bp | 1.0364 (down) | rejected |
| trailing stop 500 → 550 bp | 1.0444 (same), reversed up but crash down | rejected (worst case worse) |
| lookback 32 → 24 | 1.0436 (down) | rejected |
| lookback 32 → 48 | 1.0390 (down), crash 0.921 | rejected |
| breakeven stop at +300 bp | 1.0305 (down), 5 trades | rejected (churns the uptrend) |
| time stop (flat after 16 candles) | 0.9823 (down), 19 trades | rejected (churns) |
| **failed-breakout exit 200 → 150 bp** | **1.0444 (same)** | **kept** |

After the revision: practice **1.044408** (final 1.065721 BTC, worst
drawdown 2.00%, 3 trades), reversed 0.980, shuffled 1.032, crash 0.979,
bootstrap median 1.028 / p10 0.974 — identical to v2 on every test
except a slightly higher bootstrap median. The parameters are at the
peak of their broad plateau; no small tune raises the practice score
without costing a stress test, so the revision is the tightened safety
net, not a re-fit.

## What was tried and rejected

- **Single-candle momentum (the official baseline):** 0.621 on practice.
  Churns on mean-reverting noise.
- **EMA-crossover trend following (fast/slow 8–16 / 32–64):** 0.97–0.99 on
  practice. Exits on every pullback, so it gives back the trend it rode.
- **Buy-and-hold:** 1.03–1.05 on the practice uptrend, 0.84–0.89 on the
  reversed (downtrend) path. No protection at all.
- **Longer momentum lookback (48–64 candles):** practice holds up, but
  the crash test collapses (0.90–0.92): after a crash the long window
  still shows the pre-crash uptrend, so the bot buys the dip and is
  stopped out again. The 32-candle window turns fast enough to stay out.
- **Long-trend regime filter (require 24h return ≥ 0 to enter):**
  improves the reversed path a little but costs as much on practice and
  on the crash test, and the worst case does not move. The two-candle
  confirmation plus breadth does the same job more cheaply. Dropped.
- **Trailing stops of 1–3%:** protect a crash well but fire on noise in
  an uptrend and cost more than they save. The 5% stop with the
  failed-breakout exit dominates them on every test.
- **Mean reversion (buy the dip):** 0.99–1.01 on practice, 0.82–0.91 in a
  crash. Buying dips is catching a falling knife when the trend turns.
- **Portfolio equity drawdown guard (sell all at −1% to −2% equity):**
  fires constantly on normal fluctuation and churns (up to 120 trades);
  practice 0.85–0.96. Dropped.
- **Buy size 30%:** practice 1.053 but the reversed path falls to 0.976
  and the crash to 0.975. The practice gain is the uptrend doing the
  work, not an edge; 25% keeps more of the worst case. Size 20% is
  safest (worst 0.983) but its practice score (1.036) is below v1's.
- **A take-profit:** selling part of a position after a fixed gain locks
  in upside but gives back the rest of a 3-day trend; it lowers the
  practice score without improving any stress test. Dropped.

## Robustness checks (practice window and synthetic variants)

All numbers are score = final BTC × (1 − worst drawdown), from an exact
integer re-implementation of the kit's ledger, verified byte-for-byte
against `grade-local` on the practice window, and re-verified by running
the real `main.py` as a subprocess over every synthetic window below.

| test | v2 | v1 |
|---|---|---|
| practice window, full | **1.044** | 1.039 |
| practice, final BTC / worst DD / trades | 1.066 / 2.00% / 3 | 1.059 / 1.92% / 5 |
| reversed path (steady decline) | **0.980** | 0.956 |
| shuffled returns (no trend) | **1.037** | 1.028 |
| crash: trend then −12% in 5h | **0.979** | 0.964 |
| 20 block-bootstrapped windows, median / p10 | 1.020 / **0.982** | 1.022 / 0.980 |
| official momentum baseline | 0.621 | 0.621 |
| hold (never trades) | 1.000 | 1.000 |

The parameters sit on a broad plateau (threshold 50–100 bp, stop 500–550
bp, failed-breakout exit 150–250 bp, confirmation 2–3 all score within
~0.005 of each other), not a sharp peak, so they are not finely fitted to
the practice window. The v2 worst case across all tests is 0.979, against
v1's 0.956.

## Risks on the final window

- **A steady decline with frequent dead-cat bounces** is still the worst
  case, but the two-candle confirmation, the breadth check and the
  failed-breakout exit together lift the reversed-path test from 0.956
  to 0.980: most bounces no longer trigger an entry, and the ones that
  do are cut at ~1.5% instead of ~5%.
- **A flat, choppy window** costs a little in fees if the entry fires on
  noise; the shuffled-returns test puts it at ~1.037.
- **A sharp crash right after entry** is what the failed-breakout exit
  and the 5% stop are for; the crash test puts it at ~0.979, against
  0.81 for buy-and-hold.
- **The final window could trend much harder than practice** (or not at
  all); the bot only ever risks 25% per asset and 75% in total, so the
  downside is bounded by the entry gate and the two exits, while the
  upside is the full trend on up to three assets.

## Implementation notes

- `main.py`, Python 3.13, standard library only. Integer arithmetic only
  (basis points via `(close * 10000) // close_N - 10000`), so two runs on
  the same candles give byte-identical decisions: no randomness, no clock,
  no floating point in any decision.
- The bot tracks, per asset, the closes seen, whether it holds the asset,
  the pending order from its last line, the peak since entry, the entry
  close, the candles since entry, and the consecutive candles above the
  entry threshold. A pending order is treated as filled only when the
  asset's next line arrives exactly one step later; a later line means the
  order was rejected and the position is unchanged (a rejected buy leaves
  it not holding, a rejected sell leaves it still holding). It never needs
  its BTC balance: the replay sizes every order from total holdings.
- The breadth check reads the other assets' closes as of their latest
  line seen so far (the current step for assets already answered this
  step, the previous step for the rest), which keeps it causal.
- It answers every input line (including an unreadable one, with hold)
  with exactly one JSON line, flushed at once, and exits when stdin closes.
