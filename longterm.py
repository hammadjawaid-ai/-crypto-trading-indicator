"""📈 Long Term Investment — the plan tracker's logic (user 2026-11-14). No Streamlit in here.

The plan is FROZEN in longterm_data/plan.json: for each name, three buy tranches, a stop one step under the
last one, and three take-profits (1.5x / 2x / 3x the plan-date price). All sixteen names were re-frozen at the
29 Dec 2026 close (user 2026-12-30: "long term investment section can you redo as per current market dynamics"
· "give me indicators work and methods and expectations and predicitons accordingly");
the first plan stood at the 13 / 14 Nov 2026 closes. Six more coins joined on the same 29 Dec close (user 2026-12-30:
"add more coins to my list zec ena and strk dash algo aave"): 22 names, one plan date. A name added later carries its own plan date.
This module walks the daily candles since each name's plan date to say which orders the market has reached,
finds the "holds above" triggers for adding when price rises instead of dipping, labels where the live price
sits against the fixed levels, and works out what each sell level would return. For names really held it
builds the position from the recorded fills; for names being weighed it prices them as if bought now.

The labels (STRONG BUY / BUY / ADD / HOLD / SELL / STRONG SELL / STOP) are plan states: they say which zone of the
plan the price is in. They are not forecasts and not advice. Re-anchor the plan by re-running
research_meta/portfolio_1114/build_data.py and then freeze_plan.py --reanchor.

indicators() reads where a name stands on its own daily candles (50-day and 200-day averages, RSI, 30 / 90
day change, the fall from its 52-week high) and names its trend; cycle_read() is Bitcoin's cycle clock.
longterm_data/outlook.json holds what history says from a market like the plan date's (the entry methods side
by side, each name's range and past results, the earlier cycles), frozen with the plan.

The 30 to 50 day window (month_window, month_levels, month_walk, month_signal) is a second, shorter plan on the
same names: two buys, a stop and two sells from one daily close, re-anchored by itself every 40 days.
swing_read() and closing_high() are its candle reads; longterm_data/month.json holds what 40-day windows did before.
"""
from __future__ import annotations

import json
import math
import os
from statistics import NormalDist

HERE = os.path.dirname(os.path.abspath(__file__))
PLAN_PATH = os.path.join(HERE, "longterm_data", "plan.json")
OUTLOOK_PATH = os.path.join(HERE, "longterm_data", "outlook.json")
MONTH_PATH = os.path.join(HERE, "longterm_data", "month.json")
WORKBOOK_HTML = os.path.join(HERE, "longterm_data", "workbook.html")
WORKBOOK_PDF = os.path.join(HERE, "longterm_data", "workbook.pdf")
PICKS_FILE = ".longterm_portfolio.json"

RUNG_PRESETS = {                         # three tranches (user 2026-11-14: "we are buying in 3 trenches not 4")
    "Equal thirds: 33 / 33 / 33": (1.0 / 3.0, 1.0 / 3.0, 1.0 / 3.0),
    "Heavier lower: 20 / 30 / 50": (0.20, 0.30, 0.50),
    "Half now: 50 / 25 / 25": (0.50, 0.25, 0.25),
}
MAX_PICKS = 10                           # names in the calculator at once (user 2026-11-15: three held, six more being weighed)
TOTAL_OPTIONS = {"Option A · $10,000": 10000.0, "Option B · $12,000": 12000.0}   # user 2026-11-15
PATHS = {"now": "With what is held now", "up": "Price goes up first: the adds trigger", "full": "Every buy fills on a dip first"}
TP_FRACS = (1.0 / 3.0, 0.5, 1.0)        # a third, a third, the rest (each of what is still held)
BUY_TOL = 0.02                           # BUY while price is within 2% above the first buy level, or lower
HOLD_CLOSES = 2                          # "holds above" = this many daily closes in a row above the level
BREAKOUT_DAYS = 90                       # a close above the highest close of this many days is a breakout

# key -> (label, chip background, chip text, meaning)
SIGNALS = {
    "STRONG_BUY": ("STRONG BUY", "#0b6b2e", "#ffffff", "price is at or under the last buy: the deepest tranche"),
    "BUY": ("BUY", "#1f9d55", "#ffffff", "price is at or under the first buy level, above the last buy"),
    "ADD": ("ADD: HELD ABOVE", "#b7791f", "#ffffff", "price closed above a landmark two days running, or made a 90-day high, on the last full day"),
    "HOLD": ("HOLD", "#5b6472", "#ffffff", "price is above the buy levels and under the first take-profit"),
    "TP": ("SELL", "#2a78d6", "#ffffff", "price has reached a take-profit level: the plan sells a part there"),
    "STRONG_SELL": ("STRONG SELL", "#1b4f9c", "#ffffff", "price has reached the last take-profit: the plan sells the rest there"),
    "STOP": ("STOP HIT", "#b02a2a", "#ffffff", "price reached the stop: the plan for this name has ended"),
}
SIGNAL_ORDER = ("STRONG_BUY", "BUY", "ADD", "HOLD", "TP", "STRONG_SELL", "STOP")

# trend key -> (label, chip background, chip text, meaning): where the price sits against its own two averages
TRENDS = {
    "UP": ("UPTREND", "#1f9d55", "#ffffff", "price is above its 50-day and its 200-day average"),
    "PULLBACK": ("PULLBACK", "#b7791f", "#ffffff", "price is under its 50-day average and above its 200-day"),
    "RECOVERING": ("RECOVERING", "#2a78d6", "#ffffff", "price is above its 50-day average and still under its 200-day"),
    "DOWN": ("DOWNTREND", "#b02a2a", "#ffffff", "price is under its 50-day and its 200-day average"),
}
TREND_ORDER = ("UP", "PULLBACK", "RECOVERING", "DOWN")
RSI_N = 14

_PLAN = {"mtime": None, "plan": None}
_N = NormalDist()


def load_plan(path: str = PLAN_PATH) -> dict:
    """The frozen plan (cached by file time). Raises if the file is missing or malformed."""
    mt = os.path.getmtime(path)
    if _PLAN["plan"] is None or _PLAN["mtime"] != mt:
        with open(path, encoding="utf-8") as f:
            plan = json.load(f)
        assert plan.get("names") and plan.get("start"), "plan.json needs 'names' and 'start'"
        _PLAN.update(mtime=mt, plan=plan)
    return _PLAN["plan"]


