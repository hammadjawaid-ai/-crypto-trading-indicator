"""✳️ DECISION DESK shadow trader — the FORWARD PROOF engine.

The user's demand (2026-07-08, right): "have you taken a trade at backend
and validated that your signals are working?" — we never had. This engine
makes the 24/7 brain TAKE every tier's signal itself, at live prices, with
real futures fees modeled, and manage the exit — building a transparent
forward track record per tier. A tier earns 🟢 GREEN LIGHT (tradeable) only
when its OWN live record is profitable after fees. Until then it shows as
🧪 PROVING. No backtest numbers — only trades the system actually took.

Exit policy (uniform, answers "how long to hold"):
  - stop:     the signal's structural SL
  - BE move:  stop -> entry at +1R
  - TP1 lock: stop -> TP1 when TP1 is reached; target extends to TP2
  - trail:    after TP1, stop ratchets to (peak - 1.2*initial risk)
  - time-stop: close at market after MAX_HOLD_H hours if still open

Fees: TAKER_FEE per side (Bybit ~0.055%) charged on entry and exit,
expressed in R (fee_pct * entry/risk) so records are honest after-cost.
State: SQLite via worker_store (shadow_trades table). Pure backend — the
app only READS the record for the ✳️ DECISION DESK section.
"""
from __future__ import annotations

import json
import time

import stop_rule            # 🛡 2026-11-17: the stop a seat is opened on (coins 4h rule, stocks 15m rule)
import worker_store as store

TAKER_FEE = 0.00055          # per side (Bybit futures taker)
MAX_HOLD_H = 48.0            # time-stop: the "how long to hold" policy
# 🌊 trend_rider is a DAYS-TO-WEEKS strategy (validated ~7-10d avg hold,
# trail-decided) — the uniform 48h cut was force-closing its rides early
# and mismeasuring the tier (found 2026-07-13: LDO cut at 48h as "TIME").
MAX_HOLD_H_BY_TIER = {"trend_rider": 21 * 24.0,
                      # 2026-08-11 user call: "no 7-day hold — as long
                      # as it banks the profit we take TP accordingly."
                      # These tiers exit on the LADDER only (BE at +1R
                      # → TP1 lock → trail) or the stop; no clock ever
                      # cuts a working trade. The 365d value is a
                      # structural backstop so a forgotten position
                      # still resolves into the record, not a policy.
                      "sentry": 365 * 24.0,
                      "owl_preburst": 365 * 24.0}
TRAIL_R = 1.2                # post-TP1 trail distance in initial-risk units
GREEN_MIN_TRADES = 20        # a tier needs this many closed trades...
GREEN_MIN_NET_R = 2.0        # ...and this much net R after fees to go GREEN
# RECENCY leg (2026-07-25, the EARLY-LANE lesson: -19R over 12 days
# while still lifetime-green): green ALSO requires a non-negative last-
# 14-days record once there are enough recent closes to judge.
RECENT_DAYS = 14.0
RECENT_MIN_N = 10


def _fees_r(entry: float, risk: float) -> float:
    """Round-trip taker fees expressed in R units."""
    if risk <= 0 or entry <= 0:
        return 0.0
    return (2 * TAKER_FEE) * entry / risk


def mirror_signal(p: dict) -> dict:
    """💯↩️ REVERSED plan (user 2026-11-06, CONVICTION v2 only: "reverse the
    signals with it — if it says tp it should be considered as sl and sl
    should be considered as tp"). The opposite side on the same fire: the
    plan's TP1 becomes the stop, the plan's stop becomes TP1, TP2 is
    dropped (after TP1 the desk ladder locks and trails as always). Entry
    stays the live price at seat time (open_from_signal). conf / heat /
    symbol carry over from the original fire so the mirror's record reads
    against the same stamps. Pure; never touches the original dict."""
    side = (p.get("side") or "").upper()
    q = dict(p)
    q["side"] = "SHORT" if side == "LONG" else "LONG"
    q["stop"], q["tp1"] = p.get("tp1"), p.get("stop")
    q["tp2"] = 0.0
    q["mirror_of"] = "conviction_v2"
    return q


