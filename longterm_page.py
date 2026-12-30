"""📈 Long Term Investment — the page (user 2026-11-14: "deploy this as separate section … on the left
long term investment as headline" · "it should be updated as the market unfolds" · "have the portfolio and
colors to buy strong buy hold as per our plans" · "we are buying in 3 trenches not 4" · "can hold upto 4
instead of 3" · "show when its the time to buy the dip on the charts next buy zone … if the price hold above
when to buy on that level as well … do the calculations and show the returns and when to sell" ·
2026-11-15: six names added, "total will be option A at 10000 dollars option B at 12000", "a combine ROI as
well and calculation under one table … with their marking of numbers for buying and selling" · 2026-12-30: "long term investment section can you
redo as per current market dynamics" · "give me indicators work and methods and
expectations and predicitons accordingly": the plan re-frozen at the 29 Dec close, the market read, each name's
indicators, the entry methods side by side and what history says from here).

Light by design: one daily-candle request per name plus one for BTC, cached five minutes, and nothing
from the scanner. The indicators are worked out from those same candles; the history tables are read from
longterm_data/outlook.json, frozen with the plan. app.py calls render() before its shared header and market loads, then stops.
The logic is in longterm.py; the plan levels are frozen in longterm_data/plan.json.

A second page, 📅 Short Term Investment, drawn by render_short() (2026-12-30: "a secoction in long term investment for 1 month outlook …
roughly 30 to 50 days … with the same coins … and all the streams and the way we read candle and buying in two
tracnhes"; a switch under this section's title for a few hours, then its own section on the left menu the same day: "where is the
40 60 days investment plan can you have it ina seperate section short term investment like we have a long term investment
section"): the 30 to 50 day window. The same names on a 40-day, two-buy plan whose levels come from one daily close
and re-anchor themselves every 40 days (longterm.month_*), each name's candle reads (daily trend and structure, the
desk's 4-hour swing), the Telegram bells that rang for it, and what 40-day windows did before
(longterm_data/month.json, written by research_meta/portfolio_1114/freeze_month.py). Only that page loads the
4-hour candles (one cached request a name) and reads the worker's bell record (one indexed read).
Both pages carry the plan signal beside each name's reads (2026-12-30: "here also mention about buy strong buy, strong
sell, or hold … on both"), reload themselves every five minutes and say what updates by itself (2026-12-30: "update the long
term section frequently as for the newest updates automatically").
"""
from __future__ import annotations

import html
import json
import math
import os
import time
from datetime import datetime, timezone

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import streamlit.components.v1 as components
from urllib.parse import quote

import binance_client
import longterm as lt

SECTION = "📈 Long Term Investment"
SECTION_SHORT = "📅 Short Term Investment"       # the 30 to 50 day window: its own section on the left menu (user 2026-12-30)
REFRESH_S = 300
C_PRICE, C_BUY, C_STRONG, C_STOP, C_SELL, C_ADD = "#3987e5", "#1f9d55", "#0b6b2e", "#e66767", "#6da7ec", "#d4a017"


@st.cache_data(ttl=3600, show_spinner=False)
def _seed_bn(sym: str) -> list:
    """A coin's perpetual history shipped with the code (only names whose spot listing is recent), as
    (ts, high, low, close); [] when there is none."""
    try:
        with open(os.path.join(lt.HERE, "longterm_data", "seed", f"bn_{sym}.json"), encoding="utf-8") as f:
            return [(float(r[0]), float(r[2]), float(r[3]), float(r[4])) for r in json.load(f)]
    except Exception:
        return []