def addup_events(bars, start_ts: float) -> list:
    """The "price holds above" triggers since the plan start, oldest first.

    bars: COMPLETED daily bars (ts, high, low, close), oldest first, with history before the plan start.
    A reclaim: HOLD_CLOSES daily closes in a row above the 50-day (or 200-day) average, right after a close
    at or below it. A breakout: a close above the highest close of the BREAKOUT_DAYS before it (first day of
    the run). Each trigger is {"ts", "price" (that day's close), "label"}.
    """
    c = [float(b[3]) for b in bars]
    n = len(c)
    pre = [0.0]
    for x in c:
        pre.append(pre[-1] + x)
    sma = lambda k, i: (pre[i + 1] - pre[i + 1 - k]) / k          # mean of c[i-k+1 .. i]
    out = []
    m = HOLD_CLOSES
    for i in range(n):
        ts = bars[i][0]
        if ts < start_ts:
            continue
        for k in (50, 200):
            if i - m >= k - 1 and all(c[i - j] > sma(k, i - j) for j in range(m)) and c[i - m] <= sma(k, i - m):
                out.append({"ts": ts, "price": c[i], "label": f"held above the {k}-day average"})
        if i >= BREAKOUT_DAYS + 1 and c[i] > max(c[i - BREAKOUT_DAYS:i]) and not c[i - 1] > max(c[i - 1 - BREAKOUT_DAYS:i - 1]):
            out.append({"ts": ts, "price": c[i], "label": f"new {BREAKOUT_DAYS}-day high"})
    return out


def landmarks(bars, price: float | None = None) -> list:
    """Live levels above the price that a rise would have to hold above, nearest first:
    the 50-day and 200-day averages, the 90-day closing high and the 52-week closing high.
    bars: COMPLETED daily bars. Levels within 1% of the price or of each other are merged."""
    c = [float(b[3]) for b in bars]
    if not c:
        return []
    p = float(price) if price is not None else c[-1]
    cands = []
    if len(c) >= 50:
        cands.append(("50-day average", sum(c[-50:]) / 50.0))
    if len(c) >= 200:
        cands.append(("200-day average", sum(c[-200:]) / 200.0))
    if len(c) >= BREAKOUT_DAYS:
        cands.append((f"{BREAKOUT_DAYS}-day high", max(c[-BREAKOUT_DAYS:])))
    if len(c) >= 300:
        cands.append(("52-week high", max(c[-365:])))
    out = []
    for name, v in sorted([x for x in cands if x[1] > p * 1.01], key=lambda x: x[1]):
        if out and v < out[-1]["price"] * 1.01:
            out[-1]["name"] += " / " + name
            continue
        out.append({"name": name, "price": v})
    return out


def walk(row: dict, bars, weights=(1.0 / 3.0, 1.0 / 3.0, 1.0 / 3.0), events=None, addup: bool = False, tp_fracs=None,
         flat_stop: bool = True) -> dict:
    """Replay the plan for one name over daily bars since the plan date.

    row: plan entry (rungs, stop, tps). bars: iterable of (ts, high, low, close), oldest first, starting at
    the plan's start. weights: share of this name's money on each tranche. events: addup_events() output.
    Everything is per 1.0 of allocation. A tranche fills at its own price when a bar's low reaches it; the
    stop sells everything at the stop price and ends the plan; a take-profit sells its share at its level
    when a bar's high reaches it. With addup=True a "holds above" trigger buys the lowest unfilled tranche
    at that day's close. Inside one bar the order is: dip buys, the stop, take-profits, then the add.
    tp_fracs: the share of what is still held that each take-profit sells (default TP_FRACS).
    flat_stop=False: a fall to the stop while nothing is held (everything bought was already sold) is not a stop.
    """
    fr = tuple(tp_fracs) if tp_fracs else TP_FRACS
    rungs, stop, tps = row["rungs"], row["stop"], row["tps"]
    n = len(rungs)
    w = list(weights)[:n] + [0.0] * (n - len(weights))
    filled = [False] * n
    fill_ts, fill_px = [None] * n, [None] * n
    filled[0], fill_px[0] = True, rungs[0]             # tranche 1 is bought at the plan-date price
    units = w[0] / rungs[0] if rungs[0] > 0 else 0.0
    bought_units, spent = units, w[0]
    cash = 1.0 - w[0]
    sold, sold_ts = [False] * len(tps), [None] * len(tps)
    adds = []
    ev_by_ts = {}
    for e in (events or []):
        ev_by_ts.setdefault(e["ts"], []).append(e)
    stopped, stop_ts = False, None
    hi = lo = last = None
    for ts, h, l, c in bars:
        hi = h if hi is None else max(hi, h)
        lo = l if lo is None else min(lo, l)
        last = c
        if stopped:
            continue
        for k in range(1, n):
            if not filled[k] and w[k] > 0 and l <= rungs[k]:
                filled[k], fill_ts[k], fill_px[k] = True, ts, rungs[k]
                u = w[k] / rungs[k]
                units += u
                bought_units += u
                spent += w[k]
                cash -= w[k]
        if l <= stop and (flat_stop or units > 0):
            cash += units * stop
            units = 0.0
            stopped, stop_ts = True, ts
            continue
        for j, tp in enumerate(tps):
            if not sold[j] and h >= tp and units > 0:
                sold[j], sold_ts[j] = True, ts
                u = units * fr[min(j, len(fr) - 1)]
                units -= u
                cash += u * tp
        if addup:
            for e in ev_by_ts.get(ts, ()):
                k = next((x for x in range(n - 1, 0, -1) if not filled[x] and w[x] > 0), None)
                if k is None:
                    break
                filled[k], fill_ts[k], fill_px[k] = True, ts, float(e["price"])
                u = w[k] / float(e["price"])
                units += u
                bought_units += u
                spent += w[k]
                cash -= w[k]
                adds.append({"ts": ts, "price": float(e["price"]), "label": e["label"], "k": k})
    return {"filled": filled, "fill_ts": fill_ts, "fill_px": fill_px, "sold": sold, "sold_ts": sold_ts, "stopped": stopped,
            "stop_ts": stop_ts, "adds": adds, "units": units, "cash": cash, "spent": spent, "weights": w,
            "avg_cost": (spent / bought_units) if bought_units > 0 else None, "hi": hi, "lo": lo, "last": last}


def value(state: dict, price: float) -> float:
    """Worth of 1.0 of allocation now: cash (unspent tranches + sale proceeds) + what is still held."""
    return state["cash"] + state["units"] * float(price)


def add_plan(row: dict, state: dict, marks) -> list:
    """When price goes up instead of dipping: which money goes in at which level. The nearest landmark above
    the price takes the LOWEST unfilled tranche's money, the next landmark the next one up. Each entry is
    {"name", "price", "k" (tranche index), "share" (of this name's money)}. Empty once every tranche is in."""
    if state.get("stopped"):
        return []
    open_k = [k for k in range(len(row["rungs"]) - 1, 0, -1) if not state["filled"][k] and state["weights"][k] > 0]
    return [{"name": m["name"], "price": float(m["price"]), "k": k, "share": state["weights"][k]} for m, k in zip(marks or [], open_k)]