DEMO_FEED: list = []          # 🎮 desk seats offered to the demo (newest last). GEN 21–22: stock names; GEN 23: coins too
# 🎮 GEN 23 (user 2026-11-23): the desk tiers offered to the demo, by class. demo_account's own roster decides what
# seats (the gated coin star, APEX V2 shorts only, conviction revivals only); this is only what is put on the list.
# 🎮 GEN 24 (user 2026-12-01: "following streams only now"): coins offer second leg × PRIME and PRIME × strong trigger;
# stocks are unchanged. GEN 23 coins, for a revert: {"elite_star", "elite_confirm", "go_revived", "apex_v2",
# "star_takenow", "leg2_prime"}. The desk opens every tier exactly as before; this is only the demo's list.
# 🎮 GEN 25 (user 2026-12-10: "can we change the demo seats to the same as we have for telegram"): the desk offers the
# demo every tier with a bell on the green list for that class (tg_roster.demo_roster); demo_account asks the list
# for the side and the window. GEN 24, for a revert: coins {"leg2_prime", "prime_trig"}, stocks {"elite_star",
# "go_revived", "trig_strong"}.
DEMO_FEED_COIN: set = {"leg2_prime", "prime_trig", "elite_confirm", "go_revived", "elite_star", "apex_v2",
                       "trig_strong_kr",
                       "star_takenow"}      # 2026-12-11: seats only in a window the 70% rule added to the list
DEMO_FEED_STOCK: set = {"elite_star", "go_revived", "trig_strong", "elite_confirm", "trig_strong_kr"}
DEMO_FEED_TIERS: set = DEMO_FEED_STOCK   # the GEN 21–22 name (stock tiers), kept for callers
DEMO_FEED_KEEP = 200          # entries kept (60 while the feed was stock names only)
DEMO_FEED_TTL_S = 2700        # a seat is offered for 45 minutes (the worker goes round in 17–20)
# 🛡 GEN 21–22: the demo took the stop rule's stop only while it sat under 7.8% from entry, else the plan's, because
# a 10x seat cannot carry an 8% stop. GEN 23: the feed always carries the rule's stop and demo_account opens a stop
# that wide at 8x (WIDE_STOP_PCT / WIDE_STOP_LEV); on coins the 4h rule's stop is at its 8% cap more often than not.
DEMO_RULE_MAX = 0.078
DEMO_HOOK = None              # 🎮 callable(feed entry), set by the worker: the demo's seat is taken as the desk opens it


def demo_offer(d: dict) -> None:
    """🎮 Put one entry on the demo's feed and call the instant hook (the worker's _demo_instant). The entry is a
    desk seat, or an add-only fire such as the ⭐ star's GO (src "star_go")."""
    DEMO_FEED.append(d)
    del DEMO_FEED[:-DEMO_FEED_KEEP]
    if DEMO_HOOK is not None:
        DEMO_HOOK(DEMO_FEED[-1])


