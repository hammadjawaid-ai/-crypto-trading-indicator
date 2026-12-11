"""🔔 Telegram bells: every stream that can ring the phone, its desk record, and a switch for it that can be
flipped from the phone (user 2026-11-17: "for every telegram streams we have show me the wn rates so I can see or
mute from my mobile phone"). No Streamlit in here.

The switches are the worker's own existing on/off flags (agent_worker.TG_*). A flip made on the page is written to
<STATE_DIR>/.tg_switches.json and the worker applies it at the start of its next cycle, so the bell code itself is
untouched: a muted bell goes silent exactly as it does when its flag is False in the code (records, desk tiers
and boards go on). Deleting the file returns every bell to the code's own setting.
"""
from __future__ import annotations

import bisect
import json
import os
import re
import time

HERE = os.path.dirname(os.path.abspath(__file__))
FILE = ".tg_switches.json"
# (flag in agent_worker or None when the bell has no switch, label, desk tier or None, note)
# 🎮 = a stream the stock-only demo trades (user 2026-11-17: "add the streams to the list which I mentioned
# above that we set for demo as well so we finalize the notifications accordingly").
# 📱 2026-11-17, the phone roster by asset class (user: "measure stocks tokenzied stock seperately and crypto
# seperatly"): the list is ordered stocks, then coins, then what is off the roster. 🏦 = rings on tokenized stocks
# only, 🪙 = on coins only. A flip made before this roster is dropped (ROSTER_TAG below), so the page starts from it.
REGISTRY = [
    # 🟢 2026-12-09 (user: "We will only go with the ones now that are in green light … remove what we have right now
    # as signal stream buzz we only have the green trading ones"): the master switch of the green list. While it is
    # on, a bell below rings only in the windows he listed for its class and side (tg_roster.GREEN), whatever its
    # own switch says; a bell that is not on the list stays silent even when its switch is on.
    ("TG_GREEN_ONLY", "🟢 GREEN LIST ONLY · every entry bell", None,
     "on since 9 Dec on his word: a bell rings only in the windows on his list for its class and side; a bell that is not on the list stays silent even with its switch on. Off = every fire of the bells that are on, as before 9 Dec"),
    # 🗓 2026-12-09 evening (user: "The worker sends it weekly"): one message a week, never an entry bell
    ("TG_GREEN_WEEKLY", "🗓 WEEKLY GREEN LIST CHECK · Mondays 09:00 PKT", None,
     "one message a week from the worker: the windows on his list now under 70%, and any window not on his list now at 70% or more · since 11 Dec a silent window joins by itself at 70%+ (➕), nothing leaves the list by itself"),
    ("TG_CONFIRM_STOCK", "🏦 💎✅ ELITE CONFIRMED ENTRY · stocks", "elite_confirm", "🎮 demo stream · a stock card with stock numbers only"),
    ("TG_STAR_STOCK", "🏦 ⭐ ELITE STAR, every fire · stocks", "elite_star", "🎮 demo stream · no gate on stocks; the 1H verdict and GO fast / late reply in its thread"),
    ("TG_CONV_REVIVAL", "🏦 💎⚡ CONVICTION REVIVAL · stocks", "go_revived", "🎮 demo stream (GO revived) · entered at the GO"),
    # 💎⚡🔻 2026-11-29 (user: "just do this for stocks please, I just want to check we will mute it … seperately for
    # both longs and shorts"): the conviction revival dip bell, stocks only, one switch a side
    ("TG_REVIVAL_DIP_LONG", "🏦 💎⚡🔻 REVIVAL DIP, LONGS · stocks", "revival_dip:long",
     "on trial: a conviction revival long that falls a quarter of the way to its stop, a second and cheaper entry · replay 80% / +0.48R (5) since the stop change, 48% / −0.09R (23) before"),
    ("TG_REVIVAL_DIP_SHORT", "🏦 💎⚡🔺 REVIVAL DIP, SHORTS · stocks", "revival_dip:short",
     "on trial: a conviction revival short that rises a quarter of the way to its stop, a second and higher entry · replay 100% / +1.01R (15) since the stop change, 54% / +0.13R (11) before"),
    (None, "🪙 ⭐ ELITE STAR, gated · coins", "elite_star:gated", "rings when the star passes its four-rule read, and every star 13–17 PKT with a caution line; replies in its thread"),
    ("TG_AGRADE", "🪙 💎🏆 ELITE A-GRADE · coins", "elite_agrade", "muted on 23 Nov on his word; it keeps recording"),
    ("TG_LEG2_PRIME", "🪙 🔥🥇 SECOND LEG × PRIME · coins", "leg2_prime", ""),
    ("TG_PRIME_TRIG", "🪙 💥🥇 PRIME × STRONG TRIGGER · coins", "prime_trig", ""),
    ("TG_STAR_TAKENOW", "🪙 ⭐✅🔥 STAR × TAKE NOW HOT · coins", "star_takenow", ""),
    ("TG_APEX_V2_SHORT", "🪙 🏆🔻 APEX V2 SHORTS · coins", "apex_v2:short", "on the green list since 9 Dec: shorts ring 01–05, 09–13, 17–21, 21–01 PKT · the gate's read on one line"),
    # 📱 2026-11-23 (user: "I want these on telegram now: For Crypto Coins: 1. Confirmed Entries 2. Conviction Revival
    # (GO) 3. APEX V2 Shorts and Longs both"): three coin bells, each card with its record since the stop rule
    ("TG_APEX_V2_LONG", "🪙 🏆🔺 APEX V2 LONGS · coins", "apex_v2:long", "on since 23 Nov on his word · on the green list since 9 Dec: longs ring 21–01 PKT only"),
    ("TG_CONFIRM_COIN", "🪙 💎✅ ELITE CONFIRMED ENTRY · coins", "elite_confirm", "on since 23 Nov on his word · every confirmed entry on a coin"),
    ("TG_CONV_REVIVAL_COIN", "🪙 💎⚡ CONVICTION REVIVAL · coins", "go_revived", "on since 23 Nov on his word · every revival, entered at the GO"),
    ("TG_KR_PREMIUM", "⚡🔮 KR-STRONG PREMIUM", None, "muted on 17 Nov on his word"),
    ("TG_CONFIRM_STAR", "🪙 💎✅⭐ CONFIRMED ENTRY after a GATED STAR · coins", None,
     "built, off: 48% / −0.21R (33) with the star first. The order that paid (confirmed entry, then the gated star: 65% / +0.43R, 55) is a mark on the star's card"),
    ("TG_STAR_PRIME", "⭐🥇 STAR × PRIME", "star_prime", "off the roster since 17 Nov"),
    ("TG_STAR_TRIG", "⭐💥 STAR × STRONG TRIGGER", "star_trig", "off the roster since 17 Nov"),
    ("TG_STAR_APEXV2", "⭐🏆² STAR × APEX V2", "star_apexv2", "off the roster since 17 Nov"),
    ("TG_CONV_PRIME", "💎🥇 ELITE × PRIME", "conv_prime", "off the roster since 17 Nov"),
    ("TG_APEX_V2_GATED", "🏆💎 APEX V2 GATED", "apex_v2_gated", "off since 17 Nov: APEX V2 SHORTS took its place"),
    ("TG_GO_LIVE", "💎⚡ GO LIVE", "go_live", ""),
    ("TG_TRIGKR_PRIME", "💥🔮🥇 TRIGGER × KRONOS × PRIME", "trigkr_prime", ""),
    ("TG_ARRIVAL_T1", "⚡🔥 ARRIVAL T1", None, ""),
    ("TG_NEAR90", "🎯 90% of the way to TP1 ping", None, "a progress ping, not an entry"),
    ("TG_FREEZE", "❄️ FREEZE reply", None, "a thread reply, not an entry"),
    # 💥 2026-12-09: the strong trigger has a bell on stocks (it is on the green list); coins have none.
    # Before: (None, "🎮 💥 STRONG TRIGGER", "trig_strong", "demo stream; it has no bell") and FIXED["trig_strong"] = False
    ("TG_TRIG_STRONG_STOCK", "🏦 💥 STRONG TRIGGER · stocks", "trig_strong",
     "🎮 demo stream · a bell since 9 Dec on his word, stocks only, in the green-list windows · coins have no bell"),
    # 💥🔮 2026-12-09 night (user: "add strong trigger x kronos bell for stocks and deploy and also for coins"): the
    # strong trigger whose Kronos read points the same way, one switch a class, the whole day on the green list
    ("TG_TRIG_KR_STOCK", "🏦 💥🔮 STRONG TRIGGER × KRONOS · stocks", "trig_strong_kr",
     "a bell since 9 Dec on his word · longs and shorts 01–05 to 17–21 (11 Dec), each window with its own light · a fire that rings here does not also ring the plain stock strong trigger bell"),
    ("TG_TRIG_KR_COIN", "🪙 💥🔮 STRONG TRIGGER × KRONOS · coins", "trig_strong_kr",
     "a bell since 9 Dec on his word · longs all but 09–13, shorts all but 13–17 (11 Dec), each window with its own light · about ten fires a day"),
]
FLAGS = [r[0] for r in REGISTRY if r[0]]
# bells with no switch: what the code does with them today (True rings, False silent on the phone)
FIXED = {"elite_star:gated": True}
ROSTER_TAG = "2026-11-17"      # a switches file written under another roster is ignored: the page starts from this one


