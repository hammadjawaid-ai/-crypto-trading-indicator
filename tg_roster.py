"""📱 The phone roster by asset class (user 2026-11-17).

His words: "New Stream should be introduced for tokenized stocks … 1. Elite Confirmed Entry 2. Elite Stars (Not Gated)
3. GO Revived Fast and Late on the Elite stars bells … For Crypto 1. Prime x Second Leg 2. Elite Stars Gated and ungated
for only 13-17 pkt … with go and follow up signals … 4. Prime x Strong Trigger 5. Star X Take Hot Now 6. Elite Confirmed
on Gated Star Together" · "measure stocks tokenzied stock seperately and crypto seperatly and their information card on
the buzz should have the information related to it only with timings and emojis" · "Conviction GO revived on stocks Yes
add it!!" · APEX V2 shorts with the gate's read on one line and the market side in the header ("Yes that will be great")
· "also deploy A grade as well to the telegram crypto side" · "for tp1 hit only have on for the streams that are active
on telegram".

What lives here, all new on 17 Nov (no bell that existed before is re-worded in this file):
  · the class rule: which bells ring on stocks only and which on coins only (class_ok);
  · the stock cards: a bell on a tokenized stock prints stock numbers only, read live from the desk's tok:<tier> seats
    (record by PKT window with the 🟢 / 🟡 / 🔴 light, by side, and all), plus the US session tag;
  · the three new cards: 🏆🔻 APEX V2 SHORT, 💎✅⭐ confirmed entry after a gated star, 💎⚡ conviction revival on a stock;
  · the rang-bell log: one row in the signals stream BELL for every entry bell the phone actually heard. The 🏦 TP1 HIT
    ping and the 🚦 gatekeeper's burst read follow that log, so they follow the phone and nothing else.
No Streamlit, no network. Every function is fail-soft: a card helper returns '' rather than raise.
"""
from __future__ import annotations

import json
import time

import tg_cells

ROSTER_TAG = "2026-11-17"
BELL = "tg_bell"                 # signals stream of rung entry bells; the `tier` column carries the bell's key
# class rule. A key in neither set rings on both classes when its own switch is on.
CRYPTO_ONLY = frozenset({"leg2_prime", "star_takenow", "prime_trig", "confirm_star", "apex_v2_short",
                         "apex_v2_long", "elite_agrade"})
# 2026-11-23 (user: "I want these on telegram now: For Crypto Coins: 1. Confirmed Entries 2. Conviction Revival (GO)
# 3. APEX V2 Shorts and Longs both"): the confirmed entry and the conviction revival ring on coins too, each class
# on its own switch in the worker (TG_CONFIRM_STOCK / TG_CONFIRM_COIN, TG_CONV_REVIVAL / TG_CONV_REVIVAL_COIN), so
# no bell is stock-only any more. Before: frozenset({"elite_confirm", "conv_revival"}).
STOCK_ONLY = frozenset()
LABEL = {"elite_star": "⭐ ELITE STAR", "elite_agrade": "💎🏆 A-GRADE", "elite_confirm": "💎✅ CONFIRMED ENTRY",
         "leg2_prime": "🔥🥇 SECOND LEG × PRIME", "prime_trig": "💥🥇 PRIME × STRONG TRIGGER",
         "star_takenow": "⭐✅🔥 STAR × TAKE NOW HOT", "confirm_star": "💎✅⭐ CONFIRMED after a GATED STAR",
         "apex_v2_short": "🏆🔻 APEX V2 SHORT", "apex_v2_long": "🏆🔺 APEX V2 LONG", "conv_revival": "💎⚡ CONVICTION REVIVAL",
         "kr_premium": "⚡🔮 KR-STRONG PREMIUM", "revival_dip": "💎⚡🔻 REVIVAL DIP",
         "trig_strong": "💥 STRONG TRIGGER",       # a stock bell since 2026-12-09 (the green list)
         "trig_kr": "💥🔮 STRONG TRIGGER × KRONOS"}  # stocks and coins since the night of 2026-12-09
# 🏦 TP1 HIT ping: only for bells that rang, and for every bell on the roster (user 2026-11-17, after the first
# build left three out: "add tp1 ones to the ones that rings so add it"). The log holds rung bells only, so a muted
# bell can never ping. Remove a key to silence its ping.
TP1_PING = frozenset({"elite_star", "elite_agrade", "elite_confirm", "leg2_prime", "prime_trig", "confirm_star",
                      "kr_premium", "apex_v2_short", "apex_v2_long", "conv_revival", "star_takenow", "revival_dip",
                      "trig_strong", "trig_kr"})
# the desk tier whose stock seats a bell's stock line reads
STOCK_TIER = {"elite_star": "elite_star", "elite_confirm": "elite_confirm", "conv_revival": "go_revived",
              "star_go": "star_go_chase", "revival_dip": "revival_dip", "trig_strong": "trig_strong",
              "trig_kr": "trig_strong_kr"}
STOCK_LABEL = {"elite_star": "⭐ stars, every fire", "elite_confirm": "💎✅ confirmed entries",
               "go_revived": "💎⚡ revivals entered at the GO", "star_go_chase": "⭐⚡ fast star GOs entered at the GO",
               "revival_dip": "💎⚡🔻 revival dip entries", "trig_strong": "💥 strong triggers",
               "trig_strong_kr": "💥🔮 strong triggers with Kronos agreeing"}
STOCK_TTL = 1800.0
_STOCK_CACHE: dict = {}
# the two crypto marks' records and the new cards' all-hours lines (16 Nov ledger, desk booking, in-sample)
APEX_V2_SHORT_REC = ("shorts all hours 62% / +0.30R (84) desk · 68% / +0.29R on candles · longs 41% / −0.04R (123) "
                     "do not ring · 23 Sep → 16 Nov")
CONFIRM_STAR_REC = ("all hours 48% / −0.21R (33) · longs 35% / −0.39R (20) · shorts 69% / +0.08R (13) · "
                    "14 Oct → 13 Nov, in-sample")
# NYSE full-day closures (regular session 09:30–16:00 New York); early closes are not tracked
US_HOLIDAYS = frozenset({"2026-11-26", "2026-12-25", "2027-01-01", "2027-01-18", "2027-02-15", "2027-03-26",
                         "2027-05-31", "2027-06-18", "2027-07-05", "2027-09-06", "2027-11-25", "2027-12-24"})


def is_stock(symbol) -> bool:
    return tg_cells.is_tokenized(symbol)


def class_ok(key, symbol) -> bool:
    """False when this bell does not ring on this symbol's class (stock / coin)."""
    k = str(key or "")
    stock = is_stock(symbol)
    if k in CRYPTO_ONLY and stock:
        return False
    if k in STOCK_ONLY and not stock:
        return False
    return True


def _hm(ts: float) -> str:
    return time.strftime("%H:%M", time.gmtime(float(ts) + 5 * 3600))


def _base(d: dict) -> str:
    return str(d.get("base") or str(d.get("symbol") or "").replace("USDT", ""))


# ───────── 🏦 stock records, read live from the desk's tokenized seats ─────────
def _stock_rows(tier: str, now: float) -> list:
    """[(side, opened_at, pnl_r)] of the clean closes under tok:<tier>, cached STOCK_TTL. [] on any error."""
    c = _STOCK_CACHE.get(tier)
    if c is not None and now - c[0] < STOCK_TTL:
        return c[1]
    rows = c[1] if c is not None else []
    try:
        import worker_store as _ws
        con = _ws._open()
        try:
            rows = [(str(s or "").upper(), float(o or 0.0), float(r)) for s, o, r in con.execute(
                "SELECT side, opened_at, pnl_r FROM shadow_trades WHERE status='CLOSED' AND pnl_r IS NOT NULL AND tier=?",
                ("tok:" + str(tier),))]
        finally:
            con.close()
    except Exception:
        pass
    _STOCK_CACHE[tier] = (now, rows)
    return rows


def _cell(v):
    v = list(v)
    n = len(v)
    return None if not n else (sum(1 for x in v if x > 0) / n * 100.0, sum(v) / n, n)


def _rec(c) -> str:
    if not c:
        return "no closes yet"
    w, r, n = c
    return f"{w:.0f}% / {r:+.2f}R ({n}{', thin' if n < tg_cells.THIN_N else ''})"


def stock_line(tier: str, side, now: float | None = None) -> str:
    """'🏦 🕐 🟢 09–13 PKT 88% / +0.45R (8, thin) · longs 68% / +0.25R (31) · all 66% / +0.23R (50) ·
    💎✅ confirmed entries on stocks, desk since 10 Nov'. The window is the 4-hour PKT window of `now`, both sides
    pooled (the seats are few); the side cell is every hour. Desk booking. '' on error."""
    try:
        now = time.time() if now is None else float(now)
        lab = STOCK_LABEL.get(str(tier), str(tier))
        rows = _stock_rows(str(tier), now)
        if not rows:
            return f"🏦 {lab} on stocks: no closes yet"
        win = tg_cells.window_of(now)
        sd = str(side or "").upper()
        wc = _cell(r for _, o, r in rows if tg_cells.window_of(o) == win)
        who = {"LONG": "longs", "SHORT": "shorts"}.get(sd)
        since = time.strftime("%d %b", time.gmtime(min(o for _, o, _ in rows) + 5 * 3600)).lstrip("0")
        return (f"🏦 🕐 {tg_cells.light(wc[0]) if wc else '🟡'} {win} PKT {_rec(wc)} · "
                + (f"{who} {_rec(_cell(r for s, _, r in rows if s == sd))} · " if who else "")
                + f"all {_rec(_cell(r for _, _, r in rows))} · {lab} on stocks, desk since {since}")
    except Exception:
        return ""


# ───────── 📊 the record since the stop rule, read live from the desk ─────────
# User 2026-11-23: the new coin bells "should ring with the latest information on the buzz signal after the stop
# loss rule change", and on the stock confirmed entry "13-17 timings and 21-01 timings were best update on the
# information buzz according to our new rule applied so we should know". So these cards carry no fixed numbers:
# they read the desk's own closed trades at the moment the bell rings (cached STOCK_TTL). The record itself is the
# ⏪ / ⏩ block further down (before_after), on every entry bell; since_rule_windows is the stock confirmed entry's
# list of PKT windows since the rule. Desk booking; a count under THIN_N is marked thin.
RULE_SINCE_TS = 1794928080.0      # 17 Nov 2026 15:08 UTC (20:08 PKT): the stop rule live on the server (683be6e)
RULE_SINCE_LABEL = "17 Nov"
WINDOWS = ("01–05", "05–09", "09–13", "13–17", "17–21", "21–01")
_SINCE_CACHE: dict = {}


def _since_rows(tier: str, stock: bool, now: float) -> list:
    """[(side, opened_at, pnl_r)] of the clean closes of this tier and class opened since the stop rule. [] on error."""
    key = ("tok:" if stock else "") + str(tier)
    c = _SINCE_CACHE.get(key)
    if c is not None and now - c[0] < STOCK_TTL:
        return c[1]
    rows = c[1] if c is not None else []
    try:
        import worker_store as _ws
        con = _ws._open()
        try:
            rows = [(str(s or "").upper(), float(o or 0.0), float(r)) for s, o, r in con.execute(
                "SELECT side, opened_at, pnl_r FROM shadow_trades WHERE status='CLOSED' AND pnl_r IS NOT NULL "
                "AND tier=? AND opened_at>=?", (key, RULE_SINCE_TS))]
        finally:
            con.close()
    except Exception:
        pass
    _SINCE_CACHE[key] = (now, rows)
    return rows


def _recw(c) -> str:
    return "no trade yet" if not c else f"{c[0]:.0f}% ({c[2]}{', thin' if c[2] < tg_cells.THIN_N else ''})"


def since_rule_windows(tier: str, symbol, now: float | None = None) -> str:
    """'🕐 by window since 17 Nov: 21–01 78% (9) · 13–17 75% (4) · 05–09 12% (8)': every PKT window that has a closed
    trade since the stop rule, both sides, best first. '' with none or on error."""
    try:
        now = time.time() if now is None else float(now)
        rows = _since_rows(str(tier), is_stock(symbol), now)
        cells = [(w, _cell(r for _, o, r in rows if tg_cells.window_of(o) == w)) for w in WINDOWS]
        cells = sorted([(w, c) for w, c in cells if c], key=lambda wc: (-wc[1][0], -wc[1][2]))
        if not cells:
            return ""
        return f"🕐 by window since {RULE_SINCE_LABEL}: " + " · ".join(f"{w} {c[0]:.0f}% ({c[2]})" for w, c in cells)
    except Exception:
        return ""