def open_from_signal(tier: str, p: dict, live_px: float | None) -> bool:
    """Open a shadow trade from a brain signal. One open per (tier, symbol).
    Entry = live price NOW (forward, not the plan's idealised entry)."""
    sym = p.get("symbol")
    side = (p.get("side") or "").upper()
    stop = float(p.get("stop") or 0)
    tp1 = float(p.get("tp1") or 0)
    tp2 = float(p.get("tp2") or 0)
    entry = float(live_px or p.get("entry") or 0)
    if not sym or side not in ("LONG", "SHORT") or entry <= 0 or stop <= 0 \
            or tp1 <= 0:
        return False
    if side == "LONG" and not (stop < entry < tp1):
        return False
    if side == "SHORT" and not (stop > entry > tp1):
        return False
    # 🧹 DEGENERATE-RISK GUARD (2026-09-17): the 0917 backup held 119
    # closed rows whose ORIGINAL stop sat <0.1% from entry — pnl_r
    # divides by that near-zero risk, so a routine 6% move books as
    # ±85R and one such row nukes a tier's whole record (kr_strong's
    # "revival" was exactly this; the 119 rows net -3,951R of pure
    # accounting noise). The demo has refused these since GEN 6
    # (stop_pct <= 0.001 in try_open); the desk now refuses them too.
    # The rows seated before this guard are VOIDed at worker start-up
    # (worker_store.shadow_void_degenerate, 2026-11-05). 2026-11-06: the
    # floor is store.MIN_RISK_FRAC = 0.3% (user: "this should deploy
    # first") — the 0.1–0.3% band inflated records the same way (+65R
    # single rows); fees alone cost >=0.4R on such a stop.
    if abs(entry - stop) / entry < store.MIN_RISK_FRAC:
        return False
    # 🏦 2026-11-11 split records: a tokenized seat lives in its own tier (tok:<tier>), so
    # the stream's record stays crypto-only (store.desk_tier; config.BSTOCK_SPLIT_TIERS).
    tier = store.desk_tier(tier, sym)
    if store.shadow_has_open(tier, sym):
        return False
    _cf = p.get("conf")
    try:
        _cf = float(_cf) if _cf is not None else None
    except (TypeError, ValueError):
        _cf = None
    _ht = p.get("heat")
    try:
        _ht = float(_ht) if _ht is not None else None
    except (TypeError, ValueError):
        _ht = None
    # 🛡 THE STOP RULE (user 2026-11-17: "for everything paper trading … we are changing the rule of stops to 4h
    # rule not the ones we have today … for stocks … the rule of 15m rule stops"): the seat is opened on the
    # rule's stop (stop_rule.py: a quarter ATR beyond the nearest 4h swing past the plan stop for a coin, the
    # 15m swing for a tokenized stock; never tighter than the plan, never past 8%). The plan's own stop is
    # written to the "stop_rule" stream with the stop taken, so both can be replayed forward; the demo feed
    # below carries the rule's stop too (see DEMO_RULE_MAX). The mirrored conviction tier keeps its own plan. On any miss
    # (no candles, an error) the plan stop stays. R on the desk is measured on the seat's stop, so from
    # stop_rule.RULE_TS a win books a smaller R than before: records across that date are not comparable.
    plan_stop = stop
    try:
        if not p.get("mirror_of") and store.base_tier(tier) not in stop_rule.EXEMPT_TIERS:
            _rs = stop_rule.for_signal(sym, side, entry, stop)
            if _rs and abs(float(_rs["stop"]) - stop) > 1e-12 \
                    and ((_rs["stop"] < stop) if side == "LONG" else (_rs["stop"] > stop)):
                stop = float(_rs["stop"])
                try:
                    store.record_signal("stop_rule", {"symbol": sym, "base": p.get("base") or sym.replace("USDT", ""),
                                                      "side": side, "tier": tier, "entry": entry, "stop": stop,
                                                      "tp1": tp1, "tp2": tp2 or None, "plan_stop": plan_stop,
                                                      "rule": _rs.get("rule"), "capped": bool(_rs.get("capped"))})
                except Exception:
                    pass
    except Exception:
        stop = plan_stop
    store.shadow_open(tier, sym, side, entry, stop, tp1, tp2,
                      conf=_cf, heat=_ht)
    # 🎮 GEN 21 demo feed (user 2026-11-17: stock names only, four streams): a seat the desk opens on a
    # tokenized name under one of the watched tiers is offered to the demo with the same plan. The desk
    # itself is untouched; the worker reads this list when it fills the demo's seats.
    # 🎮 GEN 23 (user 2026-11-23): coin seats are offered too, each class from its own tier list.
    try:
        _stock = tier.startswith("tok:")
        _bt = tier[4:] if _stock else tier
        if _bt in (DEMO_FEED_STOCK if _stock else DEMO_FEED_COIN) and not p.get("mirror_of"):
            # 🛡 the demo trades the stop rule's stop (user 2026-11-17: "also on demo trading apply 15m rule to it
            # as well"). GEN 23: always, a wide one at 8x (see DEMO_RULE_MAX above); the plan's stop rides along.
            # 🎮 2026-11-18: the demo takes this seat NOW instead of at the end of the worker's cycle (demo_offer
            # calls the worker's _demo_instant). A fast signal used to be refused minutes later because price had
            # already run more than a quarter of the way to TP1.
            demo_offer({"symbol": sym, "base": p.get("base") or sym.replace("USDT", ""), "side": side,
                        "entry": entry, "stop": stop, "plan_stop": plan_stop, "tp1": tp1, "tp2": tp2 or None,
                        "conf": _cf, "heat": _ht, "score": float(p.get("score") or 85), "burst": 0.0,
                        "src": _bt, "fired_at": time.time(),
                        # GEN 23 roster reads: the star gate's stamp, and whether a revival is a star's
                        "gate": p.get("gate"), "star": bool(p.get("star")),
                        "go_tier": (str(p.get("tier") or "").upper() if _bt == "go_revived" else None)})
    except Exception:
        pass
    return True


