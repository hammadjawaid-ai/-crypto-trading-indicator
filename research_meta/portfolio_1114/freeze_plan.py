"""Freeze the long-term plan for the live page (user 2026-11-14; names added 2026-11-15 and 2026-12-30; re-anchored 2026-12-30).

Reads <work>/data.json (the workbook's data, written by build_data.py) and writes longterm_data/plan.json: for each
name the three buy tranches, the stop, the three take-profits and the add-up landmarks, exactly as the workbook
shows them, plus the time its plan starts (the first candle after the close the levels come from).

Default run: ADD every name the data holds that the plan does not, each frozen at the data's last close with
its own plan date. Names already in the plan are never touched, so their signals and fills keep their anchor.
`--reanchor` re-freezes EVERY name from the data: run that only to restart the whole plan. It also writes
  · longterm_data/outlook.json: what history says from a market like this one (the entry methods side by side on
    every start day since each coin listed, each name's range and past results, the earlier Bitcoin cycles);
  · longterm_data/seed/: the stock histories and the two perpetual histories, refreshed from <work>/raw. A share
    split re-bases a stock's whole history (SanDisk split 8-for-1 in Dec 2026), so the seed has to follow.
The standalone workbook (and its PDF) are copied beside the plan when <work> holds them.
`--work DIR`: where data.json and raw/ are (default: this folder). Paths follow the checkout this file sits in.
"""
import json
import math
import os
import shutil
import sys
import time

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
ARGS = sys.argv[1:]
WORK = os.path.abspath(ARGS[ARGS.index("--work") + 1]) if "--work" in ARGS else HERE
DST = os.path.join(ROOT, "longterm_data")
SYM = {"INJ": "INJUSDT", "SOL": "SOLUSDT", "NEAR": "NEARUSDT", "SUI": "SUIUSDT", "AVAX": "AVAXUSDT", "UNI": "UNIUSDT", "ARB": "ARBUSDT",
       "WLD": "WLDUSDT", "TAO": "TAOUSDT", "HYPE": "HYPEUSDT", "ONDO": "ONDOUSDT", "LINK": "LINKUSDT", "QNT": "QNTUSDT",
       "ZEC": "ZECUSDT", "ENA": "ENAUSDT", "STRK": "STRKUSDT", "DASH": "DASHUSDT", "ALGO": "ALGOUSDT", "AAVE": "AAVEUSDT",
       "SNDK": "SNDKBUSDT", "NVDA": "NVDABUSDT", "AVGO": "AVGOBUSDT"}          # stocks: the tokenized tickers the app already reads
REANCHOR = "--reanchor" in ARGS
METHODS = [("lump", "All in on day one"), ("dips", "Three buys on dips, no stop and no sells"),
           ("plan", "This plan: three buys, the stop, sells at 1.5× / 2× / 3×"), ("monthly", "Six monthly buys"),
           ("wait_btc", "Wait for Bitcoin back above its 200-day average, then all in"),
           ("wait_own", "Wait for the coin back above its own 200-day average, then all in")]

d = json.load(open(os.path.join(WORK, "data.json"), encoding="utf-8"))
A = d["assets"]
asof = int(A["BTC"]["asof"])                 # open time of the last completed daily candle (UTC)
start = asof + 86400                         # the first candle after that close
label = lambda t: time.strftime("%d %b %Y", time.gmtime(t)).lstrip("0")
r4 = lambda x: None if x is None or (isinstance(x, float) and (math.isnan(x) or math.isinf(x))) else round(float(x), 4)


def entry(tk, own_date):
    a = A[tk]
    e = {"tk": tk, "name": a["name"], "sym": SYM[tk], "stock": bool(a["stock"]), "px0": a["px"],
         "rungs": [r["price"] for r in a["rungs"]], "depths": [r["depth"] for r in a["rungs"]],
         "stop": a["stop15"]["price"], "tps": [a["px"] * 1.5, a["px"] * 2.0, a["px"] * 3.0],
         "addups": [{"name": x["name"], "price": x["price"]} for x in a["addups"]]}
    if own_date:                             # a name added later carries its own plan date
        e.update(asof=asof, start=start, date_label=label(asof))
    return e


