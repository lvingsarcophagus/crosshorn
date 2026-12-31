#!/usr/bin/env python3
"""Point-in-time feature build for Phase 0. Stdlib only.

At each Bybit funding timestamp t (8h cadence):
  - funding z90 uses strictly-prior funding obs (< t) only
  - OI / long-short use the last obs timestamped <= t (<=2h old, else missing)
  - price_t is the close of the hourly candle that ENDS at t (known at t)
  - forward labels use candles opening at/after t (future price only)
Anything timestamped after t never enters a feature at t. Tests in
tests/test_point_in_time.py pin this behaviour.
"""
import bisect
import csv
import datetime
import json
import math
import os
import statistics

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, "data", "raw")
with open(os.path.join(HERE, "config.json")) as f:
    CFG = json.load(f)


def clamp(x, lo=0.0, hi=100.0):
    return max(lo, min(hi, x))


def funding_component(z):
    return clamp(abs(z) / CFG["funding_norm_divisor_z"] * 100.0)


def oi_component(pct24, pct7d):
    n24 = clamp(50.0 + CFG["oi_norm24_slope_per_fraction"] * pct24)
    n7 = clamp(50.0 + CFG["oi_norm7d_slope_per_fraction"] * pct7d)
    return 0.5 * n24 + 0.5 * n7


def crowding_component(ratio):
    return clamp(abs(math.log(ratio)) / CFG["crowding_norm_divisor_ln"] * 100.0)


def score_from_components(funding_norm, oi_norm, crowding_norm):
    w = CFG["score_weights_phase0_renormalised"]
    return (w["funding"] * funding_norm + w["oi"] * oi_norm
            + w["crowding"] * crowding_norm)


def funding_z(prior_rates, current):
    """z of current vs prior window (list, oldest..newest). None if unusable."""
    if len(prior_rates) < CFG["funding_z_min_obs"]:
        return None
    window = prior_rates[-CFG["funding_z_window_obs"]:]
    sd = statistics.stdev(window)  # sample std
    if sd == 0:
        return None
    return (current - statistics.mean(window)) / sd


def load_csv(name):
    path = os.path.join(RAW, name)
    with open(path, newline="") as f:
        return [{k: v for k, v in r.items()} for r in csv.DictReader(f)]


class Series:
    """Sorted (ts_ms -> values) series with as-of lookup."""

    def __init__(self, rows):
        self.ts = [r[0] for r in rows]
        self.vals = [r[1:] for r in rows]

    def asof(self, t, max_age_ms):
        i = bisect.bisect_right(self.ts, t) - 1
        if i < 0 or t - self.ts[i] > max_age_ms:
            return None
        return self.vals[i]

    def asof_ts(self, t):
        i = bisect.bisect_right(self.ts, t) - 1
        return self.ts[i] if i >= 0 else None


def split_of(ts_ms):
    d = datetime.datetime.fromtimestamp(ts_ms / 1000, datetime.timezone.utc)
    for name, (a, b) in CFG["splits_utc"].items():
        if a <= d.date().isoformat() < b:
            return name
    return "outside"