def manage(prices: dict) -> list[dict]:
    """Walk every open shadow trade against live prices. Returns closes."""
    now = time.time()
    closed = []
    for t in store.shadow_open_trades():
        px = prices.get(t["symbol"])
        if px is None or px <= 0:
            continue
        side = t["side"]
        entry = float(t["entry"])
        stop = float(t["stop"])
        tp1 = float(t["tp1"])
        tp2 = float(t["tp2"] or 0)
        risk = abs(entry - float(t["stop0"]))
        if risk <= 0:
            continue
        long = side == "LONG"
        gain = (px - entry) if long else (entry - px)
        peak = max(float(t["peak"] or entry), px) if long \
            else min(float(t["peak"] or entry), px)
        st = dict(t)
        st["peak"] = peak
        # --- ladder ------------------------------------------------------
        if not t["be_set"] and gain >= risk:               # +1R -> BE
            stop = entry
            st["be_set"] = 1
        hit_tp1 = (px >= tp1) if long else (px <= tp1)
        if hit_tp1 and not t["tp1_hit"]:                    # lock TP1
            stop = tp1
            st["tp1_hit"] = 1
        if t["tp1_hit"] or hit_tp1:                         # trail after TP1
            trail = (peak - TRAIL_R * risk) if long else (peak + TRAIL_R * risk)
            stop = max(stop, trail) if long else min(stop, trail)
        st["stop"] = stop
        # --- exits ---------------------------------------------------------
        exit_px = None
        reason = None
        stopped = (px <= stop) if long else (px >= stop)
        hit_tp2 = tp2 > 0 and ((px >= tp2) if long else (px <= tp2))
        _hold_h = MAX_HOLD_H_BY_TIER.get(store.base_tier(t["tier"]), MAX_HOLD_H)
        expired = (now - float(t["opened_at"])) >= _hold_h * 3600
        if stopped:
            exit_px, reason = stop, ("TP1_LOCK" if st.get("tp1_hit")
                                     else "STOP")
        elif hit_tp2:
            exit_px, reason = tp2, "TP2"
        elif expired:
            exit_px, reason = px, "TIME"
        if exit_px is not None:
            g = (exit_px - entry) if long else (entry - exit_px)
            pnl_r = g / risk - _fees_r(entry, risk)
            store.shadow_close(t["id"], exit_px, reason, pnl_r)
            closed.append({**st, "exit": exit_px, "reason": reason,
                           "pnl_r": pnl_r})
        else:
            store.shadow_update(t["id"], st["stop"], st["peak"],
                                int(st.get("be_set") or 0),
                                int(st.get("tp1_hit") or 0))
    return closed


def tier_records() -> list[dict]:
    """Per-tier forward record: n, win%, net R after fees, green-light.
    Green = lifetime gate (>=20 closed, >=+2R) AND recent gate (last
    14d net > 0, once >=10 recent closes exist to judge by)."""
    out = []
    for rec in store.shadow_summary():
        n = int(rec["n"] or 0)
        wins = int(rec["wins"] or 0)
        net = float(rec["net_r"] or 0.0)
        try:
            recent = store.shadow_recent_net(rec["tier"], RECENT_DAYS)
        except Exception:
            recent = {"n": 0, "net_r": 0.0}
        recent_ok = (recent["n"] < RECENT_MIN_N
                     or recent["net_r"] > 0)
        green = (n >= GREEN_MIN_TRADES and net >= GREEN_MIN_NET_R
                 and recent_ok)
        out.append({
            "tier": rec["tier"], "n": n,
            "win_pct": (wins / n * 100.0) if n else 0.0,
            "net_r": net,
            "open": int(rec["open_n"] or 0),
            "recent_n": recent["n"],
            "recent_net": round(recent["net_r"], 2),
            "green": bool(green),
        })
    return out
