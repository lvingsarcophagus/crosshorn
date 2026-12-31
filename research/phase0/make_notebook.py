#!/usr/bin/env python3
"""Build notebook.ipynb from data/metrics.json (stdlib only).

The notebook is a readable mirror of REPORT.md; the scripts
(fetch_data.py -> features.py -> analyze.py) are the source of truth.
Regenerate after any analyze.py run: python3 make_notebook.py
"""
import csv
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "data", "metrics.json")) as f:
    M = json.load(f)
with open(os.path.join(HERE, "config.json")) as f:
    CFG = json.load(f)

# feature counts from the committed inputs snapshot
counts = {}
with open(os.path.join(HERE, "data", "features.csv"), newline="") as f:
    for r in csv.DictReader(f):
        k = (r["coin"], r["split"])
        counts.setdefault(k, [0, 0])
        counts[k][0] += 1
        counts[k][1] += 1 if r["score"] else 0
count_lines = "\n".join(
    f"{coin} {split}: {v[1]}/{v[0]} rows scored" for (coin, split), v in sorted(counts.items())[:9])


def md(text):
    return {"cell_type": "markdown", "metadata": {},
            "source": [l + "\n" for l in text.splitlines()]}


def code(text, output=None):
    c = {"cell_type": "code", "execution_count": None, "metadata": {},
         "outputs": [], "source": [l + "\n" for l in text.splitlines()]}
    if output:
        c["outputs"] = [{"output_type": "stream", "name": "stdout",
                         "text": [l + "\n" for l in output.splitlines()]}]
        c["execution_count"] = 1
    return c


gate = M["gate"]
verdict = "PASS" if gate["overall_pass"] else "FAIL"
b = M["results"]["BTC_B_test_unseen"]["score47"]
c_ = M["results"]["BTC_C_confirm"]["score47"]
cells = [
    md(f"# Crosshorn Phase 0 — Validation Notebook\n\n"
       f"Formula `{M['formula_version']}`, threshold ELEVATED={M['threshold_elevated']}, "
       f"BTC primary, point-in-time features. **Gate verdict: {verdict}** "
       f"(pre-registered in PLAN.md; scripts are the source of truth, this notebook mirrors REPORT.md)."),
    code("import json\n"
         "M = json.load(open('data/metrics.json'))\n"
         "print(json.dumps(M['gate'], indent=1))",
         json.dumps(gate, indent=1)),
    md("## Headline numbers (BTC, primary event = ≥7% drop within 24h)\n\n"
       f"- B (unseen test): precision@47={b['precision']} vs base_rate={b['base_rate']} → precision criterion FAILS; "
       f"AUC={b['auc']}, recall={b['recall']}, F1={b['f1']} (baseline z>2 F1=0.0 in B).\n"
       f"- C (confirm): precision@47={c_['precision']} vs base_rate={c_['base_rate']}, AUC={c_['auc']}, "
       f"recall={c_['recall']}, F1={c_['f1']} → all criteria pass in C.\n"
       "- Gate requires both B and C → FAIL. Frozen mappings/threshold were not tuned (see config.json)."),
    code("import csv, collections\n"
         "rows = list(csv.DictReader(open('data/features.csv')))\n"
         "scored = collections.Counter((r['coin'], r['split']) for r in rows if r['score'])\n"
         "for k in sorted(scored): print(k, scored[k])", count_lines),
    md("## Episode case studies\n\n"
       "Dec 2024 (BTC): score ≥47 from 2024-11-10, max 83.7 in prior 72h, 7/9 rows elevated — the thesis pattern.\n\n"
       "Oct 2025 (BTC): score <47 for all 9 rows in prior 72h (max 36.8); funding pinned ~0.01%/8h on Bybit, "
       "L/S ≈1.0–1.4. ETH/SOL were elevated (L/S 2.3–3.6, scores ~50s) — aggregate-market warnings hid a "
       "venue/symbol split. See REPORT.md per-coin table."),
    code("import json\nM = json.load(open('data/metrics.json'))\n"
         "for k, v in M['crash_episodes_by_coin'].items():\n"
         "    print(k, v['crash_start'], 'max72h=', v['max_score_prior72h'],\n"
         "          f\"elevated {v['n_elevated_prior72h']}/{v['n_prior72h_rows']}\")",
         "\n".join(f"{k} {v['crash_start']} max72h={v['max_score_prior72h']} elevated {v['n_elevated_prior72h']}/{v['n_prior72h_rows']}"
                   for k, v in M["crash_episodes_by_coin"].items())),
    md("## On-chain confirmer (descriptive only, not in score)\n\n"
       f"```json\n{json.dumps(M['eth_gas_confirmer'], indent=1)}\n```\n\n"
       "ETH base-fee z spiked before Dec 2024 (5.55) but not Oct 2025 (0.21) — a regime filter at best, "
       "and inconsistent across the two episodes."),
    md("## Reproduce\n\n"
       "```bash\ncd research/phase0\n"
       "python3 fetch_data.py    # free public endpoints, no keys (~20 min cold)\n"
       "python3 features.py      # -> data/features.csv (committed snapshot)\n"
       "python3 analyze.py       # -> REPORT.md + data/metrics.json\n"
       "python3 make_notebook.py # -> notebook.ipynb (this file)\n"
       "python3 -m unittest discover -s tests -v\n```\n\n"
       "## Decision\n\n"
       f"**Phase 0 gate: {verdict}.** Per the brief: pivot to a pure risk dashboard or stop; "
       "do not rescue with extra parameters. No UI, billing, or execution was built."),
]
nb = {"cells": cells, "metadata": {"kernelspec": {"display_name": "Python 3",
                                                 "language": "python", "name": "python3"},
                                   "language_info": {"name": "python", "version": "3"}},
      "nbformat": 4, "nbformat_minor": 5}
with open(os.path.join(HERE, "notebook.ipynb"), "w") as f:
    json.dump(nb, f, indent=1)
print("wrote notebook.ipynb with", len(cells), "cells; verdict", verdict)
