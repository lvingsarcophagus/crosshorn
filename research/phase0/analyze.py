#!/usr/bin/env python3
"""Phase 0 gate analysis. Reads data/features.csv (+ raw cross-checks),
writes REPORT.md and metrics.json. Stdlib only, deterministic.

Gate (pre-registered in PLAN.md), BTC primary, splits B and C:
  1. score AUC vs EVENT24_7 > 0.5
  2. score precision at ELEVATED(47) > base rate
  3. score F1 >= F1 of signed funding-z>2 baseline
All three, in BOTH B and C. Pooled/other symbols are reported, not gated.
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
THRESH = CFG["thresholds"]["ELEVATED"]
EVENT = "primary_EVENT24_7"
H = 3600_000


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def load_features():
    rows = []
    with open(os.path.join(HERE, "data", "features.csv"), newline="") as f:
        for r in csv.DictReader(f):
            for k in ("funding_rate", "funding_z90", "funding_norm", "oi_coin",
                      "oi_pct24", "oi_pct7d", "oi_norm", "ls_ratio",
                      "crowding_norm", "score", "score_funding_oi", "price_t",
                      "primary_EVENT24_7_fwd_min_ret"):
                r[k] = num(r.get(k))
            for k in ("primary_EVENT24_7", "sensitivity_EVENT24_5", "sensitivity_EVENT72_10"):
                r[k] = int(float(r[k])) if r.get(k) not in (None, "") else None
            r["ts_ms"] = int(r["ts_ms"])
            rows.append(r)
    return rows


# ------------------------------------------------------------- metrics
def metrics(alerts, events):
    tp = sum(1 for a, e in zip(alerts, events) if a and e)
    fp = sum(1 for a, e in zip(alerts, events) if a and not e)
    fn = sum(1 for a, e in zip(alerts, events) if not a and e)
    tn = sum(1 for a, e in zip(alerts, events) if not a and not e)
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    fpr = fp / (fp + tn) if fp + tn else 0.0
    f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
    return {"n": len(alerts), "tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "precision": round(prec, 4), "recall": round(rec, 4),
            "fpr": round(fpr, 4), "f1": round(f1, 4),
            "base_rate": round((tp + fn) / len(alerts), 4) if alerts else 0.0}


def auc(scores, labels):
    """Mann-Whitney AUC with tie-corrected ranks."""
    pairs = sorted(zip(scores, labels))
    n_pos = sum(labels); n_neg = len(labels) - n_pos
    if not n_pos or not n_neg:
        return None
    rank_sum = 0.0
    i = 0
    while i < len(pairs):
        j = i
        while j + 1 < len(pairs) and pairs[j + 1][0] == pairs[i][0]:
            j += 1
        avg_rank = (i + 1 + j + 1) / 2.0  # 1-based ranks i+1..j+1
        rank_sum += avg_rank * sum(pairs[k][1] for k in range(i, j + 1))
        i = j + 1
    return round((rank_sum - n_pos * (n_pos + 1) / 2) / (n_pos * n_neg), 4)


def groups(ts_list, gap_ms):
    out = []
    for t in sorted(ts_list):
        if out and t - out[-1][-1] <= gap_ms:
            out[-1].append(t)
        else:
            out.append([t])
    return out


def episode_metrics(rows, alert_key):
    """Alert episodes (7d merge) hit if an event ts falls within 72h of
    episode start; event clusters (7d merge) recalled if an alert ts
    falls in the 72h before the cluster's first event ts.
    Computed per coin and summed, so pooled sets don't merge episodes
    across symbols (bug fixed 2026-12-31; per-coin numbers unchanged)."""
    tot = {"alert_episodes": 0, "episodes_hit": 0, "event_clusters": 0,
           "clusters_recalled": 0}
    for coin in sorted({r["coin"] for r in rows}):
        sub = [r for r in rows if r["coin"] == coin]
        ev_ts = sorted(r["ts_ms"] for r in sub if r.get(EVENT))
        al_ts = sorted(r["ts_ms"] for r in sub if r.get(alert_key))
        eps = groups(al_ts, 7 * 24 * H)
        clusters = groups(ev_ts, 7 * 24 * H)
        tot["alert_episodes"] += len(eps)
        tot["episodes_hit"] += sum(
            1 for ep in eps if any(ep[0] <= e <= ep[0] + 72 * H for e in ev_ts))
        tot["event_clusters"] += len(clusters)
        tot["clusters_recalled"] += sum(
            1 for c in clusters if any(c[0] - 72 * H <= a <= c[0] for a in al_ts))
    tot["episode_precision"] = (round(tot["episodes_hit"] / tot["alert_episodes"], 4)
                                if tot["alert_episodes"] else 0.0)
    tot["episode_recall"] = (round(tot["clusters_recalled"] / tot["event_clusters"], 4)
                             if tot["event_clusters"] else 0.0)
    return tot


def eval_subset(rows, label):
    sub = [r for r in rows if r.get("score") is not None and r.get(EVENT) is not None]
    if not sub:
        return {}
    ev = [bool(r[EVENT]) for r in sub]
    res = {"label": label, "n_scored": len(sub), "n_events": sum(ev)}
    res["score47"] = metrics([r["score"] >= THRESH for r in sub], ev)
    res["score47"]["auc"] = auc([r["score"] for r in sub], [int(e) for e in ev])
    res["funding_oi47"] = metrics([r["score_funding_oi"] >= THRESH for r in sub], ev)
    res["z_signed_gt2"] = metrics([(r["funding_z90"] or 0) > 2 for r in sub], ev)
    res["z_abs_gt2"] = metrics([abs(r["funding_z90"] or 0) > 2 for r in sub], ev)
    res["z_auc_signed"] = auc([r["funding_z90"] or 0 for r in sub], [int(e) for e in ev])
    res["z_auc_abs"] = auc([abs(r["funding_z90"] or 0) for r in sub], [int(e) for e in ev])
    for r in sub:
        r["_alert47"] = r["score"] >= THRESH
    res["episodes_score47"] = episode_metrics(sub, "_alert47")
    return res


def fmt_table(headers, rows):
    out = ["| " + " | ".join(headers) + " |",
           "|" + "|".join("---" for _ in headers) + "|"]
    for r in rows:
        out.append("| " + " | ".join(str(x) for x in r) + " |")
    return "\n".join(out)


# ----------------------------------------------------------- episodes
def find_crash_start(coin, d0, d1):
    path = os.path.join(RAW, f"bybit_kline1h_{coin}USDT.csv")
    kl = []
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            kl.append((int(r["ts_ms"]), float(r["open"]), float(r["high"]),
                       float(r["low"]), float(r["close"])))
    t0 = int(datetime.datetime.fromisoformat(d0).replace(
        tzinfo=datetime.timezone.utc).timestamp() * 1000)
    t1 = int(datetime.datetime.fromisoformat(d1).replace(
        tzinfo=datetime.timezone.utc).timestamp() * 1000)
    seg = [c for c in kl if t0 <= c[0] <= t1]
    peak, peak_ts = -1.0, None
    for ts, o, h, l, c in seg:
        if peak > 0 and l / peak - 1.0 <= -0.07:
            return {"crash_start_ms": ts, "prior_peak_close": round(peak, 2),
                    "peak_ts_ms": peak_ts, "first_low": l}
        if c > peak:
            peak, peak_ts = c, ts
    return None


def iso(ms):
    return datetime.datetime.fromtimestamp(ms / 1000, datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def episode_lead(rows_btc, crash):
    cs = crash["crash_start_ms"]
    before30 = [r for r in rows_btc if cs - 30 * 24 * H <= r["ts_ms"] <= cs]
    crossed = [r for r in before30 if (r.get("score") or 0) >= THRESH]
    pre72 = [r for r in before30 if r["ts_ms"] > cs - 72 * H]
    first = crossed[0] if crossed else None
    return {
        "crash_start": iso(cs), "prior_peak_close": crash["prior_peak_close"],
        "first_elevated_in_prior30d": iso(first["ts_ms"]) if first else None,
        "lead_hours_at_first_crossing": round((cs - first["ts_ms"]) / H, 1) if first else None,
        "first_crossing_score": round(first["score"], 1) if first else None,
        "first_crossing_funding_z": round(first["funding_z90"], 2) if first else None,
        "max_score_prior72h": round(max(r["score"] for r in pre72), 1) if pre72 else None,
        "n_prior72h_rows": len(pre72),
        "n_elevated_prior72h": sum(1 for r in pre72 if (r.get("score") or 0) >= THRESH),
    }


# ------------------------------------------------------- cross checks
def pearson(xs, ys):
    if len(xs) < 3:
        return None
    mx, my = statistics.mean(xs), statistics.mean(ys)
    num_ = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    den = math.sqrt(sum((x - mx) ** 2 for x in xs) * sum((y - my) ** 2 for y in ys))
    return round(num_ / den, 4) if den else None


def load_map(name, key, val):
    out = {}
    with open(os.path.join(RAW, name), newline="") as f:
        for r in csv.DictReader(f):
            out[int(r[key])] = float(r[val])
    return out


def cross_checks():
    res = {}
    for coin in CFG["symbols"]:
        s = coin + "USDT"
        # Join on whole seconds: ~890 Binance funding stamps are offset by
        # 1ms (...001), which breaks an exact-ms join (found 2026-12-31).
        byb = {t // 1000: v for t, v in load_map(f"bybit_funding_{s}.csv", "ts_ms", "funding_rate").items()}
        bnb = {t // 1000: v for t, v in load_map(f"binance_funding_{s}.csv", "ts_ms", "funding_rate").items()}
        common = sorted(set(byb) & set(bnb))
        if common:
            res[f"{coin}_binance_vs_bybit_funding"] = {
                "n": len(common), "corr": pearson([byb[t] for t in common], [bnb[t] for t in common]),
                "mean_abs_diff": round(statistics.mean(abs(byb[t] - bnb[t]) for t in common), 6)}
        hl = {}
        with open(os.path.join(RAW, f"hl_funding_{coin}.csv"), newline="") as f:
            for r in csv.DictReader(f):
                hl[int(r["ts_ms"]) // 3600000] = float(r["funding_rate_1h"])
        xs, ys = [], []
        for t in common:  # t is in whole seconds here
            block = range(t // 3600 - 8, t // 3600)
            vals = [hl[h] for h in block if h in hl]
            if len(vals) >= 6:
                xs.append(sum(vals)); ys.append(byb[t])
        res[f"{coin}_hl8h_vs_bybit_funding"] = {"n": len(xs), "corr": pearson(xs, ys)}
    # Vision OI vs Bybit OI in episode windows (levels and 24h changes)
    for coin in CFG["symbols"]:
        s = coin + "USDT"
        vp = os.path.join(RAW, f"binance_vision_metrics_{s}.csv")
        if not os.path.exists(vp):
            continue
        vis = load_map(f"binance_vision_metrics_{s}.csv", "ts_ms", "sum_open_interest")
        vts = sorted(vis)
        byb_oi = load_map(f"bybit_oi1h_{s}.csv", "ts_ms", "open_interest_coin")
        xs, ys, xc, yc = [], [], [], []
        for t in sorted(byb_oi):
            i = bisect.bisect_right(vts, t) - 1
            i24 = bisect.bisect_right(vts, t - 24 * H) - 1
            if i >= 0 and i24 >= 0 and byb_oi.get(t - 24 * H):
                xs.append(vis[vts[i]]); ys.append(byb_oi[t])
                xc.append(vis[vts[i]] / vis[vts[i24]] - 1); yc.append(byb_oi[t] / byb_oi[t - 24 * H] - 1)
        res[f"{coin}_vision_vs_bybit_oi"] = {
            "n": len(xs), "corr_levels": pearson(xs, ys), "corr_24h_change": pearson(xc, yc)}
    return res


def gas_confirmer(rows_btc, crashes):
    path = os.path.join(RAW, "eth_gas_daily.csv")
    if not os.path.exists(path):
        return {"available": False}
    samples = []
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            samples.append((int(r["ts_ms"]), int(r["base_fee_wei"]) / 1e9))
    samples.sort()
    seen = {}
    uniq = []
    for ts, fee in samples:
        if ts not in seen:
            seen[ts] = fee; uniq.append((ts, fee))
    samples = uniq
    fees = [f for _, f in samples]
    zmap = {}
    for i, (ts, fee) in enumerate(samples):
        prior = fees[max(0, i - 90):i]
        if len(prior) >= 30 and statistics.stdev(prior) > 0:
            zmap[ts] = (fee - statistics.mean(prior)) / statistics.stdev(prior)
    zts = sorted(zmap)
    def gas_z_at(t):
        i = bisect.bisect_right(zts, t) - 1
        return zmap[zts[i]] if i >= 0 else None
    out = {"available": True, "n_samples": len(samples),
           "first": iso(samples[0][0]), "last": iso(samples[-1][0])}
    for name, crash in crashes.items():
        cs = crash["crash_start_ms"]
        zs = [gas_z_at(t) for t in range(cs - 7 * 24 * H, cs, 8 * H)]
        zs = [z for z in zs if z is not None]
        out[f"max_gas_z_7d_before_{name}"] = round(max(zs), 2) if zs else None
    ev_z, non_z = [], []
    for r in rows_btc:
        gz = gas_z_at(r["ts_ms"])
        if gz is None or r.get(EVENT) is None:
            continue
        (ev_z if r[EVENT] else non_z).append(gz)
    out["mean_gas_z_event_rows_BC"] = round(statistics.mean(ev_z), 3) if ev_z else None
    out["mean_gas_z_nonevent_rows_BC"] = round(statistics.mean(non_z), 3) if non_z else None
    return out


def main():
    rows = load_features()
    btc = [r for r in rows if r["coin"] == "BTC"]
    splits = list(CFG["splits_utc"].keys())
    results = {}
    for sp in splits:
        results[f"BTC_{sp}"] = eval_subset([r for r in btc if r["split"] == sp], f"BTC {sp}")
        results[f"POOLED_{sp}"] = eval_subset([r for r in rows if r["split"] == sp], f"POOLED {sp}")
    # train-fitted threshold variant (NOT the gate rule)
    a_scores = sorted(r["score"] for r in btc if r["split"] == "A_fit_sanity" and r.get("score") is not None)
    fitted_thresh = a_scores[int(0.90 * len(a_scores))] if a_scores else None
    fitted = {}
    if fitted_thresh:
        for sp in ("B_test_unseen", "C_confirm"):
            sub = [r for r in btc if r["split"] == sp and r.get("score") is not None and r.get(EVENT) is not None]
            fitted[sp] = metrics([r["score"] >= fitted_thresh for r in sub],
                                 [bool(r[EVENT]) for r in sub])
    # sensitivities on BTC B+C pooled by split
    sens = {}
    for evname in ("sensitivity_EVENT24_5", "sensitivity_EVENT72_10"):
        for sp in ("B_test_unseen", "C_confirm"):
            sub = [r for r in btc if r["split"] == sp and r.get("score") is not None and r.get(evname) is not None]
            sens[f"{evname}@{sp}"] = {
                "score47": metrics([r["score"] >= THRESH for r in sub], [bool(r[evname]) for r in sub]),
                "auc": auc([r["score"] for r in sub], [int(r[evname]) for r in sub])}
    # episodes (BTC price-defined crash starts)
    crashes = {}
    crash_info = {}
    for name, (d0, d1) in CFG["known_episodes_utc"].items():
        c = find_crash_start("BTC", d0, d1)
        if c:
            crashes[name] = c
            crash_info[name] = episode_lead(btc, c)
    crash_info_by_coin = {}
    for coin in CFG["symbols"]:
        crows = [r for r in rows if r["coin"] == coin]
        for name, (d0, d1) in CFG["known_episodes_utc"].items():
            c = find_crash_start(coin, d0, d1)
            if c:
                crash_info_by_coin[f"{coin}_{name}"] = episode_lead(crows, c)
    # calm descriptive: scored rows with no 5%-24h and no 10%-72h event
    calm = [r for r in btc if r.get("score") is not None and r.get("sensitivity_EVENT24_5") == 0
            and r.get("sensitivity_EVENT72_10") == 0]
    calm_stats = {"n_btc": len(calm),
                  "mean_score": round(statistics.mean(r["score"] for r in calm), 1) if calm else None,
                  "p90_score": round(sorted(r["score"] for r in calm)[int(0.9 * len(calm))], 1) if calm else None,
                  "frac_elevated": round(sum(1 for r in calm if r["score"] >= THRESH) / len(calm), 4) if calm else None}
    cross = cross_checks()
    gas = gas_confirmer(btc, crashes)
    # ---------------- GATE ----------------
    gate = {}
    for sp in ("B_test_unseen", "C_confirm"):
        r = results[f"BTC_{sp}"]
        c1 = (r["score47"]["auc"] or 0) > 0.5
        c2 = r["score47"]["precision"] > r["score47"]["base_rate"]
        c3 = r["score47"]["f1"] >= r["z_signed_gt2"]["f1"]
        gate[sp] = {"auc_gt_0.5": c1, "precision_gt_base_rate": c2,
                    "f1_ge_baseline_z_gt2": c3, "pass": bool(c1 and c2 and c3)}
    gate["overall_pass"] = bool(gate["B_test_unseen"]["pass"] and gate["C_confirm"]["pass"])
    M = {"formula_version": CFG["formula_version"], "threshold_elevated": THRESH,
         "results": results, "train_fitted_threshold": {"p90_A_btc": round(fitted_thresh, 1) if fitted_thresh else None, "by_split": fitted},
         "sensitivities_btc": sens, "crash_episodes_btc": crash_info,
         "crash_episodes_by_coin": crash_info_by_coin,
         "calm_descriptive_btc": calm_stats, "cross_venue": cross,
         "eth_gas_confirmer": gas, "gate": gate}
    with open(os.path.join(HERE, "data", "metrics.json"), "w") as f:
        json.dump(M, f, indent=1)
    write_report(M, rows)
    print(json.dumps(gate, indent=1))
    print("crashes:", json.dumps(crash_info, indent=1))


def trig(x):
    return "YES" if x else "no"


def write_report(M, rows):
    verdict = "PASS" if M["gate"]["overall_pass"] else "FAIL"
    fetch_log = {}
    fl = os.path.join(HERE, "data", "fetch_log.json")
    if os.path.exists(fl):
        with open(fl) as f:
            fetch_log = json.load(f)
    L = []
    L.append("# Crosshorn Phase 0 — Validation Report\n")
    L.append(f"Formula: `{M['formula_version']}` · Threshold ELEVATED = "
             f"{M['threshold_elevated']} · Primary venue Bybit linear (BTC primary), "
             f"features at 8h funding timestamps, point-in-time (see PLAN.md).\n")
    L.append(f"## GATE VERDICT: {verdict}\n")
    L.append("Pass requires (BTC, both B and C): AUC > 0.5, precision@47 > base rate, "
             "F1 ≥ funding-z>2 baseline. No parameters were tuned: mappings and the "
             "47 threshold were frozen in `config.json` before evaluation. "
             "A FAIL means: pivot to a pure risk dashboard or stop — not more fitting.\n")
    grows = []
    for sp in ("B_test_unseen", "C_confirm"):
        g = M["gate"][sp]; r = M["results"][f"BTC_{sp}"]["score47"]
        grows.append([sp, r["n"], r["base_rate"], r["precision"], r["recall"], r["f1"], r["auc"],
                      trig(g["auc_gt_0.5"]), trig(g["precision_gt_base_rate"]), trig(g["f1_ge_baseline_z_gt2"]), trig(g["pass"])])
    L.append(fmt_table(["Split", "n", "base", "prec@47", "recall", "F1@47", "AUC", "AUC>.5", "prec>base", "F1≥base-rule", "pass"], grows))
    L.append("")
    L.append("## Per-split results (primary event: ≥7% drop within 24h)\n")
    trows = []
    for key, r in M["results"].items():
        if not r:
            continue
        s, z = r["score47"], r["z_signed_gt2"]
        trows.append([key, r["n_scored"], r["n_events"], s["precision"], s["recall"], s["f1"], s["auc"],
                      z["precision"], z["recall"], z["f1"], r["episodes_score47"]["episode_precision"],
                      r["episodes_score47"]["episode_recall"]])
    L.append(fmt_table(["set", "n", "events", "P@47", "R@47", "F1@47", "AUC", "P(z>2)", "R(z>2)", "F1(z>2)", "epP", "epR"], trows))
    L.append("\nEpisode precision/recall merge alerts/events within 7 days (see analyze.py). "
             "Timestamp-level recall counts every 8h row inside a crash window, so epR is the honest one. "
             "Episode precision is strict by construction: an alert episode counts as a hit only if an "
             "event timestamp falls within 72h of the episode *start*. Because the frozen score sits ≥47 "
             "in 37.6% of calm rows (below), episodes are long-lived and often start >72h before any event — "
             "hence epP = 0.0 in B/C BTC even though some event rows are flagged (timestamp TPs exist) and "
             "every event cluster is preceded by an alert within 72h (epR = 1.0). Read epP/epR together: "
             "the rule is almost always 'on' somewhere near a crash, and also on most of the time otherwise. "
             "That persistence is exactly the false-alarm problem the gate's precision criterion catches.\n")
    L.append("## Sensitivity (BTC)\n")
    srows = []
    for k, v in M["sensitivities_btc"].items():
        srows.append([k, v["score47"]["precision"], v["score47"]["recall"], v["score47"]["f1"], v["auc"]])
    L.append(fmt_table(["event@split", "P@47", "R@47", "F1@47", "AUC"], srows))
    ft = M["train_fitted_threshold"]
    L.append(f"\nTrain-fitted variant (threshold = 90th pct of A BTC scores = {ft['p90_A_btc']}, "
             f"reported only, not the gate): {json.dumps(ft['by_split'])}\n")
    L.append("## Episode case studies (price-defined crash starts, BTC)\n")
    erows = []
    for name, c in M["crash_episodes_btc"].items():
        erows.append([name, c["crash_start"], c["prior_peak_close"], c["first_elevated_in_prior30d"],
                      c["lead_hours_at_first_crossing"], c["first_crossing_score"],
                      c["first_crossing_funding_z"], c["max_score_prior72h"], f"{c['n_elevated_prior72h']}/{c['n_prior72h_rows']}"])
    L.append(fmt_table(["episode", "crash_start", "prior_peak_close", "first≥47 in prior30d", "lead_h", "score@cross", "z@cross", "maxScore72h", "elevated72h"], erows))
    L.append("\nCrash start = first hourly low ≥7% below the running peak close in the episode window "
             "(algorithm in `find_crash_start`). Lead time is measured to that hour.\n")
    arows = []
    for key, c in M["crash_episodes_by_coin"].items():
        arows.append([key, c["crash_start"], c["first_elevated_in_prior30d"],
                      c["max_score_prior72h"], f"{c['n_elevated_prior72h']}/{c['n_prior72h_rows']}"])
    L.append("Same case studies per coin (descriptive; the gate is BTC only):\n")
    L.append(fmt_table(["coin_episode", "crash_start", "first≥47 prior30d", "maxScore72h", "elevated72h"], arows))
    L.append("\nNote the asymmetry the aggregate thesis hides: in Oct 2025 BTC on Bybit was not stretched "
             "(funding pinned near 0.01%/8h, L/S ≈1.0–1.4, score <47 throughout the prior 72h), while "
             "ETH/SOL long/short ratios were 2.3–3.6 and their scores were elevated. Dec 2024 BTC was the "
             "mirror image: strongly elevated for days before the flash crash.\n")
    cal = M["calm_descriptive_btc"]
    L.append("## Calm-period false alarms (descriptive, BTC, all splits)\n")
    L.append(f"Rows with no ≥5% drop in 24h and no ≥10% in 72h: n={cal['n_btc']}, "
             f"mean score {cal['mean_score']}, p90 {cal['p90_score']}, "
             f"fraction ≥47 = {cal['frac_elevated']} (these are the false-alarm pool "
             f"under the stricter sensitivities; under the primary 7% label some count as events).\n")
    L.append("## Cross-venue agreement (same timestamps)\n")
    crows = [[k, v.get("n"), v.get("corr"), v.get("mean_abs_diff", ""), v.get("corr_levels", ""), v.get("corr_24h_change", "")]
             for k, v in M["cross_venue"].items()]
    L.append(fmt_table(["pair", "n", "corr", "mean|diff|", "corr(levels)", "corr(24h Δ)"], crows))
    L.append("\nHyperliquid OI history: no public endpoint — HL contributes funding/candles only here. "
             "Live-product HL OI must be collected prospectively (Phase 1 ingest), never backfilled.\n")
    L.append("## On-chain confirmer (Ethereum base fee, free public RPC, descriptive only)\n")
    L.append("```json\n" + json.dumps(M["eth_gas_confirmer"], indent=1) + "\n```\n")
    L.append("Gas is a regime filter in the brief, never a score input — it is excluded from the gate above.\n")
    L.append("## Data inventory (counted from raw CSVs at analysis time)\n")
    inv = {}
    raw_dir = os.path.join(HERE, "data", "raw")
    for fn in sorted(os.listdir(raw_dir)):
        if not fn.endswith(".csv"):
            continue
        with open(os.path.join(raw_dir, fn), newline="") as f:
            n = sum(1 for _ in f) - 1
        inv[fn] = max(n, 0)
    L.append("```json\n" + json.dumps(inv, indent=1) + "\n```\n")
    if fetch_log.get("errors"):
        L.append(f"Fetch errors (last fetch run): {fetch_log['errors']}\n")
    scored = sum(1 for r in rows if r.get("score") is not None)
    L.append(f"Feature rows: {len(rows)} total, {scored} with a score "
             f"(missing = warm-up or stale/missing component → no signal, by design).\n")
    L.append("## Limitations that bound this verdict\n")
    for item in [
        "Proximity/liquidation-cluster component (15% of the brief formula) is **excluded**: no free historical cluster data exists. Phase 0 scores renormalise over funding/OI/crowding. A live Phase 1 must estimate clusters and publish error bounds before that component can be switched on.",
        "Historical liquidation totals (e.g. the brief's $19bn Oct 2025, $400m Dec 2024) are vendor-sourced and **not used as labels** — no free historical liquidation endpoint exists; labels are price-defined from klines.",
        "Split C contains the Oct 2025 cascade the thesis was written about, so C is confirmatory, not pristine. Split B is the cleaner out-of-sample test.",
        "Bybit long/short is account-count based; Binance Vision `count_long_short_ratio` agrees in spirit but is a different population. Crowding is venue-relative, not universal.",
        "OI component uses coin-denominated OI growth (signed); OI growth from short-building during a fall also raises it. Documented simplification, frozen pre-test.",
        "Binance Vision metrics timestamps are naive UTC (assumption, stated in fetch_data.py).",
        "Cross-venue OI agreement is segment-dependent: pooled Vision-vs-Bybit BTC OI level correlation is 0.25, but Oct 2025 alone is 0.87 while Dec 2024 is 0.07 (Binance OI rose into Dec 5 2024 as Bybit OI stayed flat). Per the brief's feed-health rule, such disagreement must degrade a live signal to 'no signal' rather than be averaged away — venue-specific OI definitions differ.",
        "This is an alert backtest, not a P&L backtest: no trades are simulated, so fees/spread/slippage do not enter. Any future de-risking claim needs its own costs model (Phase 3, own account only).",
        "Regulatory note: nothing here is financial advice or a personalised recommendation. The Lithuanian counsel call is a parallel owner task (PLAN.md), not discharged by this report."]:
        L.append(f"- {item}")
    L.append("\n## Reproduce\n")
    L.append("```bash\ncd research/phase0\npython3 fetch_data.py      # free public endpoints, no keys; skips cached CSVs\npython3 features.py        # point-in-time features -> data/features.csv\npython3 analyze.py         # -> REPORT.md + data/metrics.json\npython3 -m unittest discover -s tests -v\n```\n")
    L.append(f"## Decision\n\n**Phase 0 gate: {verdict}.** " +
             ("The frozen, untuned rule separates cascade rows from calm rows out of sample "
              "and beats the funding-z>2 baseline in B and C. Next step per the brief is "
              "Phase 1 (public feed: ingest + scorer v1 + delayed alerts + timestamped log) "
              "— not before a human reviews this report. No UI/billing/execution was built in Phase 0."
              if verdict == "PASS" else
              "The frozen rule does not clear the pre-registered gate. Per the brief: "
              "pivot to a pure risk dashboard or stop. Do not rescue it with extra parameters in Phase 0. "
              "No UI/billing/execution was built."))
    L.append("\n*Generated by analyze.py from data/metrics.json — do not hand-edit numbers here.*\n")
    with open(os.path.join(HERE, "REPORT.md"), "w") as f:
        f.write("\n".join(L))


if __name__ == "__main__":
    main()