def climb_steps(row: dict, units: float, cash: float, sold, adds=()) -> tuple:
    """(worth at each sell level, units sold at each sell level) per 1.0 of allocation as price climbs from
    here: it buys each (price, share) in `adds` as it passes it and sells at each take-profit it passes (what
    is left is marked at that level). A level already sold sells nothing."""
    steps = sorted([(float(p), 0, w) for p, w in adds] + [(float(tp), 1, j) for j, tp in enumerate(row["tps"])])
    sold = list(sold)
    out, sells = [None] * len(row["tps"]), [0.0] * len(row["tps"])
    for price, kind, x in steps:
        if kind == 0:
            units += x / price
            cash -= x
        else:
            if not sold[x] and units > 0:
                u = units * TP_FRACS[min(x, len(TP_FRACS) - 1)]
                units -= u
                cash += u * price
                sells[x] = u
            out[x] = cash + units * price
    return out, sells


def climb(row: dict, units: float, cash: float, sold, adds=()) -> list:
    """Worth of 1.0 of allocation at each sell level (see climb_steps)."""
    return climb_steps(row, units, cash, sold, adds)[0]


def outcomes(row: dict, state: dict, marks=None) -> dict:
    """What each sell level is worth per 1.0 of allocation, three ways: 'now' = with what is held today and no
    further buys; 'up' = price rises first and each add in add_plan() triggers at its level on the way;
    'full' = every remaining tranche fills at its own (lower) level first. Plus the stop, with and without
    the remaining buys."""
    units, cash, sold = state["units"], state["cash"], list(state["sold"])
    fu, fc = units, cash
    if not state["stopped"]:
        for k, r in enumerate(row["rungs"]):
            if not state["filled"][k] and state["weights"][k] > 0:
                fu += state["weights"][k] / r
                fc -= state["weights"][k]
    ups = [(a["price"], a["share"]) for a in add_plan(row, state, marks)]
    now, s_now = climb_steps(row, units, cash, sold)
    up, s_up = climb_steps(row, units, cash, sold, ups)
    full, s_full = climb_steps(row, fu, fc, sold)
    return {"now": now, "full": full, "up": up, "sells": {"now": s_now, "up": s_up, "full": s_full},
            "stop_now": cash + units * row["stop"], "stop_full": fc + fu * row["stop"], "units_full": fu}


def signal(row: dict, state: dict | None, price: float | None, fresh_add: dict | None = None) -> dict:
    """Where the live price sits against the plan's fixed levels. fresh_add: a "holds above" trigger from
    the last completed day, if there was one. Returns key, label, colours, detail."""
    if price is None:
        return {"key": None, "label": "no price", "bg": "#3a3f48", "fg": "#ffffff", "detail": "price feed unavailable"}
    rungs, stop, tps = row["rungs"], row["stop"], row["tps"]
    p = float(price)
    if (state and state.get("stopped")) or p <= stop:
        key, detail = "STOP", f"stop {fmt(stop)} reached"
    elif p >= tps[0]:
        j = max(i for i, t in enumerate(tps) if p >= t)
        key, detail = ("STRONG_SELL" if j == len(tps) - 1 else "TP"), f"at or above take-profit {j + 1} ({fmt(tps[j])})"
    elif p <= rungs[-1]:
        key, detail = "STRONG_BUY", f"in the buy {len(rungs)} zone ({fmt(rungs[-1])} or lower)"
    elif p <= rungs[0] * (1.0 + BUY_TOL):
        k = max([i for i, r in enumerate(rungs) if p <= r] or [0])
        key, detail = "BUY", (f"in the buy {k + 1} zone ({fmt(rungs[k])} or lower)" if k else f"at the first buy level ({fmt(rungs[0])})")
    elif fresh_add:
        key, detail = "ADD", f"{fresh_add['label']}, closed at {fmt(fresh_add['price'])}"
    else:
        key, detail = "HOLD", f"{(p / rungs[0] - 1) * 100:+.0f}% above the first buy level"
    lab, bg, fg, _ = SIGNALS[key]
    return {"key": key, "label": lab, "bg": bg, "fg": fg, "detail": detail}


def next_levels(row: dict, state: dict | None, price: float, marks=None) -> tuple:
    """(next level below, next level above) as (label, price) pairs. Below: the highest unfilled buy under
    the price, else the stop. Above: the nearest of the unsold take-profits and the live landmarks."""
    p = float(price)
    filled = (state or {}).get("filled") or [True] + [False] * (len(row["rungs"]) - 1)
    sold = (state or {}).get("sold") or [False] * len(row["tps"])
    below = [(f"buy {k + 1}", r) for k, r in enumerate(row["rungs"]) if r < p and not filled[k]]
    below.append(("stop", row["stop"]))
    nb = max(below, key=lambda x: x[1])
    above = [(f"take-profit {j + 1}", t) for j, t in enumerate(row["tps"]) if t > p and not sold[j]]
    above += [(m["name"], m["price"]) for m in (marks or []) if m["price"] > p]
    na = min(above, key=lambda x: x[1]) if above else None
    return nb, na


def indicators(bars, price: float | None = None, stock: bool = False) -> dict:
    """Where a name stands on its own daily candles. bars: COMPLETED daily bars (ts, high, low, close),
    oldest first; price: the live price (default: the last close). Returns the 50-day and 200-day averages
    with the gap to each, the 14-day RSI of the closes, the change over 30 and 90 days (21 and 63 sessions
    for a stock), the fall from the highest close of the last year, and the trend key (TRENDS). A piece that
    needs more history than there is comes back None; with no bars the result is {}."""
    c = [float(b[3]) for b in bars]
    if not c:
        return {}
    p = float(price) if price is not None else c[-1]
    n30, n90, ny = (21, 63, 252) if stock else (30, 90, 365)
    sma = lambda k: (sum(c[-k:]) / k) if len(c) >= k else None
    s50, s200 = sma(50), sma(200)
    rsi = None
    tail = c[-300:]
    if len(tail) > RSI_N + 1:                      # Wilder's smoothing, as the workbook computes it
        au = ad = None
        for i in range(1, len(tail)):
            d = tail[i] - tail[i - 1]
            u, dn = max(d, 0.0), max(-d, 0.0)
            au = u if au is None else au + (u - au) / RSI_N
            ad = dn if ad is None else ad + (dn - ad) / RSI_N
        rsi = (50.0 if not au else 100.0) if not ad else 100.0 - 100.0 / (1.0 + au / ad)      # no move at all reads as the middle
    hi = max(max(c[-ny:]), p)
    key = None
    if s50 is not None and s200 is not None:
        key = ("UP" if p > s200 else "RECOVERING") if p > s50 else ("PULLBACK" if p > s200 else "DOWN")
    return {"price": p, "s50": s50, "s200": s200, "vs50": (p / s50 - 1.0) if s50 else None, "vs200": (p / s200 - 1.0) if s200 else None,
            "rsi": rsi, "r30": (p / c[-n30] - 1.0) if len(c) >= n30 else None, "r90": (p / c[-n90] - 1.0) if len(c) >= n90 else None,
            "from_hi": p / hi - 1.0, "key": key}