# ───────── ⏪⏩ before / after the stop rule: one block on every entry bell ─────────
# User 2026-11-23, an hour after the three coin bells: "right now on telegram there is too much information and
# layers can we have before the stop loss rule change and after the rule change and the red green yellow buttons
# accordingly right now its getting very conufsing honestly", then "dont remove other layers but have the
# information that is adjusted accordingly". So nothing is taken off a card. Every entry bell that goes through the
# worker's _rule_card gets the same two lines at its foot, read live from the desk for the bell's own tier, class
# (coin / tok:) and SIDE:
#   ⏪ before the stop change: 🔴 shorts 54% / +0.12R (496)
#   ⏩ after the stop change (17 Nov): 🟢 shorts 80% / +0.57R (30) · 21–01 PKT 🟢 89% (19)
# The light is his window light (tg_cells.light: 🟢 68%+, 🟡 60–68%, 🔴 under 60%) on the win rate, with one guard:
# a record that has lost money (average R at or under zero) is never green. ⚪ = no closed trade. Fewer than THIN_N
# (10) trades keeps the colour and is marked (n, thin). The coin ⭐ star is cut to its gated fires (the gate stamp on
# the star's signal row), as on the Bells page. Desk booking.
BELL_TIER = {"elite_star": "elite_star", "elite_agrade": "elite_agrade", "elite_confirm": "elite_confirm",
             "leg2_prime": "leg2_prime", "prime_trig": "prime_trig", "star_takenow": "star_takenow",
             "apex_v2_short": "apex_v2", "apex_v2_long": "apex_v2", "conv_revival": "go_revived",
             "star_prime": "star_prime", "star_trig": "star_trig", "star_apexv2": "star_apexv2", "conv_prime": "conv_prime",
             "trig_strong": "trig_strong",     # no bell of this name: the demo's window light reads the tier (demo_light)
             "trig_kr": "trig_strong_kr"}      # 💥🔮 the strong trigger with Kronos agreeing (a bell since 9 Dec, night)
# 🎮 GEN 23: the demo's stream → the bell whose record is its window light. The ⭐ star's GO reads the star's.
DEMO_BELL = {"elite_star": "elite_star", "star_go": "elite_star", "elite_confirm": "elite_confirm",
             "go_revived": "conv_revival", "apex_v2": "apex_v2_short", "star_takenow": "star_takenow",
             "leg2_prime": "leg2_prime", "trig_strong": "trig_strong",
             "prime_trig": "prime_trig",      # 🎮 GEN 24 (2026-12-01): PRIME × strong trigger joins the demo, coins
             "trig_strong_kr": "trig_kr"}     # 🎮 GEN 25 (2026-12-10): strong trigger × Kronos joins, both classes
# 🎮 GEN 25 (user 2026-12-10: "can we change the demo seats to the same as we have for telegram"): the demo's stream →
# the entry bell on the green list it seats with (demo_green). APEX V2 is two bells, one a side, so demo_green picks
# it by the side. The ⭐ star's GO is not here: it is offered only for a star the phone heard, and only ever adds.
# 2026-12-11 (user, after the 70% rule and the Kronos windows went to Telegram: "also these changes to demo seats and
# demo trading as well"): ⭐✅🔥 star × take-now is on the map too. It is the one bell the 70% rule walks that the
# demo could not seat: he never listed it, so it rings (and seats) only in a window the rule added.
DEMO_GREEN = {"elite_star": "elite_star", "elite_confirm": "elite_confirm", "go_revived": "conv_revival",
              "leg2_prime": "leg2_prime", "prime_trig": "prime_trig", "trig_strong": "trig_strong",
              "trig_strong_kr": "trig_kr", "star_takenow": "star_takenow"}
_BELL_CACHE: dict = {}


def _bell_rows(key, stock: bool, now: float):
    """[(side, opened_at, pnl_r)]: every clean close of the bell's desk tier for this class, cached STOCK_TTL.
    None when the bell has no desk tier of its own."""
    tier = BELL_TIER.get(str(key))
    if not tier:
        return None
    full = ("tok:" if stock else "") + tier
    gated = str(key) == "elite_star" and not stock
    c = _BELL_CACHE.get((full, gated))
    if c is not None and now - c[0] < STOCK_TTL:
        return c[1]
    rows = c[1] if c is not None else []
    try:
        import bisect
        import worker_store as _ws
        con = _ws._open()
        try:
            got = [(str(sym), str(s or "").upper(), float(o or 0.0), float(r)) for sym, s, o, r in con.execute(
                "SELECT symbol, side, opened_at, pnl_r FROM shadow_trades WHERE status='CLOSED' AND pnl_r IS NOT NULL AND tier=?",
                (full,))]
            if gated:
                stamps: dict = {}
                for ts, sym, sd in con.execute(
                        "SELECT ts, symbol, side FROM signals WHERE stream='elite_star' AND (extra LIKE '%\"gate\": \"pass\"%' "
                        "OR extra LIKE '%\"gate\": \"1317-pass\"%') ORDER BY ts"):
                    stamps.setdefault((str(sym), str(sd or "").upper()), []).append(float(ts))
                keep = []
                for sym, s, o, r in got:
                    L = stamps.get((sym, s), [])
                    i = bisect.bisect_left(L, o)
                    if any(abs(x - o) <= 1800 for x in L[max(0, i - 1):i + 1]):
                        keep.append((sym, s, o, r))
                got = keep
            rows = [(s, o, r) for _, s, o, r in got]
        finally:
            con.close()
    except Exception:
        pass
    _BELL_CACHE[(full, gated)] = (now, rows)
    return rows


def _ba_light(c) -> str:
    """⚪ no closed trade · his window light on the win rate · never green on a record that has lost money. A thin
    record keeps its colour and the text beside it says (n, thin) (user 2026-11-23, on "⚪ 83% / +0.26R (6)": "mark
    this green instead of grey just write (thin)"); for two hours that evening under THIN_N was ⚪."""
    if not c:
        return "⚪"
    lt = tg_cells.light(c[0])
    return "🟡" if (lt == "🟢" and c[1] <= 0) else lt


def before_after(key, symbol, side, now: float | None = None, window_ts: float | None = None) -> str:
    """The two lines (see the block comment above). '' when the bell has no desk tier or on any error."""
    try:
        now = time.time() if now is None else float(now)
        rows = _bell_rows(key, is_stock(symbol), now)
        if rows is None:
            return ""
        sd = str(side or "").upper()
        who = {"LONG": "longs", "SHORT": "shorts"}.get(sd)
        mine = [(o, r) for s, o, r in rows if s == sd] if who else [(o, r) for _, o, r in rows]
        w_ = (who + " ") if who else ""
        bef = _cell(r for o, r in mine if o < RULE_SINCE_TS)
        aft = _cell(r for o, r in mine if o >= RULE_SINCE_TS)
        win = tg_cells.window_of(now if window_ts is None else float(window_ts))    # a TP1 ping: the window the bell rang in
        wc = _cell(r for o, r in mine if o >= RULE_SINCE_TS and tg_cells.window_of(o) == win)
        return (f"⏪ before the stop change: {_ba_light(bef)} {w_}{_rec(bef)}\n"
                f"⏩ after the stop change ({RULE_SINCE_LABEL}): {_ba_light(aft)} {w_}{_rec(aft)}"
                + (f" · {win} PKT {_ba_light(wc)} {_recw(wc)}" if wc else ""))
    except Exception:
        return ""


def with_record(text: str, sig: dict, key, now: float | None = None) -> str:
    """The card with the before / after block at its foot (once). The card comes back unchanged on any miss."""
    try:
        if INFO_SIMPLE:
            # 🟢 2026-12-09 (user: "keep the information buzz a little more precise there are too many green red
            # yellow"): the record lines come off and the one block of the bell's own cell goes on
            if not key:
                return text
            # 🟢 the same night ("where is the green light emoji gone … before the stop loss and after should be
            # there as well"): that block is record_block, the before / after lines back with their lights
            gl = (record_block if INFO_LIGHTS else green_line)(key, sig.get("symbol"), sig.get("side"), now)
            base = simplify(text)
            return (base + "\n" + gl) if gl else base
        if not key or "⏪ before the stop change" in str(text):
            return text
        ba = before_after(key, sig.get("symbol"), sig.get("side"), now)
        return (text + "\n" + ba) if ba else text
    except Exception:
        return text


# ───────── 🟢 THE GREEN LIST (user 2026-12-09) ─────────
# His words, after the tables of every stream by PKT window since the stop change: "We will only go with the ones now
# that are in green light, and we update the information to every signal buzz as well … We have to set the benchmark
# of being green 75% and above … remove what we have right now as signal stream buzz we only have the green trading
# ones" and then the list below, by class, side and window. "Dip entry bells for both long and short as per the
# green signals only." "For Coins: 1. We should have second leg x prime stream overall." "keep the information buzz
# a little more precise there are too many green red yellow, so keep it very understandable information."
#   · GREEN: the list exactly as he gave it. An entry bell rings only when its class, side and the PKT window of the
#     bell are on it. Every other entry bell is silent on the phone and keeps recording (desk tier, boards, demo).
#   · the dip bell has no fixed windows ("as per the green signals only"): it rings when its own cell (stock, that
#     side, the window of the dip) is at or over GREEN_BAR with an average R above zero, read live from the desk.
#   · the record on a bell is one short block (green_line): the cell the bell rang on, read live, with one mark
#     against his 75% bar. The before / after lines, the window lists, the replay lines, the clock stamps and the
#     gatekeeper line are taken off the card (simplify); nothing is deleted from the code. INFO_SIMPLE = False
#     prints the cards as they were on 8 Dec.
# Told to him with the list: picked from 22 days of a mostly falling market, many cells hold under ten trades, and
# walked forward a cell that was green with 10+ trades ran 64% / −0.04R (476) against 66% / +0.05R (2,055) for every
# fire. Two cells he listed were under his own bar on the day: stock strong trigger longs 13–17 PKT 73% / +0.04R (22)
# and stock confirmed entry longs 21–01 PKT 71% / +0.24R (14). Off entirely: agent_worker.TG_GREEN_ONLY = False.
# The same evening (user 2026-12-09): "switch to 70% instead of 75" → GREEN_BAR 75 → 70, one bar everywhere it is
# read (the mark on a bell, the dip bell's light, the weekly check). The dip bell: "ring under any revival that rang"
# "with the indicator of light attached to it" → it no longer waits for its own cell; it rings when the conviction
# revival it follows rang on the phone (GREEN_FOLLOW; the worker stamps that on the watch), and its block carries
# one light for the dip's own cell (bar_light). The weekly check: "The worker sends it weekly" → green_check.
GREEN_BAR = 70.0
RED_UNDER = 60.0                 # a bell's light: 🔴 under this win rate (tg_cells.YELLOW_W, his window light)
INFO_SIMPLE = True
# The night of 2026-12-09 (user: "where is the green light emoji gone ?? and it is very short it should have the
# previous one but a little shorter with it before the stop loss and after should be there as well. the right emoji
# is essential"): the block at the foot of a bell is record_block, the ⏪ before / ⏩ after lines back with a light
# each and the bell's window on a line of its own. Still off the card ("a little shorter"): the 🧪 replay lines, the
# older 🕐 clock stamps, the 🚦 gatekeeper line, the pair-record line and the window lists. False = the morning's
# two-line 📊 block with the ✅ / ⚠️ mark (green_line).
INFO_LIGHTS = True
ALL_DAY = frozenset(WINDOWS)
# 💡 2026-12-11 (user, asked whether the Kronos windows under 70% stay silent: "Ring them yellow"): a bell listed in
# all six windows is a windowed bell like any other. Its card ends with the 🕐 line and light of the window it rang
# in, the 📋 list prints the six windows each with its own light, the Monday check reads each window, and the
# demo's seat light is its window's. False = the reading of 9–10 Dec: one "rings every hour" line with the side's
# whole record and no window light.
DAY_AS_WINDOWS = True
# 📏 the 📋 list is one Telegram message a class (4,096 characters at most). The list only grows under the 70% rule,
# so a class whose message passes this length goes out as two: its longs, then its shorts.
LIST_MAX = 3600


def _whole_day(wins) -> bool:
    """True when a bell prints one whole-day line in place of its window's own (see DAY_AS_WINDOWS)."""
    return wins == ALL_DAY and not DAY_AS_WINDOWS


def _tg_len(text) -> int:
    """A message's length as Telegram counts it (UTF-16 units)."""
    return len(str(text).encode("utf-16-le")) // 2