def _state_dir() -> str:
    try:
        import config
        d = (getattr(config, "STATE_DIR", "") or "").strip()
    except Exception:
        d = (os.environ.get("STATE_DIR") or "").strip()
    return d if d and os.path.isdir(d) else HERE


def overrides() -> dict:
    """{flag: bool} set from the page. {} when nothing was ever flipped or the file is unreadable."""
    try:
        with open(os.path.join(_state_dir(), FILE), encoding="utf-8") as f:
            d = json.load(f)
        if not isinstance(d, dict) or d.get("_roster") != ROSTER_TAG:
            return {}
        return {k: bool(v) for k, v in d.items() if k in FLAGS}
    except Exception:
        return {}


def set_switch(flag: str, on: bool) -> bool:
    """Record one flip (atomic write). False when the flag is not a known switch or the write fails."""
    if flag not in FLAGS:
        return False
    try:
        d = overrides()
        d[flag] = bool(on)
        d["_roster"] = ROSTER_TAG
        path = os.path.join(_state_dir(), FILE)
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            json.dump(d, f)
        os.replace(path + ".tmp", path)
        return True
    except Exception:
        return False


def apply(module) -> dict:
    """Worker side: set each flipped flag on the worker module. Returns what changed {flag: new value}."""
    changed = {}
    for flag, val in overrides().items():
        if hasattr(module, flag) and bool(getattr(module, flag)) != val:
            setattr(module, flag, val)
            changed[flag] = val
    return changed


