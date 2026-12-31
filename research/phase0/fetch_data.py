#!/usr/bin/env python3
"""Phase 0 data fetcher. Stdlib only, no API keys, public endpoints only.

Verified live 2026-12-31 (see DATA_SOURCES.md). Writes CSVs under
data/raw/ (gitignored) plus data/fetch_log.json with row counts.
Re-running skips series whose CSV already exists (delete to refetch).

Usage: python3 fetch_data.py [--series NAME] [--symbols BTC,ETH,SOL]
"""
import argparse
import csv
import datetime
import io
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, "data", "raw")
os.makedirs(RAW, exist_ok=True)
with open(os.path.join(HERE, "config.json")) as f:
    CFG = json.load(f)

UA = "crosshorn-phase0/0.1 (research; contact via github repo)"
START = int(datetime.datetime.fromisoformat(CFG["fetched_from_utc"])
            .replace(tzinfo=datetime.timezone.utc).timestamp() * 1000)
END = int((datetime.datetime.fromisoformat(CFG["fetched_to_utc"])
           .replace(tzinfo=datetime.timezone.utc)
           + datetime.timedelta(days=1)).timestamp() * 1000) - 1
LOG = {"fetched_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
       "series": {}}
_existing_log = os.path.join(HERE, "data", "fetch_log.json")
if os.path.exists(_existing_log):
    try:
        with open(_existing_log) as f:
            LOG["series"] = json.load(f).get("series", {})
    except Exception:
        pass
ERRORS = []