GREEN: dict = {
    ("stock", "LONG"): {"conv_revival": frozenset({"01–05", "05–09", "13–17"}),
                        "trig_strong": frozenset({"01–05", "05–09", "13–17"}),
                        "elite_star": frozenset({"21–01", "09–13"}),
                        "elite_confirm": frozenset({"09–13", "13–17", "21–01"}),
                        # 💥🔮 the night of 9 Dec (user: "add strong trigger x kronos bell for stocks and deploy and
                        # also for coins"): the strong trigger with Kronos agreeing, every hour until 11 Dec.
                        # 2026-12-11 (user: "also for strong trigger x karnos as per the time stamps and win rates
                        # above 70% that goes to the telegram bells only. so do those changes as well for stocks
                        # and coins both even if its thin"): its windows at 70% or more won since 17 Nov on the
                        # 9 Dec ledger, marked to him in chat first, in all four blocks. Silent from here: stock
                        # longs 21–01 (50% on 4), stock shorts 21–01 (no trade), coin longs 01–05 (67% on 18) and
                        # 09–13 (63% on 19), coin shorts 13–17 (64% on 14). Coin shorts 17–21 is on by its win
                        # rate (73% on 15) with a losing average (−0.06R): its light is 🟡. A silent window comes
                        # back by itself at 70%+ (the 70% rule below).
                        # 2026-12-11, an hour later (user, asked whether the four windows under 70% stay silent:
                        # "Ring them yellow"): the four are back on and ring with their own light: stock longs
                        # 21–01 (50% on 4: its light is 🔴, the lights are as before, 🟡 from 60 to 70%), coin
                        # longs 01–05 and 09–13 and coin shorts 13–17 (all three 🟡). Stock shorts 21–01 holds no
                        # trade: it stays silent and joins at its first 70%+ read. So the bell is on every window
                        # but that one, and each window prints its own light (DAY_AS_WINDOWS).
                        # 2026-12-11, 15:40 PKT (user, on the table of what rings with its record and light,
                        # quoting the three rows "21–01 50% / −0.41R (4, thin) 🔴", "09–13 63% / −0.10R (19) 🟡",
                        # "13–17 64% / −0.08R (14) 🟡": "remove these three"): stock longs 21–01, coin longs
                        # 09–13 and coin shorts 13–17 are off the list and silent. Each comes back by itself at
                        # 70%+ (the 70% rule). Coin longs 01–05 stays: it read 70% / +0.05R (20) that day.
                        "trig_kr": frozenset({"01–05", "05–09", "09–13", "13–17", "17–21"})},
    ("stock", "SHORT"): {"conv_revival": frozenset({"01–05", "13–17", "21–01"}),
                         "trig_strong": frozenset({"09–13"}),
                         "elite_confirm": frozenset({"09–13", "21–01"}),
                         "trig_kr": frozenset({"01–05", "05–09", "09–13", "13–17", "17–21"})},
    # 🔥🥇 2026-12-11 (user, on the table of second leg × PRIME by PKT window since 17 Nov: "just deploy even if thin
    # only the ones for second leg x prime for the time staps that are 70% and above after 17th number first mark me
    # here and then we take these time stamps to telegram accordingly for second leg x prime"): the bell rings in the
    # windows that stood at 70% or more on the 9 Dec ledger, marked to him first: longs 01–05 (1 trade), 05–09 (1),
    # 17–21 (3), 21–01 (6); shorts 09–13 (4), 13–17 (1), 21–01 (1). Silent: longs 09–13 (no trade), 13–17 (0 of 1);
    # shorts 01–05 and 05–09 (no trade), 17–21 (1 of 2). Told to him: 20 trades in all, every window thin. From 9 Dec
    # until this it rang every hour on both sides ("We should have second leg x prime stream overall").
    ("coin", "LONG"): {"leg2_prime": frozenset({"01–05", "05–09", "17–21", "21–01"}),
                       "trig_kr": frozenset({"01–05", "05–09", "13–17", "17–21", "21–01"}),   # 💥🔮 2026-12-11: 09–13 off on his word ("remove these three"), as above
                       "conv_revival": frozenset({"13–17", "21–01"}),
                       "elite_star": frozenset({"21–01"}),                    # the gated star
                       "prime_trig": frozenset({"21–01", "01–05"}),
                       # 🏆 the night of 9 Dec, after the APEX V2 tables since the stop change (user: "coins short
                       # apex v2 we deploy 01-05, 09-13, 17-21 and 21-01 · longs 21-01 only"): every APEX V2 fire
                       "apex_v2_long": frozenset({"21–01"})},
    ("coin", "SHORT"): {"leg2_prime": frozenset({"09–13", "13–17", "21–01"}),     # 🔥🥇 2026-12-11, as above
                        "trig_kr": frozenset({"01–05", "05–09", "09–13", "17–21", "21–01"}),   # 💥🔮 2026-12-11: 13–17 off on his word, as above
                        "prime_trig": frozenset({"01–05", "05–09", "09–13", "21–01"}),
                        "conv_revival": frozenset({"09–13", "21–01"}),
                        "elite_confirm": frozenset({"21–01"}),
                        "elite_star": frozenset({"09–13"}),                   # the gated star
                        "apex_v2_short": frozenset({"01–05", "09–13", "17–21", "21–01"})},   # 🏆 the night of 9 Dec
}
GREEN_LIVE = frozenset()                     # a bell whose own live cell decides (the dip bell, 9 Dec morning only)
GREEN_FOLLOW = {"revival_dip": "conv_revival"}   # stocks: rings when the bell it follows rang on the phone
# ───────── ➕ THE 70% RULE: A SILENT WINDOW JOINS THE LIST BY ITSELF (user 2026-12-11) ─────────
# His words: "as per the percentages changes for the percentages as the time progress and no trade time stamps improve
# and have the percentage 70% that should automatically to be listed on the telegram this applies to all streams, it
# should automatically to be added to the telegram when timestamps performs good", and on the question whether a
# window also goes silent by itself under 70%: "no it should go silent just the emoji changed to yellow that is now.
# Deploy, 1. if the silent time stamps and no trade increases 70% and above it should be added to the telegram 2. it
# should have yellow if it falls under 70% this for every stream" (read as: it does NOT go silent, its light shows it).
#   · every bell the Monday check walks (CHECK_BELLS), each class, side and PKT window: a window that is not on the
#     list keeps its desk seat and its record while silent, so its cell fills by itself. Once its own record since the
#     stop rule reads GREEN_BAR or more won, on ANY number of trades ("even if its thin"), it joins: green_auto_scan
#     finds it, the worker writes one row to the signals stream AUTO_STREAM and sends one ➕ message, and from then on
#     green_windows / green_ok count it as listed. The win rate alone decides, as he worded it; the average R is on
#     the light.
#   · nothing leaves by itself: a window that joined, or one he listed, keeps ringing under 70% and its 🕐 line shows
#     🟡 (60–70%, or 70%+ on a losing average) or 🔴 (under 60%), the lights the bells already print. Off the list
#     only on his word (delete its AUTO_STREAM row, or take it off GREEN).
#   · told to him before the build: walked forward, fires taken while their window was already green with 10+ closes
#     ran 64% / −0.04R (476) against 66% / +0.05R (2,055) for every fire; a window with one trade joins on one win;
#     and add-only means the list only grows. AUTO_ADD = False puts the list back to GREEN alone.
AUTO_ADD = True
AUTO_STREAM = "green_auto"          # signals stream: one row per window that joined; tier = "class|SIDE|bell|window"
AUTO_TOLD = "green_auto_told"       # signals stream: one row per ➕ message that reached the phone (the worker's mark)
AUTO_TTL = 120.0
_AUTO_CACHE: dict = {}
_CONV_CACHE: dict = {}


def _conv_rows(stock: bool, now: float):
    """[(side, opened_at, pnl_r)] of the CONVICTION revivals entered at the GO (desk tier go_revived) for this class:
    the tier also holds the star revivals, which never ring this bell (they reply in the star's thread), so a seat
    whose nearest go_revived record within 25 minutes is a star's is left out. These are the rows his tables were
    built from. Cached STOCK_TTL; the whole tier on any error."""
    c = _CONV_CACHE.get(bool(stock))
    if c is not None and now - c[0] < STOCK_TTL:
        return c[1]
    rows = c[1] if c is not None else None
    try:
        import bisect
        import worker_store as _ws
        con = _ws._open()
        try:
            got = [(str(sym), str(s or "").upper(), float(o or 0.0), float(r)) for sym, s, o, r in con.execute(
                "SELECT symbol, side, opened_at, pnl_r FROM shadow_trades WHERE status='CLOSED' AND pnl_r IS NOT NULL AND tier=?",
                (("tok:" if stock else "") + "go_revived",))]
            stamps: dict = {}
            for ts, sym, sd, ex in con.execute(
                    "SELECT ts, symbol, side, extra FROM signals WHERE stream='go_revived' ORDER BY ts"):
                try:
                    star = bool((json.loads(ex or "{}") or {}).get("star"))
                except Exception:
                    star = False
                stamps.setdefault((str(sym), str(sd or "").upper()), []).append((float(ts), star))
        finally:
            con.close()
        keep = []
        for sym, s, o, r in got:
            L = stamps.get((sym, s), [])
            i = bisect.bisect_left(L, (o,))
            near = [x for x in L[max(0, i - 2):i + 2] if abs(x[0] - o) <= 1500]
            if near and min(near, key=lambda x: abs(x[0] - o))[1]:
                continue
            keep.append((s, o, r))
        rows = keep
    except Exception:
        if rows is None:
            rows = _bell_rows("conv_revival", stock, now)
    _CONV_CACHE[bool(stock)] = (now, rows)
    return rows


def _own_rows(key, stock: bool, now: float):
    """[(side, opened_at, pnl_r)]: every clean close of the bell's own desk seats for this class, any date.
    None when the bell has no desk record of its own."""
    k = str(key or "")
    if k == "revival_dip":
        return _stock_rows("revival_dip", now) if stock else []
    if k == "conv_revival":
        return _conv_rows(stock, now)
    return _bell_rows(k, stock, now)


def _green_rows(key, stock: bool, now: float):
    """_own_rows, opened since the stop rule. None when the bell has no desk record of its own."""
    rows = _own_rows(key, stock, now)
    if rows is None:
        return None
    return [(s, o, r) for s, o, r in rows if o >= RULE_SINCE_TS]


def green_added() -> dict:
    """➕ {(class, SIDE, bell key, window): (joined at, its record then)}: the windows the 70% rule has added, read
    from the ledger (signals stream AUTO_STREAM), cached AUTO_TTL on the wall clock. The first row of a window is the
    one that counts. {} when AUTO_ADD is off; the last good read on an error."""
    if not AUTO_ADD:
        return {}
    t = time.time()
    c = _AUTO_CACHE.get("rows")
    if c is not None and 0 <= t - c[0] < AUTO_TTL:
        return c[1]
    out = c[1] if c is not None else {}
    try:
        import worker_store as _ws
        con = _ws._open()
        try:
            got: dict = {}
            for ts, tier, extra in con.execute("SELECT ts, tier, extra FROM signals WHERE stream=? ORDER BY id", (AUTO_STREAM,)):
                p = str(tier or "").split("|")
                if len(p) != 4 or p[0] not in ("stock", "coin") or p[1] not in ("LONG", "SHORT") or p[3] not in WINDOWS:
                    continue
                rec = ""
                try:
                    rec = str((json.loads(extra or "{}") or {}).get("rec") or "")
                except Exception:
                    pass
                got.setdefault((p[0], p[1], p[2], p[3]), (float(ts or 0.0), rec))
            out = got
        finally:
            con.close()
    except Exception:
        pass
    _AUTO_CACHE["rows"] = (t, out)
    return out


def _added_windows(cls: str, sd: str, key: str) -> frozenset:
    """The windows the 70% rule added for this class, side and bell (empty when none, or AUTO_ADD off)."""
    if not AUTO_ADD:
        return frozenset()
    return frozenset(w for (c, s_, k, w) in green_added() if c == cls and s_ == sd and k == key)


def green_own(key, symbol, side):
    """The PKT windows HE listed for this bell, class and side (GREEN alone, without the windows that joined)."""
    return GREEN.get(("stock" if is_stock(symbol) else "coin", str(side or "").upper()), {}).get(str(key or ""), frozenset())


def green_windows(key, symbol, side):
    """The PKT windows this bell rings in for this class and side (a frozenset, empty when it rings nowhere): the
    windows he listed and, since 2026-12-11, the windows the 70% rule added (green_added)."""
    cls, sd, k = ("stock" if is_stock(symbol) else "coin"), str(side or "").upper(), str(key or "")
    wins = GREEN.get((cls, sd), {}).get(k, frozenset())
    add = _added_windows(cls, sd, k)
    return (wins | add) if add else wins


