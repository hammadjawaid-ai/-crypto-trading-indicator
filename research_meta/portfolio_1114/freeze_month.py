"""History for the 30 to 50 day window on the long-term page (user 2026-12-30).

Replays the window's two-buy plan (longterm.month_levels_from: buy 1 at a daily close, buy 2 at the dip reached
in about one in two 40-day windows, the stop, two sells) from EVERY past daily close of every name in the plan,
beside five other ways to enter over the same 40 days, and writes longterm_data/month.json for the page:
  · the ways to enter side by side, for the coins, for Bitcoin and for the two stocks with ten years of history,
    split by whether Bitcoin was under or above its 200-day average on the start day;
  · how often each level of the plan was reached (a check of the rule against what prices did);
  · what the 40 days after a daily read looked like: the trend state, the candle structure, a 20-day closing high;
  · each name's own past windows (30, 40 and 50 days);
  · the coins' windows sorted by where Bitcoin stood against its own 30-day low on the start day (longterm.low_key),
    the plan and all in, whole and by half of the dates.
Start days overlap, so the count of windows is far above the count of separate 40-day periods; the file carries
that number too. No fees. Only names that still trade.

Reads <work>/raw/bn_<SYMBOL>.json (daily candles written by build_data.py) and longterm_data/seed/yh_<TICKER>.json.
`--work DIR`: where raw/ is (default: this folder). Paths follow the checkout this file sits in.
"""
import json
import math
import os
import sys
import time

import numpy as np
import pandas as pd

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
ARGS = sys.argv[1:]
WORK = os.path.abspath(ARGS[ARGS.index("--work") + 1]) if "--work" in ARGS else HERE
DST = os.path.join(ROOT, "longterm_data")
sys.path.insert(0, ROOT)
import longterm as lt            # noqa: E402
import longterm_build as lb      # noqa: E402

METHODS = [("lump", "All in on day one"),
           ("two", "Two buys: half on day one, half on the dip, no stop and no sells"),
           ("plan", "This plan: two buys, the stop, two sells"),
           ("strength", "Two buys: half on day one, half on the first close at a 20-day high"),
           ("wait_strength", "Wait for a close at a 20-day high, then all in"),
           ("wait_dip", "Wait for the dip, then all in"),
           ("swing", "All in, with the desk's swing stop (the 5-day low, never further than 8%)")]
KEYS = [k for k, _ in METHODS]
EDGE = 0.02                      # a read has to differ from every start day by two points, in both halves, to count as steady
r4 = lambda x: None if x is None or (isinstance(x, float) and (math.isnan(x) or math.isinf(x))) else round(float(x), 4)
plan = lt.load_plan()
NAMES = [(r["tk"], bool(r.get("stock"))) for r in plan["names"]]


def frame(tk, stock):
    p = os.path.join(DST, "seed", f"yh_{tk}.json") if stock else os.path.join(WORK, "raw", "bn_" + lb.CRYPTO[tk] + ".json")
    with open(p, encoding="utf-8") as f:
        return pd.DataFrame(json.load(f), columns=list("tohlc")).drop_duplicates("t").reset_index(drop=True)


