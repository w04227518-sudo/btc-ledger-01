# Strategy: confirmed-momentum entry, wide trailing stop

## One sentence

Buy an asset only after its price has risen at least 0.75% over the last
8 hours, hold it while the trend lasts, and sell it all if it falls 4% from
its peak since entry; never risk more than 25% of total holdings on one asset.

## Why this shape

The practice window (2026-12-01 to 2026-12-04, 288 fifteen-minute candles)
shows three facts that drive the whole design:

1. **Fifteen-minute momentum mean-reverts.** The lag-1 autocorrelation of
   15-minute returns is about −0.13 for ETH and −0.16 for SOL, and the chance
   that an up candle is followed by another up candle is below 50%. The
   official momentum baseline — buy on an up candle, sell on a down candle —
   fights this: it makes 440 trades, pays ~23% of the starting capital in
   fees, finishes with 0.788 BTC and scores 0.621. Any strategy that reacts
   to single candles loses to fees.
2. **Eight-hour momentum persists a little.** The correlation between the
   32-candle (8h) return and the next candle's return is about +0.05 to
   +0.08, and after a top-quartile 32-candle move the next candle averages
   +11 to +12 bp. It is a weak edge, so the entry must be selective and the
   position must be held long enough for it to pay.
3. **The window trends up, but the final window might not.** All three
   assets rose 7–10% against BTC over the practice window, so buy-and-hold
   scores 1.03–1.05 there — but it scores 0.84–0.89 on the same path played
   backwards (a steady decline). The final window (2026-12-11 to 12-14) is
   unseen, so the bot must capture most of an uptrend without riding a
   downtrend to the bottom.

## The rules

- **Entry — 32-candle momentum ≥ +75 bp.** Per asset, compare the latest
  close with the close 32 candles earlier (8 hours). Buy 25% of total
  holdings when that return is at least +75 bp. Thirty-two candles is long
  enough that 15-minute noise rarely trips it (the entry fires only a few
  times per window) and short enough to catch a 3-day move. The +75 bp
  threshold is about two candles' worth of noise, so it needs a real move.
- **Exit — 4% trailing stop from the peak since entry.** While holding,
  track the highest close since entry; sell 100% when the price has fallen
  400 bp from it. Four percent is ~10 candles of noise, so the stop only
  fires on a genuine trend break. It is insurance against a sharp reversal
  after entry, not a trading signal: on the practice window it fires twice,
  and the bot makes 5 trades in total.
- **Size — 25% of total holdings per buy.** At most three positions, so at
  most 75% is invested and at least 25% stays in BTC. More than 25% adds
  drawdown faster than it adds final BTC; less than 25% leaves the edge
  unexploited.
- **Endgame — no new buys in the last 8 steps.** A buy that late pays the
  0.3% round-trip fee for at most a few candles of upside, so it is skipped.

## What was tried and rejected

- **Single-candle momentum (the official baseline):** 0.621 on practice.
  Churns on mean-reverting noise.
- **EMA-crossover trend following (fast/slow 8–16 / 32–64):** 0.97–0.99 on
  practice. Exits on every pullback, so it gives back the trend it rode.
- **Buy-and-hold:** 1.03–1.05 on the practice uptrend, 0.84–0.89 on the
  reversed (downtrend) path. No protection at all.
- **Trailing stops of 1–2%:** protect a crash well but fire on noise in an
  uptrend and cost more than they save (practice 0.98 vs 1.04 for 4%).
- **Mean reversion (buy the dip):** 0.99–1.01 on practice, 0.82–0.91 in a
  crash. Buying dips is catching a falling knife when the trend turns.
- **Portfolio equity drawdown guard (sell all at −1% to −2% equity):**
  fires constantly on normal fluctuation and churns (up to 120 trades);
  practice 0.85–0.96. Dropped.
- **Longer-trend regime filter (require 16–24h momentum ≥ 0 to enter):**
  delays entry by up to a day and does not improve the worst case. Dropped.
- **Asymmetric stop (tighten when short momentum turns negative):**
  more churn, worse on every test. Dropped.

## Robustness checks (practice window and synthetic variants)

All numbers are score = final BTC × (1 − worst drawdown), from an exact
integer re-implementation of the kit's ledger, verified byte-for-byte
against `grade-local` on the official momentum baseline.

| test | score | final BTC | worst DD | trades |
|---|---|---|---|---|
| practice window, full | 1.039 | 1.059 | 1.92% | 5 |
| practice, first half | 0.990 | — | — | — |
| practice, second half | 1.045 | — | — | — |
| reversed path (steady decline) | 0.951 | — | — | — |
| shuffled returns (no trend) | 1.033 | — | — | — |
| 20 block-bootstrapped windows | median 1.043, p10 1.002 | — | — | — |
| crash: +trend then −12% in 5h | 0.950 | 0.975 | 2.51% | 4 |
| official momentum baseline | 0.621 | 0.788 | 21.20% | 440 |
| hold (never trades) | 1.000 | 1.000 | 0% | 0 |

The parameters sit on a broad plateau (momentum lookback 24–48, threshold
50–100 bp, stop 350–500 bp all score within ~0.01 of each other), not a
sharp peak, so they are not finely fitted to the practice window.

## Risks on the final window

- **A steady decline with frequent dead-cat bounces** is the worst case:
  momentum pops above the entry threshold on a bounce, the bot buys, and
  the stop takes it out again. The reversed-path test puts this at ~0.95.
- **A flat, choppy window** costs a little in fees if the entry fires on
  noise; the shuffled-returns test puts it at ~1.03 (the drift there is
  still positive) and the first-half test at ~0.99.
- **A sharp crash right after entry** is what the 4% stop is for; the
  crash test puts it at ~0.95, against 0.81 for buy-and-hold.
- **The final window could trend much harder than practice** (or not at
  all); the bot only ever risks 25% per asset and 75% in total, so the
  downside is bounded by the stop and the entry gate, while the upside is
  the full trend on up to three assets.

## Implementation notes

- `main.py`, Python 3.13, standard library only. Integer arithmetic only
  (basis points via `(close * 10000) // close_N - 10000`), so two runs on
  the same candles give byte-identical decisions: no randomness, no clock,
  no floating point in any decision.
- The bot tracks, per asset, the closes seen, whether it holds the asset,
  the pending order from its last line, and the peak since entry. A pending
  order is treated as filled only when the asset's next line arrives exactly
  one step later; a later line means the order was rejected (no candle) and
  nothing changed. It never needs its BTC balance: the replay sizes every
  order from total holdings.
- It answers every input line (including an unreadable one, with hold) with
  exactly one JSON line, flushed at once, and exits when stdin closes.