def cycle_read(bars, plan: dict, now_ts: float) -> dict:
    """Bitcoin's cycle clock from daily bars (ts, high, low, close), oldest first: the day count since the
    cycle top, the fall from it now, and the lowest close since the top with its day, its fall and how far
    the price stands above it. Everything is None when the plan has no top or the bars do not reach it."""
    out = {"day": None, "from_top": None, "low": None, "low_day": None, "low_from_top": None, "off_low": None}
    top = plan.get("btc") or {}
    if not top.get("top") or not top.get("top_ts"):
        return out
    t0, tp = float(top["top_ts"]), float(top["top"])
    seg = [(float(b[0]), float(b[3])) for b in bars if float(b[0]) >= t0]
    if not seg or seg[0][0] - t0 > 3 * 86400:      # the frame must start at the top, or the low is not the cycle's
        return out
    lo_ts, lo = min(seg, key=lambda x: x[1])
    px = seg[-1][1]
    out.update(day=int((now_ts - t0) // 86400), from_top=px / tp - 1.0, low=lo, low_day=int((lo_ts - t0) // 86400),
               low_from_top=lo / tp - 1.0, off_low=px / lo - 1.0)
    return out


_OUTLOOK = {"mtime": None, "d": None}


def load_outlook(path: str = OUTLOOK_PATH) -> dict:
    """What history says from a market like the plan date's, frozen with the plan (cached by file time).
    {} when the file is missing or unreadable: the page then leaves that part out."""
    try:
        mt = os.path.getmtime(path)
        if _OUTLOOK["d"] is None or _OUTLOOK["mtime"] != mt:
            with open(path, encoding="utf-8") as f:
                d = json.load(f)
            _OUTLOOK.update(mtime=mt, d=d if isinstance(d, dict) else {})
        return _OUTLOOK["d"]
    except Exception:
        return {}


# ---- THE 30 TO 50 DAY WINDOW (user 2026-12-30: "a secoction in long term investment for 1 month outlook … roughly
# 30 to 50 days … buying in two tracnhes"). One window is 40 days. Its levels come from one daily close (the
# anchor) by a fixed rule on the name's own volatility, so nothing here is a file: every 40 days the next
# window anchors itself on the close of the last day of the one before. ----
MONTH_DAYS = 40                          # one window, the middle of "roughly 30 to 50 days"
MONTH_LO, MONTH_HI = 30, 50              # his range, shown as two dates
MONTH_BARS = {False: 40, True: 28}       # daily bars in one window: a coin trades every day, a stock about 28 sessions in 40 days
MONTH_ANCHOR0 = 1798502400               # open of the daily candle of 29 Dec 2026 (UTC): the first window's levels come from its close
# The stop and buy 2 since 30 Dec 2026 (user: "in short term investments the stops are too far"). Before that buy 2 sat at the dip reached
# in about one of two no-trend windows and the stop at the dip reached in about one of seven: 21% to 50% under buy 1 on this list.
MONTH_P_STOP = 0.45                      # the stop = the dip a price with no trend reaches in about 45 of 100 windows ...
MONTH_STOP_CAP = 0.20                    # ... and never further than 20% under buy 1
MONTH_BUY2_AT = 0.5                      # buy 2 sits half-way between buy 1 and the stop
MONTH_P_FAR = (0.5, 0.15)                # the rule before (buy 2 / the stop by their odds): kept for the history table that compares the two
MONTH_P_SELL = (0.5, 0.25)               # sell 1 / sell 2 = the rises reached in about one in two / one in four
MONTH_W = (0.5, 0.5)                     # two buys, half the name's money each
MONTH_TP_FRACS = (0.5, 1.0)              # sell 1 sells half of what is held, sell 2 the rest
MONTH_MIN_RET = {False: 180, True: 126}  # daily moves needed before a name gets levels
# plan state for the window -> (label, chip background, chip text, meaning)
MONTH_SIGNALS = {
    "STRONG_BUY": ("STRONG BUY", "#0b6b2e", "#ffffff", "both market reads say go, the name is not falling hard, and the price is at its buy level"),
    "BUY": ("BUY", "#1f9d55", "#ffffff", "one of the two market reads says go (a stock: no market read applies), the name is not falling hard, and the price is at its buy level"),
    "HOLD": ("HOLD", "#5b6472", "#ffffff", "do not start now: no market read says go, or the name is falling hard, or the price is above its buy level"),
    "TP": ("SELL", "#2a78d6", "#ffffff", "price has reached sell 1: the plan sells half of what is held there"),
    "STRONG_SELL": ("STRONG SELL", "#1b4f9c", "#ffffff", "price has reached sell 2: the plan sells the rest there"),
    "STOP": ("STOP HIT", "#b02a2a", "#ffffff", "price reached the stop: the window has ended for this name"),
    "DONE": ("SOLD OUT", "#7a5cc4", "#ffffff", "both halves were bought and sell 2 sold the rest: the window has ended for this name"),
}
MONTH_SIGNAL_ORDER = ("STRONG_BUY", "BUY", "HOLD", "TP", "STRONG_SELL", "STOP", "DONE")
# The analysis behind BUY and HOLD (user 2026-12-30: "they should be a lbased ont eh analysis that is it a good time to buy or just hold and
# dont buy ... BUT ON BROADER PICTURE"): two reads of the market, the same for every coin, and one read of the name itself. Found on the
# replay of every past 40-day window (research_meta/shortstop_1230, 30 Dec): the market reads sorted the windows in both halves of weak and
# of strong markets and for averages of 10 to 50 days; a name's own trend reads did not. They have no forward record.
MONTH_MKT_AVG = 20                       # market read 1: Bitcoin at or above the average of its last 20 daily closes
MONTH_MKT_LOOK, MONTH_MKT_MIN = 30, -0.05    # market read 2: Bitcoin's change over 30 daily candles is not worse than -5%
MONTH_FALL_AVG, MONTH_FALL_LOOK, MONTH_FALL_MIN = -0.10, 30, -0.25    # falling hard: over 10% under its 20-day average, or down over 25% in 30 daily candles
MONTH_READS = ("STRONG_BUY", "BUY", "HOLD")   # the analysis levels, best first
# Bitcoin against its own 30-day low on the day a window is fixed (user 2026-12-30: "Add it"): one market read, the same
# for every name. LOW = under the first cut, MID = between the two, HIGH = at or above the second.
MONTH_LOW_LOOK = 30                      # Bitcoin's close against its lowest close of this many days, the day itself included
MONTH_LOW_CUTS = (0.05, 0.15)            # round numbers, set once
MONTH_LOW_ORDER = ("LOW", "MID", "HIGH")
MONTH_LOW = {"LOW": "within 5% of its 30-day low", "MID": "5% to 15% above its 30-day low", "HIGH": "15% or more above its 30-day low"}
# candle structure -> (label, chip background, chip text, meaning)
SWINGS = {
    "RISING": ("RISING", "#1f9d55", "#ffffff", "a higher high and a higher low than the half before"),
    "SIDEWAYS": ("SIDEWAYS", "#5b6472", "#ffffff", "neither both higher nor both lower"),
    "FALLING": ("FALLING", "#b02a2a", "#ffffff", "a lower high and a lower low than the half before"),
}


def month_window(now_ts: float, k: int | None = None) -> dict:
    """The 40-day window `now_ts` falls in (or window number k). anchor = open of the daily candle whose close
    the levels come from; start = the first moment after that close; day = 1 … 40; lo / hi = day 30 and day 50
    counted from the start; end = the start of the next window."""
    span = MONTH_DAYS * 86400
    first = MONTH_ANCHOR0 + 86400
    if k is None:
        k = max(0, int((float(now_ts) - first) // span))
    anchor = MONTH_ANCHOR0 + int(k) * span
    start = anchor + 86400
    return {"k": int(k), "anchor": anchor, "start": start, "end": start + span, "lo": start + MONTH_LO * 86400,
            "hi": start + MONTH_HI * 86400, "day": max(1, min(MONTH_DAYS, int((float(now_ts) - start) // 86400) + 1))}


def month_vol(closes, stock: bool = False):
    """The size of one daily move (standard deviation of the log changes) over the last year of closes
    (365 for a coin, 252 sessions for a stock). None with too little history."""
    n = 252 if stock else 365
    c = [float(x) for x in closes][-(n + 1):]
    r = [math.log(c[i] / c[i - 1]) for i in range(1, len(c)) if c[i] > 0 and c[i - 1] > 0]
    if len(r) < MONTH_MIN_RET[bool(stock)]:
        return None
    m = sum(r) / len(r)
    return math.sqrt(sum((x - m) ** 2 for x in r) / (len(r) - 1))


def month_levels_from(px: float, vol_d: float, stock: bool = False) -> dict:
    """The window's levels from the anchor close and the daily move size: buy 1 at the close; the stop at the dip a
    price with no trend reaches in about 45 of 100 windows, never further than 20% under buy 1; buy 2 half-way
    between buy 1 and the stop; and two sells at the rises reached in about one in two and one in four.
    stop_free: the stop's distance before the 20% limit; capped: the limit set it. A row walk() can replay."""
    s = float(vol_d) * math.sqrt(MONTH_BARS[bool(stock)])
    z = lambda p: _N.inv_cdf(p / 2.0)             # a level touched with odds p inside the window sits this many window-moves away
    px = float(px)
    free = 1.0 - math.exp(s * z(MONTH_P_STOP))
    depth = min(free, MONTH_STOP_CAP)
    buy2, stop = px * (1.0 - depth * MONTH_BUY2_AT), px * (1.0 - depth)
    tps = [px * math.exp(-s * z(p)) for p in MONTH_P_SELL]
    half = [px * math.exp(s * q) for q in (-0.6744897501960817, 0.6744897501960817)]     # where half of no-trend windows END between
    units = MONTH_W[0] / px + MONTH_W[1] / buy2
    return {"px0": px, "rungs": [px, buy2], "stop": stop, "tps": tps, "vol_d": float(vol_d), "s": s, "end_half": half,
            "depths": [0.0, 1.0 - buy2 / px], "stop_depth": 1.0 - stop / px, "worst": units * stop - 1.0,
            "avg_full": 1.0 / units, "stop_free": free, "capped": bool(free > MONTH_STOP_CAP)}


def month_levels_far(px: float, vol_d: float, stock: bool = False) -> dict:
    """The levels by the rule before 30 Dec 2026 (buy 2 at the dip reached in about one of two no-trend windows, the
    stop at the dip reached in about one of seven), same sells: only the history table that compares the stops reads it."""
    s = float(vol_d) * math.sqrt(MONTH_BARS[bool(stock)])
    z = lambda p: _N.inv_cdf(p / 2.0)
    px = float(px)
    return {"px0": px, "rungs": [px, px * math.exp(s * z(MONTH_P_FAR[0]))], "stop": px * math.exp(s * z(MONTH_P_FAR[1])),
            "tps": [px * math.exp(-s * z(p)) for p in MONTH_P_SELL]}


def month_market(closes) -> dict:
    """The two reads of the market from Bitcoin's daily closes, oldest first, the last one the day being judged
    (on the page: the live price). gap20: the last close against the average of the last 20, itself included;
    above: it is at or above that average. ret30: the change over 30 daily candles; steady: it is not worse
    than -5%. n: how many of the two are true (None when either cannot be read)."""
    c = [float(x) for x in closes if x is not None]
    out = {"gap20": None, "above": None, "ret30": None, "steady": None, "n": None}
    if len(c) >= MONTH_MKT_AVG:
        avg = sum(c[-MONTH_MKT_AVG:]) / MONTH_MKT_AVG
        if avg > 0:
            out["gap20"] = c[-1] / avg - 1.0
            out["above"] = bool(c[-1] >= avg)
    if len(c) > MONTH_MKT_LOOK and c[-MONTH_MKT_LOOK - 1] > 0:
        out["ret30"] = c[-1] / c[-MONTH_MKT_LOOK - 1] - 1.0
        out["steady"] = bool(out["ret30"] >= MONTH_MKT_MIN)
    if out["above"] is not None and out["steady"] is not None:
        out["n"] = int(out["above"]) + int(out["steady"])
    return out


def month_falling(closes) -> dict:
    """A name's own read from its daily closes (oldest first, the last one the day being judged): gap20 = the last
    close against the average of the last 20, ret30 = the change over 30 daily candles, hard = True when it is more
    than 10% under that average or down more than 25% over those candles. hard is None with too few closes."""
    c = [float(x) for x in closes if x is not None]
    out = {"gap20": None, "ret30": None, "hard": None}
    if len(c) >= MONTH_MKT_AVG:
        avg = sum(c[-MONTH_MKT_AVG:]) / MONTH_MKT_AVG
        if avg > 0:
            out["gap20"] = c[-1] / avg - 1.0
    if len(c) > MONTH_FALL_LOOK and c[-MONTH_FALL_LOOK - 1] > 0:
        out["ret30"] = c[-1] / c[-MONTH_FALL_LOOK - 1] - 1.0
    if out["gap20"] is not None and out["ret30"] is not None:
        out["hard"] = bool(out["gap20"] < MONTH_FALL_AVG or out["ret30"] < MONTH_FALL_MIN)
    return out


def month_read(mkt_n, hard, stock: bool = False):
    """The analysis level for starting the plan now, a MONTH_READS key: HOLD when the name is falling hard; a coin
    otherwise STRONG_BUY with both market reads true, BUY with one, HOLD with none; a stock otherwise BUY (the
    market reads are Bitcoin's and no read of its own sorted a stock's windows). None when a read it needs is missing."""
    if hard is None:
        return None
    if hard:
        return "HOLD"
    if stock:
        return "BUY"
    if mkt_n is None:
        return None
    return "STRONG_BUY" if mkt_n >= 2 else "BUY" if mkt_n == 1 else "HOLD"


def _month_at_buy(levels: dict, price: float) -> bool:
    """At its buy level: at or under buy 1, or within BUY_TOL above it. Above that the stop is further away than the plan says."""
    return price <= levels["rungs"][0] * (1.0 + BUY_TOL)


def month_levels(bars, win: dict, stock: bool = False):
    """Levels for the window `win` from completed daily bars (ts, high, low, close), oldest first. Only bars that
    opened before the window started are read, and the last of them has to be the anchor day itself (a stock:
    a session in the four days up to it), or the levels would come from an older close without saying so.
    None when that fails or the history is too short."""
    base = [b for b in bars if float(b[0]) < win["start"]]
    if not base:
        return None
    gap = win["anchor"] - float(base[-1][0])
    if gap > (4 * 86400 if stock else 0) or gap < -86400:
        return None
    v = month_vol([b[3] for b in base], stock)
    if not v:
        return None
    out = month_levels_from(base[-1][3], v, stock)
    out["anchor_ts"] = float(base[-1][0])
    return out


def month_walk(levels: dict, bars) -> dict:
    """Replay the two-buy window plan over the daily bars since the window started. Buy 2 waits at its dip for the
    whole window, also after the first half was sold. "done": both halves were bought and sell 2 sold the rest, so
    nothing is left to buy or sell; a later fall to the stop then sells nothing and is not counted as a stop."""
    st = walk(levels, bars, weights=MONTH_W, tp_fracs=MONTH_TP_FRACS, flat_stop=False)
    st["done"] = bool(all(st["filled"]) and all(st["sold"]) and st["units"] == 0 and not st["stopped"])
    return st


def month_signal(levels: dict, state: dict, price: float | None, read=None) -> str:
    """The window's signal, as a MONTH_SIGNALS key. The plan's own levels come first: DONE once both halves were bought and sell 2 sold the
    rest, STOP once the stop was reached, STRONG_SELL at or above sell 2, TP (shown as SELL) at or above sell 1. Under sell 1 it answers
    "is this a time to start": HOLD while the price is above its buy level (more than BUY_TOL over buy 1), otherwise the analysis level
    `read` (month_read: STRONG_BUY / BUY / HOLD), and HOLD when that level cannot be read."""
    if state.get("done"):
        return "DONE"
    if state.get("stopped") or (price is not None and price <= levels["stop"]):
        return "STOP"
    if price is None:
        return "HOLD"
    if price >= levels["tps"][-1]:
        return "STRONG_SELL"
    if price >= levels["tps"][0]:
        return "TP"
    if not _month_at_buy(levels, price):
        return "HOLD"
    return read if read in MONTH_READS else "HOLD"


def month_why(levels: dict, state: dict, price: float | None, mkt_n=None, hard=None, stock: bool = False) -> str:
    """Why month_signal reads what it reads, as a short key in the same order: DONE, STOP, NOPRICE, SELL2, SELL1, ABOVE (the price is
    above its buy level), NOREAD (a read is missing), FALLING (the name is falling hard), STOCK (a stock: no market read applies),
    MKT2 / MKT1 / MKT0 (how many of the two market reads say go)."""
    if state.get("done"):
        return "DONE"
    if state.get("stopped") or (price is not None and price <= levels["stop"]):
        return "STOP"
    if price is None:
        return "NOPRICE"
    if price >= levels["tps"][-1]:
        return "SELL2"
    if price >= levels["tps"][0]:
        return "SELL1"
    if not _month_at_buy(levels, price):
        return "ABOVE"
    if hard is None or (mkt_n is None and not stock):
        return "NOREAD"
    if hard:
        return "FALLING"
    if stock:
        return "STOCK"
    return "MKT2" if mkt_n >= 2 else "MKT1" if mkt_n == 1 else "MKT0"


def swing_read(bars, price: float | None = None, look: int = 30) -> dict:
    """A candle read over the last `look` COMPLETED bars (ts, high, low, close), oldest first: the swing low and
    swing high, where the price sits between them (0 = at the low, 1 = at the high), and the structure: the newer half against the older half: RISING =
    a higher high and a higher low, FALLING = a lower high and a lower low, else SIDEWAYS. look=30 on 4-hour bars
    is the frame the desk's stop rule reads (five days); look=20 on daily bars is the read the window's history
    was checked on. {} with fewer than `look` bars."""
    b = list(bars)[-int(look):]
    if len(b) < int(look):
        return {}
    p = float(price) if price is not None else float(b[-1][3])
    lo, hi = min(float(x[2]) for x in b), max(float(x[1]) for x in b)
    old, new = b[:len(b) // 2], b[len(b) // 2:]
    oh, ol = max(float(x[1]) for x in old), min(float(x[2]) for x in old)
    nh, nlo = max(float(x[1]) for x in new), min(float(x[2]) for x in new)
    key = "RISING" if (nh > oh and nlo > ol) else ("FALLING" if (nh < oh and nlo < ol) else "SIDEWAYS")
    return {"low": lo, "high": hi, "pos": ((p - lo) / (hi - lo)) if hi > lo else None, "key": key, "price": p}


def closing_high(closes, n: int = 20):
    """True when the last completed close is above the highest of the `n` closes before it. None with too few."""
    c = [float(x) for x in closes]
    return (c[-1] > max(c[-(n + 1):-1])) if len(c) > n else None


def low_gap(closes, look: int = MONTH_LOW_LOOK):
    """The last close against the lowest of the last `look` closes, itself included (0.0 = it is that low).
    None with fewer than `look` closes."""
    c = [float(x) for x in closes][-int(look):]
    if len(c) < int(look) or min(c) <= 0:
        return None
    return c[-1] / min(c) - 1.0


def low_key(gap):
    """LOW / MID / HIGH for a gap above the 30-day low (MONTH_LOW_CUTS); None for no gap."""
    if gap is None:
        return None
    return "LOW" if gap < MONTH_LOW_CUTS[0] else "MID" if gap < MONTH_LOW_CUTS[1] else "HIGH"


def month_btc_low(bars, win: dict) -> dict:
    """Bitcoin against its 30-day low for the window `win`, from its daily bars (ts, high, low, close), oldest first,
    the last one still forming. gap / key: at the close the window is fixed at, the day the history is sorted on
    (None when that day is not the last bar before the window starts). now / now_key: the live price against the
    lowest of its last 30 closes."""
    rows = [b for b in bars if b and b[3] is not None]
    out = {"gap": None, "key": None, "now": None, "now_key": None}
    base = [b for b in rows if float(b[0]) < win["start"]]
    if base and abs(float(base[-1][0]) - win["anchor"]) < 3600:
        out["gap"] = low_gap([b[3] for b in base])
        out["key"] = low_key(out["gap"])
    out["now"] = low_gap([b[3] for b in rows])
    out["now_key"] = low_key(out["now"])
    return out


_MONTH = {"mtime": None, "d": None}


def load_month(path: str = MONTH_PATH) -> dict:
    """What history says about one 40-day window (the entry methods side by side, each name's past windows),
    written by research_meta/portfolio_1114/freeze_month.py. {} when missing or unreadable."""
    try:
        mt = os.path.getmtime(path)
        if _MONTH["d"] is None or _MONTH["mtime"] != mt:
            with open(path, encoding="utf-8") as f:
                d = json.load(f)
            _MONTH.update(mtime=mt, d=d if isinstance(d, dict) else {})
        return _MONTH["d"]
    except Exception:
        return {}


def btc_read(closes, plan: dict, now_ts: float) -> dict:
    """Market strip from BTC daily closes (oldest first): price, gap to the 50-day and the 200-day average,
    fall from the cycle top and the day count since it. Missing pieces come back as None."""
    xs = [float(x) for x in closes if x is not None]
    out = {"price": xs[-1] if xs else None, "vs200": None, "vs50": None, "from_top": None, "day": None}
    if len(xs) >= 50:
        out["vs50"] = xs[-1] / (sum(xs[-50:]) / 50.0) - 1.0
    if len(xs) >= 200:
        sma = sum(xs[-200:]) / 200.0
        out["vs200"] = xs[-1] / sma - 1.0
    top = (plan.get("btc") or {})
    if xs and top.get("top"):
        out["from_top"] = xs[-1] / float(top["top"]) - 1.0
    if top.get("top_ts"):
        out["day"] = int((now_ts - float(top["top_ts"])) // 86400)
    return out


def fmt(v) -> str:
    """Price with sensible digits for anything from 0.07 to 100,000."""
    if v is None:
        return "—"
    v = float(v)
    if v >= 1000:
        return f"{v:,.0f}"
    if v >= 100:
        return f"{v:.1f}"
    if v >= 10:
        return f"{v:.2f}"
    if v >= 1:
        return f"{v:.3f}"
    return f"{v:.4f}"


def _state_dir() -> str:
    try:
        import config
        d = (getattr(config, "STATE_DIR", "") or "").strip()
    except Exception:
        d = (os.environ.get("STATE_DIR") or "").strip()
    return d if d and os.path.isdir(d) else HERE


def load_picks() -> dict:
    """The saved portfolio choice: {'picks': [...], 'total': 10000, 'preset': name, 'addup': bool}. Fail-soft."""
    try:
        with open(os.path.join(_state_dir(), PICKS_FILE), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def save_picks(picks, total, preset, addup: bool = True, custom=None) -> bool:
    """Atomic write of the choice beside the other durable state. custom: {name: dollars} when the amounts per
    name were set by hand, else None. Fail-soft."""
    try:
        path = os.path.join(_state_dir(), PICKS_FILE)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"picks": list(picks)[:MAX_PICKS], "total": float(total), "preset": str(preset), "addup": bool(addup),
                       "custom": {str(k): float(v) for k, v in (custom or {}).items()}}, f)
        os.replace(tmp, path)
        return True
    except Exception:
        return False


# ───────────────────────── real fills: the buys and sells actually made ─────────────────────────
FILLS_FILE = ".longterm_fills.json"


def load_fills() -> list:
    """The recorded real buys and sells, oldest first: {"tk", "side", "price", "usd", "units", "ts"}.
    Kept on the state disk only, never in the code repository (which is public). [] when there is none."""
    try:
        with open(os.path.join(_state_dir(), FILLS_FILE), encoding="utf-8") as f:
            d = json.load(f)
        if not isinstance(d, list):
            return []
        return sorted([x for x in d if isinstance(x, dict) and x.get("tk")], key=lambda x: x.get("ts") or 0)
    except Exception:
        return []


def save_fills(fills) -> bool:
    """Atomic write of the fills beside the other durable state. Fail-soft."""
    try:
        path = os.path.join(_state_dir(), FILLS_FILE)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(list(fills), f)
        os.replace(tmp, path)
        return True
    except Exception:
        return False


def parse_fills(text: str, valid, now: float) -> tuple:
    """Lines of 'NAME buy|sell PRICE USDT [UNITS]' -> (fills, rejected lines). Units default to USDT / PRICE."""
    good, bad = [], []
    for i, line in enumerate((text or "").splitlines()):
        raw = line.strip()
        if not raw:
            continue
        parts = raw.replace(",", "").replace("$", "").split()
        try:
            tk, side = parts[0].upper(), parts[1].lower()
            nums = [float(x) for x in parts[2:5]]
            if tk not in valid or side not in ("buy", "sell") or len(nums) < 2 or nums[0] <= 0 or nums[1] <= 0:
                raise ValueError(raw)
            units = nums[2] if len(nums) > 2 and nums[2] > 0 else nums[1] / nums[0]
            good.append({"tk": tk, "side": side, "price": nums[0], "usd": nums[1], "units": units, "ts": now + i * 0.001})
        except Exception:
            bad.append(raw)
    return good, bad


def position(fills) -> dict | None:
    """The position in one name from its recorded fills, oldest first. Money decides, not the number of
    orders: 'in' is everything paid for what is held now, 'units' what is held, 'avg' the average buy price,
    'out' what sells of this holding have brought in, 'n_sells' how many sells it has had. When a holding is
    sold out completely its result moves to 'realized' and the count starts again with the next buy.
    'closed' = nothing is held now. None when there is no buy at all."""
    cyc_in = cyc_out = units = bought = realized = 0.0
    n_sells, ts0, any_buy = 0, None, False
    for f in sorted(fills, key=lambda x: x.get("ts") or 0):
        u, usd = float(f.get("units") or 0), float(f.get("usd") or 0)
        if f.get("side") == "buy":
            any_buy = True
            if units <= 0:
                ts0 = f.get("ts")
            cyc_in += usd
            units += u
            bought += u
        elif f.get("side") == "sell" and units > 0:
            cyc_out += usd
            units -= u
            n_sells += 1
            if units <= bought * 1e-6:              # sold out: this holding is finished
                realized += cyc_out - cyc_in
                cyc_in = cyc_out = units = bought = 0.0
                n_sells, ts0 = 0, None
    if not any_buy:
        return None
    return {"in": cyc_in, "out": cyc_out, "units": units, "avg": (cyc_in / bought) if bought > 0 else None, "n_sells": n_sells,
            "closed": units <= 0, "realized": realized, "ts": ts0}


def split_total(total: float, picks, money_in: dict, custom: dict | None = None) -> dict:
    """Planned dollars per name. With `custom`, those amounts (never less than what is already in). Otherwise
    the total is shared equally, levelling up: a name that already holds more than an equal share keeps what
    it has, and what is left is shared equally among the others."""
    picks = list(picks)
    ins = {t: float(money_in.get(t) or 0.0) for t in picks}
    if custom is not None:
        return {t: max(float(custom.get(t) or 0.0), ins[t]) for t in picks}
    out, left, rest = {}, float(total), list(picks)
    while rest:
        share = max(0.0, left / len(rest))
        over = [t for t in rest if ins[t] > share + 1e-9]
        if not over:
            out.update({t: share for t in rest})
            break
        for t in over:
            out[t] = ins[t]
            left -= ins[t]
            rest.remove(t)
    return out


def _norm(weights, n: int) -> list:
    w = [max(0.0, float(x)) for x in list(weights)[:n]] + [0.0] * (n - len(weights))
    tot = sum(w)
    return [x / tot for x in w] if tot > 0 else [1.0] + [0.0] * (n - 1)


def real_state(row: dict, pos: dict, alloc: float, weights=(1.0 / 3.0, 1.0 / 3.0, 1.0 / 3.0)) -> tuple:
    """(state, alloc) for a name really held, in the shape walk() returns, per 1.0 of `alloc` (the dollars
    planned for the name, never less than what is already in). The money already in counts against the
    tranches from the top: a tranche is done once the money in covers it, a part-covered tranche keeps only
    what is still to place at its level, and that is what state["weights"] holds for the open tranches.
    The n-th sell is sell level n. Nothing is inferred from candles."""
    n, m = len(row["rungs"]), len(row["tps"])
    w = _norm(weights, n)
    alloc = max(float(alloc), float(pos["in"]))
    if alloc <= 0:
        return None, 0.0
    tiny = max(1.0, 0.01 * alloc)                 # under $1 or 1% of the name's money is not an order
    left, cum = [], 0.0
    for k in range(n):
        lo, hi = cum * alloc, (cum + w[k]) * alloc
        cum += w[k]
        rem = max(0.0, hi - max(float(pos["in"]), lo))
        left.append(0.0 if rem < tiny else rem)
    filled = [x <= 0 for x in left]
    state = {"filled": filled, "fill_ts": [pos.get("ts") if f else None for f in filled], "fill_px": [pos["avg"] if f else None for f in filled],
             "sold": [j < pos["n_sells"] for j in range(m)], "sold_ts": [None] * m, "stopped": False, "stop_ts": None, "adds": [],
             "units": pos["units"] / alloc, "cash": (alloc - pos["in"] + pos["out"]) / alloc, "spent": pos["in"] / alloc,
             "weights": [(w[k] if filled[k] else left[k] / alloc) for k in range(n)], "avg_cost": pos["avg"],
             "hi": None, "lo": None, "last": None, "actual": True}
    return state, alloc


def fresh_state(row: dict, price: float, weights=(1.0 / 3.0, 1.0 / 3.0, 1.0 / 3.0)) -> dict:
    """State of a name NOT held yet, as if it were started at the price now: tranche 1 is bought at that
    price, and so is any lower tranche whose level the price has already reached. Sell levels the price is
    already above are behind it. At or under the stop nothing is bought."""
    rungs, tps = row["rungs"], row["tps"]
    n, p = len(rungs), float(price)
    w = _norm(weights, n)
    dead = p <= row["stop"]
    filled = [(not dead) and (k == 0 or rungs[k] >= p) and w[k] > 0 for k in range(n)]
    spent = sum(w[k] for k in range(n) if filled[k])
    return {"filled": filled, "fill_ts": [None] * n, "fill_px": [p if f else None for f in filled], "sold": [tp <= p for tp in tps],
            "sold_ts": [None] * len(tps), "stopped": dead, "stop_ts": None, "adds": [], "units": spent / p, "cash": 1.0 - spent,
            "spent": spent, "weights": w, "avg_cost": p if spent > 0 else None, "hi": None, "lo": None, "last": None, "fresh": True}


def to_place(row: dict, state: dict, price: float) -> list:
    """The buys still to make, top down: {"k", "price", "share", "now"}. 'now' = at the price now: the opening
    buys of a name not held yet, or a tranche whose level the price has already reached."""
    if state.get("stopped"):
        return []
    p, out = float(price), []
    for k, r in enumerate(row["rungs"]):
        sh = state["weights"][k]
        if sh <= 0:
            continue
        if state.get("fresh") and state["filled"][k]:
            out.append({"k": k, "price": p, "share": sh, "now": True})
        elif not state["filled"][k]:
            out.append({"k": k, "price": min(r, p) if r >= p else r, "share": sh, "now": r >= p})
    return out


def avg_if_filled(row: dict, state: dict) -> float | None:
    """Average buy price once every remaining tranche has filled at its own level."""
    money = state["spent"]
    units = (state["spent"] / state["avg_cost"]) if state.get("avg_cost") else 0.0
    if not state.get("stopped"):
        for k, r in enumerate(row["rungs"]):
            if not state["filled"][k] and state["weights"][k] > 0:
                money += state["weights"][k]
                units += state["weights"][k] / r
    return (money / units) if units > 0 else None