def green_auto_scan(now: float | None = None) -> list:
    """➕ -> [(class, SIDE, bell key, window, cell)]: every silent window (not listed, not joined yet) of the bells
    the Monday check walks whose own record since the stop rule now reads GREEN_BAR or more won, on any number of
    trades. The win rate is read as a bell prints it (_shown). [] when AUTO_ADD is off. Never raises."""
    out = []
    try:
        if not AUTO_ADD:
            return out
        now = time.time() if now is None else float(now)
        have = green_added()
        for cls in ("stock", "coin"):
            for sd in ("LONG", "SHORT"):
                listed = GREEN.get((cls, sd), {})
                for name in CHECK_BELLS[cls]:
                    key = ("apex_v2_short" if sd == "SHORT" else "apex_v2_long") if name == "apex_v2" else name
                    rows = _green_rows(key, cls == "stock", now)
                    if not rows:
                        continue
                    wins = listed.get(key, frozenset())
                    for w in WINDOWS:
                        if w in wins or (cls, sd, key, w) in have:
                            continue
                        c = _cell(r for s_, o, r in rows if s_ == sd and tg_cells.window_of(o) == w)
                        if c and _shown(c)[0] >= GREEN_BAR:
                            out.append((cls, sd, key, w, c))
    except Exception:
        return []
    return out


def green_auto_label(cls, sd, key, w) -> str:
    """'coin shorts · conviction revival · 05–09', as the Monday check names a window."""
    name = "apex_v2" if str(key).startswith("apex_v2") else str(key)
    return (f"{cls} {str(sd).lower()}s · " + ("gated star" if (name == "elite_star" and cls == "coin") else CHECK_NAME.get(name, name))
            + f" · {w}")


def green_auto_card(items, now: float | None = None) -> str:
    """➕ One Telegram message for the windows that just joined: items = [(class, SIDE, bell key, window, record
    text)], the record as it read when the window joined (its light first)."""
    now = time.time() if now is None else float(now)
    items = list(items)
    bar = f"{GREEN_BAR:.0f}%"
    lines = [f"➕ *ADDED TO YOUR GREEN LIST* · {time.strftime('%a %d %b', time.gmtime(now + 5 * 3600))} · {_hm(now)} PKT",
             f"silent windows that now read {bar}+ won since {RULE_SINCE_LABEL}: their bells ring from here"]
    for cls, sd, key, w, rec in items[:CHECK_MAX_LINES]:
        lines.append(f"• {green_auto_label(cls, sd, key, w)}: {rec}")
    if len(items) > CHECK_MAX_LINES:
        lines.append(f"… and {len(items) - CHECK_MAX_LINES} more (the 📋 list shows every one)")
    lines.append(f"A window stays on once it joins. Under {bar} it keeps ringing and its light shows it.")
    return "\n".join(lines)


def green_cell(key, symbol, side, ts: float, now: float | None = None):
    """(win %, average R, trades) or None: this bell's closed desk seats of this class and side since the stop rule,
    in the PKT window of `ts`; every hour for a bell that is on the list for the whole day."""
    now = time.time() if now is None else float(now)
    rows = _green_rows(key, is_stock(symbol), now)
    if not rows:
        return None
    sd = str(side or "").upper()
    if _whole_day(green_windows(key, symbol, side)):
        return _cell(r for s, _, r in rows if s == sd)
    win = tg_cells.window_of(float(ts))
    return _cell(r for s, o, r in rows if s == sd and tg_cells.window_of(o) == win)


def _shown(c):
    """(win %, average R) as a bell prints them ('70%', '+0.08R'): the light is read on these, so the emoji never
    disagrees with the number beside it (69.6% prints 70% and is at a 70% bar)."""
    return float(f"{c[0]:.0f}"), float(f"{c[1]:.2f}")


def _over_bar(c) -> bool:
    if not c:
        return False
    w, r = _shown(c)
    return w >= GREEN_BAR and r > 0


def bar_light(c) -> str:
    """One light against his bar for a (win %, average R, trades) cell: 🟢 at or over GREEN_BAR with an average R
    above zero · 🔴 under RED_UNDER · 🟡 between, or at the bar on a losing average · ⚪ no closed trade."""
    if not c:
        return "⚪"
    if _over_bar(c):
        return "🟢"
    return "🔴" if _shown(c)[0] < RED_UNDER else "🟡"


def green_ok(key, symbol, side, now: float | None = None, rang=None):
    """-> (rings, why). The green list's word on one entry bell, at the moment it would ring: its class, side and
    the PKT window of `now` must be on GREEN. A bell in GREEN_FOLLOW (the stock dip bell) has no windows of its own:
    it rings when the bell it follows rang on the phone (`rang`, the worker's own stamp; None = not known = silent).
    Raises on nothing the caller should catch as a ring: an error in the live read comes back False."""
    now = time.time() if now is None else float(now)
    k, sd = str(key or ""), str(side or "").upper()
    stock = is_stock(symbol)
    who = f"{'stock' if stock else 'coin'} {sd.lower()}s"
    win = tg_cells.window_of(now)
    if k in GREEN_FOLLOW:
        if not stock:
            return False, f"{k} rings on stocks only"
        par = LABEL.get(GREEN_FOLLOW[k], GREEN_FOLLOW[k])
        if rang:
            return True, f"{who}: its {par} rang on the phone"
        return False, (f"{who}: its {par} did not ring on the phone" if rang is not None
                       else f"{who}: not known whether its {par} rang")
    if k in GREEN_LIVE:
        if not stock:
            return False, f"{k} rings on stocks only"
        try:
            c = green_cell(k, symbol, sd, now, now)
        except Exception as exc:
            return False, f"the live cell could not be read ({str(exc)[:40]})"
        if _over_bar(c):
            return True, f"{who} {win} PKT {c[0]:.0f}% / {c[1]:+.2f}R ({c[2]}): at or over {GREEN_BAR:.0f}%"
        return False, (f"{who} {win} PKT {c[0]:.0f}% / {c[1]:+.2f}R ({c[2]}): under {GREEN_BAR:.0f}%" if c
                       else f"{who} {win} PKT has no closed trade yet")
    wins = green_windows(k, symbol, sd)
    if not wins:
        return False, f"{k} is not on the green list for {who}"
    if win not in wins:
        return False, f"{k} {who}: {win} PKT is not on the green list"
    if win not in green_own(k, symbol, sd):      # ➕ 2026-12-11: a window the 70% rule added
        return True, f"{k} {who} {win} PKT is on the green list (➕ joined at {GREEN_BAR:.0f}%+)"
    return True, f"{k} {who} {win} PKT is on the green list"


def green_line(key, symbol, side, now: float | None = None, window_ts: float | None = None) -> str:
    """The record on a bell, two short lines, read live from the desk:
        📊 stock longs · 05–09 PKT · on your list
        83% won · +0.39R · 54 trades since 17 Nov · ✅ meets your 75% bar
    The cell is the bell's own closed desk seats of this class and side since the stop rule in the PKT window the
    bell rang in (`window_ts`, a TP1 ping; else `now`); every hour for a bell listed for the whole day. One mark:
    ✅ at or over GREEN_BAR with an average R above zero, ⚠️ otherwise. '' when the bell has no record of its own."""
    try:
        now = time.time() if now is None else float(now)
        k, sd = str(key or ""), str(side or "").upper()
        stock = is_stock(symbol)
        if _green_rows(k, stock, now) is None or sd not in ("LONG", "SHORT"):
            return ""
        ts = now if window_ts is None else float(window_ts)
        win = tg_cells.window_of(ts)
        if k in GREEN_FOLLOW:
            return _follow_line(k, stock, sd, win, now)
        wins = green_windows(k, symbol, sd)
        where = "every hour" if _whole_day(wins) else f"{win} PKT"
        listed = bool(wins) and (wins == ALL_DAY or win in wins)
        head = (f"📊 {'stock' if stock else 'coin'} {sd.lower()}s · {where}"
                + (" · on your list" if listed else f" · rings only at {GREEN_BAR:.0f}%+" if k in GREEN_LIVE else ""))
        c = green_cell(k, symbol, sd, ts, now)
        if not c:
            return head + f"\nno closed trade here since {RULE_SINCE_LABEL}"
        w, r, n = c
        mark = (f"✅ meets your {GREEN_BAR:.0f}% bar" if _over_bar(c)
                else f"⚠️ {GREEN_BAR:.0f}%+ won but the average trade lost" if w >= GREEN_BAR
                else f"⚠️ under your {GREEN_BAR:.0f}% bar")
        return (head + f"\n{w:.0f}% won · {r:+.2f}R · {n} trade{'' if n == 1 else 's'} since {RULE_SINCE_LABEL}"
                + (" (few)" if n < tg_cells.THIN_N else "") + f" · {mark}")
    except Exception:
        return ""


def _won(c, since: bool = True) -> str:
    """'83% won · +0.39R · 54 trades since 17 Nov', with ' (few)' under THIN_N trades."""
    w, r, n = c
    return (f"{w:.0f}% won · {r:+.2f}R · {n} trade{'' if n == 1 else 's'}" + (f" since {RULE_SINCE_LABEL}" if since else "")
            + (" (few)" if n < tg_cells.THIN_N else ""))


def _follow_line(key, stock: bool, sd: str, win: str, now: float) -> str:
    """The dip bell's block (user 2026-12-09: "with the indicator of light attached to it"). It rings under a revival
    that rang, so the block says how the DIP entries themselves have done, with one light (bar_light) on the cell of
    this side in this window, then this side's whole record in plain text (the window cells are small):
        🟢 dip entries · stock longs · 09–13 PKT
        100% won · +1.03R · 1 trade since 17 Nov (few)
        all windows: 80% won · +0.42R · 10 trades"""
    rows = [(o, r) for s, o, r in (_green_rows(key, stock, now) or []) if s == sd]
    c = _cell(r for o, r in rows if tg_cells.window_of(o) == win)
    a = _cell(r for _, r in rows)
    out = [f"{bar_light(c)} dip entries · {'stock' if stock else 'coin'} {sd.lower()}s · {win} PKT",
           _won(c) if c else f"no closed trade here since {RULE_SINCE_LABEL}"]
    if a and (not c or a[2] != c[2]):
        out.append("all windows: " + _won(a, since=False))
    return "\n".join(out)


def record_block(key, symbol, side, now: float | None = None, window_ts: float | None = None) -> str:
    """The record at the foot of an entry bell and of its TP1 ping, since the night of 2026-12-09 (user, on the one
    block of that morning: "where is the green light emoji gone ?? and it is very short it should have the previous
    one but a little shorter with it before the stop loss and after should be there as well. the right emoji is
    essential"). The previous two lines are back, each with its light, and the bell's window has a line of its own:
        ⏪ before the stop change: 🔴 shorts 54% / +0.12R (496)
        ⏩ after the stop change (17 Nov): 🟢 shorts 80% / +0.57R (30)
        🕐 21–01 PKT · on your list: 🟢 89% / +0.61R (19)
    The rows are the bell's own closed desk seats of this class and side (the conviction revival without the star
    revivals, the coin star gated: as his tables). Every light is bar_light, so 🟢 means his bar: GREEN_BAR or more
    with the average trade above zero. The ⏪ line is left out when nothing closed before the change (the dip bell
    began after it). A bell listed for the whole day has no window line. '' when the bell has no record of its own."""
    try:
        now = time.time() if now is None else float(now)
        k, sd = str(key or ""), str(side or "").upper()
        stock = is_stock(symbol)
        rows = _own_rows(k, stock, now)
        if rows is None or sd not in ("LONG", "SHORT"):
            return ""
        who = sd.lower() + "s"
        mine = [(o, r) for s, o, r in rows if s == sd]
        bef = _cell(r for o, r in mine if o < RULE_SINCE_TS)
        aft = _cell(r for o, r in mine if o >= RULE_SINCE_TS)
        win = tg_cells.window_of(now if window_ts is None else float(window_ts))    # a TP1 ping: the window the bell rang in
        wins = green_windows(k, symbol, sd)
        out = []
        if bef:
            out.append(f"⏪ before the stop change: {bar_light(bef)} {who} {_rec(bef)}")
        out.append(f"⏩ {'dip entries ' if k in GREEN_FOLLOW else ''}after the stop change ({RULE_SINCE_LABEL}): {bar_light(aft)} {who} {_rec(aft)}"
                   + (" · rings every hour, on your list" if _whole_day(wins) else ""))
        if not _whole_day(wins):
            wc = _cell(r for o, r in mine if o >= RULE_SINCE_TS and tg_cells.window_of(o) == win)
            out.append(f"🕐 {win} PKT" + ((" · on your list" + ("" if win in green_own(k, symbol, sd) else " ➕")) if win in wins else "")
                       + f": {bar_light(wc)} " + (_rec(wc) if wc else "no trade here yet"))
        return "\n".join(out)
    except Exception:
        return ""