def code_defaults(path: str | None = None) -> dict:
    """{flag: bool} as written in agent_worker.py, read from the source so the page never imports the worker."""
    out = {}
    try:
        with open(path or os.path.join(HERE, "agent_worker.py"), encoding="utf-8") as f:
            src = f.read()
        for flag in FLAGS:
            m = re.search(rf"^{flag}\s*=\s*(True|False)\b", src, re.M)
            if m:
                out[flag] = m.group(1) == "True"
    except Exception:
        pass
    return out


def status() -> list:
    """One row per bell: {"flag", "label", "tier", "note", "on" (True / False / None = always on), "set_here"}."""
    dflt, ov = code_defaults(), overrides()
    rows = []
    for flag, label, tier, note in REGISTRY:
        on = None if flag is None else ov.get(flag, dflt.get(flag))
        rows.append({"flag": flag, "label": label, "tier": tier, "note": note, "on": on, "set_here": flag in ov,
                     "fixed": FIXED.get(tier) if flag is None else None})
    return rows


def _cell(rs) -> dict:
    n = len(rs)
    return {"n": n, "win": (sum(1 for r in rs if r > 0) / n) if n else None, "r": (sum(rs) / n) if n else None}


def records(con, now: float | None = None, days: float = 14.0) -> dict:
    """{tier key: {"all", "recent", "tok", "tok_recent"}} from the desk ledger (clean closes; a win is pnl_r > 0).
    "recent" is the last `days` by close time; "tok" / "tok_recent" are the tokenized seats of the same stream.
    The gated star is the star tier cut to the fires the bell's own gate passed (the stamp on the star's signal
    row, within 30 minutes)."""
    now = time.time() if now is None else float(now)
    cut = now - days * 86400.0
    out = {}
    tiers = sorted({r[2] for r in REGISTRY if r[2] and ":" not in r[2]})
    marks = ",".join("?" * (2 * len(tiers)))
    by = {}
    for tier, closed_at, r in con.execute(
            f"SELECT tier, closed_at, pnl_r FROM shadow_trades WHERE status='CLOSED' AND pnl_r IS NOT NULL AND tier IN ({marks})",
            tiers + ["tok:" + t for t in tiers]):
        by.setdefault(tier, []).append((closed_at, r))
    for t in tiers:
        a = by.get(t, [])
        k = by.get("tok:" + t, [])
        out[t] = {"all": _cell([r for _, r in a]), "recent": _cell([r for c, r in a if (c or 0) >= cut]),
                  "tok": _cell([r for _, r in k]), "tok_recent": _cell([r for c, r in k if (c or 0) >= cut])}
    sig = {}
    for ts, sym, side in con.execute(
            "SELECT ts, symbol, side FROM signals WHERE stream='elite_star' AND (extra LIKE '%\"gate\": \"pass\"%' "
            "OR extra LIKE '%\"gate\": \"1317-pass\"%') ORDER BY ts"):
        sig.setdefault((sym, side), []).append(ts)
    cells = {"elite_star": [], "tok:elite_star": []}
    for tier, sym, side, o, c, r in con.execute(
            "SELECT tier, symbol, side, opened_at, closed_at, pnl_r FROM shadow_trades WHERE status='CLOSED' AND pnl_r IS NOT NULL "
            "AND tier IN ('elite_star','tok:elite_star')"):
        L = sig.get((sym, side), [])
        i = bisect.bisect_left(L, o)
        if any(abs(x - o) <= 1800 for x in L[max(0, i - 1):i + 1]):
            cells[tier].append((c, r))
    g, gk = cells["elite_star"], cells["tok:elite_star"]
    out["elite_star:gated"] = {"all": _cell([r for _, r in g]), "recent": _cell([r for c, r in g if (c or 0) >= cut]),
                               "tok": _cell([r for _, r in gk]), "tok_recent": _cell([r for c, r in gk if (c or 0) >= cut])}
    # 🏆🔻 APEX V2 SHORTS / 🏆🔺 APEX V2 LONGS = the APEX V2 tier cut to one side's seats (two bells since 2026-11-23)
    for sd, key in (("SHORT", "apex_v2:short"), ("LONG", "apex_v2:long")):
        sh = {"apex_v2": [], "tok:apex_v2": []}
        for tier, c, r in con.execute(
                "SELECT tier, closed_at, pnl_r FROM shadow_trades WHERE status='CLOSED' AND pnl_r IS NOT NULL "
                "AND tier IN ('apex_v2','tok:apex_v2') AND upper(side)=?", (sd,)):
            sh[tier].append((c, r))
        a, k = sh["apex_v2"], sh["tok:apex_v2"]
        out[key] = {"all": _cell([r for _, r in a]), "recent": _cell([r for c, r in a if (c or 0) >= cut]),
                    "tok": _cell([r for _, r in k]), "tok_recent": _cell([r for c, r in k if (c or 0) >= cut])}
    # 💎⚡🔻 REVIVAL DIP, LONGS / SHORTS (stocks, 2026-11-29) = the bell's own tier cut to one side's seats
    for sd, key in (("LONG", "revival_dip:long"), ("SHORT", "revival_dip:short")):
        sh = {"revival_dip": [], "tok:revival_dip": []}
        for tier, c, r in con.execute(
                "SELECT tier, closed_at, pnl_r FROM shadow_trades WHERE status='CLOSED' AND pnl_r IS NOT NULL "
                "AND tier IN ('revival_dip','tok:revival_dip') AND upper(side)=?", (sd,)):
            sh[tier].append((c, r))
        a, k = sh["revival_dip"], sh["tok:revival_dip"]
        out[key] = {"all": _cell([r for _, r in a]), "recent": _cell([r for c, r in a if (c or 0) >= cut]),
                    "tok": _cell([r for _, r in k]), "tok_recent": _cell([r for c, r in k if (c or 0) >= cut])}
    return out
