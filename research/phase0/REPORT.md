# Crosshorn Phase 0 — Validation Report

Formula: `score_v0_phase0_2026-12-31` · Threshold ELEVATED = 47 · Primary venue Bybit linear (BTC primary), features at 8h funding timestamps, point-in-time (see PLAN.md).

## GATE VERDICT: FAIL

Pass requires (BTC, both B and C): AUC > 0.5, precision@47 > base rate, F1 ≥ funding-z>2 baseline. No parameters were tuned: mappings and the 47 threshold were frozen in `config.json` before evaluation. A FAIL means: pivot to a pure risk dashboard or stop — not more fitting.

| Split | n | base | prec@47 | recall | F1@47 | AUC | AUC>.5 | prec>base | F1≥base-rule | pass |
|---|---|---|---|---|---|---|---|---|---|---|
| B_test_unseen | 819 | 0.022 | 0.0137 | 0.2222 | 0.0257 | 0.5178 | YES | no | YES | no |
| C_confirm | 1370 | 0.0299 | 0.0426 | 0.561 | 0.0792 | 0.6576 | YES | YES | YES | YES |

## Per-split results (primary event: ≥7% drop within 24h)

| set | n | events | P@47 | R@47 | F1@47 | AUC | P(z>2) | R(z>2) | F1(z>2) | epP | epR |
|---|---|---|---|---|---|---|---|---|---|---|---|
| BTC_A_fit_sanity | 1098 | 37 | 0.0541 | 0.6486 | 0.0998 | 0.6887 | 0.1186 | 0.1892 | 0.1458 | 0.3333 | 0.9231 |
| POOLED_A_fit_sanity | 3294 | 260 | 0.0816 | 0.5615 | 0.1425 | 0.5298 | 0.1231 | 0.0923 | 0.1055 | 0.4667 | 0.9375 |
| BTC_B_test_unseen | 819 | 18 | 0.0137 | 0.2222 | 0.0257 | 0.5178 | 0.0 | 0.0 | 0.0 | 0.0 | 1.0 |
| POOLED_B_test_unseen | 2457 | 177 | 0.0711 | 0.5198 | 0.1251 | 0.504 | 0.0 | 0.0 | 0.0 | 0.0 | 1.0 |
| BTC_C_confirm | 1370 | 41 | 0.0426 | 0.561 | 0.0792 | 0.6576 | 0.1667 | 0.0244 | 0.0426 | 0.0 | 1.0 |
| POOLED_C_confirm | 4110 | 223 | 0.0596 | 0.5247 | 0.1071 | 0.5626 | 0.1667 | 0.0045 | 0.0087 | 0.0833 | 0.9487 |

Episode precision/recall merge alerts/events within 7 days (see analyze.py). Timestamp-level recall counts every 8h row inside a crash window, so epR is the honest one. Episode precision is strict by construction: an alert episode counts as a hit only if an event timestamp falls within 72h of the episode *start*. Because the frozen score sits ≥47 in 37.6% of calm rows (below), episodes are long-lived and often start >72h before any event — hence epP = 0.0 in B/C BTC even though some event rows are flagged (timestamp TPs exist) and every event cluster is preceded by an alert within 72h (epR = 1.0). Read epP/epR together: the rule is almost always 'on' somewhere near a crash, and also on most of the time otherwise. That persistence is exactly the false-alarm problem the gate's precision criterion catches.

## Sensitivity (BTC)

| event@split | P@47 | R@47 | F1@47 | AUC |
|---|---|---|---|---|
| sensitivity_EVENT24_5@B_test_unseen | 0.0444 | 0.3095 | 0.0776 | 0.5136 |
| sensitivity_EVENT24_5@C_confirm | 0.087 | 0.5465 | 0.1502 | 0.643 |
| sensitivity_EVENT72_10@B_test_unseen | 0.0341 | 0.2778 | 0.0608 | 0.491 |
| sensitivity_EVENT72_10@C_confirm | 0.0889 | 0.5783 | 0.1541 | 0.6267 |

Train-fitted variant (threshold = 90th pct of A BTC scores = 59.7, reported only, not the gate): {"B_test_unseen": {"n": 819, "tp": 1, "fp": 43, "fn": 17, "tn": 758, "precision": 0.0227, "recall": 0.0556, "fpr": 0.0537, "f1": 0.0323, "base_rate": 0.022}, "C_confirm": {"n": 1370, "tp": 10, "fp": 162, "fn": 31, "tn": 1167, "precision": 0.0581, "recall": 0.2439, "fpr": 0.1219, "f1": 0.0939, "base_rate": 0.0299}}