# what comes off an entry card when INFO_SIMPLE is on: every record line the card was built with, replaced by one
# block (record_block; green_line while INFO_LIGHTS is off)
_SIMPLE_DROP = ("⏪ before the stop change", "⏩ after the stop change", "⏩ dip entries ", "🧪 ", "🏦 ", "🕐 ", "🚦 ", "📊 ", "pair ",
                # the dip bell's own block (so with_record twice never stacks it)
                "🟢 dip entries", "🟡 dip entries", "🔴 dip entries", "⚪ dip entries", "all windows: ")
_SIMPLE_SWAP = ((" · 🟢 WITH THE MARKET", " · with the market"), (" · 🟡 BTC ABOVE ITS 50-DAY", " · BTC above its 50-day"))


def simplify(text: str) -> str:
    """An entry card without its record lines (the header, the plan, what fired, the session and the reads stay)."""
    lines = str(text).split("\n")
    out = lines[:1]
    for ln in lines[1:]:
        t = ln.lstrip()
        if t.startswith(_SIMPLE_DROP):
            continue
        # the second line of a block green_line already put on this card (so the block is never stacked)
        if t.startswith("no closed trade here since") or (t[:1].isdigit() and "% won · " in t[:12]):
            continue
        out.append(ln)
    for a, b in _SIMPLE_SWAP:
        out[0] = out[0].replace(a, b)
    return "\n".join(out)


def reply_line(tier: str, side, ts: float, now: float | None = None) -> str:
    """The record line of a reply in a stock star's thread: the stock line as it was, or with INFO_SIMPLE one line,
    '📊 stock longs · 09–13 PKT: 78% won · +0.37R · 9 trades since 17 Nov', the tok:<tier> seats of that side
    opened since the stop rule in the window of `ts`."""
    if not INFO_SIMPLE:
        return stock_line(tier, side, ts)
    try:
        now = time.time() if now is None else float(now)
        sd = str(side or "").upper()
        win = tg_cells.window_of(float(ts))
        c = _cell(r for s, o, r in _stock_rows(str(tier), now)
                  if s == sd and o >= RULE_SINCE_TS and tg_cells.window_of(o) == win)
        if INFO_LIGHTS:      # the bell's own window line, with its light
            return f"🕐 {win} PKT, stock {sd.lower()}s since {RULE_SINCE_LABEL}: {bar_light(c)} " + (_rec(c) if c else "no trade here yet")
        head = f"📊 stock {sd.lower()}s · {win} PKT: "
        if not c:
            return head + f"no closed trade here since {RULE_SINCE_LABEL}"
        return (head + f"{c[0]:.0f}% won · {c[1]:+.2f}R · {c[2]} trade{'' if c[2] == 1 else 's'} since {RULE_SINCE_LABEL}"
                + (" (few)" if c[2] < tg_cells.THIN_N else ""))
    except Exception:
        return ""


# ───────── 🗓 the weekly green list check (user 2026-12-09: "The worker sends it weekly") ─────────
# His question: "green might become yellow and yellow to green … change the signal buzz accordingly … every week if
# there is a need. how can we do so ? … either manually like i uplaod the latest or you can do it on your own".
# The option he took: once a week the worker sends ONE message, read from its own live ledger: the windows on his
# list that are now under the bar, and the windows that are not on his list and are now at the bar or over it with
# CHECK_MIN_N or more trades. Nothing moves by itself: the list changes only on his word.
CHECK_WDAY, CHECK_HOUR = 0, 9          # Monday 09:00 PKT
CHECK_MIN_N = 10                       # a window that is not on the list is named only with this many closed trades
CHECK_MAX_LINES = 18                   # a part of the message never runs longer (Telegram's 4,096 characters)
CHECK_STREAM = "green_check"           # signals stream: one row per message sent (the worker's "already sent" mark)
# the bells the check walks, by class: the ones that can ring on that class (apex_v2 = the side's own APEX V2 bell)
CHECK_BELLS = {"stock": ("conv_revival", "trig_strong", "trig_kr", "elite_star", "elite_confirm"),
               "coin": ("leg2_prime", "trig_kr", "conv_revival", "elite_star", "elite_confirm", "prime_trig", "apex_v2", "star_takenow")}
CHECK_NAME = {"conv_revival": "conviction revival", "trig_strong": "strong trigger", "elite_star": "elite star",
              "trig_kr": "strong trigger × Kronos",
              "elite_confirm": "confirmed entry", "prime_trig": "PRIME × strong trigger", "leg2_prime": "second leg × PRIME",
              "apex_v2": "APEX V2", "star_takenow": "star × take-now"}


def check_slot(now: float) -> float:
    """Epoch of the latest weekly slot (CHECK_WDAY, CHECK_HOUR:00 PKT) at or before `now`."""
    now = float(now)
    t = time.gmtime(now + 5 * 3600)                     # the PKT wall clock
    into_week = ((t.tm_wday - CHECK_WDAY) % 7) * 86400 + t.tm_hour * 3600 + t.tm_min * 60 + t.tm_sec
    slot = now - into_week + CHECK_HOUR * 3600
    return slot if slot <= now else slot - 7 * 86400


def green_check_cells(now: float | None = None):
    """-> (under, extra, thin, empty). under = [(label, cell)] the windows on his list that are not over the bar now;
    extra = [(label, cell)] windows NOT on his list that are over the bar with CHECK_MIN_N+ trades; thin = how many
    more are over the bar on fewer trades; empty = listed windows with no closed trade yet. Cells as on the bells:
    the bell's own closed desk seats of that class and side since the stop rule, by the PKT window of the open."""
    now = time.time() if now is None else float(now)
    under, extra, thin, empty = [], [], 0, 0
    for cls in ("stock", "coin"):
        for sd in ("LONG", "SHORT"):
            listed = GREEN.get((cls, sd), {})
            for name in CHECK_BELLS[cls]:
                key = ("apex_v2_short" if sd == "SHORT" else "apex_v2_long") if name == "apex_v2" else name
                rows = _green_rows(key, cls == "stock", now)
                if rows is None:
                    continue
                mine = [(o, r) for s, o, r in rows if s == sd]
                wins = listed.get(key, frozenset()) | _added_windows(cls, sd, key)      # ➕ joined windows are listed
                who = f"{cls} {sd.lower()}s · " + ("gated star" if (name == "elite_star" and cls == "coin") else CHECK_NAME[name])
                if _whole_day(wins):
                    c = _cell(r for _, r in mine)
                    if not c:
                        empty += 1
                    elif not _over_bar(c):
                        under.append((who + " · every hour", c))
                    continue
                for w in WINDOWS:
                    c = _cell(r for o, r in mine if tg_cells.window_of(o) == w)
                    if w in wins:
                        if not c:
                            empty += 1
                        elif not _over_bar(c):
                            under.append((f"{who} · {w}", c))
                    elif _over_bar(c):
                        if c[2] >= CHECK_MIN_N:
                            extra.append((f"{who} · {w}", c))
                        else:
                            thin += 1
    return under, extra, thin, empty


def green_check(now: float | None = None) -> str:
    """🗓 The weekly message (see the block comment above). Plain lines, one mark a part, no lights on the rows."""
    now = time.time() if now is None else float(now)
    under, extra, thin, empty = green_check_cells(now)
    bar = f"{GREEN_BAR:.0f}%"

    def row(lab, c):
        return (f"• {lab}: {c[0]:.0f}% · {c[1]:+.2f}R · {c[2]}" + (" (few)" if c[2] < tg_cells.THIN_N else ""))

    def part(items):
        out = [row(lab, c) for lab, c in items[:CHECK_MAX_LINES]]
        if len(items) > CHECK_MAX_LINES:
            out.append(f"… and {len(items) - CHECK_MAX_LINES} more")
        return out

    lines = [f"🗓 *WEEKLY GREEN LIST CHECK* · {time.strftime('%a %d %b', time.gmtime(now + 5 * 3600))} · {_hm(now)} PKT",
             f"your bar: {bar} won with the average trade above zero · trades since {RULE_SINCE_LABEL} · win % · average R · trades",
             ""]
    if under:
        lines.append(f"⚠️ *On your list, now under the bar* ({len(under)})")
        lines += part(under)
    else:
        lines.append(f"✅ *Every window on your list with a closed trade is at {bar} or more*")
    if empty:
        lines.append(f"listed with no closed trade yet: {empty}")
    lines.append("")
    if extra:
        lines.append(f"🟢 *Not on your list, now at {bar}+* with {CHECK_MIN_N} or more trades ({len(extra)})")
        lines += part(extra)
    else:
        lines.append(f"🟢 *Not on your list, now at {bar}+* with {CHECK_MIN_N} or more trades: none")
    if thin:
        lines.append(f"at {bar}+ on under {CHECK_MIN_N} trades: {thin} more window{'' if thin == 1 else 's'}, left out as too few to read")
    try:
        dips = []
        for sd in ("LONG", "SHORT"):
            c = _cell(r for s, _, r in (_green_rows("revival_dip", True, now) or []) if s == sd)
            dips.append(f"stock {sd.lower()}s " + (f"{bar_light(c)} {c[0]:.0f}% · {c[1]:+.2f}R · {c[2]}"
                                                    + (" (few)" if c[2] < tg_cells.THIN_N else "") if c else "⚪ no closed trade"))
        lines += ["", "dip entries (they ring under a revival that rang): " + " · ".join(dips)]
    except Exception:
        pass
    lines += ["", (f"A silent window joins your list by itself once it reads {bar}+ won (➕). Nothing leaves it without your word."
                   if AUTO_ADD else "Nothing moves on or off the list by itself: it changes only on your word.")]
    return "\n".join(lines)


# ───────── 📋 the list itself as a message (the night of 2026-12-09) ─────────
# User 2026-12-09, on the table of what rings: "answer this on telegram buzz with data like winrates and emjis so i
# know". Two messages, stocks then coins: every bell on his list with the PKT windows it rings in, each window with
# the light and the record a bell prints for it (the bell's own closed desk seats of that class and side since the
# stop rule), and the bell's whole day beside them for reference. The worker sends them once for the list as it
# stands: green_list_tag is its "already sent" mark, so a deploy that changes the list sends the new one and a
# restart sends nothing. Not under the weekly check: he chose "now only" (agent_worker.GREEN_LIST_WEEKLY).
LIST_STREAM = "green_list"             # signals stream: one row per list sent (tier = green_list_tag())
LIST_ORDER = {"stock": ("conv_revival", "trig_strong", "trig_kr", "elite_star", "elite_confirm"),
              "coin": ("leg2_prime", "trig_kr", "conv_revival", "elite_star", "elite_confirm", "prime_trig", "apex_v2_short", "apex_v2_long",
                       "star_takenow")}      # star × take-now: not on his list, shown only if the 70% rule adds a window
LIST_NAME = {"conv_revival": "💎⚡ *Conviction revival*", "trig_strong": "💥 *Strong trigger*", "elite_star": "⭐ *Elite star*",
             "trig_kr": "💥🔮 *Strong trigger × Kronos*",
             "elite_confirm": "💎✅ *Confirmed entry*", "prime_trig": "💥🥇 *PRIME × strong trigger*",
             "leg2_prime": "🔥🥇 *Second leg × PRIME*", "apex_v2_short": "🏆 *APEX V2*", "apex_v2_long": "🏆 *APEX V2*",
             "star_takenow": "⭐✅🔥 *Star × take now*"}


def green_list_tag() -> str:
    """A short tag of the list as it stands (its bells, windows, the bar, the dip rule). The same list gives the same
    tag on every run, so the worker can tell 'this list was already sent' across restarts."""
    import hashlib
    body = repr(sorted((c, s, k, tuple(w for w in WINDOWS if w in ws)) for (c, s), d in GREEN.items() for k, ws in d.items()))
    body += f"|{GREEN_BAR:g}|{sorted(GREEN_FOLLOW.items())}" + ("|auto70" if AUTO_ADD else "")
    return hashlib.sha1(body.encode("utf-8")).hexdigest()[:10]