def build_outlook():
    """What history says from a market like this one, for the page's "what history says" part."""
    import numpy as np
    import pandas as pd
    from statistics import NormalDist
    sys.path.insert(0, ROOT)
    import longterm as lt
    import longterm_build as lb
    N = NormalDist()
    picks = d["picks"]
    coins = [t for t in picks if t in lb.CRYPTO]

    def frame(tk):
        with open(os.path.join(WORK, "raw", "bn_" + lb.CRYPTO[tk] + ".json"), encoding="utf-8") as f:
            return pd.DataFrame(json.load(f), columns=list("tohlc")).drop_duplicates("t").reset_index(drop=True)

    F = {tk: frame(tk) for tk in coins + ["BTC"]}
    btc = F["BTC"]
    s200 = btc.c.rolling(200).mean()
    under = (btc.c < s200) & s200.notna()
    bel = dict(zip(btc.t.astype(int), under))
    abv = dict(zip(btc.t.astype(int), (btc.c > s200) & s200.notna()))
    runs = under.groupby((under != under.shift()).cumsum()).agg(["first", "size"])
    spells = int(((runs["first"]) & (runs["size"] >= 30)).sum())        # stretches of 30+ days under the average

    def nxt(flag):                           # index of the next True at or after each position (len = never)
        n = len(flag)
        out = np.full(n + 1, n, dtype=int)
        for i in range(n - 1, -1, -1):
            out[i] = i if flag[i] else out[i + 1]
        return out

    def run(tks, step):
        R = []
        for tk in tks:
            x = F[tk]
            c, l, h, t = x.c.values, x.l.values, x.h.values, x.t.values.astype(int)
            vol = np.log(x.c).diff().rolling(365, min_periods=180).std().values
            own = x.c.rolling(200).mean().values
            reg = np.array([bool(bel.get(v, False)) for v in t])
            ba = np.array([bool(abv.get(v, False)) for v in t])
            oa = (c > own) & np.isfinite(own)
            nb, no = nxt(ba & np.roll(ba, 1)), nxt(oa & np.roll(oa, 1))       # two closes running above the average
            for i in range(200, len(x) - 365, step):
                if not np.isfinite(vol[i]):
                    continue
                p0, end = c[i], c[i + 365]
                s6 = vol[i] * math.sqrt(365) * math.sqrt(0.5)
                deps = [1 - math.exp(s6 * N.inv_cdf(p / 2)) for p in lb.RUNG_P]
                dep15 = 1 - math.exp(s6 * N.inv_cdf(0.15 / 2))
                lo = l[i + 1:i + 366].min()
                units, cash = (1 / 3) / p0, 2 / 3
                for dep in deps:
                    if lo <= p0 * (1 - dep):
                        units += (1 / 3) / (p0 * (1 - dep))
                        cash -= 1 / 3
                row = {"rungs": [p0, p0 * (1 - deps[0]), p0 * (1 - deps[1])], "stop": p0 * (1 - dep15), "tps": [1.5 * p0, 2 * p0, 3 * p0]}
                w = lt.walk(row, zip(t[i + 1:i + 366], h[i + 1:i + 366], l[i + 1:i + 366], c[i + 1:i + 366]))
                jb, jo = nb[i + 1], no[i + 1]
                R.append((tk, int(t[i]), bool(reg[i]), end / p0 - 1, cash + units * end - 1, lt.value(w, end) - 1,
                          sum((1 / 6) / c[i + 30 * k] for k in range(6)) * end - 1,
                          (end / c[jb] - 1) if jb <= i + 365 else 0.0, (end / c[jo] - 1) if jo <= i + 365 else 0.0, bool(w["stopped"])))
        return pd.DataFrame(R, columns=["tk", "t", "reg", *[k for k, _ in METHODS], "stopped"])

    def table(R, keys):
        rows = {}
        for k in keys:
            x = R[k].to_numpy()
            rows[k] = {"med": r4(np.median(x)), "p25": r4(np.percentile(x, 25)), "p75": r4(np.percentile(x, 75)), "up": r4((x > 0).mean()),
                       "half": r4((x <= -0.5).mean()), "dbl": r4((x >= 1).mean())}
        yrs = pd.to_datetime(R.t, unit="s").dt.year.value_counts().sort_index()
        return {"n": int(len(R)), "names": int(R.tk.nunique()), "stop": r4(R.stopped.mean()), "rows": rows, "years": {str(y): int(n) for y, n in yrs.items()}}

    RC, RB = run(coins, 2), run(["BTC"], 1)
    keys = [k for k, _ in METHODS]
    methods = {"labels": dict(METHODS), "order": keys, "btc_order": keys[:-1], "spells": spells,
               "coins": {"under": table(RC[RC.reg], keys), "above": table(RC[~RC.reg], keys)},
               "btc": {"under": table(RB[RB.reg], keys[:-1]), "above": table(RB[~RB.reg], keys[:-1])}}

    cyc = d["cycle"]
    cur = cyc[2]
    dnow = cur["days"] - 1
    prior = []
    for c_ in cyc[:2]:
        s = dict((int(i), v) for i, v in c_["series"])
        at = lambda day: s[min(s, key=lambda x: abs(x - day))]
        prior.append({"label": c_["label"], "low_day": c_["bottom_day"], "low_dd": r4(c_["bottom_dd"]), "at": r4(at(dnow)),
                      "off_low": r4((1 + at(dnow)) / (1 + c_["bottom_dd"]) - 1), "f180": r4((1 + at(dnow + 180)) / (1 + at(dnow)) - 1),
                      "f365": r4((1 + at(dnow + 365)) / (1 + at(dnow)) - 1), "after_low_365": r4(c_["after_bottom_365"])})
    names = {}
    for tk in picks:
        a = A[tk]
        s6, s12, u = a["vol_y"] * math.sqrt(0.5), a["vol_y"], a["up"]
        band = lambda s, z: [r4(math.exp(-z * s)), r4(math.exp(z * s))]
        names[tk] = {"years": a["years"], "vol_y": r4(a["vol_y"]), "reg_now": bool(a["reg_now"]), "reg_name": a["reg_name"],
                     "b6": band(s6, 0.6745), "w6": band(s6, 1.2816), "b12": band(s12, 0.6745), "w12": band(s12, 1.2816),
                     "med_all": r4(a["end12_med_all"]), "med_reg": r4(a["end12_med_reg"]), "n12": a["n12"], "n12_reg": a["n12_reg"],
                     "t50": [r4(u["0.50"]["all"]), r4(u["0.50"]["reg"])], "t100": [r4(u["1.00"]["all"]), r4(u["1.00"]["reg"])],
                     "k100": [r4(u["1.00"]["end_all"]), r4(u["1.00"]["end_reg"])],
                     "buy_emp": [[r4(r["emp_all"]), r4(r["emp_reg"])] for r in a["rungs"][1:]],
                     "stop_emp": [r4(a["stop15"]["emp_all"]), r4(a["stop15"]["emp_reg"])]}
    fg = d.get("fng") or {}
    ev = d.get("addup_ev") or {}
    pick = lambda g: {k: {q: (ev.get(g) or {}).get(k, {}).get(q) for q in ("n6", "med6", "up6")} for k in ("e200", "base")}
    return {"asof": asof, "date_label": label(asof), "btc_under_200": bool(A["SOL"]["reg_now"]), "methods": methods,
            "cycle": {"day": dnow, "low_day": cur["bottom_day"], "low_dd": r4(cur["bottom_dd"]), "prior": prior},
            "fng": {"today": fg.get("today"), "avg30": fg.get("avg30"), **(fg.get("stats") or {})},
            "names": names, "addup": {"coins": pick("coins"), "stocks": pick("stocks")}}


