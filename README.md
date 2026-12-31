# Crosshorn — Perpetuals Fragility Radar

Read-only early-warning tool that scores, per perpetual market, how
fragile/stretched leveraged positioning is (0–100). It sells avoided
blow-ups and time, not a trading edge. Venues in scope: Binance, Bybit,
OKX, Hyperliquid. Start BTC/ETH/SOL, scale to top-100 perps by open interest.

**Status: Phase 0 (validation) only.** No product UI, no billing, no
execution, no custody, no keys until the Phase 0 gate passes.
See `research/phase0/PLAN.md`, the frozen `config.json`, and `REPORT.md`.

Hard rules (from the build brief, non-negotiable):

- Alerts are factual and non-personalised. The user decides. No
  "you should de-risk" recommendations, no profit guarantees.
- The score is deterministic and versioned in git. An LLM may explain a
  score in plain English; it must never compute or adjust the score.
- Every score is stored with its inputs and formula version so any past
  score is reproducible.
- Stale/disagreeing feeds degrade to "no signal", never a confident signal.
- Live product runs on free exchange APIs + free RPC only. Paid analytics
  (Glassnode/Dune/Nansen/CryptoQuant) are research-only, if ever.

Repo: <https://github.com/lvingsarcophagus/crosshorn>