def green_list_card(now: float | None = None) -> list:
    """📋 [stocks message, coins message]: what rings, with the light and the record of every ringing window, read
    live from the desk. Each is one Telegram message; a class whose message would pass LIST_MAX goes out as two,
    its longs and then its shorts. Never raises ([] on an error)."""
    try:
        now = time.time() if now is None else float(now)
        stamp = f"{time.strftime('%a %d %b', time.gmtime(now + 5 * 3600))} · {_hm(now)} PKT"
        bar = f"{GREEN_BAR:.0f}%"

        def rec(c):
            return f"{bar_light(c)} " + (_rec(c) if c else "no trade yet")

        out = []
        for cls, head in (("stock", "🏦 STOCKS"), ("coin", "🪙 COINS")):
            body, cells, thin, plus, mid = [], 0, 0, 0, 0
            for sd, mark in (("LONG", "🔺"), ("SHORT", "🔻")):
                if sd == "SHORT":
                    mid = len(body)                 # where the shorts begin (a message too long is cut here)
                listed = GREEN.get((cls, sd), {})
                part = []
                for key in LIST_ORDER[cls]:
                    own = listed.get(key) or frozenset()
                    wins = own | _added_windows(cls, sd, key)      # ➕ his windows and the ones that joined
                    if not wins:
                        continue
                    mine = [(o, r) for s, o, r in (_green_rows(key, cls == "stock", now) or []) if s == sd]
                    day = _cell(r for _, r in mine)
                    name = LIST_NAME.get(key, f"*{key}*") + (" (gated)" if (key == "elite_star" and cls == "coin") else "")
                    if _whole_day(wins):
                        part += [f"{name} · rings every hour", f"• all 24h: {rec(day)}"]
                        cells, thin = cells + 1, thin + (1 if (not day or day[2] < tg_cells.THIN_N) else 0)
                        continue
                    part.append(f"{name} · rings " + ("every hour" if wins == ALL_DAY else ", ".join(w for w in WINDOWS if w in wins)))
                    for w in WINDOWS:
                        if w in wins:
                            c = _cell(r for o, r in mine if tg_cells.window_of(o) == w)
                            part.append(f"• {w}: {rec(c)}" + ("" if w in own else " ➕"))
                            plus += 0 if w in own else 1
                            cells, thin = cells + 1, thin + (1 if (not c or c[2] < tg_cells.THIN_N) else 0)
                    part.append(f"• all 24h, for reference: {rec(day)}")
                if part:
                    body += ["", f"{mark} *{cls.upper()} {sd}S*"] + part
            if cls == "stock" and GREEN_FOLLOW:
                dips = _green_rows("revival_dip", True, now) or []
                body += ["", "💎⚡🔻 *Revival dip* · rings under any stock revival that rang"]
                for sd in ("LONG", "SHORT"):
                    body.append(f"• {sd.lower()}s: {rec(_cell(r for s, _, r in dips if s == sd))}")
            lines = [f"📋 *YOUR GREEN LIST · {head}* · {stamp}",
                     f"what rings now, with its record since {RULE_SINCE_LABEL} (the stop change): win % / average R (closed trades)",
                     f"🟢 {bar}+ with the average above zero · 🟡 {RED_UNDER:.0f}–{bar[:-1]}% or a losing average · 🔴 under {RED_UNDER:.0f}% · ⚪ no trade yet",
                     f"⚠️ {thin} of {cells} ringing windows hold under {tg_cells.THIN_N} trades (thin): too few to trust yet"]
            if plus:
                lines.append(f"➕ {plus} joined by {'itself' if plus == 1 else 'themselves'} on reaching {bar}+")
            if _tg_len("\n".join(lines + body)) > LIST_MAX and 0 < mid < len(body):
                out.append("\n".join(lines + body[:mid]))
                out.append("\n".join([f"📋 *YOUR GREEN LIST · {head}* · continued"] + body[mid:]))
            else:
                out.append("\n".join(lines + body))
        if out:
            out[-1] += ("\n\n" + (f"A silent window joins by itself once it reads {bar}+ won (➕). Nothing leaves the list without your word: "
                                   f"under {bar} a window keeps ringing and its light shows it. " if AUTO_ADD
                                   else "The list changes only on your word. ")
                        + "🗓 The Monday check names any window that falls under the bar.")
        return out
    except Exception:
        return []


def stock_trigger_card(a: dict, px: float, now: float) -> str:
    """💥 STRONG TRIGGER on a tokenized stock (a bell since 2026-12-09, in the green-list windows): the armed level
    broke, entered at the break. a = the armed level's dict (symbol, base, side, stop, tp1, tp2, trigger, conf)."""
    side = str(a.get("side") or "").upper()
    lvl = ""
    try:
        if a.get("trigger"):
            lvl = f"broke its armed level `{float(a['trigger']):g}`: entered at the break"
    except (TypeError, ValueError):
        lvl = ""
    return _join([f"💥 *STRONG TRIGGER · STOCK — {_base(a)} {side} · TAKE · {_hm(now)} PKT*",
                  _plan(px, a["stop"], a["tp1"], a.get("tp2"))
                  + (f" · conf {a['conf']}" if a.get("conf") is not None else ""),
                  lvl or "broke its armed level: entered at the break", us_session(now)])


def trigger_kr_card(a: dict, px: float, now: float) -> str:
    """💥🔮 STRONG TRIGGER × KRONOS (a bell since the night of 2026-12-09, stocks and coins, every hour; user: "add
    strong trigger x kronos bell for stocks and deploy and also for coins"): the armed level broke and the cached
    Kronos forecast points the same way; entered at the break. a = the armed level's dict (symbol, base, side, stop,
    tp1, tp2, trigger, conf). The record block under it is the bell's own desk tier, trig_strong_kr."""
    side = str(a.get("side") or "").upper()
    stock = is_stock(a.get("symbol"))
    lvl = ""
    try:
        if a.get("trigger"):
            lvl = f"broke its armed level `{float(a['trigger']):g}`: entered at the break"
    except (TypeError, ValueError):
        lvl = ""
    return _join([f"💥🔮 *STRONG TRIGGER × KRONOS{' · STOCK' if stock else ''} — {_base(a)} {side} · TAKE · {_hm(now)} PKT*",
                  _plan(px, a["stop"], a["tp1"], a.get("tp2"))
                  + (f" · conf {a['conf']}" if a.get("conf") is not None else ""),
                  lvl or "broke its armed level: entered at the break",
                  f"🔮 Kronos agrees: its forecast points {'up' if side == 'LONG' else 'down'}",
                  us_session(now) if stock else ""])


# ───────── 🏦 the conviction revival DIP bell (stocks only, longs and shorts apart) ─────────
# User 2026-11-29, after the dip study: "just do this for stocks please, I just want to check we will mute it. Just
# have this for stocks only but make sure you have this seperately for both longs and shorts" · "by dips i meant both
# ways". A conviction revival on a tokenized stock rang at its GO price; within 24 hours, before TP1, price moved a
# quarter of the way from that price to the plan's stop (down for a long, up for a short). The bell offers a second
# entry at the live price with the revival's own stop and TP1. Its desk tier is tok:revival_dip, so the card's live
# record is this bell's own, by side. The replay numbers are fixed text from the 29 Nov study (15m candles, entry at
# the close of the candle that touched the level): not live, not proof; the worker looks about every ten minutes.
REVIVAL_DIP_REPLAY = {
    "LONG": "replay on candles, before this bell existed: 80% / +0.48R (5, thin) since the stop change · 48% / −0.09R (23) before it",
    "SHORT": "replay on candles, before this bell existed: 100% / +1.01R (15) since the stop change · 54% / +0.13R (11) before it"}


def revival_dip_line(side, now: float | None = None) -> str:
    """'📊 this bell, stock longs, live: 🟢 80% / +0.48R (5, thin) · 21–01 PKT 🟢 100% (2, thin)': the bell's own closed
    desk seats for this side (tok:revival_dip), with this window's cell when it has a trade. '' on error."""
    try:
        now = time.time() if now is None else float(now)
        sd = str(side or "").upper()
        who = {"LONG": "longs", "SHORT": "shorts"}.get(sd, "both sides")
        mine = [(o, r) for s, o, r in _stock_rows("revival_dip", now) if s == sd]
        c = _cell(r for _, r in mine)
        if not c:
            return f"📊 this bell, stock {who}, live: ⚪ no closed trade yet"
        win = tg_cells.window_of(now)
        wc = _cell(r for o, r in mine if tg_cells.window_of(o) == win)
        return (f"📊 this bell, stock {who}, live: {_ba_light(c)} {_rec(c)}"
                + (f" · {win} PKT {_ba_light(wc)} {_recw(wc)}" if wc else ""))
    except Exception:
        return ""


def revival_dip_card(w: dict, px, now: float) -> str:
    """💎⚡🔻 REVIVAL DIP (a long) / 💎⚡🔺 (a short): see the block comment above. w = the worker's watch entry
    (symbol, base, side, buzz, stop, tp1, tp2, armed_at)."""
    side = str(w.get("side") or "").upper()
    lng = side == "LONG"
    buzz, e = float(w["buzz"]), float(px)
    off = abs(e - buzz) / buzz * 100.0
    return _join([f"{'💎⚡🔻' if lng else '💎⚡🔺'} *REVIVAL DIP · STOCK — {_base(w)} {side} · {_hm(now)} PKT*",
                  # "fired at", not "rang at", since 2026-12-09: under the green list the revival itself may have been silent
                  f"the conviction revival fired at `{buzz:g}` ({_hm(w.get('armed_at') or now)} PKT) · price is now {off:.1f}% "
                  f"{'under' if lng else 'over'} it: a {'cheaper' if lng else 'higher'} entry for the {'long' if lng else 'short'}, "
                  f"same stop and TP1",
                  _plan(e, w["stop"], w["tp1"], w.get("tp2")),
                  revival_dip_line(side, now),
                  "🧪 " + REVIVAL_DIP_REPLAY.get(side, ""),
                  us_session(now)])


def demo_light(src, symbol, side, ts, now: float | None = None):
    """🚦 GEN 23 (user 2026-11-23: the demo opens "as per the timeframes which are marked 🟢 and 🟡 even the size is
    thin, nothing marked 🔴 … This is after the stop loss rule"): the light the demo reads before it opens a seat or
    adds margin. It is the window cell before_after prints on the bell after "⏩ after the stop change": this stream's
    closed desk seats of this class (coin / stock) and this side, opened since the stop rule in the PKT window of
    `ts` (the fire), read live. -> (light, text). ("⚪", "… no closed trade yet") when the cell is empty: the demo
    opens on it. Raises for a stream with no record of its own, so the demo refuses rather than guesses."""
    now = time.time() if now is None else float(now)
    rows = _bell_rows(DEMO_BELL[str(src)], is_stock(symbol), now)
    if rows is None:
        raise KeyError(str(src))
    sd = str(side or "").upper()
    win = tg_cells.window_of(float(ts))
    wc = _cell(r for s, o, r in rows if s == sd and o >= RULE_SINCE_TS and tg_cells.window_of(o) == win)
    who = {"LONG": "longs", "SHORT": "shorts"}.get(sd, "")
    return _ba_light(wc), (f"{win} PKT {who} {_recw(wc)}" if wc else f"{win} PKT {who} no closed trade yet")


def demo_green(src, symbol, side, ts):
    """📋 GEN 25 (user 2026-12-10: "can we change the demo seats to the same as we have for telegram") -> (seats, why).
    The demo opens a seat, or adds margin, only for a fire whose entry bell is on the green list: the same class,
    side and PKT window that ring on the phone (green_ok), the window read at the fire (`ts`). It reads the list
    alone, so a bell's own switch or a failed send does not move the demo. The ⭐ star's GO passes: the worker offers
    it only for a star the phone heard, and it only adds to a seat the list opened. Raises KeyError for a stream with
    no bell on the list, so the demo refuses rather than guesses."""
    s, sd = str(src), str(side or "").upper()
    if s == "star_go":
        return True, "the GO of a star the phone heard"
    key = ("apex_v2_short" if sd == "SHORT" else "apex_v2_long") if s == "apex_v2" else DEMO_GREEN[s]
    return green_ok(key, symbol, sd, float(ts))


def demo_roster() -> dict:
    """📋 GEN 25 -> {"coin": {desk tiers}, "stock": {desk tiers}}: the desk tiers whose entry bell is on the green
    list for that class, on either side, and (11 Dec) the tier of every bell the 70% rule can add to it. The demo's
    two rosters and the desk's demo feed must equal this (guard
    .demo_gen25_test.py), so a bell added to the list cannot be left off the demo unnoticed."""
    out = {"coin": set(), "stock": set()}
    for (cls, _sd), bells in GREEN.items():
        out[cls].update(BELL_TIER[k] for k in bells)
    if AUTO_ADD:                # ➕ a bell the 70% rule can add (every bell it walks) has its seat ready on the demo
        for cls, names in CHECK_BELLS.items():
            out[cls].update(BELL_TIER["apex_v2_short" if n == "apex_v2" else n] for n in names)
    return out