path = os.path.join(DST, "plan.json")
cur = d["cycle"][2]
old = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {}
if REANCHOR or not old:
    plan = {"asof": asof, "start": start, "plan_date": time.strftime("%Y-%m-%d", time.gmtime(asof)), "plan_date_label": label(asof),
            "btc": {"top": cur["top"], "top_ts": cur["top_t"]}, "names": [entry(tk, False) for tk in d["picks"]]}
    added = [n["tk"] for n in plan["names"]]
else:
    plan = old
    have = {n["tk"] for n in plan["names"]}
    added = [tk for tk in d["picks"] if tk not in have]
    plan["names"] += [entry(tk, True) for tk in added]
plan["frozen_at"] = int(time.time())
plan["workbook_label"] = old.get("workbook_label") or label(asof)      # the close the shipped workbook snapshot was built from
plan["pdf_label"] = old.get("pdf_label") or old.get("workbook_label") or label(asof)
os.makedirs(DST, exist_ok=True)
if os.path.exists(os.path.join(WORK, "portfolio_plan.html")):
    shutil.copyfile(os.path.join(WORK, "portfolio_plan.html"), os.path.join(DST, "workbook.html"))
    plan["workbook_label"] = label(asof)
if os.path.exists(os.path.join(WORK, "share", "Long-term-plan-workbook.pdf")):
    shutil.copyfile(os.path.join(WORK, "share", "Long-term-plan-workbook.pdf"), os.path.join(DST, "workbook.pdf"))
    plan["pdf_label"] = label(asof)
json.dump(plan, open(path, "w", encoding="utf-8"), indent=1)
if REANCHOR:
    t0 = time.time()
    out = build_outlook()
    json.dump(out, open(os.path.join(DST, "outlook.json"), "w", encoding="utf-8"), separators=(",", ":"))
    print(f"outlook.json written in {time.time() - t0:.0f}s:", {k: v["n"] for k, v in out["methods"]["coins"].items()}, "coin start days ·", out["methods"]["spells"], "stretches under the 200-day")
    seeds = [f for f in sorted(os.listdir(os.path.join(DST, "seed"))) if os.path.exists(os.path.join(WORK, "raw", f))]
    for f in seeds:
        rows = json.load(open(os.path.join(WORK, "raw", f), encoding="utf-8"))
        assert isinstance(rows, list) and len(rows) > 200 and len(rows[-1]) == 5, f
        shutil.copyfile(os.path.join(WORK, "raw", f), os.path.join(DST, "seed", f))
    print("seed refreshed:", ", ".join(seeds))
print(("re-anchored every name at" if REANCHOR else "added " + (", ".join(added) or "nothing") + " at") + " the close of", label(asof),
      "· start", time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(start)), "· workbook", plan["workbook_label"], "· pdf", plan["pdf_label"])
for n in plan["names"]:
    print(f"  {n['tk']:5s} {n['sym']:10s} {n.get('date_label', plan['plan_date_label']):12s} px0 {n['px0']:.4g} rungs {' / '.join(f'{x:.4g}' for x in n['rungs'])} "
          f"stop {n['stop']:.4g} tps {' / '.join(f'{x:.4g}' for x in n['tps'])} addups {len(n['addups'])}")
print("files:", sorted(os.listdir(DST)))
