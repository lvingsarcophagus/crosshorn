# Phase 0 — Data sources verified live on 2026-12-31

Every endpoint below was called without any API key/email from this
machine on 2026-12-31 and returned HTTP 200 with the shape shown, unless
marked otherwise. Re-verify before building Phase 1 ingest — endpoints,
retention and terms change. Nothing here is legal advice; check each
venue's API terms before any commercial/live use.

## Works with deep history (the Phase 0 backbone)

| Endpoint | Verified | Notes / limits |
|---|---|---|
| Bybit `GET /v5/market/funding/history` | Oct 2025 window + full fetch | **Requires both `startTime` and `endTime`** (startTime-only → retCode 10001 "Time Is Invalid"). limit ≤200/8h obs. |
| Bybit `GET /v5/market/open-interest` | Oct 2025, `intervalTime=1h` | Also needs both bounds (startTime alone silently returns latest). **Despite `limit=500`, returns at most 200 rows/call (the last 200h of the window)** — verified 2026-12-31 when 20d chunks left regular 280h gaps (11,984 rows instead of ~28.5k). Fetch in ≤8d chunks. Returns coin-denominated OI. |
| Bybit `GET /v5/market/account-ratio` | Oct 2025, `period=1h` | buyRatio/sellRatio (account counts). Both bounds needed. |
| Bybit `GET /v5/market/kline?interval=60` | Oct 2025 | limit 1000 → ≤40d chunks. |
| Binance `GET /fapi/v1/fundingRate` | Oct 2025 + paged | `startTime` paging works deep into history. limit 1000. |
| Binance `GET /fapi/v1/klines?interval=1h` | Oct 2025 | limit 1500. |
| Binance Vision `data/futures/um/daily/metrics/<SYM>/<SYM>-metrics-YYYY-MM-DD.zip` | 2025-10-09 | Daily ZIP/CSV: `create_time,symbol,sum_open_interest,sum_open_interest_value,count_toptrader_long_short_ratio,sum_toptrader_long_short_ratio,count_long_short_ratio,sum_taker_long_short_vol_ratio`. Monthly metrics ZIP → 404 (daily only). Timestamps naive — assumed UTC. |
| Binance Vision `data/futures/um/monthly/fundingRate/…` | 2025-10 | Works; REST funding is simpler, kept as cross-check. |
| Hyperliquid `POST /info {"type":"fundingHistory"}` | Oct 2025 | Hourly funding + premium. Page by start/end (≤500/call). |
| Hyperliquid `POST /info {"type":"candleSnapshot"}` | Oct 2025 + full range at 1d | 1d candles cover 2023-10→2026-12 in one call (1,188 rows). **1h candles only retain the last ~5,000 hours (~208d)** — older windows return `[]` (verified 2026-12-31). Phase 0 uses 1d HL candles as a price cross-check only. |
| Hyperliquid `POST /info {"type":"metaAndAssetCtxs"}` | live | Current OI/funding/mark only — **no historical OI**. Phase 1 must collect HL OI prospectively. |
| Ethereum public RPC `https://ethereum.publicnode.com` (`eth_blockNumber`, `eth_getBlockByNumber`) | live, needs a User-Agent header | Free, no key. `baseFeePerLondon` sampled every 7200 blocks (~24h) as the Phase 0 on-chain confirmer. Other public RPCs (cloudflare-eth, llamarpc) returned 403 from this network. |

## Also live (Phase 1 candidate, not a Phase 0 gate input)

| Endpoint | Verified |
|---|---|
| OKX `GET /api/v5/public/funding-rate-history?instId=BTC-USDT-SWAP` | HTTP 200, current-period funding history |
| OKX `GET /api/v5/rubik/stat/contracts/open-interest-history?instId=BTC-USDT-SWAP&period=1H` | HTTP 200, hourly OI `[prevClose…]` rows [ts, oi, oiCcy, oiUsd] (retention to be measured in Phase 1) |
| OKX `GET /api/v5/public/open-interest?instType=SWAP&instId=…` | HTTP 200, current OI |

## Does NOT work for Phase 0 history (documented gaps, not blockers)

| Endpoint | Result |
|---|---|
| Binance `GET /futures/data/openInterestHist` | HTTP 200 only within ~30 days; older `startTime` → HTTP 400 `{"code":-1130,"msg":"parameter 'startTime' is invalid."}` (verified at now−31d and at 2025-10-10). Use Binance Vision metrics instead. |
| Binance `GET /futures/data/globalLongShortAccountRatio` | Same ~30d retention / −1130 error. Vision `count_long_short_ratio` instead. |
| Binance `GET /fapi/v1/allForceOrders` | HTTP 404. No free historical liquidation series reverse-engineered in Phase 0; cascade labels are price-defined. |
| Bybit historical liquidations | No public REST history (live WS only). Deferred to Phase 1 prospective collection. |
| Blockscout Ethereum API | HTTP 403 (bot challenge) from this network. |
| Etherscan V1 gastracker | Deprecated; V2 needs an API key. Public-RPC block sampling used instead. |

## Cost / key summary for Phase 0

$0. No exchange accounts, no API keys, no RPC key, no paid analytics.
Only free public endpoints + free public RPC. This preserves the brief's
unit-economics rule: the live product must also run on free data alone.