def http(url, data=None, timeout=30, tries=4):
    for attempt in range(tries):
        req = urllib.request.Request(
            url, data=json.dumps(data).encode() if data is not None else None,
            headers={"Content-Type": "application/json", "User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                body = r.read()
                return r.status, body.decode()
        except urllib.error.HTTPError as e:
            body = e.read().decode(errors="replace")
            if e.code in (429, 500, 502, 503) and attempt < tries - 1:
                time.sleep(1.5 * (attempt + 1)); continue
            raise RuntimeError(f"HTTP {e.code} {url[:120]} :: {body[:200]}")
        except Exception as e:  # timeouts etc.
            if attempt < tries - 1:
                time.sleep(1.5 * (attempt + 1)); continue
            raise RuntimeError(f"{e} {url[:120]}")
    raise RuntimeError("unreachable")


def get(url):
    return json.loads(http(url)[1])


def post(url, payload):
    return json.loads(http(url, data=payload)[1])


def chunks(step_days):
    t = START
    while t <= END:
        e = min(t + step_days * 86400_000 - 1, END)
        yield t, e
        t = e + 1


def write_csv(name, header, rows):
    path = os.path.join(RAW, name)
    if os.path.exists(path) and os.path.getsize(path) > 0:
        LOG["series"][name] = {"skipped_existing": True}
        return
    rows = sorted(rows, key=lambda r: r[0])
    tmp = path + ".tmp"
    with open(tmp, "w", newline="") as f:
        w = csv.writer(f); w.writerow(header); w.writerows(rows)
    os.replace(tmp, path)
    LOG["series"][name] = {"rows": len(rows)}


def sym(name, coin):
    return name.replace("{C}", coin)


# ---------------------------------------------------------------- Bybit
BYBIT = "https://api.bybit.com"
def bybit_funding(coin):
    s = coin + "USDT"; rows = []
    for a, b in chunks(25):
        u = (f"{BYBIT}/v5/market/funding/history?category=linear&symbol={s}"
             f"&limit=200&startTime={a}&endTime={b}")
        for it in get(u)["result"]["list"]:
            rows.append([int(it["fundingRateTimestamp"]), float(it["fundingRate"])])
        time.sleep(0.1)
    write_csv(f"bybit_funding_{s}.csv", ["ts_ms", "funding_rate"], rows)


def bybit_kline(coin):
    s = coin + "USDT"; rows = []
    for a, b in chunks(40):
        u = (f"{BYBIT}/v5/market/kline?category=linear&symbol={s}&interval=60"
             f"&limit=1000&startTime={a}&endTime={b}")
        for it in get(u)["result"]["list"]:
            rows.append([int(it[0]), float(it[1]), float(it[2]), float(it[3]),
                         float(it[4]), float(it[5]), float(it[6])])
        time.sleep(0.1)
    write_csv(f"bybit_kline1h_{s}.csv",
              ["ts_ms", "open", "high", "low", "close", "volume", "turnover"], rows)


def bybit_oi(coin):
    s = coin + "USDT"; rows = []
    # NOTE (found 2026-12-31): despite limit=500, this endpoint returns at
    # most 200 rows per call (the LAST 200h of the window). 20d chunks left
    # 280h gaps. 8d chunks (192h) stay safely under the cap.
    for a, b in chunks(8):
        u = (f"{BYBIT}/v5/market/open-interest?category=linear&symbol={s}"
             f"&intervalTime=1h&limit=500&startTime={a}&endTime={b}")
        for it in get(u)["result"]["list"]:
            rows.append([int(it["timestamp"]), float(it["openInterest"])])
        time.sleep(0.1)
    write_csv(f"bybit_oi1h_{s}.csv", ["ts_ms", "open_interest_coin"], rows)


def bybit_ls(coin):
    s = coin + "USDT"; rows = []
    for a, b in chunks(20):
        u = (f"{BYBIT}/v5/market/account-ratio?category=linear&symbol={s}"
             f"&period=1h&limit=500&startTime={a}&endTime={b}")
        for it in get(u)["result"]["list"]:
            rows.append([int(it["timestamp"]), float(it["buyRatio"]), float(it["sellRatio"])])
        time.sleep(0.1)
    write_csv(f"bybit_ls1h_{s}.csv", ["ts_ms", "buy_ratio", "sell_ratio"], rows)


# -------------------------------------------------------------- Binance
BINANCE = "https://fapi.binance.com"
def binance_funding(coin):
    s = coin + "USDT"; rows = []
    for a, b in chunks(90):
        u = (f"{BINANCE}/fapi/v1/fundingRate?symbol={s}&limit=1000"
             f"&startTime={a}&endTime={b}")
        for it in get(u):
            rows.append([int(it["fundingTime"]), float(it["fundingRate"])])
        time.sleep(0.1)
    write_csv(f"binance_funding_{s}.csv", ["ts_ms", "funding_rate"], rows)


def binance_kline(coin):
    s = coin + "USDT"; rows = []
    for a, b in chunks(60):
        u = (f"{BINANCE}/fapi/v1/klines?symbol={s}&interval=1h&limit=1500"
             f"&startTime={a}&endTime={b}")
        for it in get(u):
            rows.append([int(it[0]), float(it[1]), float(it[2]), float(it[3]),
                         float(it[4]), float(it[5])])
        time.sleep(0.1)
    write_csv(f"binance_kline1h_{s}.csv",
              ["ts_ms", "open", "high", "low", "close", "volume"], rows)


def binance_vision_metrics(coin):
    """Daily metrics ZIPs (OI + long/short ratios) for the episode windows.

    REST openInterestHist / globalLongShortAccountRatio only keep ~30d,
    so Binance OI history before that must come from Vision dumps.
    Timestamps in the CSV are naive; treated as UTC (documented assumption).
    """
    s = coin + "USDT"; rows = []
    windows = [("2024-11-05", "2024-12-12"), ("2025-09-09", "2025-10-22")]
    for d0, d1 in windows:
        d = datetime.date.fromisoformat(d0); end = datetime.date.fromisoformat(d1)
        while d <= end:
            url = (f"https://data.binance.vision/data/futures/um/daily/metrics/"
                   f"{s}/{s}-metrics-{d.isoformat()}.zip")
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=30) as r:
                z = zipfile.ZipFile(io.BytesIO(r.read()))
            txt = z.read(z.namelist()[0]).decode()
            for line in txt.splitlines()[1:]:
                p = line.split(",")
                if len(p) < 8:
                    continue
                ts = int(datetime.datetime.strptime(p[0], "%Y-%m-%d %H:%M:%S")
                         .replace(tzinfo=datetime.timezone.utc).timestamp() * 1000)
                rows.append([ts, float(p[2]), float(p[3]), float(p[6])])
            time.sleep(0.05)
            d += datetime.timedelta(days=1)
    write_csv(f"binance_vision_metrics_{s}.csv",
              ["ts_ms", "sum_open_interest", "sum_open_interest_value", "count_long_short_ratio"],
              rows)


# ----------------------------------------------------------- Hyperliquid
HL = "https://api.hyperliquid.xyz/info"
def hl_funding(coin):
    rows = []
    for a, b in chunks(20):  # hourly funding, 480 < 500/page
        for it in post(HL, {"type": "fundingHistory", "coin": coin,
                            "startTime": a, "endTime": b}):
            rows.append([int(it["time"]), float(it["fundingRate"]), float(it["premium"])])
        time.sleep(0.1)
    write_csv(f"hl_funding_{coin}.csv", ["ts_ms", "funding_rate_1h", "premium"], rows)


def hl_candles(coin):
    # NOTE (found 2026-12-31): HL 1h candles only retain the last ~5000
    # hours (~208d); older windows return []. 1d candles cover the full
    # range in one call, which suffices for the price cross-check.
    rows = []
    for a, b in chunks(1000):
        for it in post(HL, {"type": "candleSnapshot",
                            "req": {"coin": coin, "interval": "1d",
                                    "startTime": a, "endTime": b}}):
            rows.append([int(it["t"]), float(it["o"]), float(it["h"]),
                         float(it["l"]), float(it["c"]), float(it["v"])])
        time.sleep(0.1)
    write_csv(f"hl_candle1d_{coin}.csv",
              ["ts_ms", "open", "high", "low", "close", "volume"], rows)


def hl_snapshot():
    path = os.path.join(RAW, "hl_metaAndAssetCtxs_snapshot.json")
    if os.path.exists(path) and os.path.getsize(path) > 0:
        LOG["series"]["hl_snapshot"] = {"skipped_existing": True}; return
    data = post(HL, {"type": "metaAndAssetCtxs"})
    with open(path, "w") as f:
        json.dump({"fetched_at_utc": LOG["fetched_at_utc"], "data": data}, f)
    LOG["series"]["hl_snapshot"] = {"note": "current-only; no historical OI endpoint"}


# ------------------------------------------------------------- ETH gas
ETH_RPC = "https://ethereum.publicnode.com"  # free public RPC, no key
def eth_rpc(method, params):
    return post_raw(method, params)

def post_raw(method, params):
    payload = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    req = urllib.request.Request(ETH_RPC, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json",
                                          "User-Agent": UA})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode())["result"]
        except Exception:
            if attempt == 3:
                raise
            time.sleep(1.5 * (attempt + 1))