# 🎮 2026-12-11 (user: "on demo trading it should show the emoji with every opened trade and closed histroy should
# also mentione dwhat time it got closed after the signal … and also add the moji of green red signal into it"): the
# Demo page names a seat's stream as its bell is named on the phone, and a seat carries the light of its own cell on
# the list, read as the seat opens (demo_lamp, handed to the demo by the worker), so a closed trade shows the light it
# opened on and never one its own result has since moved. Display only: nothing here opens or refuses a seat.
DEMO_NAME = {"go_revived": "💎⚡ Conviction revival", "trig_strong": "💥 Strong trigger",
             "trig_strong_kr": "💥🔮 Strong trigger × Kronos", "elite_star": "⭐ Elite star", "star_go": "⭐ Star GO",
             "elite_confirm": "💎✅ Confirmed entry", "leg2_prime": "🔥🥇 Second leg × PRIME",
             "prime_trig": "💥🥇 PRIME × strong trigger", "apex_v2": "🏆 APEX V2",
             "star_takenow": "⭐✅🔥 Star × take now"}


def demo_name(src) -> str:
    """A demo seat's stream as its bell is named on the phone; the raw key for a stream with no bell of its own."""
    return DEMO_NAME.get(str(src), str(src or ""))


def demo_lamp(src, symbol, side, ts, now: float | None = None) -> str:
    """'🟢 88% / +0.45R (16)': the light and the record a listed bell prints for this fire, read live: the bell's own
    closed desk seats of this class and side since the stop rule, in the PKT window of `ts` (every hour for a bell
    that is on the list for the whole day). '⚪ no trade here yet' for an empty cell; '' for a stream with no bell
    of its own or on any error, so the caller prints nothing rather than a guess."""
    try:
        s, sd = str(src), str(side or "").upper()
        if sd not in ("LONG", "SHORT"):
            return ""
        key = (("apex_v2_short" if sd == "SHORT" else "apex_v2_long") if s == "apex_v2"
               else "elite_star" if s == "star_go" else DEMO_GREEN.get(s) or DEMO_BELL[s])
        now = time.time() if now is None else float(now)
        if _green_rows(key, is_stock(symbol), now) is None:
            return ""
        c = green_cell(key, symbol, sd, float(ts), now)
        return f"{bar_light(c)} {_rec(c) if c else 'no trade here yet'}"      # the light and words of the bell's own line
    except Exception:
        return ""


def us_session(now: float | None = None) -> str:
    """'🏛 US market OPEN (regular hours)' / '🏛 US market CLOSED · pre-market | after-hours | overnight | weekend |
    holiday'. New York time through zoneinfo; '' when the zone data is missing."""
    try:
        import datetime as _dt
        from zoneinfo import ZoneInfo
        t = _dt.datetime.fromtimestamp(time.time() if now is None else float(now), ZoneInfo("America/New_York"))
    except Exception:
        return ""
    m = t.hour * 60 + t.minute
    if t.weekday() >= 5:
        return "🏛 US market CLOSED · weekend"
    if t.strftime("%Y-%m-%d") in US_HOLIDAYS:
        return "🏛 US market CLOSED · holiday"
    if 570 <= m < 960:
        return "🏛 US market OPEN (regular hours)"
    return "🏛 US market CLOSED · " + ("pre-market" if 240 <= m < 570 else "after-hours" if 960 <= m < 1200 else "overnight")


def market_tag(side, now: float | None = None) -> str:
    """Header tag from BTC's last daily close against its 50-day average (tg_cells.set_btc_regime):
    ' · 🟢 WITH THE MARKET' · ' · ⚠️ AGAINST THE MARKET' (a long under the average) · ' · 🟡 BTC ABOVE ITS 50-DAY'
    (a short over it: not measured as a penalty). '' with no fresh read."""
    try:
        m = tg_cells._MKT
        now = time.time() if now is None else float(now)
        if m.get("below") is None or now - float(m.get("t") or 0.0) > tg_cells.MKT_MAX_AGE:
            return ""
        sd = str(side or "").upper()
        if m["below"]:
            return " · 🟢 WITH THE MARKET" if sd == "SHORT" else " · ⚠️ AGAINST THE MARKET"
        return " · 🟢 WITH THE MARKET" if sd == "LONG" else " · 🟡 BTC ABOVE ITS 50-DAY"
    except Exception:
        return ""


def _join(lines) -> str:
    return "\n".join(str(x) for x in lines if x)


def _plan(entry, stop, tp1, tp2=None, word="entry") -> str:
    e, s, t1 = float(entry), float(stop), float(tp1)
    rk = max(1e-12, abs(e - s))
    out = f"{word} `{e:g}` · SL `{s:g}` · TP1 `{t1:g}` (+{abs(t1 - e) / rk:.1f}R)"
    if tp2:
        out += f" · TP2 `{float(tp2):g}` (+{abs(float(tp2) - e) / rk:.1f}R)"
    return out


# ───────── 🏦 stock cards ─────────
def stock_star_card(p: dict, conf, now: float, partners=(), marks: str = "", bank=None) -> str:
    """⭐ ELITE STAR on a tokenized stock: rings on every fire (no gate on stocks), stock numbers only."""
    side = str(p.get("side") or "").upper()
    plan = (_plan(p["entry"], p["stop"], p["tp1"], p.get("tp2")) + f" · {str(p.get('tier') or 'HIGH')} "
            f"{float(p.get('score') or 0):.0f} · " + ("🚀 approved" if p.get("appr") else "⚠️ unapproved"))
    if bank:
        try:
            import bank_zone as _bz
            plan += " · " + _bz.chip(bank)
        except Exception:
            pass
    bits = []
    try:
        import rung_stats as _rs
        pl = _rs.star_partner_line(partners)
        if pl:
            bits.append("with: " + pl)
    except Exception:
        pass
    if conf is not None:
        bits.append(f"conf {conf}")
    if p.get("heat") is not None:
        try:
            bits.append(f"heat {float(p['heat']):.0f}")
        except (TypeError, ValueError):
            pass
    return _join([f"⭐ *ELITE STAR · STOCK — {_base(p)} {side} · TAKE · {_hm(now)} PKT*", plan, marks,
                  " · ".join(bits), stock_line("elite_star", side, now), us_session(now),
                  f"next: ⏱ verdict {_hm(now + 3600)} · GO till {_hm(now + 4 * 3600)} · both reply here"])


def stock_confirm_card(w: dict, close: float, now: float, conf=None) -> str:
    """💎✅ ELITE CONFIRMED ENTRY on a tokenized stock: the pullback to the plan that confirmed."""
    side = str(w.get("side") or "").upper()
    ap = "🚀 approved" if w.get("appr") else "approval unknown" if w.get("appr") is None else "unapproved"
    plan = (_plan(close, w["stop"], w["tp1"], w.get("tp2"), word="enter")
            + f" · elite {w.get('tier')} {float(w.get('score') or 0):.0f} · {ap}"
            + (f" · conf {conf}" if conf is not None else ""))
    # 2026-11-23: the record and the window list are the trades since the stop rule (user: "13-17 timings and 21-01
    # timings were best update on the information buzz according to our new rule applied so we should know").
    # Before: stock_line("elite_confirm", side, now), every stock close since 10 Nov on both stop rules.
    return _join([f"💎✅ *ELITE CONFIRMED ENTRY · STOCK — {_base(w)} {side} · TAKE · {_hm(now)} PKT*", plan,
                  "pulled back to the plan and confirmed on the 15-minute close",
                  since_rule_windows("elite_confirm", w.get("symbol"), now), us_session(now)])


def coin_confirm_card(w: dict, close: float, now: float, conf=None) -> str:
    """💎✅ ELITE CONFIRMED ENTRY on a coin (rings since 2026-11-23): the pullback to the plan that confirmed, with
    the coin record since the stop rule and the gatekeeper's read."""
    side = str(w.get("side") or "").upper()
    ap = "🚀 approved" if w.get("appr") else "approval unknown" if w.get("appr") is None else "unapproved"
    plan = (_plan(close, w["stop"], w["tp1"], w.get("tp2"), word="enter")
            + f" · elite {w.get('tier')} {float(w.get('score') or 0):.0f} · {ap}"
            + (f" · conf {conf}" if conf is not None else ""))
    card = _join([f"💎✅ *ELITE CONFIRMED ENTRY — {_base(w)} {side} · TAKE · {_hm(now)} PKT{market_tag(side, now)}*", plan,
                  "pulled back to the plan and confirmed on the 15-minute close"])
    return card + tg_cells.gate_note("elite_confirm", side, now, symbol=w.get("symbol"))


def _left(ew: dict, px: float) -> str:
    try:
        e0 = float(ew.get("entry0") or 0)
        risk = abs(e0 - float(ew["stop"]))
        if not e0 or risk <= 0:
            return ""
        sg = 1 if str(ew.get("side") or "").upper() == "LONG" else -1
        return f" · {(float(ew['tp1']) - float(px)) * sg / risk:.1f}R left to TP1"
    except Exception:
        return ""


def _fire_plan(ew: dict, prg: float, px: float) -> str:
    e0 = float(ew.get("entry0") or 0)
    return ((f"fire `{e0:g}`" if e0 else "fire `?`") + f" · SL `{float(ew['stop']):g}` · TP1 `{float(ew['tp1']):g}`"
            + (f" · TP2 `{float(ew['tp2']):g}`" if ew.get("tp2") else "")
            + f" · ignited {float(prg) * 100:+.0f}% of the path · live `{float(px):g}`" + _left(ew, px))


def stock_go_card(ew: dict, prg: float, age_s: float, px: float, now: float) -> str:
    """⭐⚡ GO FAST / GO LATE (and REVIVED) reply under a stock star's bell."""
    late = float(age_s) > 4 * 3600
    rev = ew.get("oneh") == "DEAD"
    side = str(ew.get("side") or "").upper()
    # a fast GO has its own stock record (entered at the GO); a late one has none yet, so it shows the star's
    rec = reply_line("elite_star" if late else "star_go_chase", side, now, now)
    return _join([f"⭐⚡ *{_base(ew)} {side} · GO {'LATE' if late else 'FAST'}{' · REVIVED' if rev else ''} · STOCK · "
                  f"{_hm(now)} PKT*", _fire_plan(ew, prg, px),
                  f"{float(age_s) / 60:.0f} min after the fire" + (" · graded DEAD at the hour, then ignited" if rev else ""),
                  rec, us_session(now)])


def stock_verdict(ew: dict, prg: float, now: float) -> str:
    """⏱ the 1H verdict reply under a stock star's bell."""
    side = str(ew.get("side") or "").upper()
    live = ew.get("oneh") == "LIVE"
    return _join([f"⏱ *{_base(ew)} {side} · 1H {'LIVE' if live else 'DEAD'} · STOCK · {_hm(now)} PKT*",
                  f"{float(prg) * 100:+.0f}% of the path to TP1 at the hour · the plan's SL / TP stay",
                  reply_line("elite_star", side, float(ew.get("fired_at") or now), now), us_session(now)])


def stock_revival_card(ew: dict, prg: float, age_s: float, px: float, now: float) -> str:
    """💎⚡ CONVICTION REVIVAL on a tokenized stock: an elite conviction fire graded DEAD at the hour that then
    ignited to +25% of its path. The stock record is of entering at the GO (desk tier tok:go_revived)."""
    side = str(ew.get("side") or "").upper()
    cls = "LATE" if float(age_s) > 4 * 3600 else "FAST"
    return _join([f"💎⚡ *CONVICTION REVIVAL · STOCK — {_base(ew)} {side} · GO {cls} · {_hm(now)} PKT*",
                  _fire_plan(ew, prg, px),
                  f"graded DEAD at the hour, then ignited · {float(age_s) / 60:.0f} min after the fire"
                  + ("" if ew.get("appr") else " · unapproved fire"),
                  stock_line("go_revived", side, now), us_session(now)])


def coin_revival_card(ew: dict, prg: float, age_s: float, px: float, now: float) -> str:
    """💎⚡ CONVICTION REVIVAL on a coin (rings since 2026-11-23, every revival, as on stocks): an elite conviction
    fire graded DEAD at the hour that then ignited to +25% of its path. The record is of entering at the GO since
    the stop rule (desk tier go_revived, which also holds the few star revivals)."""
    side = str(ew.get("side") or "").upper()
    cls = "LATE" if float(age_s) > 4 * 3600 else "FAST"
    card = _join([f"💎⚡ *CONVICTION REVIVAL — {_base(ew)} {side} · GO {cls} · {_hm(now)} PKT{market_tag(side, now)}*",
                  _fire_plan(ew, prg, px),
                  f"graded DEAD at the hour, then ignited · {float(age_s) / 60:.0f} min after the fire"
                  + ("" if ew.get("appr") else " · unapproved fire")])
    return card + tg_cells.gate_note("conv_revival", side, now, symbol=ew.get("symbol"))