def build_coin(coin):
    s = coin + "USDT"
    funding = [(int(r["ts_ms"]), float(r["funding_rate"]))
               for r in load_csv(f"bybit_funding_{s}.csv")]
    funding.sort()
    oi = Series(sorted([(int(r["ts_ms"]), float(r["open_interest_coin"]))
                        for r in load_csv(f"bybit_oi1h_{s}.csv")]))
    ls = Series(sorted([(int(r["ts_ms"]), float(r["buy_ratio"]), float(r["sell_ratio"]))
                        for r in load_csv(f"bybit_ls1h_{s}.csv")]))
    kl = sorted([(int(r["ts_ms"]), float(r["open"]), float(r["high"]),
                  float(r["low"]), float(r["close"]))
                 for r in load_csv(f"bybit_kline1h_{s}.csv")])
    kl_ts = [r[0] for r in kl]
    f_ts = [r[0] for r in funding]
    f_rates = [r[1] for r in funding]
    out = []
    H = 3600_000
    for idx, (t, rate) in enumerate(funding):
        prior = f_rates[:idx]  # strictly prior funding obs only
        z = funding_z(prior, rate)
        oi_now = oi.asof(t, 2 * H)
        oi_24 = oi.asof(t - 24 * H, 2 * H)
        oi_7d = oi.asof(t - 7 * 24 * H, 2 * H)
        ls_now = ls.asof(t, 2 * H)
        # price known at t: close of candle [t-1h, t)
        ci = bisect.bisect_right(kl_ts, t - H) - 1
        price_t = kl[ci][4] if ci >= 0 and kl[ci][0] == t - H else None
        if price_t is None and ci >= 0:
            price_t = kl[ci][4]  # last completed candle close (documented fallback)
        row = {"coin": coin, "ts_ms": t,
               "ts_utc": datetime.datetime.fromtimestamp(
                   t / 1000, datetime.timezone.utc).isoformat(),
               "split": split_of(t), "funding_rate": rate,
               "funding_z90": z, "price_t": price_t}
        if z is not None:
            row["funding_norm"] = funding_component(z)
        if oi_now and oi_24 and oi_7d and oi_24[0] > 0 and oi_7d[0] > 0:
            pct24 = oi_now[0] / oi_24[0] - 1.0
            pct7d = oi_now[0] / oi_7d[0] - 1.0
            row.update(oi_coin=oi_now[0], oi_pct24=pct24, oi_pct7d=pct7d,
                       oi_norm=oi_component(pct24, pct7d))
        if ls_now and ls_now[1] > 0:
            ratio = ls_now[0] / ls_now[1]
            row.update(ls_ratio=ratio, crowding_norm=crowding_component(ratio))
        if all(k in row for k in ("funding_norm", "oi_norm", "crowding_norm")):
            row["score"] = score_from_components(
                row["funding_norm"], row["oi_norm"], row["crowding_norm"])
            wf = CFG["score_weights_funding_oi_only"]
            row["score_funding_oi"] = wf["funding"] * row["funding_norm"] + wf["oi"] * row["oi_norm"]
        # ---- forward labels (future price only; never a feature) ----
        if price_t:
            for label, spec in CFG["event_definitions"].items():
                horizon_ms = spec["horizon_h"] * H
                j0 = bisect.bisect_left(kl_ts, t)
                j1 = bisect.bisect_left(kl_ts, t + horizon_ms)
                if j1 > j0:
                    fwd_min = min(r[3] for r in kl[j0:j1])
                    row[label] = 1 if fwd_min / price_t - 1.0 <= -spec["drop_fraction"] else 0
                    row[label + "_fwd_min_ret"] = fwd_min / price_t - 1.0
        out.append(row)
    return out


def main():
    rows = []
    for coin in CFG["symbols"]:
        rows.extend(build_coin(coin))
        print(coin, "rows", len(rows))
    rows.sort(key=lambda r: (r["coin"], r["ts_ms"]))
    fields = ["coin", "ts_ms", "ts_utc", "split", "funding_rate", "funding_z90",
              "funding_norm", "oi_coin", "oi_pct24", "oi_pct7d", "oi_norm",
              "ls_ratio", "crowding_norm", "score", "score_funding_oi", "price_t",
              "primary_EVENT24_7", "sensitivity_EVENT24_5", "sensitivity_EVENT72_10",
              "primary_EVENT24_7_fwd_min_ret"]
    path = os.path.join(HERE, "data", "features.csv")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in fields})
    scored = [r for r in rows if "score" in r]
    print(f"wrote {path}: {len(rows)} rows, {len(scored)} with score")
    for sp in CFG["splits_utc"]:
        sub = [r for r in scored if r["split"] == sp]
        ev = [r for r in sub if r.get("primary_EVENT24_7")]
        print(sp, "scored", len(sub), "events", len(ev))


if __name__ == "__main__":
    main()