@st.cache_data(ttl=REFRESH_S, show_spinner=False)
def _daily(sym: str, limit: int, deep: bool = False) -> list:
    """Daily bars as (ts, high, low, close), oldest first; the last one is still in progress. [] on failure.
    deep (coins): a short frame means the feed fell back to a recent spot listing (Hyperliquid's dates from
    Sep 2026), so the perpetual feed is asked directly, and failing that the perpetual history shipped with
    the code is put in front of the spot candles. The averages and the chart then have their full length."""
    rows = []
    try:
        df = binance_client.get_klines(sym, "1d", limit=int(limit))
        if df is not None and len(df):
            rows = [(pd.Timestamp(i).timestamp(), float(h), float(l), float(c))
                    for i, h, l, c in zip(df.index, df["high"], df["low"], df["close"])]
    except Exception:
        rows = []
    if deep and rows and len(rows) < min(int(limit), 250):
        alt = []
        try:
            raw = binance_client._get("/fapi/v1/klines", {"symbol": sym, "interval": "1d", "limit": int(limit)},
                                      bases=binance_client.FUTURES_BASES, max_attempts=2)
            alt = [(int(x[0]) / 1000.0, float(x[2]), float(x[3]), float(x[4])) for x in (raw or [])]
        except Exception:
            alt = []
        if len(alt) > len(rows):
            rows = alt
        else:
            first = int(rows[0][0] // 86400)
            rows = [b for b in _seed_bn(sym) if int(b[0] // 86400) < first] + rows
    return rows


@st.cache_data(ttl=3600, show_spinner=False)
def _seed(tk: str) -> list:
    """A stock's US daily history shipped with the code, as (ts, high, low, close)."""
    try:
        with open(os.path.join(lt.HERE, "longterm_data", "seed", f"yh_{tk}.json"), encoding="utf-8") as f:
            return [(float(r[0]), float(r[2]), float(r[3]), float(r[4])) for r in json.load(f)]
    except Exception:
        return []


def _history(r: dict, full: list) -> list:
    """Completed daily bars for the averages and the triggers. Coins: the feed itself. Stocks: the US
    history, then the tokenized ticker's weekday candles after it, so the averages count trading days."""
    done = full[:-1]
    if not r.get("stock"):
        return done
    seed = _seed(r["tk"])
    if not seed:
        return done
    last_day = int(seed[-1][0] // 86400)
    return seed + [b for b in done if int(b[0] // 86400) > last_day and time.gmtime(b[0]).tm_wday < 5]


@st.cache_data(ttl=3600, show_spinner=False)
def _read_text(path: str, mtime: float) -> str:
    """File text, cached per (path, modified time) so a fresh rebuild shows on the next load."""
    with open(path, encoding="utf-8") as f:
        return f.read()


def _workbook() -> tuple:
    """(html, status): the daily rebuild from the state disk when there is one, else the repo's snapshot."""
    stt = {}
    try:
        import longterm_build as lb
        p, stt = lb.live_workbook(), lb.read_status()
        if os.path.exists(p) and stt.get("last_ok") and stt.get("ver") == lb.BUILD_VER:
            return _read_text(p, os.path.getmtime(p)), stt
    except Exception:
        stt = {}
    return _read_text(lt.WORKBOOK_HTML, os.path.getmtime(lt.WORKBOOK_HTML)), {k: v for k, v in stt.items() if k == "error"}


@st.cache_data(ttl=3600, show_spinner=False)
def _workbook_pdf() -> bytes:
    with open(lt.WORKBOOK_PDF, "rb") as f:
        return f.read()


def _d(ts) -> str:
    return datetime.fromtimestamp(float(ts), timezone.utc).strftime("%d %b") if ts else ""


def _pct(v, digits=0) -> str:
    if v is None:
        return "—"
    v = round(v * 100, digits) + 0.0               # a rounded zero carries no sign
    return f"{'+' if v > 0 else '−' if v < 0 else ''}{abs(v):.{digits}f}%"


def _pct_html(v, digits=0) -> str:
    if v is None:
        return "—"
    z = round(v * 100, digits)
    col = "#34c26b" if z > 0 else "#ff6b6b" if z < 0 else "inherit"
    return f"<span style='color:{col}'>{_pct(v, digits)}</span>"


def _usd(v) -> str:
    v = round(v)
    return f"{'−' if v < 0 else ''}${abs(v):,.0f}"


def _gain(v, base) -> str:
    """'$12,345 (+$2,345, +23%)' with the result coloured."""
    d = v - base
    col = "#34c26b" if d > 0 else "#ff6b6b" if d < 0 else "inherit"
    return f"{_usd(v)} <span style='color:{col}'>({'+' if d >= 0 else '−'}${abs(d):,.0f}, {_pct(d / base if base else 0)})</span>"


def _chip(sig: dict) -> str:
    return (f"<span style='display:inline-block;padding:3px 10px;border-radius:999px;font-weight:700;font-size:.78rem;"
            f"letter-spacing:.02em;background:{sig['bg']};color:{sig['fg']};white-space:nowrap'>{html.escape(sig['label'])}</span>")


def _trend_chip(key) -> str:
    if key not in lt.TRENDS:
        return "<span class='mu'>too little history</span>"
    lab, bg, fg, _ = lt.TRENDS[key]
    return _chip({"label": lab, "bg": bg, "fg": fg})


def _rng(lo, hi) -> str:
    return f"{lt.fmt(lo)} to {lt.fmt(hi)}"


def _mag(v) -> str:
    """A size with no sign, for a sentence that already says above or under."""
    return f"{abs(v) * 100:.0f}%"


def _state_key(vs50, vs200):
    """The trend from the two gaps the strip prints, so the sentence and the numbers above it always agree."""
    if vs50 is None or vs200 is None:
        return None
    return "UP" if vs50 > 0 and vs200 > 0 else "PULLBACK" if vs200 > 0 else "RECOVERING" if vs50 > 0 else "DOWN"


def _market_read(br: dict, cy: dict, inds: dict, ol: dict, fg) -> str:
    """Plain sentences under the market strip: the state, the cycle clock, what extreme fear has meant."""
    out = []
    have = [t for t, v in inds.items() if v.get("key")]
    ab200 = [t for t in have if v_gt(inds[t].get("vs200"))]
    key = _state_key(br.get("vs50"), br.get("vs200"))
    if key:
        side = lambda v: "above" if v > 0 else "under"
        out.append(f"<b>Market state: {lt.TRENDS[key][0]}.</b> Bitcoin is {_mag(br['vs50'])} {side(br['vs50'])} its 50-day average and "
                   f"{_mag(br['vs200'])} {side(br['vs200'])} its 200-day average. {len(ab200)} of the {len(have)} names here "
                   f"{'is' if len(ab200) == 1 else 'are'} above {'its' if len(ab200) == 1 else 'their'} own 200-day average"
                   + (f" ({', '.join(ab200)})." if 0 < len(ab200) <= 5 else "."))
    prior = ((ol.get("cycle") or {}).get("prior") or [])
    if cy.get("day") is not None and cy.get("low_day") is not None:
        txt = (f"<b>Cycle clock: day {cy['day']} after the Oct 2025 top.</b> The lowest close so far came on day {cy['low_day']}, "
               f"{_mag(cy['low_from_top'])} under the top; the price now is {_mag(cy['off_low'])} above that low.")
        if prior:
            txt += " " + " ".join(f"After the {html.escape(c['label'])} the low came on day {c['low_day']}, {_mag(c['low_dd'])} down." for c in prior)
            txt += " Nothing marks a low as final while it is forming."
        out.append(txt)
    st_ = ol.get("fng") or {}
    try:
        fgv = int(fg["value"]) if fg else None
    except Exception:
        fgv = None
    if fgv is not None and fgv <= 25 and st_.get("n_low") and st_.get("med_low") is not None:
        out.append(f"<b>Fear &amp; Greed reads {fgv}. Extreme fear is not a signal by itself.</b> Readings of 15 or less were followed 12 months later "
                   f"by a Bitcoin median of {_pct(st_['med_low'])}, in profit in {st_['up_low'] * 100:.0f}% of cases ({st_['n_low']} days), against "
                   f"{_pct(st_['med_all'])} and {st_['up_all'] * 100:.0f}% for any day.")
    return ("<div class='lt-do'>" + "<br>".join(out) + "</div>") if out else ""


def v_gt(v) -> bool:
    return v is not None and v > 0


def _ind_table(names: list, live: dict) -> str:
    """One row per name: its plan signal (the price against the plan's fixed levels), then its trend and the readings
    behind it, from its own daily candles."""
    rows = []
    for r in names:
        L = live[r["tk"]]
        i = L.get("ind") or {}
        if L.get("price") is None or not i:
            rows.append(f"<tr><td><b>{r['tk']}</b> <span class='mu'>{html.escape(r['name'])}</span></td><td colspan='9' class='l mu'>price feed unavailable</td></tr>")
            continue
        rsi = i.get("rsi")
        sig = L.get("sig")
        rows.append(
            f"<tr><td><b>{r['tk']}</b> <span class='mu'>{html.escape(r['name'])}</span></td><td>{lt.fmt(i['price'])}</td>"
            f"<td class='l'>{_chip(sig) if sig else '<span class=mu>—</span>'}</td>"
            f"<td class='l'>{_trend_chip(i.get('key'))}</td><td>{_pct_html(i.get('vs50'))}</td><td>{_pct_html(i.get('vs200'))}</td>"
            f"<td>{'—' if rsi is None else f'{rsi:.0f}'}</td><td>{_pct_html(i.get('r30'))}</td><td>{_pct_html(i.get('r90'))}</td>"
            f"<td>{_pct_html(i.get('from_hi'))}</td></tr>")
    return _table([("Name", ""), ("Price now", ""), ("Plan signal", "l"), ("Trend", "l"), ("Against its 50-day average", ""),
                   ("Against its 200-day average", ""), ("RSI, 14 days", ""), ("Last 30 days", ""), ("Last 90 days", ""),
                   ("From its highest close in a year", "")], rows)


def _signal_legend() -> str:
    """The plan signals with their meanings on one line: under the indicators table and under the plan board."""
    leg = " &nbsp; ".join(f"{_chip({'label': lt.SIGNALS[k][0], 'bg': lt.SIGNALS[k][1], 'fg': lt.SIGNALS[k][2]})} "
                          f"<span style='opacity:.75;font-size:.8rem'>{lt.SIGNALS[k][3]}</span>" for k in lt.SIGNAL_ORDER)
    return f"<div style='margin:8px 0 2px;line-height:2.1'>{leg}</div>"


_METHOD = """
**Buy 1** is the plan price: the close of {date}. **Buy 2** and **buy 3** are the dips that a price with this name's own
volatility, and no trend, reaches in about two of three and one of three six-month periods. A calm name gets close buy
levels and a wild one deep levels.

**The stop** sits one step under buy 3, at the dip reached in about 15% of six-month periods. It sells everything and
ends the plan for that name.

**The sells** are a third at 1.5×, a third at 2× and the rest at 3× the plan price.

**If price rises first**, an unfilled tranche goes in once the price has closed two days running above its 50-day or
200-day average, or has made a first close above its highest close of the last 90 days.

**The plan signal** is where the price sits against these levels: STRONG BUY at or under buy 3, BUY at or under buy 1
(or within 2% above it), ADD after a hold above a landmark, HOLD between the buys and the first sell, SELL at the first
or the second sell, STRONG SELL at the last sell, STOP HIT at the stop. It is the plan's rule on the price: it is not
a rating worked out from the indicators, and it is not a forecast.

The levels stay fixed until the plan is frozen again. The prices, the indicators and the signals move every five minutes.
"""


def _method_rows(block: dict, order: list, labels: dict) -> str:
    rows = []
    for k in order:
        v = (block.get("rows") or {}).get(k)
        if not v:
            continue
        rows.append(f"<tr><td class='l'>{html.escape(labels.get(k, k))}</td><td>{_pct_html(v['med'])}</td>"
                    f"<td>{_pct(v['p25'])} to {_pct(v['p75'])}</td><td>{v['up'] * 100:.0f}%</td><td>{v['half'] * 100:.0f}%</td><td>{v['dbl'] * 100:.0f}%</td></tr>")
    return _table([("Way of entering", "l"), ("Median result after 12 months", ""), ("Middle half of results", ""), ("Ended in profit", ""),
                   ("Lost half or more", ""), ("Doubled or more", "")], rows)


def _history_block(ol: dict, names: list, live: dict, br: dict, cy: dict) -> None:
    """What history says from a market like this: the entry methods side by side, each name's range and past
    results, and Bitcoin's cycle clock against the two before it. Read from the frozen outlook; drawn only
    when it is there."""
    M = ol.get("methods") or {}
    if not M or not ol.get("names"):
        return
    date = html.escape(str(ol.get("date_label") or ""))
    under = (br["vs200"] < 0) if br.get("vs200") is not None else bool(ol.get("btc_under_200"))
    now_k, other_k = ("under", "above") if under else ("above", "under")
    word = {"under": "under", "above": "above"}
    labels = M.get("labels") or {}
    st.markdown("#### What history says from here")
    st.caption(f"Past results, measured at the close of {date}. They describe what happened before from markets like this one. "
               "They are not a forecast, and nobody can make one that holds.")
    st.markdown(f"##### Six ways to enter, and what each returned 12 months later")
    cu = (M.get("coins") or {}).get(now_k) or {}
    bu = (M.get("btc") or {}).get(now_k) or {}
    st.markdown(f"<div style='font-size:.9rem;opacity:.85;margin:2px 0 4px'>Bitcoin is <b>{word[now_k]}</b> its 200-day average now, so these two tables "
                f"use only start days like that. <b>The {cu.get('names', 13)} coins on this page</b>, {cu.get('n', 0):,} start days:</div>", unsafe_allow_html=True)
    st.markdown(_method_rows(cu, M.get("order") or [], labels), unsafe_allow_html=True)
    st.markdown(f"<div style='font-size:.9rem;opacity:.85;margin:10px 0 4px'><b>Bitcoin itself</b>, {bu.get('n', 0):,} start days:</div>", unsafe_allow_html=True)
    st.markdown(_method_rows(bu, M.get("btc_order") or [], labels), unsafe_allow_html=True)
    yrs = cu.get("years") or {}
    top = sorted(yrs, key=lambda y: -yrs[y])[:2]
    st.caption("Every second day since each coin listed is a start day, followed for 12 months. Results are on the money set aside for the name: "
               "money not yet spent counts at face value. Fees are left out. "
               + (f"The start days come from about {M.get('spells')} separate stretches of Bitcoin under its average"
                  + (f", most of them in {' and '.join(sorted(top))}" if under and top else "") + ". " if M.get("spells") else "")
               + "Neighbouring days share most of their 12 months, so this is a handful of market episodes, not thousands of separate tests. "
               "Only coins that still trade today are counted, which flatters every row. "
               + (f"The plan's stop was reached within 12 months in {cu['stop'] * 100:.0f}% of these starts." if cu.get("stop") is not None else ""))
    with st.expander(f"The same tables for the other kind of market: Bitcoin {word[other_k]} its 200-day average"):
        co, bo = (M.get("coins") or {}).get(other_k) or {}, (M.get("btc") or {}).get(other_k) or {}
        st.markdown(f"<div style='font-size:.9rem;opacity:.85;margin:2px 0 4px'><b>The coins</b>, {co.get('n', 0):,} start days:</div>", unsafe_allow_html=True)
        st.markdown(_method_rows(co, M.get("order") or [], labels), unsafe_allow_html=True)
        st.markdown(f"<div style='font-size:.9rem;opacity:.85;margin:10px 0 4px'><b>Bitcoin itself</b>, {bo.get('n', 0):,} start days:</div>", unsafe_allow_html=True)
        st.markdown(_method_rows(bo, M.get("btc_order") or [], labels), unsafe_allow_html=True)

    st.markdown("##### Each name: the range ahead and what followed before")
    rows = []
    for r in names:
        n, L = (ol.get("names") or {}).get(r["tk"]), live[r["tk"]]
        p = L.get("price")
        if not n or p is None:
            continue
        yrs_ = float(n.get("years") or 0)
        new = yrs_ < 2.5
        weak = under if not r.get("stock") else bool(n.get("reg_now"))
        hist = f"{yrs_:.1f} years" + (" · <b>too new</b>" if new else " · short" if yrs_ < 4 else "")
        pair = lambda v, f: ("<span class='mu'>too new to say</span>" if new else
                             f"{'<b>' if weak else ''}{f(v[1])}{'</b>' if weak else ''} <span class='mu'>·</span> {'' if weak else '<b>'}{f(v[0])}{'' if weak else '</b>'}")
        share = lambda x: "—" if x is None else f"{x * 100:.0f}%"
        med = lambda x: "—" if x is None else _pct(x)
        rows.append(
            f"<tr><td><b>{r['tk']}</b> <span class='mu'>{html.escape(r['name'])}</span></td><td class='l'>{hist}</td><td>{lt.fmt(p)}</td>"
            f"<td>{_rng(p * n['b6'][0], p * n['b6'][1])}</td><td>{_rng(p * n['w6'][0], p * n['w6'][1])}</td><td>{_rng(p * n['b12'][0], p * n['b12'][1])}</td>"
            f"<td>{pair([n['med_all'], n['med_reg']], med)}</td><td>{pair(n['t100'], share)}</td><td>{pair(n['k100'], share)}</td></tr>")
    st.markdown(_table([("Name", ""), ("Price history", "l"), ("Price now", ""), ("Half of 6-month outcomes land between", ""), ("8 in 10 land between", ""),
                        ("Half of 12-month outcomes land between", ""), ("12 months later, median: weak market · any day", ""),
                        ("Doubled at some point within 12 months", ""), ("Still doubled at month 12", "")], rows), unsafe_allow_html=True)
    st.caption("The ranges assume no trend at all: they are the spread this name's own volatility produces around the price now, so they say how far it can "
               "travel, not which way. The last three columns are what actually followed: “weak market” counts only days when Bitcoin was under its "
               "200-day average (for a stock: days when the stock itself was 25% or more under its high), “any day” counts every day. The one in bold "
               "is the kind of market the name is in now. A name with under four years of prices has lived through one such market at most; under "
               "two and a half years it is too new for these columns to mean anything. A stock that rose through most of its history (Nvidia and Broadcom "
               "here) shows strong past results for that reason alone.")

    prior = (ol.get("cycle") or {}).get("prior") or []
    if prior:
        st.markdown("##### Bitcoin's cycle clock against the two before it")
        d0 = (ol.get("cycle") or {}).get("day")
        rows = [f"<tr><td class='l'>{html.escape(c['label'])}</td><td>day {c['low_day']}</td><td>{_pct(c['low_dd'])}</td><td>{_pct(c['at'])}</td>"
                f"<td>{_pct(c['off_low'])}</td><td>{_pct_html(c['f180'])}</td><td>{_pct_html(c['f365'])}</td></tr>" for c in prior]
        if cy.get("low_day") is not None:
            rows.append(f"<tr class='tot'><td class='l'>This cycle, now (day {cy['day']})</td><td>day {cy['low_day']} so far</td><td>{_pct(cy['low_from_top'])} so far</td>"
                        f"<td>{_pct(cy['from_top'])}</td><td>{_pct(cy['off_low'])}</td><td class='mu'>not known</td><td class='mu'>not known</td></tr>")
        st.markdown(_table([("Cycle", "l"), ("Its low came on", ""), ("Fall from the top at the low", ""), (f"On day {d0} it stood, from the top", ""),
                            ("Above its low by then", ""), ("The 180 days after that", ""), ("The 365 days after that", "")], rows), unsafe_allow_html=True)
        st.caption(f"Two earlier cycles are all there is, so this is a comparison and not a rule. Both had made their low before day {d0}. This cycle's "
                   "lowest close so far came later and is shallower than either, and a lower one can still come.")


_TABLE_CSS = """
<style>
.lt-wrap{overflow-x:auto}
table.lt{border-collapse:collapse;width:100%;font-size:.88rem;font-variant-numeric:tabular-nums}
table.lt th,table.lt td{padding:8px 10px;text-align:right;border-bottom:1px solid rgba(128,128,128,.22);white-space:nowrap}
table.lt th{font-weight:600;font-size:.74rem;opacity:.7;text-transform:none}
table.lt th:first-child,table.lt td:first-child,table.lt td.l,table.lt th.l{text-align:left}
table.lt td.w{white-space:normal;min-width:190px}
table.lt .mu{opacity:.6}
table.lt tr.tot td{font-weight:700;border-top:2px solid rgba(128,128,128,.4)}
.lt-do{border:1px solid rgba(128,128,128,.25);border-radius:10px;padding:10px 14px;margin:4px 0 10px;font-size:.92rem;line-height:1.65}
.lt-do b{font-weight:700}
</style>
"""


def _table(head: list, rows: list, cls: str = "") -> str:
    th = "".join(f"<th class='{c}'>{h}</th>" for h, c in head)
    body = "".join(rows)
    return f"<div class='lt-wrap'><table class='lt {cls}'><tr>{th}</tr>{body}</table></div>"


def _chart(r: dict, bars: list, state: dict, marks: list, price: float, alloc: float | None):
    """Daily closes with the plan's levels drawn in: the buy zones, the stop, the three sell levels and the
    live "holds above" levels. Log scale so the stop and the furthest sell level both fit."""
    show = bars[-240:]
    base = len(bars) - len(show)
    closes = [b[3] for b in bars]
    xs = [datetime.fromtimestamp(b[0], timezone.utc) for b in show]

    def sma(k):
        return [(sum(closes[base + i - k + 1:base + i + 1]) / k) if base + i - k + 1 >= 0 else None for i in range(len(show))]

    rungs, stop, tps, w = r["rungs"], r["stop"], r["tps"], state["weights"]
    lo, hi = stop * 0.88, max(tps[-1] * 1.07, max(b[3] for b in show) * 1.04)
    fig = go.Figure()
    fig.add_hrect(y0=rungs[-1], y1=rungs[0], fillcolor=C_BUY, opacity=0.10, line_width=0)
    fig.add_hrect(y0=stop, y1=rungs[-1], fillcolor=C_STRONG, opacity=0.24, line_width=0)
    fig.add_trace(go.Scatter(x=xs, y=sma(200), name="200-day average", mode="lines", line=dict(color="#898781", width=1.5),
                             hovertemplate="%{y:.4g}<extra>200-day average</extra>"))
    fig.add_trace(go.Scatter(x=xs, y=sma(50), name="50-day average", mode="lines", line=dict(color="#5f6570", width=1.5),
                             hovertemplate="%{y:.4g}<extra>50-day average</extra>"))
    fig.add_trace(go.Scatter(x=xs, y=[b[3] for b in show], name="Price", mode="lines", line=dict(color=C_PRICE, width=2),
                             hovertemplate="%{y:.4g}<extra>Price</extra>"))
    fig.add_trace(go.Scatter(x=[xs[-1]], y=[price], name="Now", mode="markers", showlegend=False,
                             marker=dict(color=C_PRICE, size=10, line=dict(color="#0b0c10", width=2)),
                             hovertemplate="%{y:.4g}<extra>Now</extra>"))
    labels = []
    for k, rg in enumerate(rungs):
        did = state["filled"][k]
        money = f" · {_usd(w[k] * alloc)}" if alloc else ""
        tail = (f" · buy now at {lt.fmt(price)}{money}" if state.get("fresh") else " · covered by what is in" if state.get("actual") else " · bought") if did else money
        fig.add_hline(y=rg, line=dict(color=C_BUY, width=1.3, dash="dash"))
        labels.append((rg, f"Buy {k + 1} · {lt.fmt(rg)}{tail}"))
    fig.add_hline(y=stop, line=dict(color=C_STOP, width=1.3, dash="dash"))
    labels.append((stop, f"Stop · {lt.fmt(stop)}"))
    for j, tp in enumerate(tps):
        fig.add_hline(y=tp, line=dict(color=C_SELL, width=1.3, dash="dash"))
        labels.append((tp, f"Sell {j + 1} · {lt.fmt(tp)} · {_pct(tp / price - 1)}" + (" · sold" if state["sold"][j] else "")))
    if not state["stopped"]:                       # where an add would trigger if price goes up, and with whose money
        plan_adds = lt.add_plan(r, state, marks)
        for i, m in enumerate(marks[:3]):
            if lo < m["price"] < hi:
                a = plan_adds[i] if i < len(plan_adds) else None
                money = (f" · {_usd(a['share'] * alloc)}" if alloc else "") if a else " · new money only"
                fig.add_hline(y=m["price"], line=dict(color=C_ADD, width=1.3, dash="dot"))
                labels.append((m["price"], f"Add {i + 1} above {lt.fmt(m['price'])} · {m['name'].split(' / ')[0].replace(' average', '')}{money}"))
    plot_h, span = 440 - 10 - 34, math.log(hi) - math.log(lo)
    pos = sorted(((math.log(y) - math.log(lo)) / span * plot_h, y, t) for y, t in labels)
    shift, prev = {}, -1e9
    for px_, y, t in pos:                          # keep right-hand labels at least 14px apart
        at = max(px_, prev + 14)
        shift[(y, t)] = at - px_
        prev = at
    for y, t in labels:
        fig.add_annotation(xref="paper", x=1.005, xanchor="left", yref="y", y=math.log10(y), text=t, showarrow=False,
                           yshift=shift[(y, t)], font=dict(size=11, color="#c3c2b7"), align="left")
    fig.update_layout(template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", height=440,
                      margin=dict(l=52, r=250, t=10, b=34), hovermode="x unified",
                      legend=dict(orientation="h", yanchor="bottom", y=1.0, xanchor="left", x=0, font=dict(size=11)))
    fig.update_yaxes(type="log", range=[math.log10(lo), math.log10(hi)], gridcolor="rgba(128,128,128,.15)", tickfont=dict(size=11))
    fig.update_xaxes(gridcolor="rgba(128,128,128,.08)", tickfont=dict(size=11))
    return fig


def _next_steps(r: dict, state: dict, marks: list, price: float, alloc: float | None) -> str:
    """Plain sentences: the next buy on a dip, the trigger if price rises instead, the sells and the stop."""
    rungs, stop, tps, w = r["rungs"], r["stop"], r["tps"], state["weights"]
    if state["stopped"]:
        return f"<div class='lt-do'><b>The stop at {lt.fmt(stop)} was reached on {_d(state['stop_ts'])}.</b> The plan for this name has ended; nothing further is bought or sold.</div>"
    open_k = [k for k, f in enumerate(state["filled"]) if not f and w[k] > 0]
    amt = lambda k: (f" ({_usd(w[k] * alloc)})" if alloc else "")
    out = []
    if state.get("fresh"):                         # not held yet: the opening buy is at the price now
        now_k = [k for k, f in enumerate(state["filled"]) if f]
        out.append(f"<b>To start this name:</b> buy {' and '.join(str(k + 1) for k in now_k)} at the price now, about <b>{lt.fmt(price)}</b>"
                   + (f" ({_usd(sum(w[k] for k in now_k) * alloc)})" if alloc else "")
                   + ("." if len(now_k) == 1 else ": price is already at or under the lower level, so that money goes in now too."))
    if open_k:
        k = open_k[0]
        if price <= rungs[k]:
            out.append(f"<b>Buy the dip:</b> price is in the buy {k + 1} zone now ({lt.fmt(rungs[k])} or lower){amt(k)}.")
        else:
            out.append(f"<b>Buy the dip:</b> the next buy zone starts at <b>{lt.fmt(rungs[k])}</b>, {_pct(rungs[k] / price - 1)} from here: buy {k + 1}{amt(k)}."
                       + (f" After it, buy {open_k[1] + 1} at {lt.fmt(rungs[open_k[1]])}{amt(open_k[1])}." if len(open_k) > 1 else ""))
        plan_adds = lt.add_plan(r, state, marks)
        if plan_adds:
            bits = [f"<b>add {i + 1}</b> puts in buy {a['k'] + 1}'s money{amt(a['k'])} once price has closed above the "
                    f"<b>{a['name']} at {lt.fmt(a['price'])}</b> ({_pct(a['price'] / price - 1)}) two days running" for i, a in enumerate(plan_adds)]
            out.append("<b>If price goes up instead, when to add:</b> " + "; then ".join(bits)
                       + f". A first close above the highest close of the last {lt.BREAKOUT_DAYS} days also counts as a trigger. "
                       + ("After these every tranche is in." if len(plan_adds) == len(open_k) else "The last tranche then waits for a dip or a new 90-day high."))
        else:
            out.append("<b>If price goes up instead:</b> there is no average or recent high left above the price to hold above; a new 90-day closing high is the trigger.")
    else:
        if state.get("actual"):
            out.append("<b>Nothing left to buy for the amount planned" + (f" ({_usd(alloc)})" if alloc else "") + ":</b> what is already in covers it. "
                       "To keep money for the lower buy levels of this name, give it a larger amount (set your own amount for each name, or choose fewer names).")
        else:
            out.append("<b>Buying is finished:</b> all three tranches are in. If price goes up from here the plan has nothing left to add; an add at the levels on the chart would be new money.")
    sells = [(j, tp) for j, tp in enumerate(tps) if not state["sold"][j]]
    if sells and state["units"] > 0:
        out.append("<b>When to sell:</b> " + ", then ".join(f"{'a third' if j < 2 else 'the rest'} at <b>{lt.fmt(tp)}</b> ({_pct(tp / price - 1)})" for j, tp in sells) + ".")
    out.append(f"<b>Stop:</b> {lt.fmt(stop)} ({_pct(stop / price - 1)}) sells everything and ends the plan for this name.")
    return "<div class='lt-do'>" + "<br>".join(out) + "</div>"


def _returns(r: dict, state: dict, price: float, alloc: float, marks: list) -> str:
    """What each sell level is worth in dollars, three ways: with what is held now, if price rises first and
    the adds trigger on the way, and if every buy fills on a dip first."""
    oc = lt.outcomes(r, state, marks)
    rows = []
    for j, tp in enumerate(r["tps"]):
        rows.append(f"<tr><td class='l'>Sell {j + 1}: {'a third' if j < 2 else 'the rest'}</td><td>{lt.fmt(tp)}</td><td>{_pct(tp / price - 1)}</td>"
                    f"<td>{_gain(oc['now'][j] * alloc, alloc)}</td><td>{_gain(oc['up'][j] * alloc, alloc)}</td><td>{_gain(oc['full'][j] * alloc, alloc)}</td></tr>")
    rows.append(f"<tr><td class='l'>Stop: sell everything</td><td>{lt.fmt(r['stop'])}</td><td>{_pct(r['stop'] / price - 1)}</td>"
                f"<td>{_gain(oc['stop_now'] * alloc, alloc)}</td><td class='mu'>—</td><td>{_gain(oc['stop_full'] * alloc, alloc)}</td></tr>")
    return _table([("If price reaches", "l"), ("Price", ""), ("From now", ""), ("This name is worth, with what is held now", ""),
                   ("If price goes up first and the adds trigger", ""), ("If every buy fills on a dip first", "")], rows)


def _build(by_name: dict, live: dict, pos: dict, picks, targets: dict, w, addup: bool, fresh_mode: bool) -> list:
    """One entry per picked name: its state, the dollars planned for it and its outcomes. A name really held
    comes from the recorded fills; one not held is priced as if started at the price now (when real fills
    are in view) or follows the plan from its plan date as if every order was resting."""
    out = []
    for tk in picks:
        r, L = by_name[tk], live[tk]
        price, alloc = L["price"], float(targets.get(tk) or 0.0)
        x = {"tk": tk, "r": r, "L": L, "ok": False, "alloc": alloc, "p": price}
        if price is not None and alloc > 0:
            if tk in pos:
                stt, alloc = lt.real_state(r, pos[tk], alloc, w)
                tag = "mine"
            elif fresh_mode:
                stt, tag = lt.fresh_state(r, price, w), "if bought now"
            else:
                stt, tag = lt.walk(r, L["since"], w, L["events"], addup), "plan"
            if stt:
                x.update(ok=True, stt=stt, alloc=alloc, tag=tag, oc=lt.outcomes(r, stt, L["marks"]))
        out.append(x)
    return out


def _worth(rows: list, spare: float, fn) -> float:
    """Portfolio worth under one outcome: every name's worth plus the money not assigned to a name."""
    return spare + sum(fn(x) * x["alloc"] for x in rows if x["ok"])


def _two(top: str, sub: str) -> str:
    return f"{top}<br><span class='mu' style='font-size:.78rem'>{sub}</span>"


def _calc_table(rows: list, path: str, total: float, spare: float, realized: dict) -> str:
    """The calculator: one row per name with what is in, what is still to buy and where, the stop, and what
    each sell level is worth; the last row adds the portfolio up against the total."""
    body = []
    t_in = t_place = 0.0
    for x in rows:
        r, tk = x["r"], x["tk"]
        if not x["ok"]:
            body.append(f"<tr><td><b>{tk}</b></td><td colspan='10' class='l mu'>{'price feed unavailable' if x['p'] is None else 'no money assigned'}</td></tr>")
            continue
        stt, alloc, price, oc = x["stt"], x["alloc"], x["p"], x["oc"]
        fresh = bool(stt.get("fresh"))
        units, in_usd = stt["units"] * alloc, stt["spent"] * alloc
        val = lt.value(stt, price) * alloc
        buys = lt.to_place(r, stt, price)
        place = sum(b["share"] for b in buys) * alloc
        t_place += place
        if not fresh:
            t_in += in_usd
        sig = lt.signal(r, None if x["tag"] == "mine" else stt, price, x["L"]["fresh"])
        c_in = "<span class='mu'>not held</span>" if fresh else _two(_usd(in_usd), f"{units:,.4g} units at {lt.fmt(stt['avg_cost'])}")
        c_now = "<span class='mu'>—</span>" if fresh else _two(_usd(units * price), f"{_usd(val - alloc)} {_pct_html((val - alloc) / in_usd if in_usd else 0, 1)}")
        c_buy = "<br>".join(f"Buy {b['k'] + 1} {'now ' if b['now'] else ''}at {lt.fmt(b['price'])}: <b>{_usd(b['share'] * alloc)}</b>" for b in buys) \
            or ("<span class='mu'>stop reached</span>" if stt.get("stopped") else "<span class='mu'>all in</span>")
        stop_v = oc["stop_full"] * alloc
        sells = "".join(
            f"<td>{_two(lt.fmt(tp) + ' <span class=mu>' + _pct(tp / price - 1) + '</span>', _usd(oc[path][j] * alloc) + ' ' + _pct_html(oc[path][j] - 1))}</td>"
            for j, tp in enumerate(r["tps"]))
        body.append(
            f"<tr><td>{_two('<b>' + tk + '</b> ' + html.escape(r['name']), x['tag'])}</td><td class='l'>{_chip(sig)}</td>"
            f"<td>{_two(_usd(alloc), f'{alloc / total * 100:.0f}% of the total' if total else '')}</td><td>{c_in}</td><td>{c_now}</td>"
            f"<td class='l'>{c_buy}</td><td>{lt.fmt(lt.avg_if_filled(r, stt))}</td>"
            f"<td>{_two(lt.fmt(r['stop']) + ' <span class=mu>' + _pct(r['stop'] / price - 1) + '</span>', _usd(stop_v - alloc) + ' ' + _pct_html(oc['stop_full'] - 1))}</td>{sells}</tr>")
    for tk, v in realized.items():
        body.append(f"<tr><td>{_two('<b>' + tk + '</b>', 'sold out')}</td><td colspan='3' class='l mu'>finished holding, result counted in the total</td>"
                    f"<td>{_usd(v)}</td><td colspan='6'></td></tr>")
    if abs(spare) >= 1:
        body.append(f"<tr><td colspan='2' class='l mu'>{'Not assigned to a name' if spare > 0 else 'Assigned beyond the total'}</td><td>{_usd(abs(spare))}</td><td colspan='8'></td></tr>")
    ok = [x for x in rows if x["ok"]]
    if ok and total:
        now_w = _worth(ok, spare, lambda x: lt.value(x["stt"], x["p"]))
        stop_w = _worth(ok, spare, lambda x: x["oc"]["stop_full"])
        sells = "".join(f"<td>{_two(_usd(v), _usd(v - total) + ' ' + _pct_html(v / total - 1))}</td>"
                        for v in (_worth(ok, spare, lambda x, j=j: x["oc"][path][j]) for j in range(3)))
        body.append(f"<tr class='tot'><td>Whole portfolio</td><td></td><td>{_usd(total)}</td><td>{_usd(t_in)}</td>"
                    f"<td>{_two(_usd(now_w), _usd(now_w - total) + ' ' + _pct_html(now_w / total - 1, 1))}</td>"
                    f"<td class='l'>Still to place: {_usd(t_place)}</td><td></td>"
                    f"<td>{_two('every stop', _usd(stop_w - total) + ' ' + _pct_html(stop_w / total - 1))}</td>{sells}</tr>")
    return _table([("Name", ""), ("Plan signal", "l"), ("Planned", ""), ("In so far", ""), ("Worth now · result", ""), ("Buys still to make", "l"),
                   ("Average price if all fill", ""), ("Stop · result if hit after every buy", ""), ("Sell 1 (a third) · worth then", ""),
                   ("Sell 2 (a third) · worth then", ""), ("Sell 3 (the rest) · worth then", "")], body)


def _roi_grid(rows: list, total: float, spare: float) -> str:
    """Combined result of the whole portfolio at each stage, on the three paths, against the total."""
    ok = [x for x in rows if x["ok"]]
    cell = lambda v: _gain(v, total)
    now_w = _worth(ok, spare, lambda x: lt.value(x["stt"], x["p"]))
    body = [f"<tr><td class='l'>Today: everything at the prices now</td><td>{cell(now_w)}</td><td class='mu'>—</td><td class='mu'>—</td></tr>",
            f"<tr><td class='l'>Every stop is hit</td><td>{cell(_worth(ok, spare, lambda x: x['oc']['stop_now']))}</td><td class='mu'>—</td>"
            f"<td>{cell(_worth(ok, spare, lambda x: x['oc']['stop_full']))}</td></tr>"]
    for j, nm in enumerate(("Sell 1 is reached on every name (1.5× its plan price)", "Sell 2 is reached on every name (2×)", "Sell 3 is reached on every name (3×): everything sold")):
        body.append(f"<tr><td class='l'>{nm}</td>" + "".join(f"<td>{cell(_worth(ok, spare, lambda x, j=j, k=k: x['oc'][k][j]))}</td>" for k in lt.PATHS) + "</tr>")
    return _table([("If", "l")] + [(v, "") for v in lt.PATHS.values()], body)


def _orders(rows: list, path: str) -> str:
    """Every order with its numbers: money and units for each buy, units and proceeds for each sell."""
    body = []
    for x in rows:
        if not x["ok"]:
            continue
        r, tk, stt, alloc, price, oc = x["r"], x["tk"], x["stt"], x["alloc"], x["p"], x["oc"]
        nm = f"<td><b>{tk}</b></td>"
        if not stt.get("fresh") and stt["spent"] > 0:
            body.append(f"<tr>{nm}<td class='l'>Bought so far</td><td>{lt.fmt(stt['avg_cost'])}</td><td>{_pct(stt['avg_cost'] / price - 1) if stt['avg_cost'] else '—'}</td>"
                        f"<td>{_usd(stt['spent'] * alloc)}</td><td>{stt['spent'] * alloc / stt['avg_cost']:,.4g}</td><td class='l'>{'recorded buys, average price' if x['tag'] == 'mine' else 'the plan’s buys so far, as if resting'}</td></tr>")
        for b in lt.to_place(r, stt, price):
            usd = b["share"] * alloc
            body.append(f"<tr>{nm}<td class='l'>Buy {b['k'] + 1}</td><td>{lt.fmt(b['price'])}</td><td>{_pct(b['price'] / price - 1)}</td><td>{_usd(usd)}</td>"
                        f"<td>{usd / b['price']:,.4g}</td><td class='l'>{'at the price now' if b['now'] else 'waiting for the dip'}</td></tr>")
        for j, tp in enumerate(r["tps"]):
            u = oc["sells"][path][j] * alloc
            stat = "sold" if stt["sold"][j] else "waiting"
            body.append(f"<tr>{nm}<td class='l'>Sell {j + 1} ({'a third' if j < 2 else 'the rest'})</td><td>{lt.fmt(tp)}</td><td>{_pct(tp / price - 1)}</td>"
                        f"<td>{_usd(u * tp) if u else '—'}</td><td>{f'{u:,.4g}' if u else '—'}</td><td class='l'>{stat}</td></tr>")
        us = (oc["units_full"] if path == "full" else stt["units"]) * alloc
        body.append(f"<tr>{nm}<td class='l'>Stop-loss (sell everything)</td><td>{lt.fmt(r['stop'])}</td><td>{_pct(r['stop'] / price - 1)}</td>"
                    f"<td>{_usd(us * r['stop'])}</td><td>{us:,.4g}</td><td class='l'>{'reached' if stt['stopped'] else 'waiting'}</td></tr>")
    return _table([("Name", ""), ("Order", "l"), ("Price", ""), ("From the price now", ""), ("Money", ""), ("Units", ""), ("Status", "l")], body)


# ─────────────────────────── the 30 to 50 day window (user 2026-12-30) ───────────────────────────
_UPDATES = """
**Every five minutes**, while the page is open: the prices, the plan signals, the indicators and the candle reads, the
market strip, Fear & Greed and the Telegram bells. The page reloads itself.

**Once a day**, about 20 minutes after the 00:00 UTC close (05:20 in Pakistan): the research workbook in the Long Term
section, with its charts, odds and fundamentals.

**Every 40 days**: the short-term window fixes its new levels from that day's close, by itself.

**Fixed until they are frozen again**: the 12-month plan's levels (a plan whose levels moved every day would not be a
plan) and the history tables (one more day changes them by a hair). The workbook's hand-written notes carry the date
they were read on.
"""


def _head(title: str, other: str, lead: str) -> None:
    """The section's title, and one line that links to its sister section. An old ?view= in the link is dropped."""
    st.markdown(_TABLE_CSS, unsafe_allow_html=True)
    st.markdown(f"<div style='font-size:1.9rem;font-weight:800;letter-spacing:-.02em;line-height:1.15'>{html.escape(title)}</div>", unsafe_allow_html=True)
    st.markdown(f"<div style='opacity:.75;font-size:.85rem;margin:2px 0 8px'>{html.escape(lead)} <a href='?section={quote(other)}' target='_self'>"
                f"{html.escape(other)}</a> on the left menu.</div>", unsafe_allow_html=True)
    try:
        if "view" in st.query_params:
            del st.query_params["view"]
    except Exception:
        pass


def _foot() -> None:
    """When the page was drawn, and the script that reloads it: both sections update themselves."""
    st.caption(f"Updated {datetime.now(timezone.utc):%H:%M:%S} UTC · reloads itself every {REFRESH_S // 60} minutes while this tab is open.")
    components.html(
        "<script>(function(){var P=window.parent||window;if(!P.__ltReload){P.__ltReload=1;setTimeout(function(){"
        "try{P.location.reload();}catch(e){}}," + str(REFRESH_S * 1000) + ");}})();</script>", height=0)
BELL_DAYS = 7
BELL_STREAM = "tg_bell"                  # the worker's record of every entry bell that rang on Telegram (tg_roster.BELL)

_MONTH_METHOD = """
**The window** is 40 days, the middle of 30 to 50. Its levels are worked out once, from the close of {anchor}, and stay
fixed until the window ends on {end}. The next window then fixes itself at that day's close, with no new file and no deploy.

**Buy 1** is half of the name's money at the window's first price: the close of {anchor}. **Buy 2** is the other half,
half-way between buy 1 and the stop. If that dip does not come, half the money stays in cash. Buy 2 waits for the whole
window, also after the first half was sold higher. Once both halves were bought and sell 2 sold the rest, the name
reads SOLD OUT and its window has ended.

**The stop** is the dip that a price with this name's own daily moves, and no trend, reaches in about 45 of 100
40-day windows, and never further than 20% under buy 1. It sells everything and ends the window for that name. Until
30 Dec 2026 it sat at the dip reached in about one of seven windows, 21% to 50% under buy 1 on this list. On the same
past windows the closer stop gave about the same average result, was reached far more often and lost less each time:
the table "The stop: how far, how often" in the history part has the numbers.

**The plan signal** answers one question: is this a time to start the plan for this name? It reads two things about
the market and one about the name. The market reads are Bitcoin's: (1) its price is at or above the average of its
last 20 daily closes; (2) its change over 30 days is not worse than −5%. The name's own read: it is falling hard when
it is more than 10% under its own 20-day average, or down more than 25% in 30 daily candles.
STRONG BUY: both market reads say go, the name is not falling hard, and the price is at its buy level (at or under
buy 1, or within 2% above it). BUY: the same with one of the two market reads. HOLD: do not start now, because no
market read says go, or the name is falling hard, or the price is above its buy level, where the stop would be
further away than the plan says. The market reads are Bitcoin's, so they do not apply to the three stocks: a stock
reads BUY at its buy level unless it is falling hard. SELL at sell 1, STRONG SELL at sell 2, STOP HIT and SOLD OUT
are the plan's own levels.

**What the signal rests on.** The reads were found on 30 Dec 2026 by replaying every past 40-day window of the coins
on this list. STRONG BUY days did better than HOLD days in both halves of the dates, in weak and in strong markets
(in one of those four cells by a few points only), and the market reads still sorted with averages of 10 to 50 days.
They were chosen by looking back, they have no forward record yet, and the best level is far from a sure thing: the
table "What each signal level did before" has every number. A signal is the rule's read, not advice and not a forecast.

**Sell 1** sells half of what is held at the rise reached in about one of two windows. **Sell 2** sells the rest at the
rise reached in about one of four. What is still held when the window ends is counted at its price that day.

**The candle reads.** The 20-day structure compares the last ten daily candles with the ten before: a higher high and
a higher low is RISING, a lower high and a lower low is FALLING. The 4h swing is the desk's own frame: the last 30
four-hour candles (five days), the candles its stop rule reads. Its low and high are the lowest low and the highest
high of those candles.

**The bells** are the entry bells that rang on Telegram for the name in the last seven days, longs and shorts, with
the last one named: its side, its stream and how long ago it rang.

**Bitcoin against its 30-day low** is one read of the market on the day the window is fixed: Bitcoin's close against
its lowest close of the 30 days up to it. The history shows what the coins' windows did from each kind of day. It is
the same for every name.
"""


@st.cache_data(ttl=REFRESH_S, show_spinner=False)
def _h4(sym: str) -> list:
    """4-hour bars as (ts, high, low, close), oldest first; the last one is still in progress. [] on failure."""
    try:
        df = binance_client.get_klines(sym, "4h", limit=45)
        if df is None or not len(df):
            return []
        return [(pd.Timestamp(i).timestamp(), float(h), float(l), float(c)) for i, h, l, c in zip(df.index, df["high"], df["low"], df["close"])]
    except Exception:
        return []


@st.cache_data(ttl=REFRESH_S, show_spinner=False)
def _bells(syms: tuple, days: int = BELL_DAYS):
    """Entry bells that rang on Telegram for these symbols in the last `days` days, from the worker's own record:
    {symbol: {"LONG": n, "SHORT": n, "last": ts, "last_side": side, "last_bell": the bell's name}}.
    None when that record cannot be read."""
    try:
        import worker_store
        rows = worker_store._rows("SELECT ts,symbol,side,tier FROM signals WHERE stream=? AND ts>=? ORDER BY ts",
                                  (BELL_STREAM, time.time() - float(days) * 86400.0))
    except Exception:
        return None
    try:                                         # the bells' own names, as the phone shows them
        import tg_roster
        label = dict(tg_roster.LABEL)
    except Exception:
        label = {}
    out = {}
    for r in rows:
        if r.get("symbol") in syms and r.get("side") in ("LONG", "SHORT"):
            d = out.setdefault(r["symbol"], {"LONG": 0, "SHORT": 0, "last": None, "last_side": None, "last_bell": ""})
            d[r["side"]] += 1
            k = str(r.get("tier") or "")
            d["last"], d["last_side"], d["last_bell"] = r["ts"], r["side"], (label.get(k) or k.replace("_", " "))
    return out


def _ago(ts, now) -> str:
    """How long ago, in the words the page uses: 40m, 6h, 3d."""
    m = max(0.0, float(now) - float(ts)) / 60.0
    return f"{m:.0f}m" if m < 60 else f"{m / 60:.0f}h" if m < 2880 else f"{m / 1440:.0f}d"


def _dy(ts) -> str:
    return datetime.fromtimestamp(float(ts), timezone.utc).strftime("%d %b %Y").lstrip("0") if ts else ""


def _shr(v) -> str:
    """A share of cases (0.56 -> 56%): no sign, unlike a result."""
    return "—" if v is None else f"{float(v) * 100:.0f}%"


def _key_chip(table: dict, key) -> str:
    if key not in table:
        return "<span class='mu'>—</span>"
    lab, bg, fg, _ = table[key]
    return _chip({"label": lab, "bg": bg, "fg": fg})


def _month_rows(block: dict, order: list, labels: dict) -> str:
    rows = []
    for k in order:
        d = (block.get("rows") or {}).get(k) or {}
        if not d.get("n"):
            continue
        rows.append(f"<tr><td class='w'>{html.escape(labels.get(k, k))}</td><td>{_pct_html(d.get('med'))}</td><td>{_pct_html(d.get('mean'))}</td>"
                    f"<td>{_pct(d.get('p25'))} to {_pct(d.get('p75'))}</td><td>{_shr(d.get('up'))}</td><td>{_shr(d.get('loss20'))}</td>"
                    f"<td>{_shr(d.get('gain20'))}</td></tr>")
    return _table([("Way of entering, result after 40 days", "l"), ("Median", ""), ("Average", ""), ("Middle half of results", ""),
                   ("Ended in profit", ""), ("Lost 20% or more", ""), ("Gained 20% or more", "")], rows)


def _month_sample(block: dict, mo: dict, under: bool, what: str) -> str:
    per = block.get("periods") or (mo.get("periods") or {}).get("under_periods" if under else "above_periods")   # this table's own start days
    reach = block.get("reach") or {}
    return (f"{block.get('n', 0):,} start days of {what}, {block.get('from', '')} to {block.get('to', '')}. The start days overlap: they come from about "
            f"{per} separate 40-day periods of this kind of market, so read the table as a handful of episodes, not thousands of tests. Only names "
            f"that still trade are counted, and fees are left out. Over those start days buy 2 was reached in {_shr(reach.get('hit2'))} of windows, "
            f"the stop in {_shr(reach.get('stopped'))}, sell 1 in {_shr(reach.get('sell1'))} and sell 2 in {_shr(reach.get('sell2'))}. "
            "Unspent money counts as cash at 0%.")


_VERDICT = {"above": "steadily better", "below": "steadily worse", "mixed": "no steady difference", "thin": "too few to say"}
_LOW_VERDICT = {"above": "By this page's own rule that is steadily better than every start day: two points or more in the average and in the share, "
                         "in both halves of the dates.",
                "below": "By this page's own rule that is steadily worse than every start day: two points or more in the average and in the share, "
                         "in both halves of the dates.",
                "mixed": "By this page's own rule that is not a steady difference: the gap to every start day did not reach two points in the "
                         "average and in the share in both halves of the dates.",
                "thin": "There are too few such start days to say more."}
_READ_NAMES = {"trend": ("Trend", {k: lt.TRENDS[k][0].capitalize() for k in lt.TREND_ORDER}),
               "structure": ("20-day structure", {"RISING": "Rising", "SIDEWAYS": "Sideways", "FALLING": "Falling"}),
               "high20": ("Closed at a 20-day high", {"True": "Yes", "False": "No"})}


def _reads_table(X: dict) -> str:
    """The 40 days after each daily read, beside every start day, whole and by half of the dates."""
    any_ = X.get("any") or {}
    hv, hu = any_.get("halves") or [None, None], any_.get("halves_up") or [None, None]
    cell = lambda a, b: f"{_pct(a)} · {_shr(b)}"
    rows = [f"<tr class='tot'><td class='l'>Every start day</td><td class='l'></td><td>{any_.get('n', 0):,}</td><td>{_pct_html(any_.get('med'))}</td>"
            f"<td>{_pct_html(any_.get('mean'))}</td><td>{_shr(any_.get('up'))}</td><td>{cell(hv[0], hu[0])}</td><td>{cell(hv[1], hu[1])}</td>"
            f"<td class='l mu'>the line to beat</td></tr>"]
    for grp in ("trend", "structure", "high20"):
        title, names = _READ_NAMES[grp]
        for k, lab in names.items():
            d = (X.get(grp) or {}).get(k) or {}
            if not d.get("n"):
                continue
            a, b = d.get("halves") or [None, None], d.get("halves_up") or [None, None]
            v = d.get("verdict")
            col = "#34c26b" if v == "above" else "#ff6b6b" if v == "below" else "inherit"
            rows.append(f"<tr><td class='l'>{title}</td><td class='l'>{lab}</td><td>{d['n']:,}</td><td>{_pct_html(d.get('med'))}</td>"
                        f"<td>{_pct_html(d.get('mean'))}</td><td>{_shr(d.get('up'))}</td><td>{cell(a[0], b[0])}</td><td>{cell(a[1], b[1])}</td>"
                        f"<td class='l' style='color:{col}'>{_VERDICT.get(v, '—')}</td></tr>")
    return _table([("Read on the start day", "l"), ("Value", "l"), ("Start days", ""), ("Median after 40 days", ""), ("Average", ""), ("Ended up", ""),
                   ("Earlier half: average · ended up", ""), ("Later half: average · ended up", ""), ("Against every start day", "l")], rows)


def _month_signal_legend() -> str:
    """The window's plan signals with their meanings on one line: under the read table and under the plan table."""
    leg = " &nbsp; ".join(f"{_key_chip(lt.MONTH_SIGNALS, k)} <span style='opacity:.75;font-size:.8rem'>{lt.MONTH_SIGNALS[k][3]}</span>"
                          for k in lt.MONTH_SIGNAL_ORDER)
    return f"<div style='margin:8px 0 2px;line-height:2.1'>{leg}</div>"


_WHY = {"DONE": "both halves were bought and sold: the window has ended", "STOP": "the stop was reached", "NOPRICE": "no price",
        "SELL2": "the price is at sell 2", "SELL1": "the price is at sell 1", "NOREAD": "a read is unavailable",
        "STOCK": "at its buy level and not falling hard (a stock: the market reads do not apply)",
        "MKT2": "at its buy level, both market reads say go", "MKT1": "at its buy level, one of two market reads says go",
        "MKT0": "at its buy level, but no market read says go"}


def _month_why(L: dict) -> str:
    """The reason beside a name's signal, in words (longterm.month_why)."""
    lv, k, p, f = L.get("lv"), L.get("why"), L.get("price"), L.get("fall") or {}
    if not lv or not k or p is None:
        return "—"
    if k == "ABOVE":
        return (f"price {(p / lv['rungs'][0] - 1) * 100:.1f}% above buy 1 ({lt.fmt(lv['rungs'][0])}): "
                f"from here the stop is {_mag(1 - lv['stop'] / p)} away")
    if k == "FALLING":
        bits = ([f"{_mag(f['gap20'])} under its 20-day average"] if f.get("gap20") is not None and f["gap20"] < lt.MONTH_FALL_AVG else []) \
            + ([f"down {_mag(f['ret30'])} in 30 days"] if f.get("ret30") is not None and f["ret30"] < lt.MONTH_FALL_MIN else [])
        return "falling hard: " + " and ".join(bits)
    return _WHY.get(k, "—")


def _signal_table(SB: dict, keys) -> str:
    """What the plan did from start days of each analysis level, beside every start day."""
    rows = []
    for k in ("any", *keys):
        d = SB.get(k) or {}
        if not d.get("n"):
            continue
        pl, hu, yrs = d.get("plan") or {}, d.get("halves_up") or [None, None], d.get("years")
        lab = "Every start day" if k == "any" else _key_chip(lt.MONTH_SIGNALS, k)
        last = ("the line to beat" if k == "any" else "—" if not yrs or not yrs[1] else f"better in {yrs[0]} of {yrs[1]} years")
        cls = " class='tot'" if k == "any" else ""
        rows.append(f"<tr{cls}><td class='l'>{lab}</td><td>{_shr(d.get('share'))}</td><td>{d.get('periods', 0)}</td>"
                    f"<td>{_shr(pl.get('up'))}</td><td>{_pct_html(pl.get('mean'))}</td><td>{_pct_html(pl.get('med'))}</td><td>{_shr(d.get('stopped'))}</td>"
                    f"<td>{_shr(d.get('sell1'))}</td><td>{_pct(d.get('p10'))}</td><td>{_shr(hu[0])} · {_shr(hu[1])}</td><td class='l mu'>{last}</td></tr>")
    return _table([("Read on the start day", "l"), ("Share of start days", ""), ("Separate 40-day periods", ""), ("This plan: ended in profit", ""),
                   ("Average", ""), ("Median", ""), ("Stop reached", ""), ("Sell 1 reached", ""), ("One window in ten did worse than", ""),
                   ("In profit: earlier half · later half", ""), ("Against HOLD, year by year", "l")], rows)


def _stops_table(TB: dict, order: list, labels: dict) -> str:
    """The same windows with the stop at four distances."""
    rows = []
    for k in order:
        d = TB.get(k) or {}
        if not d.get("n"):
            continue
        cls = " class='tot'" if k == "plan" else ""
        rows.append(f"<tr{cls}><td class='w'>{html.escape(labels.get(k, k))}</td><td>{_pct(-d['dist']) if d.get('dist') is not None else '—'}</td>"
                    f"<td>{_shr(d.get('stopped'))}</td><td>{_shr(d.get('up'))}</td><td>{_pct_html(d.get('mean'))}</td><td>{_pct_html(d.get('med'))}</td>"
                    f"<td>{_pct(d.get('p10'))}</td><td>{_pct(d.get('p90'))}</td></tr>")
    return _table([("Where the stop sits", "l"), ("Stop under buy 1, median", ""), ("Stop reached", ""), ("Ended in profit", ""), ("Average", ""),
                   ("Median", ""), ("One window in ten did worse than", ""), ("One in ten did better than", "")], rows)


def _low_table(LB: dict, cur_key) -> str:
    """The coins' windows by where Bitcoin stood against its own 30-day low on the start day: the plan and all in on
    day one, whole and by half of the dates. cur_key: the row this window started in."""
    hv = lambda d, k: " · ".join(_shr(x) for x in (d.get(k) or [None, None]))
    rows = []
    for k, lab in (("any", "Every start day"), *((q, "Bitcoin " + lt.MONTH_LOW[q]) for q in lt.MONTH_LOW_ORDER)):
        d = LB.get(k) or {}
        if not d.get("n"):
            continue
        pl, al = d.get("plan") or {}, d.get("lump") or {}
        v = d.get("verdict_plan")
        col = "#34c26b" if v == "above" else "#ff6b6b" if v == "below" else "inherit"
        cls = " class='tot'" if k == "any" else ""
        tag = " <span class='mu'>· this window</span>" if k == cur_key else ""
        last = "<td class='l mu'>the line to beat</td>" if k == "any" else f"<td class='l' style='color:{col}'>{_VERDICT.get(v, '—')}</td>"
        rows.append(f"<tr{cls}><td class='l'>{lab}{tag}</td><td>{d['n']:,}</td><td>{d.get('periods', 0)}</td>"
                    f"<td>{_pct_html(pl.get('med'))}</td><td>{_pct_html(pl.get('mean'))}</td><td>{_shr(pl.get('up'))}</td><td>{hv(d, 'plan_halves_up')}</td>"
                    f"<td>{_pct_html(al.get('med'))}</td><td>{_pct_html(al.get('mean'))}</td><td>{_shr(al.get('up'))}</td><td>{hv(d, 'lump_halves_up')}</td>"
                    f"{last}</tr>")
    return _table([("Bitcoin on the start day", "l"), ("Start days", ""), ("Separate 40-day periods", ""), ("This plan: median", ""), ("Average", ""),
                   ("Ended in profit", ""), ("Earlier half · later half", ""), ("All in on day one: median", ""), ("Average", ""),
                   ("Ended in profit", ""), ("Earlier half · later half", ""), ("This plan against every start day", "l")], rows)


def _month_view(plan: dict, names: list, load_fear_greed, now: float) -> None:
    """The 30 to 50 day window: the same names on a 40-day, two-buy plan that anchors itself, with each name's
    candle reads, the bells that rang for it, and what 40-day windows did before."""
    win = lt.month_window(now)
    mo = lt.load_month()
    left = lt.MONTH_DAYS - win["day"] + 1
    last_day = win["end"] - 86400
    st.markdown(
        f"<div style='opacity:.7;font-size:.9rem;margin:2px 0 10px'>{len(names)} names, one 40-day window each: two buys, a stop and two sells, "
        f"fixed at the close of {_dy(win['anchor'])}. Day {win['day']} of {lt.MONTH_DAYS}; your 30 to 50 day range runs from {_dy(win['lo'])} to "
        f"{_dy(win['hi'])}. The next window fixes itself at the close of {_dy(last_day)}. Prices and reads refresh every five minutes.</div>",
        unsafe_allow_html=True)
    st.info("This page tracks a plan; it does not give advice. Strong buy, buy and hold say whether the plan's reads of the market and of the name "
            "support starting now; sell, strong sell and stop say where the price is against the window's levels. Nothing here is a "
            "forecast: the ranges and the tables are what prices did before, and the choice of names and amounts is yours.", icon="ℹ️")
    with st.expander("How the window works: the method"):
        st.markdown(_MONTH_METHOD.format(anchor=_dy(win["anchor"]), end=_dy(last_day)))
    with st.expander("What updates by itself, and how often"):
        st.markdown(_UPDATES)

    # ── every name: price, daily history, the window's levels and state, the candle reads ──
    bells = _bells(tuple(r["sym"] for r in names))
    btc_bars = _daily("BTCUSDT", 1000)
    mk = lt.month_market([b[3] for b in btc_bars])          # the two market reads behind BUY and HOLD: Bitcoin's, the same for every coin
    live = {}
    for r in names:
        stock = bool(r.get("stock"))
        full = _daily(r["sym"], 500, not stock)
        if not full:
            live[r["tk"]] = {"price": None}
            continue
        hist = _history(r, full)
        price = full[-1][3]
        closes = [b[3] for b in hist]
        n7 = 5 if stock else 7
        lv = lt.month_levels(hist, win, stock)
        since = [b for b in full if b[0] >= win["start"]]
        state = lt.month_walk(lv, since) if lv else None
        b4 = _h4(r["sym"])
        fall = lt.month_falling(closes + [price])              # the name's own read, on its completed closes and the price now
        read = lt.month_read(mk.get("n"), fall.get("hard"), stock)
        live[r["tk"]] = {"price": price, "ind": lt.indicators(hist, price, stock), "lv": lv, "state": state, "fall": fall, "read": read,
                         "sig": lt.month_signal(lv, state, price, read) if lv else None,
                         "why": lt.month_why(lv, state, price, mk.get("n"), fall.get("hard"), stock) if lv else None,
                         "r7": (price / closes[-n7] - 1.0) if len(closes) >= n7 else None,
                         "day20": lt.swing_read(hist, price, 20), "high20": lt.closing_high(closes, 20),
                         "h4": lt.swing_read(b4[:-1], price, 30) if b4 else {},
                         "bells": None if bells is None else bells.get(r["sym"], {"LONG": 0, "SHORT": 0, "last": None})}

    # ── the market for this window ──
    st.markdown("#### The market for this window")
    br = lt.btc_read([b[3] for b in btc_bars], plan, now)
    under = br["vs200"] is not None and br["vs200"] < 0
    side = lambda v: "above" if v > 0 else "below"
    fg = None
    if load_fear_greed is not None:
        try:
            fg = load_fear_greed()
        except Exception:
            fg = None
    ok = [t for t in live if live[t].get("price") is not None]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Bitcoin", f"${br['price']:,.0f}" if br["price"] else "unavailable")
    c2.metric("Bitcoin against its 50-day average", (f"{_pct(br['vs50'])} · {side(br['vs50'])}") if br.get("vs50") is not None else "unavailable")
    c3.metric("Bitcoin against its 200-day average", (f"{_pct(br['vs200'])} · {side(br['vs200'])}") if br["vs200"] is not None else "unavailable")
    c4.metric("Fear & Greed", f"{fg['value']} · {fg['label']}" if fg else "unavailable")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Day of the window", f"{win['day']} of {lt.MONTH_DAYS}", delta=f"{left} days left", delta_color="off")
    c2.metric("Names in a rising 20-day structure", f"{sum(1 for t in ok if (live[t].get('day20') or {}).get('key') == 'RISING')} of {len(ok)}" if ok else "unavailable")
    c3.metric("Names above their 50-day average", f"{sum(1 for t in ok if v_gt((live[t].get('ind') or {}).get('vs50')))} of {len(ok)}" if ok else "unavailable")
    if bells is None:
        c4.metric(f"Telegram bells here, {BELL_DAYS} days", "unavailable")
    else:
        nlg, nsh = sum(v["LONG"] for v in bells.values()), sum(v["SHORT"] for v in bells.values())
        c4.metric(f"Telegram bells here, {BELL_DAYS} days", f"{nlg + nsh}", delta=f"{nlg} long · {nsh} short", delta_color="off")
    kind = "under" if under else "above"
    bt = (((mo.get("names") or {}).get("BTC") or {}).get(kind) or {}).get("f40") or {}
    cn = ((((mo.get("methods") or {}).get("coins") or {}).get(kind) or {}).get("rows") or {}).get("lump") or {}
    if bt.get("n") and cn.get("n") and br["vs200"] is not None:
        st.markdown(
            f"<div class='lt-do'>Bitcoin is <b>{_mag(br['vs200'])} {'under' if under else 'above'}</b> its 200-day average. From days like that, 40 days "
            f"later Bitcoin was higher <b>{_shr(bt['up'])}</b> of the time, with a median of {_pct(bt['med'])} and half of the results between "
            f"{_pct(bt['p25'])} and {_pct(bt['p75'])}. The coins on this page, bought on such a day and held 40 days: median <b>{_pct(cn['med'])}</b>, "
            f"higher {_shr(cn['up'])} of the time, half of the results between {_pct(cn['p25'])} and {_pct(cn['p75'])}. A wide spread around "
            f"very little: that is why the window buys in two parts and carries a stop.</div>", unsafe_allow_html=True)
    # Bitcoin against its own 30-day low on the day the window was fixed, and what the coins' windows did from such a day
    bl = lt.month_btc_low(btc_bars, win)
    LB = ((mo.get("btc_low") or {}).get("coins") or {}).get(kind) or {}
    cur, anyd = LB.get(bl.get("key") or "") or {}, LB.get("any") or {}
    if bl.get("gap") is not None and (cur.get("plan") or {}).get("n") and (anyd.get("plan") or {}).get("n"):
        where = "at its lowest close of the last 30 days" if bl["gap"] < 0.005 else f"{_mag(bl['gap'])} above its lowest close of the last 30 days"
        nowt = "" if bl.get("now") is None else (" (the price now is at that low)" if bl["now"] < 0.005
                                                 else f" (the price now: {_mag(bl['now'])} above its 30-day low)")
        st.markdown(
            f"<div class='lt-do'>On the day this window was fixed, Bitcoin closed <b>{where}</b>{nowt}. The coins on this page, in windows that "
            f"started with Bitcoin {lt.MONTH_LOW[bl['key']]} and {'under' if under else 'above'} its 200-day average: this plan ended in profit "
            f"<b>{_shr(cur['plan'].get('up'))}</b> of the time and all in on day one {_shr(cur['lump'].get('up'))}, against "
            f"{_shr(anyd['plan'].get('up'))} and {_shr(anyd['lump'].get('up'))} from every start day. {_LOW_VERDICT.get(cur.get('verdict_plan'), '')} "
            f"About {cur.get('periods', 0)} separate 40-day periods stand behind it. It is one read of the market, the same for every name: it ranks "
            f"no name and forecasts nothing.</div>", unsafe_allow_html=True)

    # the two market reads behind BUY and HOLD, and what the plan did from start days with as many of them true
    SG = (mo.get("signal") or {}).get("coins") or {}
    if mk.get("n") is not None:
        lvl = lt.month_read(mk["n"], False)
        go = lambda ok: "<b style='color:#34c26b'>go</b>" if ok else "<b style='color:#ff6b6b'>wait</b>"
        says = (f"a coin that is at its buy level and not falling hard reads {_key_chip(lt.MONTH_SIGNALS, lvl)}" if lvl != "HOLD"
                else f"every coin reads {_key_chip(lt.MONTH_SIGNALS, 'HOLD')}: the rule says do not start now")
        txt = (f"<b>The market read: {mk['n']} of 2.</b> Bitcoin is {_mag(mk['gap20'])} {'above' if mk['gap20'] >= 0 else 'under'} the average of its "
               f"last {lt.MONTH_MKT_AVG} daily closes: {go(mk['above'])}. Its change over {lt.MONTH_MKT_LOOK} days is {_pct(mk['ret30'])}: {go(mk['steady'])} "
               f"(the line is {_pct(lt.MONTH_MKT_MIN)}). With {mk['n']} of 2, {says}.")
        rec, anyr = (SG.get("all") or {}).get(lvl) or {}, (SG.get("all") or {}).get("any") or {}
        if (rec.get("plan") or {}).get("n") and (anyr.get("plan") or {}).get("n"):
            txt += (f" Past windows that started on such a day: this plan ended in profit <b>{_shr(rec['plan'].get('up'))}</b> of the time, "
                    f"{_pct(rec['plan'].get('mean'))} on average, and its stop was reached in {_shr(rec.get('stopped'))}; from every start day: "
                    f"{_shr(anyr['plan'].get('up'))}, {_pct(anyr['plan'].get('mean'))} and {_shr(anyr.get('stopped'))}.")
            kr, ka = (SG.get(kind) or {}).get(lvl) or {}, (SG.get(kind) or {}).get("any") or {}
            if (kr.get("plan") or {}).get("n") and (ka.get("plan") or {}).get("n"):
                txt += (f" With Bitcoin {'under' if under else 'above'} its 200-day average, as now: {_shr(kr['plan'].get('up'))}, "
                        f"{_pct(kr['plan'].get('mean'))} and {_shr(kr.get('stopped'))}, from about {kr.get('periods', 0)} separate 40-day periods, "
                        f"against {_shr(ka['plan'].get('up'))}, {_pct(ka['plan'].get('mean'))} and {_shr(ka.get('stopped'))} from every start day "
                        "in such a market.")
            txt += " The reads were found by looking back and have no forward record yet; they are not a forecast."
        st.markdown(f"<div class='lt-do'>{txt}</div>", unsafe_allow_html=True)

    # ── the reads ──
    st.markdown("#### The read: each name on its candles")
    rows = []
    for r in names:
        L = live[r["tk"]]
        nm = f"<td><b>{r['tk']}</b> <span class='mu'>{html.escape(r['name'])}</span></td>"
        if L.get("price") is None:
            rows.append(f"<tr>{nm}<td colspan='13' class='l mu'>price feed unavailable</td></tr>")
            continue
        i, d20, h4, bl = L.get("ind") or {}, L.get("day20") or {}, L.get("h4") or {}, L.get("bells")
        rsi = i.get("rsi")
        pos = h4.get("pos")
        place = "—" if pos is None else ("under the swing low" if pos < 0 else "above the swing high" if pos > 1 else f"{pos * 100:.0f}% of the way up")
        bell = "—" if bl is None else f"{bl['LONG']} long · {bl['SHORT']} short"
        if bl and bl.get("last"):                # the last bell that rang for the name: its side, its stream, how long ago
            bell += (f"<br><span class='mu'>last: {'long' if bl.get('last_side') == 'LONG' else 'short'} · "
                     f"{html.escape(str(bl.get('last_bell') or ''))} · {_ago(bl['last'], now)} ago</span>")
        hi20 = L.get("high20")
        rows.append(
            f"<tr>{nm}<td>{lt.fmt(L['price'])}</td><td class='l'>{_key_chip(lt.MONTH_SIGNALS, L.get('sig'))}</td>"
            f"<td class='l mu'>{_month_why(L)}</td>"
            f"<td class='l'>{_trend_chip(i.get('key'))}</td><td>{_pct_html(i.get('vs50'))}</td>"
            f"<td>{'—' if rsi is None else f'{rsi:.0f}'}</td><td>{_pct_html(L.get('r7'))}</td><td>{_pct_html(i.get('r30'))}</td>"
            f"<td class='l'>{_key_chip(lt.SWINGS, d20.get('key'))}</td><td>{'—' if hi20 is None else 'yes' if hi20 else 'no'}</td>"
            f"<td>{_rng(h4['low'], h4['high']) if h4 else '—'}</td><td class='l'>{place}</td><td class='l'>{bell}</td></tr>")
    st.markdown(_table([("Name", ""), ("Price now", ""), ("Plan signal", "l"), ("Why", "l"), ("Trend", "l"), ("Against its 50-day average", ""), ("RSI, 14 days", ""),
                        ("Last 7 days", ""), ("Last 30 days", ""), ("20-day structure", "l"), ("Closed at a 20-day high", ""),
                        ("4h swing: low to high", ""), ("Place in the 4h swing", "l"), (f"Telegram bells, {BELL_DAYS} days", "l")], rows),
                unsafe_allow_html=True)
    st.markdown(_month_signal_legend(), unsafe_allow_html=True)
    sleg = " &nbsp; ".join(f"{_key_chip(lt.SWINGS, k)} <span style='opacity:.75;font-size:.8rem'>{lt.SWINGS[k][3]}</span>" for k in lt.SWINGS)
    st.markdown(f"<div style='margin:8px 0 2px;line-height:2.1'>{sleg}</div>", unsafe_allow_html=True)
    st.caption("The plan signal says whether this is a time to start the plan for the name. STRONG BUY and BUY need three things: the market reads "
               "(Bitcoin at or above its 20-day average; its 30-day change not worse than −5%), the name not falling hard (more than 10% under its "
               "own 20-day average, or down more than 25% in 30 days), and the price at its buy level. HOLD means do not start now, and the Why "
               "column says which of the three is missing. The trend, RSI and structure columns beside it are not part of the signal: on their "
               "own they did not sort the next 40 days (the history part has that table). The signal's record is in the history part too; it is "
               "the rule's read, not a forecast and not advice. "
               "Trend, RSI and the 20-day structure come from each name's completed daily candles; the 4h swing is the desk's own frame (the last 30 "
               "four-hour candles, five days). Stocks count trading days (5 and 21 sessions for the 7 and 30 day columns). The bells are the entry "
               "bells that rang on Telegram. They time a trade of hours to a few days: held as a swing, the desk's signals since July did the same "
               "as a random coin taken at the same moment (study of 28 Dec), so a bell here is context for timing a buy, not a 40-day call.")

    # ── the plan ──
    st.markdown("#### The two-buy plan for this window")
    rows = []
    for r in names:
        L = live[r["tk"]]
        nm = f"<td><b>{r['tk']}</b> <span class='mu'>{html.escape(r['name'])}</span></td>"
        lv, stt = L.get("lv"), L.get("state")
        if L.get("price") is None or not lv:
            why = "price feed unavailable" if L.get("price") is None else "levels not ready: the anchor day's close is not in the feed yet, or the history is too short"
            rows.append(f"<tr>{nm}<td colspan='10' class='l mu'>{why}</td></tr>")
            continue
        done = []
        if stt["filled"][1]:
            done.append(f"buy 2 filled {_d(stt['fill_ts'][1])}")
        for j, lab in enumerate(("sell 1", "sell 2")):
            if stt["sold"][j]:
                done.append(f"{lab} reached {_d(stt['sold_ts'][j])}")
        if stt["stopped"]:
            done.append(f"stop reached {_d(stt['stop_ts'])}")
        p = L["price"]
        rows.append(
            f"<tr>{nm}<td class='l'>{_key_chip(lt.MONTH_SIGNALS, L.get('sig'))}</td><td>{lt.fmt(p)}</td>"
            f"<td>{lt.fmt(lv['rungs'][0])} <span class='mu'>{_pct(p / lv['rungs'][0] - 1)}</span></td>"
            f"<td>{lt.fmt(lv['rungs'][1])} <span class='mu'>−{lv['depths'][1] * 100:.0f}%</span></td>"
            f"<td>{lt.fmt(lv['stop'])} <span class='mu'>−{lv['stop_depth'] * 100:.0f}%{' · limit' if lv.get('capped') else ''}</span></td>"
            f"<td>{_pct(lv['stop'] / p - 1)}</td>"
            f"<td>{lt.fmt(lv['tps'][0])} <span class='mu'>{_pct(lv['tps'][0] / lv['px0'] - 1)}</span></td>"
            f"<td>{lt.fmt(lv['tps'][1])} <span class='mu'>{_pct(lv['tps'][1] / lv['px0'] - 1)}</span></td>"
            f"<td>{_pct_html(lv['worst'])}</td><td class='l'>{' · '.join(done) if done else '<span class=mu>nothing yet</span>'}</td></tr>")
    st.markdown(_table([("Name", ""), ("Plan signal", "l"), ("Price now", ""), ("Buy 1: half · price against it", ""), ("Buy 2: half · half-way to the stop", ""),
                        ("Stop · under buy 1", ""), ("Stop from the price now", ""), ("Sell 1: half", ""), ("Sell 2: the rest", ""),
                        ("Both buys, then the stop", ""), ("Reached so far", "l")], rows),
                unsafe_allow_html=True)
    st.markdown(_month_signal_legend(), unsafe_allow_html=True)
    st.caption("The percentages beside buy 2, the stop and the sells are measured from buy 1. The stop is the dip a price with the name's own daily "
               "moves and no trend reaches in about 45 of 100 windows, and never further than 20%: \"limit\" marks a name whose own moves would put "
               "it further, so for that name the stop is reached more often. \"Stop from the price now\" is the same level measured from the live "
               "price. \"Both buys, then the stop\" is the loss on the name's "
               "money when both halves are bought and the stop is then reached: the largest loss the plan allows, before fees and gaps. "
               "The stocks are read through their tokenized tickers, which trade thinly outside US hours: a stray wick there can mark a level as reached.")
    with st.expander("In money: the two buys and the loss at the stop"):
        amt = float(st.number_input("Money for one name ($)", min_value=10.0, max_value=1_000_000.0, value=500.0, step=50.0, key="lt_m_amt"))
        mrows = []
        for r in names:
            lv = live[r["tk"]].get("lv")
            if not lv:
                continue
            u1, u2 = amt / 2 / lv["rungs"][0], amt / 2 / lv["rungs"][1]
            best = (u1 + u2) * (lv["tps"][0] + lv["tps"][1]) / 2
            mrows.append(f"<tr><td><b>{r['tk']}</b></td><td>{_usd(amt / 2)} = {u1:,.4g} units</td><td>{_usd(amt / 2)} = {u2:,.4g} units</td>"
                         f"<td>{lt.fmt(lv['avg_full'])}</td><td>{_gain(amt + amt * lv['worst'], amt)}</td><td>{_gain(best, amt)}</td></tr>")
        st.markdown(_table([("Name", ""), ("Buy 1", ""), ("Buy 2, if the dip comes", ""), ("Average price with both", ""),
                            ("Worth at the stop after both buys", ""), ("Worth if both buys fill and both sells are reached", "")], mrows),
                    unsafe_allow_html=True)
        st.caption("Arithmetic on the levels above, before fees. It is not a suggestion of how much to put in.")

    # ── what history says ──
    M = mo.get("methods") or {}
    if M:
        st.markdown("#### What history says about 40 days")
        st.caption(f"Each way of entering replayed from every past daily close, with this window's own rule, up to {html.escape(str(mo.get('asof_label', '')))}. "
                   "History, not a forecast.")
        labels, order = mo.get("labels") or {}, mo.get("order") or []
        other = "above" if under else "under"
        said = {"under": "Bitcoin under its 200-day average" + (", as now" if under else ""),
                "above": "Bitcoin above its 200-day average" + ("" if under else ", as now")}
        # what each signal level did before
        if ((SG.get("all") or {}).get("any") or {}).get("n"):
            st.markdown("##### What each signal level did before")
            st.markdown("**The coins on this page, every start day**")
            st.markdown(_signal_table(SG.get("all") or {}, lt.MONTH_READS), unsafe_allow_html=True)
            if ((SG.get(kind) or {}).get("any") or {}).get("n"):
                st.markdown(f"**The coins, started with {said[kind]}**")
                st.markdown(_signal_table(SG.get(kind) or {}, lt.MONTH_READS), unsafe_allow_html=True)
            sall = (SG.get("all") or {}).get("any") or {}
            st.caption(f"Every past daily close of the coins on this page taken as a start day ({sall.get('n', 0):,} of them, about {sall.get('periods', 0)} "
                       "separate 40-day periods), sorted by what the signal's reads said that day, with the price at buy 1. STRONG BUY: both market "
                       "reads true and the coin not falling hard. BUY: one of the two. HOLD: neither, or the coin falling hard. Read it as it is: "
                       "the best level ended in profit about half the time, with the stop reached in close to half of its windows; what it changed "
                       "is the average and the share against HOLD. BUY, with one read, did about as well as STRONG BUY while Bitcoin was under its "
                       "200-day average and about as badly as HOLD while it was above, so overall it is no better than any start day. The reads were "
                       "chosen by looking back on these same windows, the start days overlap, only coins that still trade are counted and fees are "
                       "left out. There is no forward record yet.")
            SS = ((mo.get("signal") or {}).get("stocks") or {})
            if ((SS.get("all") or {}).get("any") or {}).get("n"):
                with st.expander(f"The stocks with ten years of history ({', '.join(SS.get('names') or [])})"):
                    st.markdown(_signal_table(SS.get("all") or {}, ("BUY", "HOLD")), unsafe_allow_html=True)
                    st.caption("The market reads are Bitcoin's and are not applied to a stock. Of the reads tried on the stocks themselves, only "
                               "\"falling hard\" set windows apart, and it rests on a few hundred start days. Both stocks rose through most of these "
                               "years, which flatters every row.")
        # the stop: how far, how often
        TB = ((mo.get("stops") or {}).get("coins") or {}).get(kind) or {}
        if (TB.get("plan") or {}).get("n"):
            st.markdown("##### The stop: how far, how often")
            st.markdown(_stops_table(TB, (mo.get("stops") or {}).get("order") or [], (mo.get("stops") or {}).get("labels") or {}), unsafe_allow_html=True)
            st.caption(f"The coins on this page, started with {said[kind]}: the same start days and the same sells, only the stop and buy 2 moved. "
                       "The average barely changes with the stop's distance. A closer stop is reached more often and loses less each time; a "
                       "further one is reached seldom and loses more. So a closer stop does not make a window more likely to end in profit: it "
                       "caps what one bad window costs. Before fees; a gap through the stop is not counted.")
        for grp, what in (("coins", "the coins on this page"), ("btc", "Bitcoin")):
            blk = (M.get(grp) or {}).get(kind) or {}
            if blk.get("n"):
                st.markdown(f"##### {'The coins' if grp == 'coins' else 'Bitcoin itself'}: started with {said[kind]}")
                st.markdown(_month_rows(blk, order, labels), unsafe_allow_html=True)
                st.caption(_month_sample(blk, mo, kind == "under", what))
        sb = (M.get("stocks") or {}).get("all") or {}
        if sb.get("n"):
            st.markdown(f"##### The stocks with ten years of history ({', '.join((M.get('stocks') or {}).get('names') or [])}): every start day")
            st.markdown(_month_rows(sb, order, labels), unsafe_allow_html=True)
            st.caption(f"{sb.get('n', 0):,} start days, {sb.get('from', '')} to {sb.get('to', '')}, 28 trading days a window. Both stocks rose through most "
                       "of those years, so every way of entering looks good here for that reason alone. A stock with under two years of prices is left out.")
        with st.expander(f"The other kind of market: started with {said[other]}"):
            for grp, what in (("coins", "the coins on this page"), ("btc", "Bitcoin")):
                blk = (M.get(grp) or {}).get(other) or {}
                if blk.get("n"):
                    st.markdown(f"**{'The coins' if grp == 'coins' else 'Bitcoin itself'}**")
                    st.markdown(_month_rows(blk, order, labels), unsafe_allow_html=True)
                    st.caption(_month_sample(blk, mo, other == "under", what))

        # each name: the days left and its own past windows
        st.markdown("##### Each name: the days left and its own past windows")
        rows = []
        for r in names:
            L = live[r["tk"]]
            nb = (mo.get("names") or {}).get(r["tk"]) or {}
            blk = nb.get(kind) or {}
            f30, f40, f50 = blk.get("f30") or {}, blk.get("f40") or {}, blk.get("f50") or {}
            nm = f"<td><b>{r['tk']}</b> <span class='mu'>{html.escape(r['name'])}</span></td>"
            lv, p = L.get("lv"), L.get("price")
            if p is None or not lv:
                rng_ = "—"
            else:
                bars_left = max(1, round(left * lt.MONTH_BARS[bool(r.get("stock"))] / lt.MONTH_DAYS))
                s_ = lv["vol_d"] * math.sqrt(bars_left)
                rng_ = _rng(p * math.exp(-0.6745 * s_), p * math.exp(0.6745 * s_))
            years = (nb.get("bars") or 0) / (252.0 if r.get("stock") else 365.0)
            if not f40.get("n") or years < 2.5:
                rows.append(f"<tr>{nm}<td>{rng_}</td><td colspan='5' class='l mu'>too new to say: under two and a half years of prices</td></tr>")
                continue
            note = "short history" if years < 4 else ""
            rows.append(f"<tr>{nm}<td>{rng_}</td><td>{_pct_html(f30.get('med'))}</td><td>{_pct_html(f40.get('med'))} <span class='mu'>{_pct(f40.get('p25'))} to "
                        f"{_pct(f40.get('p75'))}</span></td><td>{_pct_html(f50.get('med'))}</td><td>{_shr(f40.get('up'))}</td>"
                        f"<td class='l mu'>{f40['n']:,} start days{' · ' + note if note else ''}</td></tr>")
        st.markdown(_table([("Name", ""), (f"Half of no-trend paths end the window between ({left} days left)", ""), ("After 30 days: median", ""),
                            ("After 40 days: median · middle half", ""), ("After 50 days: median", ""), ("Higher after 40 days", ""), ("Sample", "l")], rows),
                    unsafe_allow_html=True)
        st.caption("The first column is a range, not a forecast: where a price with this name's own daily moves and no direction ends the window from "
                   f"the live price; half the time it ends outside. The other columns are the name's own past windows started with {said[kind]}. "
                   "Overlapping start days from a few episodes; a coin with a short history has seen one such market at most.")

        # do the daily reads say anything about the next 40 days?
        X = ((mo.get("reads") or {}).get("coins") or {}).get(kind) or {}
        if (X.get("any") or {}).get("n"):
            st.markdown("##### Do the daily reads say anything about the next 40 days?")
            st.markdown(_reads_table(X), unsafe_allow_html=True)
            pick = lambda want: [f"{_READ_NAMES[g][0].lower()} = {_READ_NAMES[g][1][k].lower()}" for g in ("trend", "structure", "high20")
                                 for k in _READ_NAMES[g][1] if ((X.get(g) or {}).get(k) or {}).get("verdict") == want]
            good, bad = pick("above"), pick("below")
            st.caption(f"The coins on this page, started with {said[kind]}. A read counts as steady only when its average and its share ending up differ "
                       "from every start day by two points or more in both halves of the dates. "
                       + (f"Steadily better: {'; '.join(good)}. " if good else "No read was steadily better. ")
                       + (f"Steadily worse: {'; '.join(bad)}. " if bad else "No read was steadily worse. ")
                       + "The reads describe where a name stands today; this table is what the next 40 days did after them, nothing more.")

        # Bitcoin against its own 30-day low on the start day
        if (LB.get("any") or {}).get("n"):
            st.markdown("##### Does Bitcoin's place against its 30-day low say anything?")
            st.markdown(_low_table(LB, bl.get("key")), unsafe_allow_html=True)
            st.caption(f"The coins on this page, started with {said[kind]}, sorted by where Bitcoin's close stood against its lowest close of the 30 days "
                       "up to the start day; the 5% and 15% cuts are round numbers set once. \"Steadily\" is the rule of the table above: two points or "
                       "more in the average and in the share ending in profit, in both halves of the dates. This was the first market read tested, with the "
                       "stop the plan had until 30 Dec 2026: three "
                       "were tried then (Bitcoin against its 50-day average, its last seven days, its 30-day low) and this is the one that showed a "
                       "difference then, which flatters it; the table shows it with the stop where it is now. "
                       "It is not part of the signal: the signal's two reads come from the wider test that followed "
                       "(\"What each signal level did before\"). The start days overlap, so each row rests on the count of separate periods beside it. "
                       "It is the same read for every name: it ranks none of them and it is not a forecast.")
    else:
        st.caption("The history tables are not in this build.")

    # ── the window before ──
    if win["k"] >= 1:
        try:
            prev = lt.month_window(now, win["k"] - 1)
            rows = []
            for r in names:
                stock = bool(r.get("stock"))
                full = _daily(r["sym"], 500, not stock)
                lv = lt.month_levels(_history(r, full), prev, stock) if full else None
                seg = [b for b in full if prev["start"] <= b[0] < prev["end"]] if full else []
                if not lv or not seg:
                    continue
                stt = lt.month_walk(lv, seg)
                done = [x for x, y in (("buy 2", stt["filled"][1]), ("sell 1", stt["sold"][0]), ("sell 2", stt["sold"][1]), ("the stop", stt["stopped"])) if y]
                rows.append(f"<tr><td><b>{r['tk']}</b></td><td>{lt.fmt(lv['rungs'][0])}</td><td>{lt.fmt(lv['rungs'][1])}</td><td>{lt.fmt(lv['stop'])}</td>"
                            f"<td>{lt.fmt(lv['tps'][0])} / {lt.fmt(lv['tps'][1])}</td><td class='l'>{', '.join(done) if done else 'nothing'}</td>"
                            f"<td>{_pct_html(lt.value(stt, seg[-1][3]) - 1.0)}</td><td>{_pct_html(seg[-1][3] / lv['px0'] - 1.0)}</td></tr>")
            if rows:
                with st.expander(f"The window before: {_dy(prev['start'])} to {_dy(prev['end'] - 86400)}"):
                    st.markdown(_table([("Name", ""), ("Buy 1", ""), ("Buy 2", ""), ("Stop", ""), ("Sells", ""), ("Reached", "l"),
                                        ("The plan's result", ""), ("All in on day one", "")], rows), unsafe_allow_html=True)
                    st.caption("Each name's result on the plan as written, per unit of its money, before fees; unspent money counts as cash.")
        except Exception:
            pass


def render_short(load_fear_greed=None) -> None:
    """Draw the 📅 Short Term Investment section: the 30 to 50 day, two-buy window on the long-term list's names.
    load_fear_greed: the app's cached Fear & Greed loader (optional)."""
    try:
        plan = lt.load_plan()
    except Exception as exc:                     # a missing plan must not take the page down
        st.error(f"The plan file could not be read: {exc}")
        return
    _head(SECTION_SHORT, SECTION, "A 30 to 50 day plan for the names on the long-term list, bought in two parts. The 12-month plan for the same names:")
    _month_view(plan, plan["names"], load_fear_greed, time.time())
    _foot()


def render(load_fear_greed=None, admin: bool = False) -> None:
    """Draw the whole section. load_fear_greed: the app's cached Fear & Greed loader (optional).
    admin: the page was opened with the site's admin link; only then are real fills shown and editable."""
    try:
        plan = lt.load_plan()
    except Exception as exc:                     # a missing plan must not take the page down
        st.error(f"The long-term plan file could not be read: {exc}")
        return
    now = time.time()
    names = plan["names"]
    tks = [r["tk"] for r in names]
    by_name = {r["tk"]: r for r in names}
    pdl = html.escape(plan.get("plan_date_label", ""))
    wbl = html.escape(plan.get("workbook_label") or plan.get("plan_date_label", ""))
    later = {}
    for r in names:
        if r.get("date_label"):
            later.setdefault(r["date_label"], []).append(r["tk"])
    later_txt = "".join(f" {', '.join(v)} joined later and are fixed at the close of {html.escape(k)}." for k, v in later.items())
    # the 30 to 50 day window is its own section now (render_short); app.py sends an old ?view=month link there
    _head(SECTION, SECTION_SHORT, "The 12-month plan. The 30 to 50 day, two-buy plan for the same names has its own section:")
    st.markdown(
        f"<div style='opacity:.7;font-size:.9rem;margin:2px 0 10px'>{len(names)} names, one plan each: three buy tranches, a stop and three sell "
        f"levels, fixed at the close of {pdl}.{later_txt} Prices and signals refresh every five minutes.</div>", unsafe_allow_html=True)
    st.info("This page tracks a plan; it does not give advice. A signal says which zone of the plan the price is in "
            "(for example, under the last buy). It is not a forecast, and the choice of names and amounts is yours.", icon="ℹ️")

    with st.expander("How the plan works: the method"):
        st.markdown(_METHOD.format(date=pdl))
    with st.expander("What updates by itself, and how often"):
        st.markdown(_UPDATES)
    ol = lt.load_outlook()

    # ── real fills: private to the admin link unless LONGTERM_FILLS_PUBLIC=1 ──
    show_real = bool(admin) or os.environ.get("LONGTERM_FILLS_PUBLIC") == "1"
    fills = lt.load_fills() if show_real else []
    by_tk = {}
    for f in fills:
        if f["tk"] in tks:
            by_tk.setdefault(f["tk"], []).append(f)
    pos_all = {tk: lt.position(v) for tk, v in by_tk.items()}
    pos = {tk: q for tk, q in pos_all.items() if q and not q["closed"]}                             # held now
    realized = {tk: q["realized"] for tk, q in pos_all.items() if q and abs(q["realized"]) >= 0.005}   # finished holdings

    # ── every name: live price, history, triggers ──
    saved = lt.load_picks()
    addup0 = bool(saved.get("addup", True))
    weights0 = next(iter(lt.RUNG_PRESETS.values()))
    live = {}
    for r in names:
        start = float(r.get("start") or plan["start"])
        full = _daily(r["sym"], 500, not r.get("stock"))
        if not full:
            live[r["tk"]] = {"price": None}
            continue
        hist = _history(r, full)
        since = [b for b in full if b[0] >= start]
        price = full[-1][3]
        events = lt.addup_events(hist, start)
        fresh = next((e for e in events if hist and e["ts"] == hist[-1][0]), None)
        mech = lt.walk(r, since, weights0, events, addup0)
        live[r["tk"]] = {"price": price, "since": since, "events": events, "fresh": fresh, "marks": lt.landmarks(hist, price),
                         "chart": hist + [full[-1]], "mech": mech, "ind": lt.indicators(hist, price, bool(r.get("stock"))),
                         "sig": lt.signal(r, None if r["tk"] in pos else mech, price, fresh)}   # one signal a name: both tables show it

    # ── the market now: Bitcoin, the cycle clock, fear, and how many names are above their averages ──
    st.markdown("#### The market now")
    btc_bars = _daily("BTCUSDT", 1000)
    br = lt.btc_read([b[3] for b in btc_bars], plan, now)
    cy = lt.cycle_read(btc_bars, plan, now)
    inds = {t: (live[t].get("ind") or {}) for t in tks}
    have = [t for t in tks if inds[t].get("key")]
    side = lambda v: "above" if v > 0 else "below"
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Bitcoin", f"${br['price']:,.0f}" if br["price"] else "unavailable")
    c2.metric("Bitcoin against its 200-day average", (f"{_pct(br['vs200'])} · {side(br['vs200'])}") if br["vs200"] is not None else "unavailable")
    c3.metric("Bitcoin against its 50-day average", (f"{_pct(br['vs50'])} · {side(br['vs50'])}") if br.get("vs50") is not None else "unavailable")
    c4.metric("From the Oct 2025 top" + (f" · day {br['day']}" if br["day"] is not None else ""),
              _pct(br["from_top"]) if br["from_top"] is not None else "unavailable")
    fg = None
    if load_fear_greed is not None:
        try:
            fg = load_fear_greed()
        except Exception:
            fg = None
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Fear & Greed", f"{fg['value']} · {fg['label']}" if fg else "unavailable")
    c2.metric("Names above the 200-day", f"{sum(1 for t in have if v_gt(inds[t].get('vs200')))} of {len(have)}" if have else "unavailable")
    c3.metric("Names above the 50-day", f"{sum(1 for t in have if v_gt(inds[t].get('vs50')))} of {len(have)}" if have else "unavailable")
    c4.metric("Bitcoin's low since the top", (f"{_pct(cy['low_from_top'])} · day {cy['low_day']}") if cy.get("low_day") is not None else "unavailable",
              delta=(f"now {_pct(cy['off_low'])} above it" if cy.get("off_low") is not None else None), delta_color="off")
    st.markdown(_market_read(br, cy, inds, ol, fg), unsafe_allow_html=True)

    st.markdown("#### Indicators: where each name stands")
    st.markdown(_ind_table(names, live), unsafe_allow_html=True)
    tleg = " &nbsp; ".join(f"{_trend_chip(k)} <span style='opacity:.75;font-size:.8rem'>{lt.TRENDS[k][3]}</span>" for k in lt.TREND_ORDER)
    st.markdown(f"<div style='margin:8px 0 2px;line-height:2.1'>{tleg}</div>", unsafe_allow_html=True)
    st.markdown(_signal_legend(), unsafe_allow_html=True)
    st.caption("The plan signal is the plan's rule on the price: where it sits against the name's fixed buy levels, sells and stop (the plan board "
               "further down has each level). It is not a rating worked out from the indicators beside it, and it is not a forecast. "
               "The indicators come from each name's own daily candles and refresh with the prices. RSI runs from 0 to 100: under 30 the name has been sold "
               "hard, above 70 bought hard. In a downtrend a low RSI can stay low for weeks, so it describes the selling and does not call its end. "
               "Stocks count trading days (21 and 63 sessions for the 30 and 90 day columns).")

    _history_block(ol, names, live, br, cy)

    st.markdown("#### The plan board")
    rows = []
    for r in names:
        L = live[r["tk"]]
        p = L["price"]
        if p is None:
            rows.append(f"<tr><td><b>{r['tk']}</b> <span class='mu'>{html.escape(r['name'])}</span></td><td colspan='8' class='l mu'>price feed unavailable</td></tr>")
            continue
        stt = L["mech"]
        mine = r["tk"] in pos
        sig = L["sig"]
        nb, na = lt.next_levels(r, stt, p, L["marks"])
        reached = sum(1 for x in stt["filled"] if x)
        tp_hit = sum(1 for x in stt["sold"] if x)
        prog = f"mine · {_usd(pos[r['tk']]['in'])} in" if mine else (f"{reached} of {len(r['rungs'])} buys" + (f" · {tp_hit} sold" if tp_hit else ""))
        extra = (" · tokenized, 24h" if r.get("stock") else "") + (f" · plan from {html.escape(r['date_label'].rsplit(' ', 1)[0])}" if r.get("date_label") else "")
        rows.append(
            f"<tr><td><b>{r['tk']}</b> <span class='mu'>{html.escape(r['name'])}{extra}</span></td>"
            f"<td>{lt.fmt(p)}</td><td>{_pct_html(p / r['px0'] - 1, 1)}</td><td class='l'>{_chip(sig)}</td>"
            f"<td class='l w'>{html.escape(sig['detail'])}</td>"
            f"<td>{lt.fmt(nb[1])} <span class='mu'>{nb[0]} · {_pct(nb[1] / p - 1)}</span></td>"
            f"<td>{(lt.fmt(na[1]) + ' <span class=mu>' + html.escape(na[0]) + ' · ' + _pct(na[1] / p - 1) + '</span>') if na else '—'}</td>"
            f"<td>{prog}</td><td>{lt.fmt(r['stop'])}</td></tr>")
    st.markdown(_table([("Name", ""), ("Price now", ""), ("Since its plan date", ""), ("Plan signal", "l"), ("Where price sits", "l"),
                        ("Next buy zone below", ""), ("Next level above", ""), ("Orders reached", ""), ("Stop", "")], rows), unsafe_allow_html=True)
    st.markdown(_signal_legend(), unsafe_allow_html=True)
    st.caption("An order counts as reached when a daily candle since the name's plan date touched its price. Stock prices here are the "
               "tokenized tickers, which trade around the clock and can sit slightly off the US close.")

    # ── my portfolio: the calculator ──
    st.markdown("#### My portfolio: the calculator")
    label = lambda t: f"{t} · {by_name[t]['name']}"
    held = [t for t in tks if t in pos]
    default = (held + [t for t in (saved.get("picks") or []) if t in tks and t not in held])[:lt.MAX_PICKS]
    a1, a2, a3 = st.columns([3.2, 1.5, 1.9])
    picks = a1.multiselect(f"Names (up to {lt.MAX_PICKS})", tks, default=default, max_selections=lt.MAX_PICKS, key="lt_picks", format_func=label)
    opts = list(lt.TOTAL_OPTIONS) + ["Other amount"]
    total0 = float(saved.get("total") or 10000.0)
    opt = a2.radio("Total to invest", opts, key="lt_opt",
                   index=next((i for i, k in enumerate(lt.TOTAL_OPTIONS) if abs(lt.TOTAL_OPTIONS[k] - total0) < 0.5), len(opts) - 1))
    total = lt.TOTAL_OPTIONS[opt] if opt in lt.TOTAL_OPTIONS else a2.number_input("Amount ($)", min_value=0.0, value=total0, step=500.0, key="lt_total")
    presets = list(lt.RUNG_PRESETS)
    preset = a3.selectbox("Money per tranche", presets, index=presets.index(saved.get("preset")) if saved.get("preset") in presets else 0, key="lt_preset")
    w = lt.RUNG_PRESETS[preset]
    addup = st.toggle("If price goes up instead of dipping, add the lowest unfilled tranche once it holds above a landmark", value=addup0, key="lt_addup")
    au = ol.get("addup") or {}
    ce, cb = (au.get("coins") or {}).get("e200") or {}, (au.get("coins") or {}).get("base") or {}
    se = (au.get("stocks") or {}).get("e200") or {}
    st.caption("Holds above = two daily closes in a row over the 50-day or 200-day average, or a first close over the highest close of the last 90 days. "
               + (f"In the past this did not help for the coins: six months after a first close back over the 200-day average their median result was "
                  f"{_pct(ce['med6'])} ({ce['n6']} cases), against {_pct(cb['med6'])} for any ordinary day. " if ce.get("med6") is not None and cb.get("med6") is not None else "")
               + (f"For Nvidia, Broadcom and Marvell it was somewhat better, on only {se['n6']} cases." if se.get("n6") else ""))
    ins = {t: pos[t]["in"] for t in picks if t in pos}
    banked = sum(realized.values())
    avail = float(total) + banked                  # finished holdings add their result to (or take it from) the money to share out
    equal = lt.split_total(avail, picks, ins)
    custom = None
    if picks and st.toggle("Set my own amount for each name (off: the total is shared equally, names already holding more keep what they have)",
                           value=bool(saved.get("custom")), key="lt_custom_on"):
        sc, cols, custom = saved.get("custom") or {}, st.columns(4), {}
        for i, t in enumerate(picks):
            custom[t] = cols[i % 4].number_input(f"{t} ($)", min_value=0.0, value=float(sc.get(t, round(equal[t]))), step=100.0, key=f"lt_amt_{t}")
    targets = lt.split_total(avail, picks, ins, custom)
    if (list(picks), float(total), preset, bool(addup), custom or {}) != (list(saved.get("picks") or []), float(saved.get("total") or 10000.0),
                                                                           saved.get("preset") or presets[0], addup0, saved.get("custom") or {}):
        lt.save_picks(picks, total, preset, addup, custom)
    fresh_mode = bool(pos)
    if show_real and pos:
        st.caption("Names marked “mine” come from the buys and sells you recorded, at your real prices and amounts. A name marked “if bought now” "
                   "is not held: it is priced as if its first tranche were bought at the price now.")
    elif not show_real:
        st.caption("Real buys and sells are private: they are shown and recorded only when this page is opened with the admin link. "
                   "Without it the calculator follows the plan from each name's plan date, as if every order was resting at its price.")
    if not picks:
        st.caption(f"Choose up to {lt.MAX_PICKS} names and this shows, in one table, what is in, what is still to buy and where, the stop, "
                   "what each sell level is worth, and the combined result of the whole portfolio.")
        see = st.selectbox("Or look at the chart and levels of one name", ["—"] + tks, key="lt_see", format_func=lambda t: t if t == "—" else label(t))
        if see != "—" and live[see]["price"] is not None:
            r, L = by_name[see], live[see]
            stt = lt.walk(r, L["since"], weights0, L["events"], addup)
            st.plotly_chart(_chart(r, L["chart"], stt, L["marks"], L["price"], None), use_container_width=True, key=f"lt_ch_{see}")
            st.markdown(_next_steps(r, stt, L["marks"], L["price"], None), unsafe_allow_html=True)
    else:
        calc = _build(by_name, live, pos, picks, targets, w, addup, fresh_mode)
        ok = [x for x in calc if x["ok"]]
        spare = avail - sum(x["alloc"] for x in ok)
        path = st.radio("Work out the sell levels", list(lt.PATHS), format_func=lt.PATHS.get, horizontal=True, key="lt_path")
        st.markdown(_calc_table(calc, path, float(total), spare, realized), unsafe_allow_html=True)
        st.caption("Each sell cell shows the sell price, how far it is from the price now, and what the name is then worth with its result on the money "
                   "planned for it; money not yet spent counts at face value. The last row adds the names up against the total. Fees are left out.")
        if ok and total:
            st.markdown("##### Combined result of the whole portfolio")
            st.markdown(_roi_grid(calc, float(total), spare), unsafe_allow_html=True)
            st.caption("Each line assumes every name reaches that level, which coins that move together often do and names that do not move together "
                       "often do not. These are sums of the plan's own levels, not forecasts.")
            if custom is None:
                cmp_rows = {}
                for lab, tv in lt.TOTAL_OPTIONS.items():
                    cx = [x for x in _build(by_name, live, pos, picks, lt.split_total(tv + banked, picks, ins), w, addup, fresh_mode) if x["ok"]]
                    sp = tv + banked - sum(x["alloc"] for x in cx)
                    cmp_rows[lab] = (tv, sum(sum(b["share"] for b in lt.to_place(x["r"], x["stt"], x["p"])) * x["alloc"] for x in cx),
                                     _worth(cx, sp, lambda x: x["oc"]["stop_full"]), _worth(cx, sp, lambda x: x["oc"]["now"][-1]),
                                     _worth(cx, sp, lambda x: x["oc"]["full"][-1]))
                labs = list(cmp_rows)
                st.markdown("##### Option A against Option B, same names, shared equally")
                st.markdown(_table([("", "l")] + [(k, "") for k in labs], [
                    "<tr><td class='l'>Money still to place</td>" + "".join(f"<td>{_usd(cmp_rows[k][1])}</td>" for k in labs) + "</tr>",
                    "<tr><td class='l'>Every remaining buy fills, then every stop is hit</td>" + "".join(f"<td>{_gain(cmp_rows[k][2], cmp_rows[k][0])}</td>" for k in labs) + "</tr>",
                    "<tr><td class='l'>Every sell level is reached with what is held now</td>" + "".join(f"<td>{_gain(cmp_rows[k][3], cmp_rows[k][0])}</td>" for k in labs) + "</tr>",
                    "<tr><td class='l'>Every remaining buy fills on a dip, then every sell level is reached</td>" + "".join(f"<td>{_gain(cmp_rows[k][4], cmp_rows[k][0])}</td>" for k in labs) + "</tr>"]),
                    unsafe_allow_html=True)
        with st.expander("Every order with its numbers: money and units for each buy, units and proceeds for each sell"):
            st.markdown(_orders(calc, path), unsafe_allow_html=True)
            st.caption(f"Sells and the stop are worked out on the path chosen above: {lt.PATHS[path].lower()}.")
        if ok:
            see = st.radio("Chart and next steps for", [x["tk"] for x in ok] + ["All"], horizontal=True, key="lt_detail",
                           index=len(ok) if len(ok) <= 3 else 0)
            for x in ok:
                if see not in ("All", x["tk"]):
                    continue
                r, L, stt, alloc = x["r"], x["L"], x["stt"], x["alloc"]
                sig = lt.signal(r, None if x["tag"] == "mine" else stt, L["price"], L["fresh"])
                st.markdown(f"##### {r['tk']} · {html.escape(r['name'])} &nbsp; {_chip(sig)} <span style='opacity:.6;font-size:.8rem'>{x['tag']}</span>", unsafe_allow_html=True)
                st.plotly_chart(_chart(r, L["chart"], stt, L["marks"], L["price"], alloc), use_container_width=True, key=f"lt_ch_{r['tk']}")
                st.caption("Light green band: the buy zone between buy 1 and the last buy. Dark green band: under the last buy, down to the stop. "
                           "Blue dashed lines are the sell levels. Amber dotted lines are the adds if price goes up: each needs two daily closes above it, "
                           "and shows the money it would put in. Log scale.")
                st.markdown(_next_steps(r, stt, L["marks"], L["price"], alloc), unsafe_allow_html=True)
                st.markdown(_returns(r, stt, L["price"], alloc, L["marks"]), unsafe_allow_html=True)

    # ── record real buys and sells (admin link only) ──
    if admin:
        with st.expander("Record a buy or a sell I actually made" + (f" · {len(fills)} recorded" if fills else "")):
            st.caption("One per line: NAME buy|sell PRICE USDT UNITS, for example “SOL buy 70.00 1400 20”. Units are optional. A line can be one "
                       "order or a whole position at its average price. These are saved on this server's private disk only.")
            with st.form("lt_fill_form", clear_on_submit=True):
                txt = st.text_area("Fills to add", height=110, key="lt_fill_text")
                wipe = st.checkbox("Replace everything recorded so far with these lines", value=False, key="lt_fill_wipe")
                ok_btn = st.form_submit_button("Save")
            if ok_btn:
                good, bad = lt.parse_fills(txt, tks, time.time())
                if good and lt.save_fills(([] if wipe else fills) + good):
                    st.success(f"Saved {len(good)} fill(s).")
                    st.rerun()
                if bad:
                    st.warning("Could not read: " + " | ".join(html.escape(b) for b in bad))
            if fills:
                st.markdown(_table([("Recorded", "l"), ("Name", "l"), ("Side", "l"), ("Price", ""), ("USDT", ""), ("Units", "")],
                                   [f"<tr><td class='l'>{_d(f.get('ts'))}</td><td class='l'><b>{f['tk']}</b></td><td class='l'>{f['side']}</td>"
                                    f"<td>{lt.fmt(f['price'])}</td><td>{_usd(f['usd'])}</td><td>{f['units']:,.6g}</td></tr>" for f in fills]),
                            unsafe_allow_html=True)
                u1, u2 = st.columns(2)
                if u1.button("Remove the last recorded fill", key="lt_fill_undo"):
                    lt.save_fills(fills[:-1])
                    st.rerun()
                if u2.checkbox("Tick to confirm: clear every recorded fill", value=False, key="lt_fill_clear_ok") and \
                        u2.button("Clear every recorded fill", key="lt_fill_clear"):
                    lt.save_fills([])
                    st.rerun()

    # ── the research behind it ──
    st.markdown("#### The research workbook")
    wb_html, wb_st = None, {}
    try:
        wb_html, wb_st = _workbook()
    except Exception as exc:
        st.warning(f"The workbook could not be loaded: {exc}")
    if wb_st.get("last_ok"):
        at_plan = bool(wb_st.get("asof_label")) and str(wb_st.get("asof_label")) == plan.get("plan_date_label")       # rebuilt on the plan's own close
        st.caption("Charts, odds, fundamentals, the plan builder and the method. Rebuilt automatically every day after the 00:00 UTC close: "
                   f"last rebuilt {datetime.fromtimestamp(float(wb_st['last_ok']), timezone.utc):%d %b %H:%M} UTC with prices to the close of "
                   f"{html.escape(str(wb_st.get('asof_label') or ''))}"
                   + (", the close the plan above is fixed at. From the next rebuild its buy levels restart from each new close, while the plan "
                      "above stays fixed." if at_plan else ". Its buy levels restart from that close, so they differ from the fixed plan above."))
    else:
        same = (plan.get("workbook_label") or "") == plan.get("plan_date_label")
        st.caption(f"Charts, odds, fundamentals, the plan builder and the method, as a snapshot from the close of {wbl}"
                   + (", the close the plan above is fixed at. The automatic daily rebuild replaces it after its first run; from then on its buy "
                      "levels restart from each new close, while the plan above stays fixed." if same else
                      ". Its buy levels start from that close, so they differ from the fixed plan above. The automatic daily rebuild replaces it "
                      "after its first run."))
    if wb_st.get("error"):
        st.caption(f"The latest rebuild attempt did not finish ({html.escape(str(wb_st['error'])[:140])}); the copy shown is the last good one.")
    b1, b2 = st.columns([1, 3])
    try:
        b1.download_button(f"⬇ Download the PDF ({html.escape(plan.get('pdf_label') or wbl)} snapshot)", _workbook_pdf(), file_name="Long-term-plan-workbook.pdf", mime="application/pdf", key="lt_pdf")
    except Exception:
        b1.caption("PDF not available")
    if b2.toggle("Show the full workbook here", value=False, key="lt_show_wb") and wb_html:
        components.html(wb_html, height=1400, scrolling=True)

    _foot()