def eth_gas_samples():
    """One block every 7200 blocks (~24h) back to START: base fee per block.

    Using block-number steps (not calendar search) keeps point-in-time
    honest: the block's own timestamp is the observation time.
    Incremental-appended, resumable.
    """
    path = os.path.join(RAW, "eth_gas_daily.csv")
    done = {}  # block_number -> ts_ms
    if os.path.exists(path):
        with open(path) as f:
            for line in f.readlines()[1:]:
                if line.strip():
                    p = line.split(","); done[int(p[0])] = int(p[1])
    tip = int(eth_rpc("eth_blockNumber", []), 16)
    # Align the step ladder to the tip so resumed runs reuse the same blocks.
    f = open(path, "a", newline="")
    w = csv.writer(f)
    if not done:
        w.writerow(["block_number", "ts_ms", "base_fee_wei"]); f.flush()
    n = tip
    while n >= 0:
        if n in done:
            ts_ms = done[n]
        else:
            blk = eth_rpc("eth_getBlockByNumber", [hex(n), False])
            ts_ms = int(blk["timestamp"], 16) * 1000
            # publicnode names it baseFeePerGas (not baseFeePerLondon)
            fee = int(blk.get("baseFeePerLondon") or blk.get("baseFeePerGas") or "0x0", 16)
            w.writerow([n, ts_ms, fee]); f.flush(); done[n] = ts_ms
            time.sleep(0.05)
        if ts_ms < START:
            break
        n -= 7200
    f.close()
    LOG["series"]["eth_gas_daily.csv"] = {"blocks_sampled": len(done)}


SERIES = {
    "bybit_funding": bybit_funding, "bybit_kline": bybit_kline,
    "bybit_oi": bybit_oi, "bybit_ls": bybit_ls,
    "binance_funding": binance_funding, "binance_kline": binance_kline,
    "binance_vision_metrics": binance_vision_metrics,
    "hl_funding": hl_funding, "hl_candles": hl_candles,
}
SINGLE = {"eth_gas_samples": eth_gas_samples, "hl_snapshot": hl_snapshot}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--series", help="single series name (default: all)")
    ap.add_argument("--symbols", default=",".join(CFG["symbols"]))
    args = ap.parse_args()
    coins = [c.strip() for c in args.symbols.split(",") if c.strip()]
    jobs = []
    if args.series in SINGLE:
        jobs.append((args.series, lambda c: None))
    elif args.series:
        jobs.append((args.series, SERIES[args.series]))
    else:
        jobs = list(SERIES.items()) + [(n, None) for n in SINGLE]
    for name, fn in jobs:
        if name in SINGLE:
            try:
                SINGLE[name](); print("ok", name, flush=True)
            except Exception as e:
                ERRORS.append(f"{name}: {e}"); print("FAIL", name, e, flush=True)
            continue
        for coin in coins:
            expected = {
                "bybit_funding": f"bybit_funding_{coin}USDT.csv",
                "bybit_kline": f"bybit_kline1h_{coin}USDT.csv",
                "bybit_oi": f"bybit_oi1h_{coin}USDT.csv",
                "bybit_ls": f"bybit_ls1h_{coin}USDT.csv",
                "binance_funding": f"binance_funding_{coin}USDT.csv",
                "binance_kline": f"binance_kline1h_{coin}USDT.csv",
                "binance_vision_metrics": f"binance_vision_metrics_{coin}USDT.csv",
                "hl_funding": f"hl_funding_{coin}.csv",
                "hl_candles": f"hl_candle1d_{coin}.csv",
            }.get(name)
            if expected and os.path.exists(os.path.join(RAW, expected)) \
                    and os.path.getsize(os.path.join(RAW, expected)) > 0:
                LOG["series"][expected] = {"skipped_existing": True}
                print(f"skip {name} {coin} (cached)", flush=True)
                continue
            t0 = time.time()
            try:
                fn(coin); print(f"ok {name} {coin} {time.time()-t0:.1f}s", flush=True)
            except Exception as e:
                ERRORS.append(f"{name} {coin}: {e}")
                print("FAIL", name, coin, e, flush=True)
    LOG["errors"] = ERRORS
    with open(os.path.join(HERE, "data", "fetch_log.json"), "w") as f:
        json.dump(LOG, f, indent=1)
    print(json.dumps(LOG["series"], indent=1))
    if ERRORS:
        print("ERRORS:", ERRORS, file=sys.stderr); sys.exit(1)


if __name__ == "__main__":
    main()
