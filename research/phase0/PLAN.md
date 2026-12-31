# Crosshorn Phase 0 — Validation Plan (pre-registered 2026-12-31)

Written **before** fetching the evaluation data or computing any label.
`config.json` freezes every parameter in this plan. If the gate fails,
report the failure; do not add parameters to rescue a dead signal.

## Question

On free public data alone, does a deterministic fragility score
(funding stretch + open-interest growth + long/short crowding) separate
cascade days from calm days **out of sample**, better than chance and
better than a funding-z > 2 rule alone — with hours-to-days of lead time?

Out of sample matters, not in-sample fit. The Oct 2025 and Dec 2024
episodes are known-history case studies, not proof.

## Data (all free, no keys — verified live 2026-12-31, see DATA_SOURCES.md)

| Series | Primary source | Depth verified |
|---|---|---|
| Funding history (8h) | Bybit `GET /v5/market/funding/history` (needs both `startTime`+`endTime`), cross-checked vs Binance `GET /fapi/v1/fundingRate` | back to 2024-10 at least; Binance to 2025-10 verified, paged by `startTime` |
| Open interest (1h, coin units) | Bybit `GET /v5/market/open-interest?intervalTime=1h` (needs both bounds) | Oct 2025 verified |
| Long/short accounts (1h) | Bybit `GET /v5/market/account-ratio?period=1h` | Oct 2025 verified |
| Price (1h klines) | Bybit `GET /v5/market/kline?interval=60`, Binance `GET /fapi/v1/klines` | Oct 2025 verified |
| Binance OI + long/short (5-min metrics) | Binance Vision daily dumps `data/futures/um/daily/metrics/<SYM>/` (ZIP/CSV: `sum_open_interest`, `count_long_short_ratio`, …) | 2025-10-09 verified — needed because Binance REST OI/LS keep only ~30 days (`-1130` beyond) |
| Hyperliquid funding (1h) + candles | `POST https://api.hyperliquid.xyz/info` `fundingHistory` / `candleSnapshot` | Oct 2025 verified |
| Hyperliquid OI history | **No public historical OI endpoint exists** (`metaAndAssetCtxs` is current-only). Phase 0 therefore cannot backtest an HL-OI component; recorded as a data gap, not papered over. | — |
| Historical liquidations | **No free historical endpoint** (Binance `allForceOrders` returns 404; Bybit liquidation history is WS-live only). Cascade labels are defined from price/OI below, not vendor liquidation totals. The brief's $19bn / $400m figures are vendor-sourced and treated as unverified context. | — |
| One on-chain confirmer | Ethereum base fee sampled from free public RPC (`ethereum.publicnode.com`, `eth_getBlockByNumber` every 7200 blocks ≈ daily). Descriptive regime filter only; never part of the score. Failed-tx rate and exchange-inflow z need a keyed indexer — deferred, documented. | block fetch verified |
| Liquidation-cluster proximity | **Not reconstructable historically from free data.** Excluded in Phase 0; score renormalised over available components (below). Estimating clusters in the live product is a Phase 1 design task with documented error, per the brief. | — |

Window fetched: **2023-10-01 → 2026-12-31** (90-day warm-up before the
first evaluated day, 2024-01-01). Symbols: BTC, ETH, SOL (USDT linear perps).

## Score v0 (frozen in config.json)

Brief formula: `0.40*funding + 0.25*OI + 0.20*crowding + 0.15*proximity`.
Phase 0 renormalises over the three components free history supports:
funding 40/85, OI 25/85, crowding 20/85. A funding+OI-only variant is
reported secondarily (the brief's gate explicitly allows that rule).

Each component is 0–100, computed point-in-time at 8h funding timestamps
(00/08/16 UTC) — minutes-level cadence, not tick level:

- **funding**: `z90` = current 8h funding vs the **prior** 90d (270 obs,
  sample std; ≥180 obs required else no signal). Component =
  `clamp(|z90|/3*100)`. Extremes vs own history, either sign — funding is
  positive >92% of the time, so the signal is stretch, not sign.
- **OI**: coin-denominated OI change. `norm24 = clamp(50 + 500*pct24)`,
  `norm7 = clamp(50 + 250*pct7d)`; component = mean of the two
  (+10% in 24h → 100; −10% → 0: stored energy released lowers risk).
- **crowding**: `r = buyRatio/sellRatio`; component =
  `clamp(|ln r| / ln 2 * 100)` (r=1 → 0; r=2 or 0.5 → 100).

Thresholds: **ELEVATED ≥ 47** (the brief's example band, frozen — not
fitted on the test data), HIGH ≥ 65, EXTREME ≥ 80 (descriptive only).
Comparator baseline: signed funding `z90 > 2` (per the brief), with
`|z90| > 2` as sensitivity.

## Evaluation (point-in-time, alert backtest — no P&L, so no fees/slippage apply)

Features at time *t* use only observations timestamped ≤ *t* (funding
z uses strictly prior funding obs). Labels use only future price:

- **Primary event**: within 24h after *t*, the symbol's hourly low falls
  ≥7% below the last close at ≤*t* (`EVENT24_7`).
- Sensitivities: ≥5% in 24h; ≥10% in 72h.

Metrics per split: base rate, precision, recall, false-positive rate,
F1, and rank AUC (Mann–Whitney) of (a) the score, (b) signed funding z,
(c) |z|. Episode-level precision/recall (alerts/events merged within
7 days) reported alongside timestamp-level so overlapping 8h alerts
cannot inflate recall. Lead time for Oct 2025: first ELEVATED crossing
in the 30 days before the crash leg, and its distance in hours.

Walk-forward splits (thresholds frozen a priori, so B and C are unseen
by construction for the primary rule):

- **A (fit/sanity)**: 2024-01-01 → 2024-12-31 — includes the Dec 2024
  flash crash (public coverage: Dec 5 2024, BTC ≈ $103.9k → $92.3k).
  Used only to sanity-check the frozen rule behaves; a train-fitted
  threshold variant is reported separately and is not the gate.
- **B (test, unseen)**: 2025-01-01 → 2025-09-30.
- **C (confirm)**: 2025-10-01 → 2026-12-31 — contains the Oct 10–11 2025
  cascade (public coverage: >$19bn liquidated in ~1 day, BTC −14%+).
  Honest caveat: the thesis was written knowing C contains a cascade, so
  C confirms the frozen rule exhibits lead time; B is the cleaner
  out-of-sample test.

Calm periods are described ex post (lowest realised-vol quartile) and
are never used to select the rule.

## GATE (pass/fail, decided by REPORT.md numbers)

Pass requires, in **both** B and C (BTC primary; pooled BTC/ETH/SOL reported):

1. Score AUC vs `EVENT24_7` > 0.5 (better than chance), **and**
2. Score precision at ≥47 > base rate, **and**
3. Score F1 ≥ F1 of the funding-z>2 baseline.

If it fails: pivot to a pure risk dashboard or stop, per the brief.
Do not add components/parameters to rescue it in Phase 0.

## Parallel non-code track (owner, not this repo's code)

1-hour Lithuanian crypto/fintech counsel call on the read-only alert
shape (budget €500–2,000) and draft Terms/risk disclaimer. No code in
this repo makes a legal claim.

## Kill criteria (from the brief, recorded now)

Phase 0 gate fails; counsel says a feature needs an unaffordable CASP
licence; (later phases) <10 payers after 8 weeks of Pro; missed cascade
→ published post-mortem, never hidden.