## Episode case studies (price-defined crash starts, BTC)

| episode | crash_start | prior_peak_close | first≥47 in prior30d | lead_h | score@cross | z@cross | maxScore72h | elevated72h |
|---|---|---|---|---|---|---|---|---|
| dec2024_flash_crash | 2024-12-05 22:00 UTC | 103627.2 | 2024-11-10 08:00 UTC | 614.0 | 64.2 | 5.88 | 83.7 | 7/9 |
| oct2025_cascade | 2025-10-10 18:00 UTC | 125981.3 | 2025-09-11 00:00 UTC | 714.0 | 56.5 | -1.36 | 36.8 | 0/9 |

Crash start = first hourly low ≥7% below the running peak close in the episode window (algorithm in `find_crash_start`). Lead time is measured to that hour.

Same case studies per coin (descriptive; the gate is BTC only):

| coin_episode | crash_start | first≥47 prior30d | maxScore72h | elevated72h |
|---|---|---|---|---|
| BTC_dec2024_flash_crash | 2024-12-05 22:00 UTC | 2024-11-10 08:00 UTC | 83.7 | 7/9 |
| BTC_oct2025_cascade | 2025-10-10 18:00 UTC | 2025-09-11 00:00 UTC | 36.8 | 0/9 |
| ETH_dec2024_flash_crash | 2024-12-05 22:00 UTC | 2024-11-06 00:00 UTC | 93.7 | 9/9 |
| ETH_oct2025_cascade | 2025-10-08 04:00 UTC | 2025-09-08 08:00 UTC | 51.6 | 3/9 |
| SOL_dec2024_flash_crash | 2024-12-02 12:00 UTC | 2024-11-02 16:00 UTC | 83.3 | 8/9 |
| SOL_oct2025_cascade | 2025-10-07 23:00 UTC | 2025-09-08 00:00 UTC | 51.1 | 5/9 |

Note the asymmetry the aggregate thesis hides: in Oct 2025 BTC on Bybit was not stretched (funding pinned near 0.01%/8h, L/S ≈1.0–1.4, score <47 throughout the prior 72h), while ETH/SOL long/short ratios were 2.3–3.6 and their scores were elevated. Dec 2024 BTC was the mirror image: strongly elevated for days before the flash crash.

## Calm-period false alarms (descriptive, BTC, all splits)

Rows with no ≥5% drop in 24h and no ≥10% in 72h: n=3072, mean score 44.0, p90 59.3, fraction ≥47 = 0.3763 (these are the false-alarm pool under the stricter sensitivities; under the primary 7% label some count as events).

## Cross-venue agreement (same timestamps)

| pair | n | corr | mean|diff| | corr(levels) | corr(24h Δ) |
|---|---|---|---|---|---|
| BTC_binance_vs_bybit_funding | 3563 | 0.8173 | 3.8e-05 |  |  |
| BTC_hl8h_vs_bybit_funding | 3562 | 0.6756 |  |  |  |
| ETH_binance_vs_bybit_funding | 3563 | 0.8169 | 3.6e-05 |  |  |
| ETH_hl8h_vs_bybit_funding | 3562 | 0.6881 |  |  |  |
| SOL_binance_vs_bybit_funding | 3563 | 0.8666 | 5.1e-05 |  |  |
| SOL_hl8h_vs_bybit_funding | 3562 | 0.7389 |  |  |  |
| BTC_vision_vs_bybit_oi | 18857 | None |  | 0.2512 | 0.2859 |
| ETH_vision_vs_bybit_oi | 18857 | None |  | 0.3151 | 0.2113 |
| SOL_vision_vs_bybit_oi | 18857 | None |  | 0.3182 | 0.127 |

Hyperliquid OI history: no public endpoint — HL contributes funding/candles only here. Live-product HL OI must be collected prospectively (Phase 1 ingest), never backfilled.

## On-chain confirmer (Ethereum base fee, free public RPC, descriptive only)

```json
{
 "available": true,
 "n_samples": 1182,
 "first": "2023-09-30 11:26 UTC",
 "last": "2026-12-31 16:20 UTC",
 "max_gas_z_7d_before_dec2024_flash_crash": 5.55,
 "max_gas_z_7d_before_oct2025_cascade": 0.21,
 "mean_gas_z_event_rows_BC": 1.219,
 "mean_gas_z_nonevent_rows_BC": 0.113
}
```