# ───────── crypto: the two new cards ─────────
def apex_v2_card(sig: dict, px, read_line, gate_ok: bool, now: float) -> str:
    """🏆🔻 APEX V2 SHORT / 🏆🔺 APEX V2 LONG: every APEX V2 fire on a coin (longs ring too since 2026-11-23, user:
    "APEX V2 Shorts and Longs both"), the three-rule gate's read on one line, the market side in the header, and
    this side's record since the stop rule with the other side beside it. The 1H verdict replies in this thread.
    Before 2026-11-23 the short card printed the fixed 23 Sep → 16 Nov window stamp and APEX_V2_SHORT_REC here."""
    side = str(sig.get("side") or "").upper()
    short = side == "SHORT"
    key = "apex_v2_short" if short else "apex_v2_long"
    e = float(px or sig["entry"])
    ticks = str(read_line or "").split(" — ")[0].replace("read: ", "")
    card = _join([f"{'🏆🔻' if short else '🏆🔺'} *APEX V2 {side} — {_base(sig)} · TAKE · {_hm(now)} PKT{market_tag(side, now)}*",
                  ("gate: ✅ PASSED · " if gate_ok else "gate: ⚠️ NOT PASSED · ") + ticks,
                  f"entry `{float(sig['entry']):g}` · live `{e:g}` · "
                  + _plan(e, sig["stop"], sig["tp1"], sig.get("tp2")).split(" · ", 1)[1]
                  + f" · score {float(sig.get('score') or 0):.0f} · heat {float(sig.get('heat') or 0):.0f}",
                  "⏱ 1h verdict replies here"])
    return card + tg_cells.gate_note(key, side, now, symbol=sig.get("symbol"))


def apex_v2_short_card(sig: dict, px, read_line, gate_ok: bool, now: float) -> str:
    """The old name of apex_v2_card (the card reads the side from the signal)."""
    return apex_v2_card(sig, px, read_line, gate_ok, now)


def confirm_star_card(w: dict, close: float, now: float, star_ts: float, conf=None) -> str:
    """💎✅⭐ a confirmed entry on a coin whose GATED star fired in the 6 hours before, same side."""
    side = str(w.get("side") or "").upper()
    return _join([f"💎✅⭐ *CONFIRMED ENTRY after a GATED STAR — {_base(w)} {side} · {_hm(now)} PKT{market_tag(side, now)}*",
                  f"⭐ gated star fired {_hm(star_ts)} PKT ({max(0.0, now - float(star_ts)) / 60:.0f} min ago) · "
                  "pulled back to the plan and confirmed",
                  _plan(close, w["stop"], w["tp1"], w.get("tp2"), word="enter") + (f" · conf {conf}" if conf is not None else ""),
                  tg_cells.stamp("confirm_star", None, now), CONFIRM_STAR_REC]) \
        + tg_cells.gate_note("confirm_star", side, now, symbol=w.get("symbol"))


def gated_star_ts(store, symbol, side, now: float, hours: float = 6.0):
    """ts of the latest ⭐ star fire on this coin + side whose gate passed, from `hours` before to now; else None."""
    try:
        sd = str(side or "").upper()
        best = None
        for r in store.recent_by_stream("elite_star", 150):
            if r.get("symbol") != symbol or str(r.get("side") or "").upper() != sd:
                continue
            ts = float(r.get("ts") or 0)
            if not (now - hours * 3600 <= ts <= now + 60):
                continue
            try:
                g = (json.loads(r.get("extra") or "{}") or {}).get("gate")
            except Exception:
                g = None
            if g in ("pass", "1317-pass") and (best is None or ts > best):
                best = ts
        return best
    except Exception:
        return None


# ───────── the rang-bell log and the TP1 ping's stamp ─────────
# ───────── 🛡 the stop rule on entry bells (stop_rule.py) ─────────
# User 2026-11-17: "we are changing the rule of stops to 4h rule not the ones we have today this goes to all paper
# trading and to our telegram notificaion streams … for stocks on telegram notificaitons … we add the rule of 15m
# rule stops" · "we will have this information of updated win rates for every buzz or signals notificaition on
# telegram so we know what is what" · "stops please dont add line instead carry it within the tp sls and entry we
# have". On an entry bell the SL in the card's own entry · SL · TP line IS the rule's stop (coins the 4h rule,
# stocks the 15m rule), and the (+x.xR) figures that line prints for TP1 / TP2 are re-cut on it. No stop line is
# added. One 🧪 line follows the card: the candle replay of this bell on this stop (by PKT window on stocks).
# Nothing else on the card is re-worded: a level a card derives from the plan's risk (the star's half-off level,
# the bank zone) stays where it was measured. The gate and the signal keep the plan stop (stop_rule: applied
# where a trade is printed, never where it is judged).
# The replay cells: closed desk trades to 16 Nov on 15m candles, wicks counted, fees in, stop or TP1 in full,
# R per 1R risked, in-sample. (key, None) = the bell; (key, window) = the bell in that PKT window (stocks).
RULE_REPLAY_PERIOD = "to 16 Nov"
RULE_REPLAY = {
    ("elite_star", None): (71, 0.17, 106), ("elite_agrade", None): (67, 0.16, 9), ("leg2_prime", None): (82, 0.07, 22),
    ("prime_trig", None): (78, 0.15, 32), ("star_takenow", None): (67, 0.05, 3), ("apex_v2_short", None): (81, 0.23, 84),
}
RULE_REPLAY_STOCK = {
    # ("elite_confirm", …) removed 2026-11-23: the stock confirmed entry prints its live record and windows since
    # the stop rule instead (since_rule_line / since_rule_windows); the cells to 16 Nov read 01–13 PKT 82–100% and
    # 21–01 29% (7), and since the rule the same windows read the other way round.
    ("elite_star", None): (65, 0.10, 26),
    ("elite_star", "01–05"): (50, -0.08, 6), ("elite_star", "05–09"): (100, 0.66, 5), ("elite_star", "09–13"): (100, 0.67, 3),
    ("elite_star", "17–21"): (43, -0.32, 7), ("elite_star", "21–01"): (60, 0.00, 5),
    ("conv_revival", None): (77, 0.10, 43),
    ("conv_revival", "01–05"): (82, 0.19, 11), ("conv_revival", "05–09"): (100, 0.34, 7), ("conv_revival", "09–13"): (87, 0.23, 15),
    ("conv_revival", "13–17"): (50, -0.32, 2), ("conv_revival", "17–21"): (33, -0.53, 6), ("conv_revival", "21–01"): (50, 0.20, 2),
}
RULE_TTL = 36 * 3600.0
_RULE_LAST: dict = {}     # (symbol, side) -> (plan stop, rule stop, rule name, ts): the swap made on the last bell


def _cellr(c) -> str:
    return f"{c[0]:.0f}% / {c[1]:+.2f}R ({c[2]}" + (", thin)" if c[2] < 20 else ")")


def rule_replay_line(key, symbol, side, now: float) -> str:
    """'🧪 …' the candle replay of this bell on the rule's stop ('' when the bell has no cell)."""
    try:
        if is_stock(symbol):
            c = RULE_REPLAY_STOCK.get((str(key), None))
            if not c:
                return ""
            win = tg_cells.window_of(now)
            w = RULE_REPLAY_STOCK.get((str(key), win))
            return (f"🧪 replay on this stop ({RULE_REPLAY_PERIOD}, candles): {_cellr(c)}"
                    + (f" · {win} PKT {_cellr(w)}" if w else f" · {win} PKT no trades yet"))
        c = RULE_REPLAY.get((str(key), None))
        return f"🧪 replay on this stop ({RULE_REPLAY_PERIOD}, candles): {_cellr(c)}" if c else ""
    except Exception:
        return ""


def rule_card(text: str, sig: dict, rs, key=None, now=None) -> str:
    """The entry bell's text with the rule's stop carried in its own entry · SL · TP line, and the 🧪 replay line.
    rs = the dict of stop_rule.for_signal. None (no candles, rule off) leaves the card exactly as it is."""
    try:
        now = time.time() if now is None else float(now)
        side = str(sig.get("side") or "").upper()
        e, plan = float(sig.get("entry") or 0), float(sig.get("stop") or 0)
        if not rs or e <= 0 or plan <= 0:
            return text
        new = float(rs["stop"])
        d, d0 = abs(e - new), abs(e - plan)
        if d > d0 * 1.001 and f"SL `{plan:g}`" in text:
            text = text.replace(f"SL `{plan:g}`", f"SL `{new:g}`")
            for k in ("tp1", "tp2"):                      # the (+x.xR) a plan line prints beside TP1 / TP2
                try:
                    t = float(sig.get(k) or 0)
                    if t > 0:
                        text = text.replace(f"`{t:g}` (+{abs(t - e) / d0:.1f}R)", f"`{t:g}` (+{abs(t - e) / d:.1f}R)")
                except Exception:
                    pass
            _RULE_LAST[(str(sig.get("symbol")), side)] = (plan, new, str(rs["rule"]), now)
        rp = rule_replay_line(key, sig.get("symbol"), side, now) if key else ""
        return text + (("\n" + rp) if rp else "")
    except Exception:
        return text


def rule_reply(text: str, symbol, side) -> str:
    """A thread reply's text with the plan's SL swapped for the stop the bell printed (within RULE_TTL, in memory)."""
    try:
        hit = _RULE_LAST.get((str(symbol), str(side or "").upper()))
        if not hit or time.time() - float(hit[3]) > RULE_TTL:
            return text
        return text.replace(f"SL `{float(hit[0]):g}`", f"SL `{float(hit[1]):g}`")
    except Exception:
        return text


def bell_row(key: str, sig: dict) -> dict:
    """The row written to the BELL stream when an entry bell rang."""
    row = {"symbol": sig.get("symbol"), "base": _base(sig), "side": str(sig.get("side") or "").upper(),
           "tier": str(key), "entry": sig.get("entry"), "stop": sig.get("stop"), "tp1": sig.get("tp1"),
           "tp2": sig.get("tp2")}
    try:
        w = _RULE_LAST.get((str(sig.get("symbol")), row["side"]))
        if w and time.time() - float(w[3]) < 900:
            row["rule_stop"], row["rule"] = w[1], w[2]      # 🛡 the stop this bell printed, for the forward replay
    except Exception:
        pass
    return row


def took_span(seconds) -> str:
    """A span of seconds as the Demo page's 'took' column prints it (demo_view._span): '4m' · '3h 20m' · '2d 4h'."""
    m = int(max(0.0, float(seconds)) // 60)
    if m < 60:
        return f"{m}m"
    h, m = divmod(m, 60)
    if h < 24:
        return f"{h}h {m:02d}m"
    d, h = divmod(h, 24)
    return f"{d}d {h}h"


def ping_took(bell_ts, hit_ts, exact: bool = True) -> str:
    """'\\n⏱ …' for the 🏦 TP1 HIT ping (user 2026-12-14: "for tp hit on telegram also mention what time it took to
    reach the tp that will be great. deploy that only"): how long after the bell rang TP1 first printed, and the
    bell's own PKT time. `exact` False = the print could not be placed on the 5m candles (agent_worker._tp1_touch), so
    the span runs to the ping itself and the line says 'under'. '' when the two times give no span: the ping then
    reads as it did before."""
    try:
        bell_ts, hit_ts = float(bell_ts), float(hit_ts)
        span = hit_ts - bell_ts
        if bell_ts <= 0 or not span > 0:
            return ""
        if span < 60:
            return f"\n⏱ took under 1m to reach TP1 · signal {_hm(bell_ts)} PKT"
        return f"\n⏱ took {'' if exact else 'under '}{took_span(span)} to reach TP1 · signal {_hm(bell_ts)} PKT"
    except Exception:
        return ""


def ping_stamp(key, symbol, side, ts: float) -> str:
    """'\\n…' under a 🏦 TP1 HIT ping: the bell's own record line as before (the stock line for a stock, the bell's
    🕐 crypto cell for a coin, nothing where the bell has no cell), THEN the bell's live ⏪ / ⏩ record, read from the
    desk as the ping goes out, so a closed trade shows the stream's updated win rate with no backup in between
    (user 2026-11-23: "for every closed trades can it update it by itself … can the telegram notification do it
    after the closed trades and update the win rates as per the streams by themselves" · "Yes, add them"). The
    window cell on the ⏩ line is the window the bell rang in (`ts`); the records are as of now."""
    try:
        if INFO_SIMPLE:      # 🟢 2026-12-09: the same one block as the bell, as of now, for the window the bell rang in
            gl = (record_block if INFO_LIGHTS else green_line)(key, symbol, side, time.time(), window_ts=ts)
            return ("\n" + gl) if gl else ""
        if is_stock(symbol):
            ln = stock_line(STOCK_TIER.get(str(key), str(key)), side, ts)
            out = ("\n" + ln) if ln else ""
        else:
            out = tg_cells.stamp_src(str(key), side, ts) or ""
        ba = before_after(key, symbol, side, time.time(), window_ts=ts)
        return out + (("\n" + ba) if ba else "")
    except Exception:
        return ""