BTC = frame("BTC", False)
_s200 = BTC.c.rolling(200).mean()
UNDER = dict(zip((BTC.t // 86400).astype(int), ((BTC.c < _s200) & _s200.notna())))
KNOWN = dict(zip((BTC.t // 86400).astype(int), _s200.notna()))
_low = BTC.c / BTC.c.rolling(lt.MONTH_LOW_LOOK).min() - 1.0     # Bitcoin's close against its lowest close of the last 30 days, the day itself included
LOWK = {int(d_): lt.low_key(float(v)) for d_, v in zip((BTC.t // 86400).astype(int), _low) if np.isfinite(v)}


def run(tk, stock):
    x = frame(tk, stock)
    c, h, l, o, t = x.c.values, x.h.values, x.l.values, x.o.values, x.t.values.astype(float)
    H = lt.MONTH_BARS[stock]
    hs = (21, 28, 35) if stock else (30, 40, 50)                     # 30 / 40 / 50 days in this name's bars
    ny = 252 if stock else 365
    vol = np.log(x.c).diff().rolling(ny, min_periods=lt.MONTH_MIN_RET[stock]).std().values
    s50, s200 = x.c.rolling(50).mean().values, x.c.rolling(200).mean().values
    brk = (x.c > x.c.shift(1).rolling(20).max()).values              # a close above the highest close of the 20 bars before
    oh, ol = x.h.shift(10).rolling(10).max().values, x.l.shift(10).rolling(10).min().values
    nh, nl = x.h.rolling(10).max().values, x.l.rolling(10).min().values
    sw = x.l.rolling(5).min().values
    R = []
    for i in range(200, len(x) - hs[2]):
        day = int(t[i] // 86400)
        if not np.isfinite(vol[i]) or not KNOWN.get(day, False):
            continue
        p0, end = c[i], c[i + H]
        L = lt.month_levels_from(p0, vol[i], stock)
        b2 = L["rungs"][1]
        sl = slice(i + 1, i + H + 1)
        w = lt.month_walk(L, zip(t[sl], h[sl], l[sl], c[sl]))
        lo, hi = l[sl].min(), h[sl].max()
        hit = lo <= b2
        j = next((k for k in range(i + 1, i + H + 1) if brk[k]), None)
        stp = max(sw[i], p0 * 0.92)
        js = next((k for k in range(i + 1, i + H + 1) if l[k] <= stp), None)
        key = ("UP" if p0 > s200[i] else "RECOVERING") if p0 > s50[i] else ("PULLBACK" if p0 > s200[i] else "DOWN")
        st = "RISING" if (nh[i] > oh[i] and nl[i] > ol[i]) else ("FALLING" if (nh[i] < oh[i] and nl[i] < ol[i]) else "SIDEWAYS")
        R.append((tk, t[i], bool(UNDER.get(day, False)), key, st, bool(brk[i]), LOWK.get(day),
                  c[i + hs[0]] / p0 - 1, end / p0 - 1, c[i + hs[2]] / p0 - 1,
                  end / p0 - 1,
                  0.5 * end / p0 + (0.5 * end / b2 if hit else 0.5) - 1,
                  lt.value(w, end) - 1,
                  0.5 * end / p0 + (0.5 * end / c[j] if j else 0.5) - 1,
                  (end / c[j] - 1) if j else 0.0,
                  (end / b2 - 1) if hit else 0.0,
                  (min(stp, o[js]) / p0 - 1) if js else end / p0 - 1,
                  bool(hit), bool(w["stopped"]), bool(w["sold"][0]), bool(w["sold"][1]), lo / p0 - 1, hi / p0 - 1))
    return pd.DataFrame(R, columns=["tk", "t", "reg", "key", "st", "brk", "low", "f30", "f40", "f50", *KEYS, "hit2", "stopped", "sell1", "sell2", "mae", "mfe"])


def dist(x):
    x = np.asarray(x, dtype=float)
    if not len(x):
        return {"n": 0}
    return {"n": int(len(x)), "med": r4(np.median(x)), "mean": r4(x.mean()), "p25": r4(np.percentile(x, 25)), "p75": r4(np.percentile(x, 75)),
            "up": r4((x > 0).mean()), "loss20": r4((x <= -0.2).mean()), "gain20": r4((x >= 0.2).mean())}


def halves(R):
    if len(R) < 40:
        return None, None
    cut = R.t.sort_values().iloc[len(R) // 2]
    return R[R.t < cut], R[R.t >= cut]


def table(R):
    if not len(R):
        return {"n": 0}
    a, b = halves(R)
    out = {"n": int(len(R)), "names": int(R.tk.nunique()), "rows": {k: dist(R[k]) for k in KEYS},
           "reach": {k: r4(R[k].mean()) for k in ("hit2", "stopped", "sell1", "sell2")},
           "mae_med": r4(R.mae.median()), "mfe_med": r4(R.mfe.median()),
           "from": time.strftime("%Y", time.gmtime(R.t.min())), "to": time.strftime("%Y", time.gmtime(R.t.max()))}
    if a is not None:
        out["halves"] = {k: [r4(a[k].mean()), r4(b[k].mean())] for k in KEYS}
        out["halves_med"] = {k: [r4(np.median(a[k])), r4(np.median(b[k]))] for k in KEYS}
    return out


def cut_of(R):
    return R.t.sort_values().iloc[len(R) // 2]


def any_day(R):
    """Every start day of the group, whole and by half of its dates: what a read has to beat."""
    cut = cut_of(R)
    hv = (R[R.t < cut], R[R.t >= cut])
    return {**dist(R.f40), "halves": [r4(g.f40.mean()) for g in hv], "halves_up": [r4((g.f40 > 0).mean()) for g in hv]}


def sort_by(R, col, order):
    """The 40 days after each value of one daily read. verdict: "above" when its average AND its share ending up beat
    every start day by two points or more in BOTH halves of the dates, "below" when both are that far under it in both halves, "mixed" otherwise,
    "thin" with fewer than 100 windows in a half."""
    cut = cut_of(R)
    hv = (R[R.t < cut], R[R.t >= cut])
    base = [(g.f40.mean(), (g.f40 > 0).mean()) for g in hv]
    out = {}
    for v in order:
        g = R[R[col] == v]
        d = dist(g.f40)
        parts = (g[g.t < cut], g[g.t >= cut])
        d["halves_n"] = [int(len(q)) for q in parts]
        if min(d["halves_n"]) >= 100:
            m, u = [q.f40.mean() for q in parts], [(q.f40 > 0).mean() for q in parts]
            d["halves"], d["halves_up"] = [r4(z) for z in m], [r4(z) for z in u]
            hi = all(m[i] - base[i][0] >= EDGE and u[i] - base[i][1] >= EDGE for i in (0, 1))
            lo = all(base[i][0] - m[i] >= EDGE and base[i][1] - u[i] >= EDGE for i in (0, 1))
            d["verdict"] = "above" if hi else "below" if lo else "mixed"
        else:
            d["verdict"] = "thin"
        out[str(v)] = d
    return out


def by_low(R):
    """The window's result by where Bitcoin stood against its own 30-day low on the start day: the plan and all in on day one,
    whole and by half of the dates, with the days and the separate 40-day periods behind each row. verdict_plan / verdict_lump:
    the reads' own rule against every start day: "above" when the average AND the share ending in profit are two points or
    more better in BOTH halves, "below" when both are that far worse in both, "mixed" otherwise, "thin" under 100 windows in a half."""
    if not len(R):
        return {}
    cut = cut_of(R)

    def cell(g):
        parts = (g[g.t < cut], g[g.t >= cut])
        d = {"n": int(len(g)), "days": int(g.t.nunique()), "periods": int(g.t.nunique() // lt.MONTH_DAYS),
             "plan": dist(g.plan), "lump": dist(g.lump), "halves_n": [int(len(q)) for q in parts]}
        raw = None
        if min(d["halves_n"]) >= 100:
            raw = {k: ([q[k].mean() for q in parts], [(q[k] > 0).mean() for q in parts]) for k in ("plan", "lump")}
            for k in ("plan", "lump"):
                d[k + "_halves"], d[k + "_halves_up"] = [r4(z) for z in raw[k][0]], [r4(z) for z in raw[k][1]]
        return d, raw

    out = {}
    out["any"], base = cell(R)
    for key in lt.MONTH_LOW_ORDER:
        d, raw = cell(R[R.low == key])
        for k in ("plan", "lump"):
            if raw is None or base is None:
                d["verdict_" + k] = "thin"
                continue
            gaps = [raw[k][j][i] - base[k][j][i] for j in (0, 1) for i in (0, 1)]
            d["verdict_" + k] = "above" if all(x >= EDGE for x in gaps) else "below" if all(x <= -EDGE for x in gaps) else "mixed"
        out[key] = d
    return out


def name_block(R):
    return {s: {"n": int(len(g)), "f30": dist(g.f30), "f40": dist(g.f40), "f50": dist(g.f50),
                "reach": ({k: r4(g[k].mean()) for k in ("hit2", "stopped", "sell1", "sell2")} if len(g) else {}),
                "by_key": {k: dist(g[g.key == k].f40) for k in lt.TREND_ORDER}}
            for s, g in (("all", R), ("under", R[R.reg]), ("above", R[~R.reg]))}


coins = [tk for tk, s in NAMES if not s]
stocks = [tk for tk, s in NAMES if s]
F = {tk: run(tk, s) for tk, s in NAMES}
F["BTC"] = run("BTC", False)
RC = pd.concat([F[tk] for tk in coins], ignore_index=True)
RB = F["BTC"]
long_st = [tk for tk in stocks if len(F[tk]) >= 1500]              # stocks with years of history: the others are too new to pool
RS = pd.concat([F[tk] for tk in long_st], ignore_index=True) if long_st else RB.iloc[0:0]
under_days = int(sum(1 for v in UNDER.values() if v))
above_days = int(sum(1 for d_, v in KNOWN.items() if v and not UNDER.get(d_, False)))
out = {"days": lt.MONTH_DAYS, "frozen_at": int(time.time()), "asof": int(BTC.t.iloc[-1]),
       "asof_label": time.strftime("%d %b %Y", time.gmtime(int(BTC.t.iloc[-1]))).lstrip("0"),
       "labels": dict(METHODS), "order": KEYS,
       "periods": {"under_days": under_days, "under_periods": under_days // lt.MONTH_DAYS, "above_days": above_days,
                   "above_periods": above_days // lt.MONTH_DAYS},
       "methods": {"coins": {"under": table(RC[RC.reg]), "above": table(RC[~RC.reg])},
                   "btc": {"under": table(RB[RB.reg]), "above": table(RB[~RB.reg])},
                   "stocks": {"all": table(RS), "names": long_st}},
       "reads": {"coins": {s: {"any": any_day(g), "trend": sort_by(g, "key", lt.TREND_ORDER),
                               "structure": sort_by(g, "st", ("RISING", "SIDEWAYS", "FALLING")),
                               "high20": sort_by(g, "brk", (True, False))}
                           for s, g in (("under", RC[RC.reg]), ("above", RC[~RC.reg]))}},
       "btc_low": {"look": lt.MONTH_LOW_LOOK, "cuts": list(lt.MONTH_LOW_CUTS),
                   "coins": {"under": by_low(RC[RC.reg]), "above": by_low(RC[~RC.reg])}},
       "names": {tk: name_block(F[tk]) for tk in [*(t for t, _ in NAMES), "BTC"]}}
for tk in out["names"]:
    out["names"][tk]["bars"] = int(len(frame(tk, tk in stocks)))
with open(os.path.join(DST, "month.json"), "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=1)

pc = lambda v: "   — " if v is None else f"{v * 100:+5.0f}%"
for title, T in (("COINS, BTC under its 200-day", out["methods"]["coins"]["under"]), ("COINS, BTC above", out["methods"]["coins"]["above"]),
                 ("BITCOIN, under", out["methods"]["btc"]["under"]), ("BITCOIN, above", out["methods"]["btc"]["above"]),
                 ("STOCKS " + "+".join(long_st), out["methods"]["stocks"]["all"])):
    if not T.get("n"):
        continue
    print(f"\n{title}: {T['n']} windows, {T['names']} names, {T['from']}–{T['to']} · reached: buy 2 {pc(T['reach']['hit2'])} stop {pc(T['reach']['stopped'])} "
          f"sell 1 {pc(T['reach']['sell1'])} sell 2 {pc(T['reach']['sell2'])} · median worst {pc(T['mae_med'])} best {pc(T['mfe_med'])}")
    for k in KEYS:
        d = T["rows"][k]
        hv = T.get("halves", {}).get(k, [None, None])
        print(f"  {dict(METHODS)[k][:62]:62} med {pc(d['med'])} mean {pc(d['mean'])} mid {pc(d['p25'])}…{pc(d['p75'])} up {pc(d['up'])} "
              f"-20% {pc(d['loss20'])} +20% {pc(d['gain20'])} | mean by half {pc(hv[0])} {pc(hv[1])}")
for s in ("under", "above"):
    X = out["reads"]["coins"][s]
    print(f"\nREADS, coins, BTC {s}: any day med {pc(X['any']['med'])} mean {pc(X['any']['mean'])} up {pc(X['any']['up'])} (n {X['any']['n']}) | mean by half {pc(X['any']['halves'][0])} {pc(X['any']['halves'][1])} up by half {pc(X['any']['halves_up'][0])} {pc(X['any']['halves_up'][1])}")
    for grp in ("trend", "structure", "high20"):
        for k, d in X[grp].items():
            if d.get("n"):
                hv, hu = d.get("halves", [None, None]), d.get("halves_up", [None, None])
                print(f"  {grp:9} {k:11} n {d['n']:6} med {pc(d['med'])} mean {pc(d['mean'])} up {pc(d['up'])} | mean by half {pc(hv[0])} {pc(hv[1])} up by half {pc(hu[0])} {pc(hu[1])} {d['verdict']}")
for s in ("under", "above"):
    X = out["btc_low"]["coins"][s]
    print(f"\nBITCOIN AGAINST ITS 30-DAY LOW, coins, BTC {s}: the plan / all in (median, average, in profit, in profit by half)")
    for k in ("any", *lt.MONTH_LOW_ORDER):
        d = X.get(k) or {}
        if d.get("n"):
            f = lambda m: f"med {pc(d[m]['med'])} mean {pc(d[m]['mean'])} up {pc(d[m]['up'])} by half {pc((d.get(m + '_halves_up') or [None, None])[0])} {pc((d.get(m + '_halves_up') or [None, None])[1])}"
            print(f"  {k:5} n {d['n']:6} days {d['days']:5} periods {d['periods']:3} | plan {f('plan')} {d.get('verdict_plan', '')} | all in {f('lump')} {d.get('verdict_lump', '')}")
print("\nEACH NAME, 40 days: under (n, med, mid half, up) · all")
for tk, b in out["names"].items():
    u, a = b["under"]["f40"], b["all"]["f40"]
    f = lambda d: f"n {d['n']:5} med {pc(d.get('med'))} mid {pc(d.get('p25'))}…{pc(d.get('p75'))} up {pc(d.get('up'))}" if d.get("n") else "n     0"
    print(f"  {tk:5} bars {b['bars']:5} | under {f(u)} | all {f(a)}")
print("\nperiods:", out["periods"], "· wrote", os.path.join(DST, "month.json"), os.path.getsize(os.path.join(DST, "month.json")), "bytes")