Gas is a regime filter in the brief, never a score input — it is excluded from the gate above.

## Data inventory (counted from raw CSVs at analysis time)

```json
{
 "binance_funding_BTCUSDT.csv": 3564,
 "binance_funding_ETHUSDT.csv": 3564,
 "binance_funding_SOLUSDT.csv": 3564,
 "binance_kline1h_BTCUSDT.csv": 28505,
 "binance_kline1h_ETHUSDT.csv": 28505,
 "binance_kline1h_SOLUSDT.csv": 28505,
 "binance_vision_metrics_BTCUSDT.csv": 23616,
 "binance_vision_metrics_ETHUSDT.csv": 23616,
 "binance_vision_metrics_SOLUSDT.csv": 23616,
 "bybit_funding_BTCUSDT.csv": 3563,
 "bybit_funding_ETHUSDT.csv": 3563,
 "bybit_funding_SOLUSDT.csv": 3563,
 "bybit_kline1h_BTCUSDT.csv": 28504,
 "bybit_kline1h_ETHUSDT.csv": 28504,
 "bybit_kline1h_SOLUSDT.csv": 28504,
 "bybit_ls1h_BTCUSDT.csv": 28504,
 "bybit_ls1h_ETHUSDT.csv": 28504,
 "bybit_ls1h_SOLUSDT.csv": 28505,
 "bybit_oi1h_BTCUSDT.csv": 28505,
 "bybit_oi1h_ETHUSDT.csv": 28505,
 "bybit_oi1h_SOLUSDT.csv": 28505,
 "eth_gas_daily.csv": 1182,
 "hl_candle1d_BTC.csv": 1188,
 "hl_candle1d_ETH.csv": 1188,
 "hl_candle1d_SOL.csv": 1188,
 "hl_funding_BTC.csv": 28504,
 "hl_funding_ETH.csv": 28504,
 "hl_funding_SOL.csv": 28504
}
```

Feature rows: 10689 total, 10149 with a score (missing = warm-up or stale/missing component → no signal, by design).

## Limitations that bound this verdict

- Proximity/liquidation-cluster component (15% of the brief formula) is **excluded**: no free historical cluster data exists. Phase 0 scores renormalise over funding/OI/crowding. A live Phase 1 must estimate clusters and publish error bounds before that component can be switched on.
- Historical liquidation totals (e.g. the brief's $19bn Oct 2025, $400m Dec 2024) are vendor-sourced and **not used as labels** — no free historical liquidation endpoint exists; labels are price-defined from klines.
- Split C contains the Oct 2025 cascade the thesis was written about, so C is confirmatory, not pristine. Split B is the cleaner out-of-sample test.
- Bybit long/short is account-count based; Binance Vision `count_long_short_ratio` agrees in spirit but is a different population. Crowding is venue-relative, not universal.
- OI component uses coin-denominated OI growth (signed); OI growth from short-building during a fall also raises it. Documented simplification, frozen pre-test.
- Binance Vision metrics timestamps are naive UTC (assumption, stated in fetch_data.py).
- Cross-venue OI agreement is segment-dependent: pooled Vision-vs-Bybit BTC OI level correlation is 0.25, but Oct 2025 alone is 0.87 while Dec 2024 is 0.07 (Binance OI rose into Dec 5 2024 as Bybit OI stayed flat). Per the brief's feed-health rule, such disagreement must degrade a live signal to 'no signal' rather than be averaged away — venue-specific OI definitions differ.
- This is an alert backtest, not a P&L backtest: no trades are simulated, so fees/spread/slippage do not enter. Any future de-risking claim needs its own costs model (Phase 3, own account only).
- Regulatory note: nothing here is financial advice or a personalised recommendation. The Lithuanian counsel call is a parallel owner task (PLAN.md), not discharged by this report.

## Reproduce

```bash
cd research/phase0
python3 fetch_data.py      # free public endpoints, no keys; skips cached CSVs
python3 features.py        # point-in-time features -> data/features.csv
python3 analyze.py         # -> REPORT.md + data/metrics.json
python3 -m unittest discover -s tests -v
```

## Decision

**Phase 0 gate: FAIL.** The frozen rule does not clear the pre-registered gate. Per the brief: pivot to a pure risk dashboard or stop. Do not rescue it with extra parameters in Phase 0. No UI/billing/execution was built.

*Generated by analyze.py from data/metrics.json — do not hand-edit numbers here.*
