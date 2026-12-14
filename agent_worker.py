"""24/7 signal worker — the always-on brain.

Scans on a timer (independent of any browser), STORES every best-signal to
SQLite, and pushes ONLY the best setups to your phone via Telegram:
  ✅🔥 TAKE NOW HOT   (ELITE MAX/HIGH, pulled-back + confirmed + elevated ATR)
  💠 SST1 conv≥70     (the proven ~72% tier)

Alert-only — it does NOT place trades. Cloud-safe: no winotify, no Streamlit,
env-var config. Deploy on Railway/Render as an always-on worker
(see README_WORKER.md). Stop with Ctrl+C locally.
"""
from __future__ import annotations

import io
import sys
import threading
import time
import traceback
from datetime import datetime, timezone

if hasattr(sys.stdout, "buffer"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

import best_board
import binance_client
import btc2h
import bottom_watch
import shock_watch
import buzz_clock
import clock_cells
import tg_cells        # 🕐 2026-11-08: the one window-stamp rule for every bell
import tg_roster       # 📱 2026-11-17: the phone roster by asset class (class rule, stock cards, rang-bell log)
import stop_rule       # 🛡 2026-11-17: the stop rule (coins 4h, stocks 15m) for desk seats and entry bells
stop_rule.LIVE = True  # the worker is the one process that may fetch the rule's candles
import demo_watch      # 🕐 2026-11-18: the demo's one-minute watcher (TP1 / stop on candle highs and lows)
import bank_zone
import support_resistance
import rung_stats
import news_radar
import btc_outlook
import market_context as _mc_w
import news as _news_w
import news_impact as _ni_w
import sentiment as _sent_w
import signals as _sig_w
import coinalyze_client as cz
import config
import channel_desk      # 📡 outside signal channels, own books (2026-11-05)
import demo_account
import entry_timing
import experimental_signals as es
import fast_confirm
import ignition
import kronos_forecast as kf
import liq_flush
import live_executor
import lunarcrush
import moonshot_desk
import one_trade
import polymarket_events
import true_signal
import scan_core
import shadow_trader
import smart_stop as _ss_w
import surge_radar
import telegram_notify as tg
import velocity_burst as _vb_w
import sniper as _sn_w
import early_trend as _et_w
import derivatives as _dv_w
import worker_store as store

INTERVAL = max(1, int(getattr(config, "WORKER_INTERVAL_MIN", 5))) * 60
# 🔮 per-symbol Kronos forecast cache — the worker process is long-lived
# so this persists across cycles. 24h-horizon forecasts move slowly;
# 2h TTL + a per-cycle cap keeps CPU/RAM bounded on the deploy.
_KR_CACHE: dict = {}
# 🔄 flip-watch memory: last seen kronos direction per watched symbol
_FLIP_PREV: dict = {}
# last direction we actually BUZZED (debounce: FLAT notices only after
# a buzzed UP/DOWN — kills the UP→FLAT flicker spam, user 2026-08-07)
_FLIP_BUZZED: dict = {}
# 🎯 watchlist sentry: last entry-timing state per watched symbol
_SENTRY_PREV: dict = {}
# 🚀 moonshot desk memory: social snapshots per coin (ts, alt_rank,
# interactions), positioning cache on rotation, rotation pointer
_MOON_SOC: dict = {}
_MOON_POS: dict = {}
_MOON_ROT = [0]
# 🌋 armed coils waiting for their break — {sym: {"p": plan, "t": ts}}.
# A coil is NOT a trade until price crosses the trigger (2026-08-11
# fix); unbroken setups expire after PB_ARM_H hours.
_PB_ARMED: dict = {}
PB_ARM_H = 24.0
KR_TTL = 2 * 3600
KR_MAX_PER_CYCLE = 8
# extra on-demand forecasts per cycle, spent ONLY on in-zone
# approval candidates that the budgeted capture loop missed — so a
# 🔮✅ agreement reaches Telegram at fire time, not a cycle later.
KR_APPROVE_EXTRA = 6
# 🌋 rotating scan counter — top-100 universe in halves (50/cycle)
_PB_ROT = [0]
COOLDOWN = max(1, int(getattr(config, "WORKER_ALERT_COOLDOWN_MIN", 360))) * 60
MIN_CONV = float(getattr(config, "WORKER_SST1_MIN_CONV", 70))
LB_MIN = float(getattr(config, "WORKER_LEADERBOARD_MIN_SCORE", 85))
# 🎯 CONFIDENCE FLOOR for signal buzzes (user 2026-07-14: "only max
# confidence, 85 or above"). 85 == the 💎 bar: a validated top cell
# alone or 2+ systems agreeing. Lone single-system fires stay board-only.
# Loosen anytime via env ALERT_CONF_MIN (e.g. 60 = everything again).
import os as _os
ALERT_CONF_MIN = float(_os.environ.get("ALERT_CONF_MIN", "85") or 85)


def _tp2(p):
    return f" · TP2 `{p['tp2']:g}`" if p.get("tp2") else ""


def _fmt_takenow(p) -> str:
    return (f"✅🔥 *TAKE NOW HOT* — {p['base']} {p['side']} "
            f"({p['tier']} {p['score']:.0f})\n"
            f"entry `{p['entry']:g}` · SL `{p['stop']:g}` · "
            f"TP1 `{p['tp1']:g}`{_tp2(p)}\n"
            f"_ATR {p.get('atr_pct','?')}pct — firing with force "
            f"(validated higher-edge)_")


def _fmt_sst1(p) -> str:
    return (f"💠 *SST1 conv {p['conviction']:.0f}* — {p['base']} {p['side']}\n"
            f"entry `{p['entry']:g}` · SL `{p['stop']:g}` · "
            f"TP1 `{p['tp1']:g}`{_tp2(p)}\n"
            f"_proven ~72% tier_")


def _fmt_leaderboard(p) -> str:
    return (f"🏆 *Leaderboard {p['tier']} {p['score']:.0f}* — "
            f"{p['base']} {p['side']}\n"
            f"entry `{p['entry']:g}` · SL `{p['stop']:g}` · "
            f"TP1 `{p['tp1']:g}`{_tp2(p)}\n"
            f"_top-conviction ELITE — early heads-up_")


def _fmt_best(p) -> str:
    tags = " · ".join(p.get("tags") or [])
    prog = p.get("_prog")
    zone = (f" · 🟢 IN ZONE ({prog * 100:.0f}% to TP1)"
            if prog is not None else "")
    hold = p.get("hold_est") or "hours-2 days"
    return (f"💎 *BEST OF THE BEST* — {p['base']} {p['side']} "
            f"(stack {p.get('best_score', 0):g}){zone}\n"
            f"entry `{p['entry']:g}` · SL `{p['stop']:g}` · "
            f"TP1 `{p['tp1']:g}`{_tp2(p)}\n"
            f"⏱ hold: *{hold}*\n"
            f"_{tags} — systems agreeing; BE at +1R, trail after TP1._")


def _fmt_early_rest(p) -> str:
    prog = p.get("_prog")
    zone = (f" · 🟢 IN ZONE ({prog * 100:.0f}% to TP1)"
            if prog is not None else "")
    return (f"⚡ *EARLY MOVER* — {p['base']} {p['side']} "
            f"(STRONG {p['score']:.0f}){zone}\n"
            f"entry `{p['entry']:g}` · SL `{p['stop']:g}` · "
            f"TP1 `{p['tp1']:g}`{_tp2(p)}\n"
            f"_STRONG + TAKE NOW 🔥 HOT (69% cell) — desk tier is 🟢 "
            f"green. Size smaller than 🚀 early-lane._")


def _fmt_surge(p) -> str:
    return (f"📡 *SURGE (fresh pump)* — {p['base']} LONG "
            f"(+{p.get('surge_pct')}% in {p.get('surge_age_bars')}x15m · "
            f"24h {p.get('chg24'):+.0f}%)\n"
            f"entry `{p['entry']:g}` · SL `{p['stop']:g}` (surge low) · "
            f"TP1 `{p['tp1']:g}`{_tp2(p)}\n"
            f"_Whole-market ignition radar — fires ONLY in a pump's "
            f"first ~2h; refuses extended chases. UNPROVEN construct, "
            f"desk tier 📡 surge is proving it. SIZE SMALL._")


def _fmt_fast30(p) -> str:
    return (f"⏱ *FAST CONFIRM 30m* — {p['base']} {p['side']} "
            f"({p['tier']} {p['score']:.0f} · 🚀 approved)\n"
            f"entry `{p['entry']:g}` · SL `{p['stop']:g}` · "
            f"TP1 `{p['tp1']:g}`{_tp2(p)}\n"
            f"_30m-candle confirm — ~30min earlier than the proven 1h. "
            f"Measured weaker (68% / −0.02R vs 77% / +0.05R) — your "
            f"explicit call. SIZE SMALLER. Desk tier fast30 is proving "
            f"it forward._")


def _fmt_ignition(p) -> str:
    return (f"🚨 *IGNITION (early)* — {p['base']} {p['side']} "
            f"({p['tier']} {p['score']:.0f} · 🚀 approved)\n"
            f"entry `{p['entry']:g}` · SL `{p['stop']:g}` · "
            f"TP1 `{p['tp1']:g}`{_tp2(p)}\n"
            f"_AT-FIRE — 1-2h earlier than confirmation, by your call "
            f"('fast even if it fails'). Honest odds ~50-65%. SIZE "
            f"SMALLER. Desk is proving it forward._")


# 💥 TRIGGER WATCH (user 2026-08-15, the BMT case: "just before it is
# about to pump hard... it gives me a buzz on telegram but this has to
# be before it fires hard"): a dedicated 60-second watch loop over the
# strongest armed setups — every 💎 approved ELITE CONVICTION card and
# every ⚡ STRONG watch coil — with a trigger at the 24-bar high (low
# for shorts), THE one construct that ever measured positive across
# six pre-burst studies (+0.10-0.12R break entry). The buzz lands the
# MINUTE the trigger breaks, not up to 5 minutes later when the next
# worker cycle happens to look. Honest boundary, measured six ways:
# predicting the pump BEFORE any price confirmation is a losing game
# (coil -0.21R, 15m thrust -0.15R, flips -0.05R, OWL -0.23R, flow
# -0.20R, at-fire unverified ~23%) — the break IS the earliest moment
# that pays, so that is the moment this watches, at 60s resolution.
_TRIG_ARMED: dict = {}
_TRIG_LOCK = threading.Lock()
_TRIG_STARTED = False
TRIG_POLL_S = 60
TRIG_ARM_H = 24.0
# 🔥 SECOND-LEG memory (user 2026-08-17, the ACE case: elite winner
# re-ignited days after its card expired and nothing was watching —
# "we make sure we dont miss out anything here again"): every elite
# MAX/HIGH fire is remembered for SECOND_LEG_DAYS after the card
# dies. Remembered coins stay armed on the 60s watch at their
# consolidation high (low for shorts) — the moment a second leg
# breaks out, the 🔶/💥 ladder speaks even though the composite
# reads NEUTRAL (its anti-chase suppression blinds it to second
# legs by design). Desk tier second_leg builds the live record;
# backtest_secondleg validates the construct + pattern cells.
_SECOND_LEG: dict = {}
SECOND_LEG_DAYS = 7.0
# 🎮 GEN 6 demo feed (user 2026-08-23: demo money goes ONLY to strong
# triggers, re-runs, and elite MAX/HIGH): the 60s watch appends every
# BREAK here — ⚡ arm → strong_trigger, 🔥 arm → rerun, 💎 arm →
# elite_conv entering on the validated break. The 5-min cycle drains
# fresh fires (<=30 min old) into the demo pools; the zone gate and
# one-per-coin rule in demo_account do the rest. Guarded by
# _TRIG_LOCK (written from the watch thread, read from the cycle).
_DEMO_FIRES: list = []
# 🔬 ELITE IGNITION FIRE-WATCH (user 2026-09-13 "wire it on decision
# desk" + telegram roster the same hour). Every elite desk fire is
# watched after it fires; grades from the certified ignition study
# are stamped as signal records and, per the user's roster, buzzed:
#   elite_1h  tier LIVE/DEAD — >= +10% of the entry->TP1 path at the
#             60m mark (LIVE measured 60.9%/+0.485R FROM FIRE ENTRY;
#             DEAD ~zero forward). Buzzes for APPROVED fires, no cap.
#   star_go   tier FAST/LATE — +25% of path, <=4h / after (FAST
#             measured 71.6%/+0.335R hold law; silent stars 2.2%).
#             Buzzes; FAST also opens the star_go_chase control tier
#             AT the ignition price to forward-test that chasing
#             measured worthless (+0.05R).
# HONESTY LAW carried on every bell: these are HOLD/grade signals for
# a seat taken AT THE FIRE — entering at the bell measured negative.
# Main-cycle thread only — no lock.
_EGO_WATCH: list = []


def _ego_add(p, star=False, fam="elite"):
    """Queue a fired elite card for ignition grading. entry0 fills
    with the first live price the checker sees (<=5 min after fire —
    the same fill timing the desk trade got)."""
    try:
        sym = p.get("symbol")
        side = (p.get("side") or "").upper()
        if not sym or not (p.get("stop") and p.get("tp1")):
            return
        _t9 = time.time()
        for w in _EGO_WATCH:
            if (w["symbol"] == sym and w["side"] == side
                    and w.get("fam", "elite") == fam
                    and _t9 - w["fired_at"] < 2 * 3600):
                # ⭐ 2026-10-24 (ENA 23 Oct): a STAR never merges into a
                # conviction's watch — it gets its own entry below, with
                # its own plan and clock, so its 1H verdict and GO FAST
                # are graded and ring. A conviction still folds into an
                # existing entry (star or not) as before.
                if star and not w.get("star"):
                    continue
                w["star"] = w["star"] or bool(star)
                w["appr"] = w["appr"] or bool(p.get("appr"))
                return
        _EGO_WATCH.append(
            {"symbol": sym,
             "base": p.get("base") or sym.replace("USDT", ""),
             "side": side, "stop": float(p["stop"]),
             "tp1": float(p["tp1"]), "tp2": p.get("tp2"),
             "tier": str(p.get("tier") or "HIGH"),
             "star": bool(star), "appr": bool(p.get("appr")),
             "conf": p.get("conf"), "score": p.get("score"),
             "entry0": None, "go": None, "oneh": None,
             "froze": False, "buzzed": False, "fam": fam,
             "fired_at": _t9})
        try:
            # 🧵 a fire bell already went out for this coin+side (<2h):
            # adopt its thread so verdict / GO / freeze reply to it.
            _th = _TG_THREADS.get((sym, side))
            if (_th and fam == "elite"
                    and _t9 - float(_th.get("ts") or 0) < 2 * 3600):
                _EGO_WATCH[-1]["buzzed"] = True
                _EGO_WATCH[-1]["tg_ids"] = _th.get("ids")
        except Exception:
            pass
        try:
            # ⭐ adopt the fire read the star bell remembered (2026-10-18)
            _sr = _STAR_READS.get((sym, side))
            if (_sr and fam == "elite"
                    and _t9 - float(_sr.get("ts") or 0) < 2 * 3600):
                _EGO_WATCH[-1]["star_gate"] = _sr.get("gate")
                _EGO_WATCH[-1]["star_read"] = _sr.get("read")
        except Exception:
            pass
        del _EGO_WATCH[:-80]
    except Exception:
        pass
DEMO_FIRE_TTL_S = 1800
# 📵 ROSTER-9 (user 2026-09-10: "have those on my telegram buzz
# nothing else"): the chosen nine — apex×4/5 conf70+, moonshot
# conf 55-64, elite conviction approved-only (+⭐ star), my watch
# confirm+waking, strong trigger conf65+, prime conf55+, second
# chance family, discount ladder, reports. Everything else buzzes
# through _MUTE_R9 (silent; records/desks continue untouched).
# A muted stream that proves its ledger can earn its voice back on
# the user's word. Revert any site: _MUTE_R9 -> tg.send.
_MUTE_R9 = lambda *_a, **_k: (False, "roster9-muted")
# 📵🧵 TG RULES (user 2026-10-05: "Mute the following rows: Apex, Prime,
# Early Movers, Prime Entry, Live Executor Safety, Elite conviction (your
# call), Morning and evening reports — rest bring the ones we discussed").
# ONE switch. True = the rung-thread phone: ⭐ star / 💎🏆 A-GRADE / ⚡🔥
# ARRIVAL bells lead with an action word (TAKE · TAKE HALF — a label by
# PKT hour, never a gate) and carry measurement stamps; the ⏱ verdict,
# ⭐⚡ GO and ❄️ FREEZE arrive as REPLIES in the fire's thread; the 09:00
# PKT RUNG-1 SCOREBOARD; and every _MUTE_RULES site below is silent.
# False = the phone exactly as the git tag telegram-baseline-2026-10-05
# (the user's one-word "revert telegram"). Records, desk tiers, boards
# and demo feeds never depend on this flag.
TG_RULES = True
_MUTE_RULES = _MUTE_R9 if TG_RULES else tg.send
# ❄️ FREEZE reply muted (user 2026-10-06: "mute ❄️ FREEZE reply"); the froze
# flag, stamps and board stay. True = back in the thread.
TG_FREEZE = False
# ⭐⚡ GO REVIVED = LONG + FAST only (2026-10-09, .go_entry_study.py: 119
# recorded GOs entered at the GO close with the fire stop — LONG 79% /
# +1.15% / +0.21R (77) vs SHORT 48% / -1.92% (42); FAST 73% / +0.59% vs
# LATE 52% / -1.74%). Shorts and late GOs still stamp; no bell, no tier.
# (user 2026-10-09 later: "it's ok to have shorts or late but it should have
#  the heading to it, we are not letting go of any notifications" -> every
#  class rings; rung_stats.go_text names the class with its numbers.)
REVIVED_LONG_FAST = False
# 💎⚡ GO after a LIVE verdict for an ELITE CONVICTION fire (user 2026-10-12:
# "go for elite convictions … similar to what we have for elite star"). The
# plain conviction fire bell is muted, so these GOs had no thread and never
# reached the phone (stamp "not-buzzed"). Now their own message, APPROVED
# fires AND unapproved (user, same day: "this is for elite approve and
# unapproved as well" — unapproved carry a tag with their thin cell: LIVE then
# ignited 40% / +0.51R over 15); stars untouched — their LIVE GO stays a
# thread reply. Sep desk from the fire price, non-star elite conviction LIVE
# then ignited: 61% / +0.69R (171) · longs 63% / +0.78R (129) · shorts 55% /
# +0.38R (42) · FAST 62% / +0.70R (162) · LATE 44% / +0.36R (9); LIVE that
# never ignited 0% / -0.65R (11). ~6 a day measured. False = silent, the
# go_live desk tier and the board continue.
# 2026-10-12 later, user: "deploy it only to paper trading under go revived
# board … so we check on the website instead of notifications" -> OFF: a
# hold bell for an entry the phone never heard is noise; the LIVE section
# under GO REVIVED + the go_live ledger carry it. True = the bell is back.
# 2026-10-12 night, user: "can we have just this bell on only on our telegram
# notifications?" -> ON again (approved + unapproved, unapproved tagged).
TG_GO_LIVE = False   # 📵 2026-11-07 (user: "rest, if data is not aligning, remove it"): entered at the GO 53% / −0.01R FAST (72), 58% / −0.09R LATE (12), 13 Oct → 4 Nov — a hold read for a seat nobody holds. Tier go_live + board continue. True = ring again.
GO_LIVE_LINE = ("class: 💎 LIVE then GO — elite conviction, from the fire price: "
                "61% / +0.69R (171) · longs 63% / +0.78R (129) · shorts 55% / "
                "+0.38R (42) · desk 01 Sep → 28 Sep")
# 🏦 TP1 HIT ride ping (user 2026-10-12: "rung for only streams we have live
# on telegram, not the muted ones" + "add the stream line"): the watch list
# IS the phone roster — stream recorded at each live bell -> its label. The
# four streams it used to watch (conviction_v2, elite_confirm, personal_watch,
# personal_watch_early) have silent entry bells and are out. Band-gated
# bells (⭐🥇/💎🥇 pairs, 🌙 moonshot) record every fire, so a record outside
# the band list can still ping — the line names the stream either way.
TP1_STREAMS = {
    "elite_star": "⭐ ELITE STAR",
    "prime_trig": "💥🥇 PRIME × STRONG TRIGGER",   # bell since 2026-10-24
    "elite_agrade": "💎🏆 A-GRADE",
    # "trig_hot": "⚡🔥 ARRIVAL T1" — off the phone roster 2026-11-01 with its bell (TG_ARRIVAL_T1)
    "kr_premium_bell": "⚡🔮 KR-STRONG PREMIUM",
    "apex_v2": "🏆💎 APEX V2",
    "apex_v2_gated": "🏆💎 APEX V2 (gated)",   # bell since 2026-11-01
    "moonshot": "🌙 MOONSHOT",
    "star_prime": "⭐🥇 STAR × PRIME",
    "conv_prime": "💎🥇 ELITE × PRIME",
    "trigkr_prime": "💥🔮🥇 TRIG × KR × PRIME",
    "leg2_prime": "🔥🥇 SECOND LEG × PRIME",
    "go_revived": "⭐⚡ GO REVIVED (entry at the GO)",
    "go_live": "💎⚡ GO LIVE (entry at the GO)"}
_RG_DONE: set = set()      # (stream, symbol, side, ts) already banked / stopped
GO_LIVE_UNAPPR = (" · this one is an UNAPPROVED fire: LIVE then GO 40% / +0.51R "
                  "(15), thin — size down")
# 🚦 TELEGRAM GATES (user 2026-10-14, from the winners-vs-losers splits on
# his 10-14 backup; restore point git tag telegram-baseline-2026-10-14):
# ⭐ star fire, ⭐⚡/💎⚡ GO REVIVED and 💎⚡ GO LIVE ring only when the read
# below passes; muted fires still record, open their desk trade and sit
# on the boards (stamp "gate"). Each read uses only what is known at the
# bell; a missing input passes (🟡). TG_GATES = False = the ungated phone.
TG_GATES = True
# BTC day-move thresholds (user 2026-10-14 asked 1.5 vs 2.5 for the star cap:
# on the ledger +1.5..+2.5 is the bad band — 35% / -0.33R (17) — while >+4% is
# fine; with heat / window / stop held the cap is the weakest rule either way:
# 1.5 -> 71% / +0.45R (146), 2.5 -> 69% / +0.42R (154), none -> 69% / +0.40R (173)).
# One line to change. GATE_BTC_MIN is the down-side floor for the GO classes
# (< -2.5% ran 33% / -0.01R).
STAR_BTC_MAX = 1.5
# 🕐 ⭐ 13–17 PKT is the ONE UNGATED WINDOW for the star bell (user 2026-10-17:
# "should also ring … with caution and it is the only time that can remain
# ungated"): the rung cell read 33% / -0.40R (9) while the muted ones read
# 68% / +0.25R (25) — too thin to flip the rules, so the window rings as a
# whole with a caution line and the record stamps 1317-pass / 1317-muted
# for the forward split. Phone only: the demo seat still follows the read.
STAR_UNGATED_1317 = True    # ON again 2026-11-17 (user: "Elite Stars Gated and ungated for only 13-17 pkt as we had previously"), coins only, with the caution line. Was False from 2026-11-07 (user: "sort elite star fires and notifications"): one gate in every window — gated 13–17 stars 50% / −0.15R (22) vs muted 65% / +0.25R (37), both thin and contradictory; decide the window at 60 fires, not with two kinds of bell. Revert: True.
GATE_BTC_MIN = -1.5
STAR_GATE_REC = ("gated set 71% / +0.45R (146) vs rejected 48% / -0.05R (205) · "
                 "desk 09 Sep → 14 Oct")
REVIVED_GATE_REC = ("gated set 62% / +0.36R (143) vs rejected 26% / -0.15R (23) · "
                    "from the fire price, 13 Sep → 14 Oct · two card rules")
REVIVED_ENTRY_OK = ("✅ entry cell — 0.3–0.6R left to TP1, not 21–05 PKT: "
                    "82% / +0.35R (22) entered at the GO")
REVIVED_ENTRY_NO = ("⚠️ hold only — outside the entry cell (46% / -0.16R entered "
                    "at the GO): hold the fire seat, do not enter here")
# 💎 unapproved elite fires ring on GO REVIVED too (user 2026-10-15: "do both" —
# OP went past TP1 silently); tagged the way GO LIVE tags them.
REVIVED_UNAPPR = ("💎 this one is an UNAPPROVED elite fire: DEAD then ignited "
                  "41% / +0.49R (17), thin — size down")
# ⭐ a STAR's revival is sorted by the star's own fire read, not by the card
# rules every star passes (user 2026-10-18): revived stars whose fire RANG
# 80% / +0.64R (46), FAST 87% / +0.74R (30); whose fire was MUTED 58% /
# +0.12R (55); all 68% / +0.36R (101). Both still ring; the line tells them
# apart. The read reaches the watch entry via _STAR_READS (memo + adoption,
# persisted with the watch) because the entry may be created after the bell.
STAR_REV_RANG_REC = ("revivals of rung stars 68% / +0.22R (44) held from the fire · "
                     "entered at the GO ≈ −0.07R · 14 Sep → 04 Nov")   # 2026-11-04 refresh
STAR_REV_MUTED_REC = "revivals of muted stars 68% / +0.24R (31) held from the fire · 14 Sep → 04 Nov"
STAR_REV_ALL_REC = "all star revivals 67% / +0.21R (95) held from the fire · 14 Sep → 04 Nov"
_STAR_READS: dict = {}     # (symbol, side) -> {ts, gate, read} from the fire bell


def _star_revived_line(ew) -> str:
    """The ⭐⚡ GO REVIVED read line: the star's fire-read outcome + its cell."""
    g = str(ew.get("star_gate") or "")
    bits = str(ew.get("star_read") or "").strip()
    if g in ("pass", "1317-pass"):
        return f"⭐ fire read: RANG — {bits} — {STAR_REV_RANG_REC}"
    if g == "1317-muted":
        return (f"⭐ fire read: FAILED (rang only via the 13–17 ungated window) — "
                f"{bits} — {STAR_REV_MUTED_REC}")
    if g == "muted":
        return f"⭐ fire read: MUTED — this star never rang — {bits} — {STAR_REV_MUTED_REC}"
    if g == "off":
        return f"⭐ fire read: gates were off — {STAR_REV_ALL_REC}"
    return f"⭐ fire read: unknown (fired before this build or across a restart) — {STAR_REV_ALL_REC}"


# 🔔 revival bells by family (user 2026-10-19): the header names the family
# and the class, the class line carries the family's FAST / LATE record.
STAR_REV_CLASS_REC = ("star revivals FAST 67% / +0.24R (48) · LATE 68% / +0.19R (47) held from the fire · "
                      "entered at the GO FAST −0.07R · LATE −0.11R · 14 Sep → 04 Nov")   # 2026-11-04 refresh
CONV_REV_CLASS_REC = ("conviction revivals FAST 63% / +0.47R (91) · LATE 68% / +0.40R (85) held from the fire · "
                      "entered at the GO FAST −0.10R · LATE 0.00R · 14 Sep → 04 Nov")


CONV_REV_CARD_REC = {"FAST": "entered at the GO 46% / −0.14R (63) · held from the fire 46% / +0.69R",
                     "LATE": "entered at the GO 58% / +0.06R (50) · held from the fire 58% / +0.91R"}


def _fmt_conv_revival(ew, prg, age_s, px, now, rg, unappr=False):
    """💎 CONVICTION REVIVAL bell, concise (2026-11-07): header with the class and
    HOLD READ, the plan, the read's ticks, one record line. Entered at the GO the
    class is breakeven; the record says so on every card."""
    try:
        cls = str(ew.get("go") or ("LATE" if float(age_s) > 4 * 3600 else "FAST")).upper()
        head = (f"💎 *CONVICTION REVIVAL — {ew.get('base')} {ew.get('side')} · {cls} · "
                f"{rung_stats.pkt_hm(now)} PKT · HOLD READ*")
        e0 = float(ew.get("entry0") or 0)
        plan = ((f"fire `{e0:g}`" if e0 else "fire `?`")
                + f" · SL `{float(ew['stop']):g}` · TP1 `{float(ew['tp1']):g}`"
                + f" · ignited {float(prg) * 100:+.0f}% · live `{float(px):g}`")
        read = " · ".join(x for x in (str(rg[1] or "").split(" — ")[0], str(rg[2] or "").split(" — ")[0]) if x)
        rec_line = (CONV_REV_CARD_REC.get(cls, "") + " · 6 Oct → 4 Nov"
                    + (" · UNAPPROVED fire — size down" if unappr else ""))
        st_line = (tg_cells.stamp("conv_revival", cls, now)   # 🕐 2026-11-08: this GO class in this window
                   + tg_cells.tok_note(ew.get("symbol"), "go_revived")   # 🏦 2026-11-10
                   + tg_cells.gate_note("conv_revival", ew.get("side"), symbol=ew.get("symbol")))   # 🚦 gatekeeper
        return "\n".join(x for x in (head, plan, read, rec_line, st_line) if x)
    except Exception:
        return _revival_dress(rung_stats.go_text(ew, prg, age_s, px, now), ew, age_s, now)


def _revival_dress(msg, ew, age_s, now):
    """Rename a revived GO's header by family (⭐ STAR REVIVAL / 💎 CONVICTION
    REVIVAL · FAST|LATE · time) and swap the generic class line for the
    family's FAST / LATE record. Fail-soft: returns msg unchanged on error."""
    try:
        lines = str(msg).split("\n")
        star = bool(ew.get("star"))
        cls = str(ew.get("go") or ("LATE" if float(age_s) > 4 * 3600 else "FAST")).upper()
        head = (f"{'⭐' if star else '💎'} *{'STAR' if star else 'CONVICTION'} REVIVAL — "
                f"{ew.get('base')} {ew.get('side')} · {cls} · {rung_stats.pkt_hm(now)} PKT "
                f"({float(age_s) / 3600:.1f}h after the fire)*")
        body = [ln for ln in lines[1:] if not ln.startswith("class:")]
        cls_line = f"class: {cls} — " + (STAR_REV_CLASS_REC if star else CONV_REV_CLASS_REC)
        at = next((i for i, ln in enumerate(body) if ln.startswith("fire entry")), len(body))
        body.insert(at, cls_line)
        return "\n".join([head] + body)
    except Exception:
        return msg
GOLIVE_GATE_REC = ("gated set 65% / +1.27R (23) vs rejected 45% / +0.36R (42) · "
                   "from the fire price")
_BTC_DAY_CACHE: dict = {"t": 0.0, "v": None}


def _btc_day_pct():
    """BTC's last-24h move in %, cached 5 min (a gate input). None when
    unreadable — and an unreadable input passes every gate."""
    try:
        if time.time() - _BTC_DAY_CACHE["t"] < 300:
            return _BTC_DAY_CACHE["v"]
        _d = binance_client.get_klines("BTCUSDT", "1h", limit=26)
        _c = _d["close"].to_numpy(float)
        _v = ((float(_c[-1]) / float(_c[-25]) - 1.0) * 100.0
              if len(_c) >= 25 and float(_c[-25]) > 0 else None)
        _BTC_DAY_CACHE.update(t=time.time(), v=_v)
        return _v
    except Exception:
        return None


def _stop_pct(entry, stop):
    try:
        e, s = float(entry), float(stop)
        return abs(e - s) / e * 100.0 if e > 0 and s > 0 else None
    except (TypeError, ValueError):
        return None


def _gate_bits(rules):
    """rules: [(value_or_None, passes_bool, label)] -> (passed, 'read: …').
    A None value is unknown: shown 🟡, never blocks."""
    passed, bits = True, []
    for val, ok, lab in rules:
        if val is None:
            bits.append(f"🟡 {lab} ?")
        elif ok:
            bits.append(f"✅ {lab}")
        else:
            bits.append(f"⚠️ {lab}")
            passed = False
    return passed, "read: " + " · ".join(bits)


def _star_gate(p, now, btc=None):
    """⭐ four-rule read: heat >= 25 · BTC day <= +1.5% · not 01–05 PKT ·
    stop <= 7%. Returns (passed, line)."""
    try:
        heat = float(p.get("heat")) if p.get("heat") is not None else None
    except (TypeError, ValueError):
        heat = None
    win = buzz_clock.window_of(rung_stats.pkt_hour(now))
    sp = _stop_pct(p.get("entry"), p.get("stop"))
    passed, line = _gate_bits([
        (heat, heat is not None and heat >= 25, f"heat {heat:g}" if heat is not None else "heat"),
        (btc, btc is not None and btc <= STAR_BTC_MAX, f"BTC {btc:+.2f}% today" if btc is not None else "BTC today"),
        (win, win != "01–05", f"{win} PKT"),
        (sp, sp is not None and sp <= 7.0, f"stop {sp:.1f}%" if sp is not None else "stop")])
    return passed, line + " — " + STAR_GATE_REC


_NR_CTX_STREAMS = {"elite_star": "⭐ star", "elite_conv": "💎 conviction", "prime": "🥇 PRIME",
                   "trig_strong": "💥 strong trigger", "trigger_fire": "💥 trigger",
                   "apex_v2": "🏆² APEX V2", "kr_strong": "🔮 KR-STRONG", "one_trade": "👑 one trade",
                   "trig_hot": "⚡🔥 arrival T1", "arr_long": "⚡ arrival", "early_strong": "🚀 early",
                   "second_leg": "🔥 second leg", "star_prime": "⭐🥇 star×prime",
                   "go_revived": "⭐⚡ GO revived", "go_live": "💎⚡ GO live"}


def _nr_coin_ctx(base):
    """👁 coin-watch context for the news radar (user 2026-10-21): what our own
    scanner says about the coin — fires in the last 24h by stream + side and the
    board's confidence both ways. Information for the bell, never a gate."""
    sym = f"{base}USDT"
    bits = []
    try:
        seen = {}
        for r in store.recent_for_symbol(sym, 24.0, 60):
            lab = _NR_CTX_STREAMS.get(r.get("stream"))
            if not lab:
                continue
            k = (lab, (r.get("side") or "").upper())
            if k in seen:
                seen[k]["n"] += 1
                continue
            seen[k] = {"n": 1, "ts": float(r.get("ts") or 0)}
        for (lab, sd), v in sorted(seen.items(), key=lambda kv: -kv[1]["ts"])[:4]:
            bits.append(f"{lab} {sd} {rung_stats.pkt_hm(v['ts'])} PKT" + (f" ×{v['n']}" if v["n"] > 1 else ""))
        if not bits:
            bits.append("no fire on the coin in the last 24h")
    except Exception:
        bits.append("fire history unavailable")
    try:
        cl, cs = best_board.confidence(sym, "LONG"), best_board.confidence(sym, "SHORT")
        bits.append(f"board conf long {cl if cl is not None else '?'} · short {cs if cs is not None else '?'}")
    except Exception:
        pass
    return " · ".join(bits)


def _sr_levels(sym, side):
    """🎯 chart levels on the TP1 side of the trade for bank_zone: 1h
    resistances for a long, 1h supports for a short (support_resistance
    zones, 0.6% clusters). [] on any error — the zone then defaults to 90%."""
    try:
        sr = support_resistance.fetch_and_compute(
            sym, interval="1h", limit=300, n_above=3, n_below=3,
            window=4, lookback=200, tolerance_pct=0.6)
        key = "resistances" if (side or "").upper() == "LONG" else "supports"
        return list(sr.get(key) or [])
    except Exception:
        return []


def _fmt_prime_trig(sig, px, now):
    """💥🥇 PRIME × STRONG TRIGGER bell (user 2026-10-24): the two fires, the plan,
    the PRIME read (information), the bank zone, the pair record + forward ledger."""
    side = (sig.get("side") or "").upper()
    head = (f"💥🥇 *PRIME × STRONG TRIGGER — {sig.get('base')} {side} · TAKE · "
            f"{rung_stats.pkt_hm(now)} PKT*")
    l2 = ("🥇 PRIME fire + 💥 strong trigger on the same coin and side (trigger within "
          "2h before → 30 min after the PRIME)")
    t2 = f" · TP2 `{float(sig['tp2']):g}`" if sig.get("tp2") else ""
    plan = (f"entry `{float(sig['entry']):g}` · live `{float(px):g}` · SL "
            f"`{float(sig['stop']):g}` · TP1 `{float(sig['tp1']):g}`{t2}")
    rd = str(sig.get("read_line") or "")
    try:
        bl = bank_zone.line(bank_zone.compute(sig.get("entry"), sig.get("stop"), sig.get("tp1"),
                                              side, _sr_levels(sig.get("symbol"), side)))
    except Exception:
        bl = ""
    try:
        fwd = rung_stats.rec(rung_stats.tier_rec("prime_trig", None, now))
    except Exception:
        fwd = "record unavailable"
    # 2026-11-07 concise card: header · plan (+ bank chip) · the PRIME read's ticks · one record line
    try:
        bl = bank_zone.chip(bank_zone.compute(sig.get("entry"), sig.get("stop"), sig.get("tp1"),
                                              side, _sr_levels(sig.get("symbol"), side)))
    except Exception:
        bl = ""
    plan = plan + (f" · {bl}" if bl else "")
    rd = str(rd).split(" — ")[0] if rd else ""
    l5 = f"pair {PRIME_TRIG_REC} · forward {fwd} · bank at TP1"
    l6 = (tg_cells.stamp("prime_trig", None, now)   # 🕐 2026-11-08
          + tg_cells.tok_note(sig.get("symbol"), "prime_trig")   # 🏦 2026-11-10
          + tg_cells.gate_note("prime_trig", side, symbol=sig.get("symbol")))   # 🚦 gatekeeper
    return "\n".join(x for x in (head, plan, rd, l5, l6) if x)


def _prime_read(p, now, btc=None):
    """🥇 PRIME read (2026-10-19, .prime_native_read.py): TP1 < 1.5R away ·
    stop >= 3% · BTC day <= +1.5% · fire not 01–05 and not 13–17 PKT. A stamp
    on the record, never a gate. Returns (passed, line)."""
    try:
        e, s, t = float(p.get("entry")), float(p.get("stop")), float(p.get("tp1"))
        rr = abs(t - e) / abs(e - s) if e > 0 and s > 0 and t > 0 and e != s else None
    except (TypeError, ValueError):
        rr = None
    sp = _stop_pct(p.get("entry"), p.get("stop"))
    win = buzz_clock.window_of(rung_stats.pkt_hour(now))
    passed, line = _gate_bits([
        (rr, rr is not None and rr < 1.5, f"TP1 {rr:.2f}R away" if rr is not None else "TP1 distance"),
        (sp, sp is not None and sp >= 3.0, f"stop {sp:.1f}%" if sp is not None else "stop"),
        (btc, btc is not None and btc <= STAR_BTC_MAX, f"BTC {btc:+.2f}% today" if btc is not None else "BTC today"),
        (win, win not in ("01–05", "13–17"), f"{win} PKT")])
    return passed, line + " — " + PRIME_READ_REC


def _revived_gate(ew, px, now, btc=None):
    """⭐⚡/💎⚡ GO REVIVED: the FIRE read (not MAX · score < 90) -> (passed, line,
    entry_line). DROPPED on the 7-week candle replay (.revived_clock_history.py):
    2026-10-14 the 'fire not 13–17 PKT' and 'conf not 65–84' rules (neither
    sorted outside the 13 Sep -> 14 Oct desk window); 2026-10-15 the 'BTC day
    >= -1.5%' rule (user: "remove btc movement" — the BTC axis is flat at the
    GO, the rejects were 48% / +0.09R on the desk, RLC hit TP1 gated on it);
    the BTC day stays on the read as a third, non-gating item (✅ / ⚠️ caution).
    entry_line = the ENTRY-cell read at the GO (0.3–0.6R left to TP1, GO not
    21–05 PKT; its BTC condition dropped the same day: 82% / +0.35R (22))."""
    try:
        score = float(ew.get("score")) if ew.get("score") is not None else None
    except (TypeError, ValueError):
        score = None
    tier = str(ew.get("tier") or "").upper() or None
    passed, line = _gate_bits([
        (tier, tier != "MAX", f"{tier} card" if tier else "card"),
        (score, score is not None and score < 90, f"score {score:g}" if score is not None else "score")])
    # 🟡 BTC day — SHOWN as the third item, never a gate (user 2026-10-15:
    # "btc with caution … it still can fire … the notification on telegram
    # should be similar" to the board card's read).
    if btc is None:
        line += " · 🟡 BTC today ?"
    elif btc >= GATE_BTC_MIN:
        line += f" · ✅ BTC {btc:+.2f}% today"
    else:
        line += f" · ⚠️ BTC {btc:+.2f}% today (caution, not a gate)"
    try:
        e0, st, t1 = float(ew.get("entry0") or 0), float(ew["stop"]), float(ew["tp1"])
        sgn = 1.0 if ew.get("side") == "LONG" else -1.0
        risk = abs(e0 - st)
        r_left = ((t1 - float(px)) * sgn / risk) if (risk > 0 and px) else None
    except (TypeError, ValueError, KeyError):
        r_left = None
    gwin = buzz_clock.window_of(rung_stats.pkt_hour(now))
    in_cell = (r_left is not None and 0.3 <= r_left <= 0.6
               and gwin not in ("21–01", "01–05"))
    entry_line = ((REVIVED_ENTRY_OK if in_cell else REVIVED_ENTRY_NO)
                  + (f" · {r_left:.2f}R left now" if r_left is not None else ""))
    return passed, line + " — " + REVIVED_GATE_REC, entry_line


def _golive_gate(ew, btc=None):
    """💎⚡ GO LIVE: HIGH card · stop < 5% · BTC day >= -1.5% -> (passed, line)."""
    tier = str(ew.get("tier") or "").upper() or None
    sp = _stop_pct(ew.get("entry0"), ew.get("stop"))
    passed, line = _gate_bits([
        (tier, tier == "HIGH", f"{tier} card" if tier else "card"),
        (sp, sp is not None and sp < 5.0, f"stop {sp:.1f}%" if sp is not None else "stop"),
        (btc, btc is not None and btc >= GATE_BTC_MIN, f"BTC {btc:+.2f}% today" if btc is not None else "BTC today")])
    return passed, line + " — " + GOLIVE_GATE_REC
# 🧵 thread memory: (symbol, side) -> {ts, ids} of the fire bell the phone
# heard, so a watch entry created after the send still answers in-thread.
_TG_THREADS: dict = {}
# 💎⚡🔻 CONVICTION REVIVAL DIP · STOCKS (user 2026-11-29: "just do this for stocks please, I just want to check we
# will mute it. Just have this for stocks only but make sure you have this seperately for both longs and shorts" ·
# "by dips i meant both ways"). After a conviction revival rang on a tokenized stock, the name is watched for 24
# hours: if price moves REV_DIP_FRAC of the way from the GO price to the plan's stop (down for a long, up for a
# short) before TP1 or the stop, a second entry is recorded at the live price with the revival's own stop and TP1
# (signals stream revival_dip, desk tier tok:revival_dip), and its bell rings: TG_REVIVAL_DIP_LONG for a long,
# TG_REVIVAL_DIP_SHORT for a short, each its own switch on the Telegram Bells page. A muted side keeps recording.
# Coins and star revivals are never armed. The demo does not trade it. One dip bell a revival.
# MEASURED, told to him before he asked for it (29 Nov ledger, 15m candles, replay): stocks since the stop change
# 95% / +0.88R (20) (longs 80% / +0.48R on 5, shorts 100% / +1.01R on 15) while the buzz itself was 96% / +0.52R
# (46); before the change 50% / −0.02R (34). On coins 58% / +0.09R (81) after and 43% / −0.12R (175) before: not
# built. A revival that never dips wins 95–96%; the dip is the warning sign. Off entirely: REV_DIP_ON = False.
REV_DIP_ON = True
REV_DIP_FRAC = 0.25               # the dip level: this share of the way from the GO price to the plan's stop
REV_DIP_WAIT_S = 24 * 3600.0      # the watch lasts this long after the revival's bell
_REV_DIP_WATCH: list = []         # persisted with the ignition watch (.ego_watch.json, key "rev_dip")
_EGO_FILE = config.state_path(".ego_watch.json")


def _ego_save() -> None:
    """🧵 persist the ignition watch + thread memory so a redeploy never
    drops a fire's verdict / GO / freeze (2026-10-05: AAVE lost its 1h
    verdict to the 19:50 PKT restart). Called once per cycle."""
    try:
        import json as _json_eg
        _now = time.time()
        with open(str(_EGO_FILE), "w", encoding="utf-8") as _fd:
            _json_eg.dump({"ts": _now,
                           "watch": [w for w in _EGO_WATCH
                                     if _now - float(w.get("fired_at") or 0)
                                     < 24 * 3600],
                           "threads": {f"{k[0]}|{k[1]}": v
                                       for k, v in _TG_THREADS.items()
                                       if _now - float((v or {}).get("ts")
                                                       or 0) < 2 * 3600},
                           "star_reads": {f"{k[0]}|{k[1]}": v
                                          for k, v in _STAR_READS.items()
                                          if _now - float((v or {}).get("ts")
                                                          or 0) < 2 * 3600},
                           # 💎⚡🔻 the stock revival dip watch (2026-11-29)
                           "rev_dip": [w for w in _REV_DIP_WATCH
                                       if _now - float(w.get("armed_at") or 0)
                                       < REV_DIP_WAIT_S]},
                          _fd, default=str)
    except Exception as _eg_exc:
        print("  ego save error:", _eg_exc, flush=True)


def _ego_load() -> int:
    """Restore the watch at start; returns the number of fires restored."""
    try:
        import json as _json_eg
        with open(str(_EGO_FILE), encoding="utf-8") as _fd:
            _d = _json_eg.load(_fd)
        _now = time.time()
        n = 0
        for w in _d.get("watch") or []:
            try:
                if (w.get("symbol") and w.get("stop") and w.get("tp1")
                        and _now - float(w.get("fired_at") or 0) < 24 * 3600):
                    w["stop"], w["tp1"] = float(w["stop"]), float(w["tp1"])
                    w["fired_at"] = float(w["fired_at"])
                    _EGO_WATCH.append(w)
                    n += 1
            except Exception:
                continue
        for k, v in (_d.get("threads") or {}).items():
            try:
                sym, side = k.split("|", 1)
                _TG_THREADS[(sym, side)] = v
            except Exception:
                continue
        for k, v in (_d.get("star_reads") or {}).items():
            try:
                sym, side = k.split("|", 1)
                _STAR_READS[(sym, side)] = v
            except Exception:
                continue
        for w in _d.get("rev_dip") or []:      # 💎⚡🔻 the stock revival dip watch (2026-11-29)
            try:
                if (w.get("symbol") and w.get("side") in ("LONG", "SHORT")
                        and _now - float(w.get("armed_at") or 0) < REV_DIP_WAIT_S):
                    for _k in ("buzz", "stop", "tp1", "level", "armed_at"):
                        w[_k] = float(w[_k])
                    _REV_DIP_WATCH.append(w)
            except Exception:
                continue
        return n
    except Exception:
        return 0


# restored at IMPORT, not in __main__: on Render launch.py imports this module
# and calls cycle() from its brain thread, so __main__ never runs there.
_EGO_RESTORED = _ego_load()
print(f"  ignition watch restored: {_EGO_RESTORED} fire(s)", flush=True)
# 🎮 GEN 8 feeds (user 2026-09-05): the duo-pair buzzes and the ⚡
# waking lane get demo seats. Cycle-thread only; TTL-drained like
# _DEMO_FIRES. _DEMO_REOPEN holds TP1-banked winners whose momentum
# check passed — they re-enter next cycle ("if the momentum is still
# there open the trade again"), chain-capped at 2.
_DEMO_DUOS: list = []
_DEMO_WAKE: list = []
_DEMO_REOPEN: list = []
# 🎮 GEN 10 (user 2026-09-07): 🟢 my-watch confirms get demo seats
# (65-84 conf band only, gated in demo_account). Cycle-thread only.
_DEMO_CONFIRMS: list = []
# 🎮 GEN 11 (user 2026-09-10): 💎⭐ elite star fires are the demo's
# TOP priority seat. Cycle-thread only; TTL-drained like the rest.
_DEMO_STARS: list = []
# 🎮 GEN 17 seat feeds (user 2026-10-14): ⭐⚡/💎⚡ GO REVIVED entries (appended
# where the go_revived desk tier is recorded) and ⚡🔥 ARRIVAL T1 fires
# (appended at the arrival site, tier 1 only). Same TTL/drain as _DEMO_STARS.
_DEMO_GO: list = []
_DEMO_T1: list = []
# 🎮 GEN 17.2 seat feed (user 2026-10-14): ⭐🥇 STAR × PRIME — a star fire with
# a PRIME signal on the same coin+side, appended by the pairing pass.
_DEMO_SP: list = []
_DEMO_PT: list = []     # 💥🥇 GEN 18.2 seat feed (user 2026-10-24) — off the GEN 19 roster, feed kept
_DEMO_ST: list = []     # ⭐💥 GEN 19 seat feed: STAR × STRONG TRIGGER at the second fire
_DEMO_SV2: list = []    # ⭐🏆² GEN 19 seat feed: STAR × APEX V2 at the second fire
_DEMO_V2G: list = []    # 🏆💎 GEN 20 seat feed (user 2026-11-17: "APEX V2 Gated add to the list")
_DEMO_PB: list = []     # 🔶💥 GEN 16.5 pressed-first breaks, LONGS ONLY
# 🗞 NEWS RADAR runs off the main loop (its RSS pass takes ~16-18s);
# news_radar holds its own lock, this just avoids piling up threads.
_NR = {"thread": None, "syms": [], "syms_t": 0.0}
_SW = {"thread": None}   # 🌊 shock watch runs off the main loop too


def _kr_cache_agree(sym: str, side: str) -> bool:
    """🔮 cached-forecast agreement (no API cost): the fresh cached
    kronos read points the trade's way. Used as the buzz gate for
    elite + early lanes (user roster 2026-09-13)."""
    try:
        _h = _KR_CACHE.get(sym)
        _s = (_h["s"] if _h and time.time() - _h["t"] <= KR_TTL
              else None)
        if not _s:
            return False
        return ((_s.get("direction") == "UP"
                 and (side or "").upper() == "LONG")
                or (_s.get("direction") == "DOWN"
                    and (side or "").upper() == "SHORT"))
    except Exception:
        return False


def _kr_recent(sym: str, side: str, window_s: float = 45 * 60) -> bool:
    """🔮 KR backing (GEN 12): a KR-STRONG or TRIG×KR fire on the same
    coin+side within the window. kr_approved is EXCLUDED — measured
    -0.10..-0.28R, the family's red sheep."""
    try:
        import sqlite3 as _sq_kb
        _kbc = _sq_kb.connect(store.DB_PATH, timeout=5)
        try:
            _n = _kbc.execute(
                "SELECT COUNT(*) FROM signals WHERE stream IN "
                "('kr_strong','trig_strong_kr') AND symbol=? AND "
                "side=? AND ts>=?",
                (sym, (side or "").upper(),
                 time.time() - window_s)).fetchone()[0]
        finally:
            _kbc.close()
        return bool(_n)
    except Exception:
        return False
# 🎯 GEN 9: sniper fires feed demo seats (written from the 60s watch
# thread under _TRIG_LOCK, drained by cycle()).
_DEMO_SNIPES: list = []
# 🎯 SNIPER v2 golden-cell cache (re-mined hourly from the ledger)
_GOLDEN_CELLS: dict = {}
_GOLDEN_TS: float = 0.0
# 💎✅ ELITE CONFIRMED ENTRY watch (user 2026-08-23: "make this one
# then... built separately, no touching the elite conviction cards,
# and it have the buzz of its own"). The VALIDATED entry style on
# elite fires — pullback to the card's entry + a confirming candle
# with volume — measured 67.8% win / +0.025R after fees, green in
# BOTH history halves (backtest_elite_entry, 387 fires, 100 coins).
# Every MAX/HIGH fire is watched for 48h; the stream speaks only at
# the confirmed moment. Cycle-thread only — no lock needed.
_EC_WATCH: dict = {}
EC_WATCH_H = 48.0
# 🕵️ OI LOAD pre-spike radar clock (15-min cadence — the tell is an
# 8h positioning build; faster polling adds calls, not information)
_OI_LAST = 0.0
# 🎮 confirmed entries feed the GEN 6 demo too (user 2026-08-23
# follow-up: "lets also have elite confirm entry in place as well —
# 3 to 4 confirm elite entry and elite entry altogether"). Same
# TTL/drain pattern as _DEMO_FIRES; cycle-thread only.
_ECF_FIRES: list = []
# 🦅 EAGLE EYE (user 2026-08-29: "monitor very sharply like an eagle
# even if its 3m movement and the time we sense anything that is
# heating up it should buzz right at the point"): every 🌟 EARLY
# ELITE / 💎 BEST card at 🎯 conf >= 70 goes under the 60s daemon's
# fast-clock watch (3m + 5m) for 48h — falls included. Populated by
# the cycle, scanned by the trigger daemon, shared under _TRIG_LOCK.
_EAGLE_WATCH: dict = {}
# 🎯 SNIPER armed levels (symbol -> {level, coil, armed_at}) — written
# by cycle() every 5 min from sniper.arm_check, consumed by the 60s
# clock above. _TRIG_LOCK guards it.
_SNIPER_ARMED: dict = {}
EAGLE_WATCH_H = 48.0
EAGLE_MAX = 10
# 💎🔄 RE-QUALIFICATION (user 2026-08-19, after ALICE/BANK hit
# TP1): when a coin we already traded goes quiet and then
# qualifies MAX/HIGH AGAIN, that is a NEW setup and must be
# notified — approved OR unapproved — so he knows when to get
# back in. A gap of this many hours since the card last fired
# is what separates a fresh setup from a card still running.
RE_GAP_H = 6.0


def _conf_votes(df1h, side: str):
    """🎯 conf = 25 + 20 x stacked edge votes, computed from candles.

    The SAME ladder best_board.confidence encodes, but self-contained
    so it works on ANY symbol (LAST_VOTES only covers the scan
    universe and would fall back to 55). Votes: HOT ATR (top 40% of
    trailing 100) + HOT ROC (6-bar, top 40%) + 1h velocity burst >=78
    on the trade side. VALIDATED 2026-08-31 on 197 resolved confirms:
    conf>=65 -> 63.9% / +0.241R (older +0.119, recent +0.331 — green
    BOTH halves); conf<65 -> 50.7% / -0.035R (flat-to-red).
    """
    try:
        side = (side or "").upper()
        h = df1h["high"].to_numpy()
        l = df1h["low"].to_numpy()
        c = df1h["close"].to_numpy()
        if len(c) < 40:
            return None
        tr = h - l
        atr_now = float(tr[-15:-1].mean())
        hist = [float(tr[j - 14:j].mean())
                for j in range(max(15, len(tr) - 100), len(tr))]
        hot = (len(hist) >= 30
               and sum(1 for x in hist if x < atr_now)
               / len(hist) >= 0.6)
        roc_now = float(c[-1] / c[-7] - 1)
        rh = [float(c[j] / c[j - 6] - 1)
              for j in range(max(7, len(c) - 100), len(c))]
        hotroc = (len(rh) >= 30
                  and sum(1 for x in rh if x < roc_now)
                  / len(rh) >= 0.6)
        bs, bd, _ = _vb_w.lane_velocity_burst(df1h)
        b78 = bs >= 78 and (bd or "").upper() == side
        votes = int(hot) + int(hotroc) + int(b78)
        return int(min(98, 25 + 20 * votes))
    except Exception:
        return None


def _conf_chip(a: dict) -> str:
    """The 🎯 conf chip for a buzz line — empty when unknown."""
    cf = a.get("conf")
    if cf is None:
        return ""
    return (f" · 🎯 conf {int(cf)}/100"
            + (" 💪 EDGE ZONE" if int(cf) >= 65
               else " (below the 65 line)"))


def _atr_heat(df1h) -> int | None:
    """🌡 HEAT 0-100 — the ONE candle input that survived validation
    (2026-09-04 conf rebuild: HOT ATR spread +0.200R ON-vs-OFF, both
    halves; ROC inert, burst sign-flipped — both dropped). Continuous
    percentile of the current 14-bar ATR vs its trailing 100, instead
    of the old 0.6 cliff. Display-only, gates nothing."""
    try:
        h = df1h["high"].to_numpy()
        l = df1h["low"].to_numpy()
        if len(h) < 45:
            return None
        tr = h - l
        atr_now = float(tr[-15:-1].mean())
        hist = [float(tr[j - 14:j].mean())
                for j in range(max(15, len(tr) - 100), len(tr))]
        if len(hist) < 30:
            return None
        return int(round(sum(1 for x in hist if x < atr_now)
                         / len(hist) * 100))
    except Exception:
        return None


def _pair_chips(symbol, side) -> str:
    """🤝 cluster + 🌡 heat chips (2026-09-04 conf rebuild, display-
    only). Cluster = which other elite-family streams opened the same
    coin+side in the last 30 min — measured agreement instead of the
    abstract vote sum (2 streams was THE winner cell; 3+ downgrades).
    NEVER raises — a chip must not kill a buzz (the _b3 lesson)."""
    bits = []
    try:
        others = [t for t in store.live_cluster(symbol, side)]
        _nm = {"apex": "APEX", "best_board": "BEST",
               "one_trade": "ONE", "elite_conv": "ELITE",
               "elite_confirm": "CONFIRM", "elite_early": "E-ELITE",
               "takenow_hot": "TN"}
        if others:
            names = "+".join(_nm.get(t, t) for t in others[:3])
            warn = " ⚠️ crowd" if len(others) >= 3 else ""
            bits.append(f"🤝 with {names}{warn}")
    except Exception:
        pass
    try:
        _dfh = binance_client.get_klines(symbol, "1h", limit=120)
        _ht = _atr_heat(_dfh)
        if _ht is not None:
            bits.append(f"🌡 heat {_ht}")
    except Exception:
        pass
    return (" · " + " · ".join(bits)) if bits else ""


def _trigger_pass(a: dict, px: float) -> bool:
    """True when live price has broken the armed trigger."""
    if px <= 0:
        return False
    return (px >= a["trigger"] if a["side"] == "LONG"
            else px <= a["trigger"])


def _arrival_grade(d15, side) -> dict | None:
    """⚡🔥 ARRIVAL GRADE (study 2026-10-05, .prefire_study.py, 1,691 breaks):
    how the price ARRIVED at the number in the two CLOSED 15m bars before
    the break bar. HOT = volume 1.3-3x the 7-day median bar AND drift
    toward the number 0.3-1.5 ATR(14) -> long breaks 83% / +0.23R (n=197;
    strong-coil longs 86% / +0.21R, 6 of 8 weeks green, survives the
    drop-3-days and day-weighted tests). COLD = volume <1x AND drift
    <0.3 ATR -> 68% / -0.02R. Everything else NEUTRAL. Shorts are not
    rescued by a hot arrival (59% / -0.07R). `d15` = 15m frame with the
    FORMING (break) bar last. Pure; None when the frame is too short."""
    try:
        import numpy as _np
        if d15 is None or len(d15) < 120:
            return None
        closed = d15.iloc[:-1]
        c = closed["close"].to_numpy(float)
        h = closed["high"].to_numpy(float)
        l = closed["low"].to_numpy(float)
        v = closed["volume"].to_numpy(float)
        if len(c) < 20:
            return None
        tr = (_np.maximum(h[-14:], c[-15:-1])
              - _np.minimum(l[-14:], c[-15:-1]))
        atr = float(tr.mean())
        if not atr > 0:
            return None
        sgn = 1.0 if (side or "").upper() == "LONG" else -1.0
        mom3 = sgn * (c[-1] - c[-4]) / atr
        base = float(_np.median(v[max(0, len(v) - 674):-2])) or 1e-12
        vol2 = float(v[-2:].mean()) / base
        if 1.3 <= vol2 <= 3.0 and 0.3 <= mom3 <= 1.5:
            grade = "HOT"
        elif vol2 < 1.0 and mom3 < 0.3:
            grade = "COLD"
        else:
            grade = "NEUTRAL"
        return {"grade": grade, "vol2": round(vol2, 2), "mom3": round(mom3, 2)}
    except Exception:
        return None


# ⚡🔥 T1 by the fire's PKT window (replay 15 Aug → 28 Sep, 154 fires; user
# 2026-10-13: "add time line to the t1 notifications and add percentage to
# it which reached tp1"): light, record, share that reached TP1. 🟢 5+ trades,
# win >= 50% and avg >= +0.10R · 🔴 5+ trades, avg <= 0 · 🟡 thin / flat.
T1_WINDOWS = {
    "05–09": ("🟢", "87% / +0.26R (30)", "90%"),
    "09–13": ("🟢", "100% / +0.35R (18)", "100%"),
    "13–17": ("🟢", "89% / +0.26R (37)", "92%"),
    "17–21": ("🟢", "95% / +0.25R (22)", "95%"),
    "21–01": ("🔴", "71% / -0.01R (24)", "67%"),
    "01–05": ("🟢", "78% / +0.16R (23)", "83%")}
T1_TP1_ALL = "88%"            # 135 of 154 replay fires reached TP1
ARRIVAL_TIERS = {
    1: ("⚡🔥", "HOT strong coil", "86% / +0.21R over 154 replay breaks"),
    2: ("⚡🔥", "HOT arrival", "83% / +0.23R over 197 replay breaks"),
    3: ("⚡", "long break at the number", "76% / +0.11R over 1,190 replay breaks"),
}


def _arrival_tier(src, side, grade):
    """The ARRIVAL banner tier for a break (user 2026-10-05, from the
    .prefire_study replay, Aug 15 - Sep 28):
      1 = HOT arrival at a ⚡ strong-coil number     86% / +0.21R n=154
      2 = HOT arrival at any ⚡/🔥/💎 number     83% / +0.23R n=197
      3 = any LONG break at an armed number        76% / +0.11R n=1,190
      None = shorts (58% / -0.11R) or an unknown source.
    T1 is inside T2 is inside T3 — each keeps its own desk ledger. Pure."""
    s = str(src or "")
    if (side or "").upper() != "LONG" or s[:1] not in ("⚡", "🔥", "💎"):
        return None
    if grade == "HOT":
        return 1 if s.startswith("⚡") else 2
    return 3


def _fmt_arrival(a: dict, px: float, tier: int, now=None) -> str:
    """One banner for all three classes; the tier line says which one.
    now (TG RULES 2026-10-05): when given, the header carries the action
    word + fire time and a stamped record line follows the plan."""
    emo, label, rec = ARRIVAL_TIERS[int(tier)]
    g = a.get("arrival")
    v2, m3 = a.get("arr_vol2"), a.get("arr_mom3")
    if g == "HOT":
        how = f"arrived HOT: {v2}x the 7-day bar with a {m3} ATR drift into the number"
    elif g == "COLD":
        how = (f"arrived COLD: {v2}x volume, {m3} ATR drift (the weak end, "
               f"68% / -0.02R in the replay)")
    elif g == "NEUTRAL":
        how = f"arrival neutral: {v2}x volume, {m3} ATR drift"
    else:
        how = "arrival: no read (short candle history)"
    t2 = f" · TP2 `{float(a['tp2']):g}`" if a.get("tp2") else ""
    src = str(a.get("src") or "").strip()
    head = f"{emo} *ARRIVAL T{int(tier)} — {a['base']} LONG · {label}*"
    tail = ""
    win_line = ""
    if now is not None:
        head = (f"{emo} *ARRIVAL T{int(tier)} — {a['base']} LONG · {label} · "
                f"TAKE · {rung_stats.pkt_hm(now)} PKT*")
        try:
            tail = "\n" + rung_stats.arrival_record(int(tier), now)
        except Exception:
            tail = ""
        if int(tier) == 1:
            # ⏰ the T1 window line (user 2026-10-13): this window's
            # replay record, its light, and the share that reached TP1
            try:
                _wn = buzz_clock.window_of(rung_stats.pkt_hour(now))
                _lt, _wrec, _wtp = T1_WINDOWS.get(_wn, ("🟡", "no read", "?"))
                win_line = (f"window: {_lt} {_wn} PKT — T1 here {_wrec} · "
                            f"TP1 reached {_wtp} · all T1 TP1 reached "
                            f"{T1_TP1_ALL} · replay 15 Aug → 28 Sep · 🟢 5+ "
                            f"trades earning · 🔴 5+ trades losing · 🟡 thin\n")
            except Exception:
                win_line = ""
    return (head + "\n"
            f"{src} number `{float(a['trigger']):g}` broke · {how}\n"
            f"entry `{float(px):g}` · SL `{float(a['stop']):g}` · TP1 "
            f"`{float(a['tp1']):g}`{t2}\n"
            + win_line +
            f"_this tier: {rec}. T1 HOT strong coil 86% / +0.21R · T2 HOT "
            f"83% / +0.23R · T3 any long break 76% / +0.11R (Aug 15 - Sep 28). "
            f"Shorts at the number lost 58% / -0.11R, so only longs ring. "
            f"Desk tiers arrival T1 / T2 / T3 prove it forward._" + tail)


def _fmt_trigger(a: dict, px: float, vk: float) -> str:
    _t2 = (f" · TP2 `{a['tp2']:g}`" if a.get("tp2") else "")
    _age = (time.time() - float(a.get("armed_at") or time.time())) / 3600
    # 🔥 burst grade (validated 2026-08-18, backtest_secondleg, 346
    # breaks): a break carrying burst>=85 ran 64.7%/+0.288R vs
    # 55.4%/+0.107R without — nearly 3x the expectancy, and the most
    # stable cell measured all week (older +0.296 / recent +0.280).
    # Burst is also the only gate that transferred to STRONG at-fire,
    # so it earns a headline verdict on every break message.
    _bs = float(a.get("burst") or 0)
    _grade = (f"\n🔥 BURST {_bs:.0f} — the A-grade break (validated "
              f"64.7% · +0.288R)" if _bs >= 85
              else f"\n· burst {_bs:.0f} — no hard burst behind this "
                   f"break (baseline 55.4% · +0.107R)")
    return (f"💥 *{a['src']} TRIGGER* — {a['base']} {a['side']} "
            f"breaking `{a['trigger']:g}` NOW\n"
            f"live `{px:g}` · 15m vol {vk:.1f}x · score "
            f"{float(a.get('score') or 0):.0f} · armed {_age:.1f}h ago"
            f"{_conf_chip(a)}"
            f"{_grade}\n"
            f"entry `{a['entry']:g}` · SL `{a['stop']:g}` · "
            f"TP1 `{a['tp1']:g}`{_t2}\n"
            f"_the ignition moment, caught on the 60s watch — the "
            f"validated break construct. This is as early as the data "
            f"lets an honest signal be._")


# 🔶 the middle ground (user 2026-08-15: "armed heads-up AND buzz
# will create confusion — find a middle ground, a little before"):
# arming stays SILENT; the one early warning fires when price is
# PRESSING the trigger (within NEAR_PCT), minutes-not-days before
# the break — the smell-the-move moment. Then 💥 on the break.
TRIG_NEAR_PCT = 0.004          # within 0.4% of the trigger = near


def _trigger_near(a: dict, px: float) -> bool:
    """True when live price is pressing the trigger but not through."""
    if px <= 0:
        return False
    t = a["trigger"]
    if a["side"] == "LONG":
        return t * (1 - TRIG_NEAR_PCT) <= px < t
    return t < px <= t * (1 + TRIG_NEAR_PCT)


def _fmt_press_break(a: dict, px: float, mins: float) -> str:
    """🔶💥 PRESSED & BROKE (user 2026-10-02: "log the pressing-first
    cases separately AND have a telegram notification for it"): an
    armed number that price PRESSED (sat within 0.4%) before breaking.
    Logged under desk tier press_break so pressed-first breaks can be
    judged against gap-through breaks; the record decides."""
    _t2 = (f" · TP2 `{float(a['tp2']):g}`" if a.get("tp2") else "")
    _cf = a.get("conf")
    _bits = []
    if _cf is not None:
        _bits.append(f"🎯 conf {_cf}")
    if a.get("burst"):
        _bits.append(f"🔥 burst {float(a['burst']):.0f}")
    _tail = (" · " + " · ".join(_bits)) if _bits else ""
    return (f"🔶💥 *PRESSED & BROKE — {a['base']} {a['side']}* "
            f"({str(a.get('src', '')).strip()})\n"
            f"pressed the number `{float(a['trigger']):g}` for "
            f"{mins:.0f} min (within 0.4%), then broke it{_tail}\n"
            f"entry `{px:g}` · SL `{float(a['stop']):g}` · TP1 "
            f"`{float(a['tp1']):g}`{_t2}\n"
            f"_logged separately (its own desk tier) so pressed-first "
            f"breaks are judged against gap-through breaks; the record "
            f"decides. All breaks so far: ⚡ coils 70%/+0.11R (longs "
            f"74%, shorts lose), 🔥 2nd legs 54%/+0.16R, 💎 elite "
            f"42%/+0.04R._")


# 💎🌀 momentum re-fire (user 2026-08-16: "elite conviction max or
# high — if it notifies and the movement is soon, it refires again as
# soon as we see the momentum, even a little bit, no matter the
# time"): an armed 💎 card that moves MOM_PCT in its direction from
# the fire price re-notifies immediately — the wake-up call between
# the fire buzz and the trigger break. One per armed setup.
TRIG_MOM_PCT = 0.01            # +1% from the fire = momentum
                               # (1.5 -> 1.0 same day, user order:
                               # "even +1% from its fire price")


def _trigger_momentum(a: dict, px: float) -> bool:
    if px <= 0 or not a.get("entry"):
        return False
    if a["side"] == "LONG":
        return px >= a["entry"] * (1 + TRIG_MOM_PCT)
    return px <= a["entry"] * (1 - TRIG_MOM_PCT)


def _fmt_momentum(a: dict, px: float) -> str:
    _t2 = (f" · TP2 `{a['tp2']:g}`" if a.get("tp2") else "")
    _mv = abs(px / a["entry"] - 1) * 100
    return (f"💎🌀 *ELITE CONV MOMENTUM* — {a['base']} {a['side']} "
            f"waking up\n"
            f"live `{px:g}` — {_mv:+.1f}% from the fire · score "
            f"{float(a.get('score') or 0):.0f} · trigger "
            f"`{a['trigger']:g}` still ahead\n"
            f"plan: entry `{a['entry']:g}` · SL `{a['stop']:g}` · "
            f"TP1 `{a['tp1']:g}`{_t2}\n"
            f"_the notified card is MOVING — momentum showing before "
            f"the trigger. 🔶 pressing and 💥 break follow if it "
            f"keeps going._")


def _fmt_near(a: dict, px: float) -> str:
    _t2 = (f" · TP2 `{a['tp2']:g}`" if a.get("tp2") else "")
    _d = abs(px / a["trigger"] - 1) * 100
    return (f"🔶 *{a['src']} NEAR TRIGGER* — {a['base']} {a['side']}\n"
            f"live `{px:g}` pressing the trigger `{a['trigger']:g}` "
            f"({_d:.2f}% away) · score "
            f"{float(a.get('score') or 0):.0f}"
            f"{_conf_chip(a)}\n"
            f"plan: entry `{a['entry']:g}` · SL `{a['stop']:g}` · "
            f"TP1 `{a['tp1']:g}`{_t2}\n"
            f"_the smell-the-move moment — get ready. The 💥 fires "
            f"the minute it breaks. One warning per setup._")


def _bstock_quiet(sym) -> bool:
    """🏦 True while a tokenized symbol must stay off the phone.
    2026-08-17 later the same day: the user turned the buzz ON
    (BSTOCK_BUZZ) — B-stocks now notify like crypto through every
    stream. The MONEY gate (BSTOCK_VALIDATED, demo seats) stays
    separate and closed until the cohort validates."""
    if getattr(config, "BSTOCK_BUZZ", False) \
            or getattr(config, "BSTOCK_VALIDATED", False):
        return False
    return sym in getattr(config, "TOKENIZED_STOCKS", ())


def _trigger_watch() -> None:
    """60s daemon: watch armed setups, buzz the second one breaks."""
    while True:
        time.sleep(TRIG_POLL_S)
        try:
            _now = time.time()
            with _TRIG_LOCK:
                items = list(_TRIG_ARMED.items())
            for k, a in items:
                if _now - float(a.get("armed_at") or 0) \
                        > TRIG_ARM_H * 3600:
                    with _TRIG_LOCK:
                        _TRIG_ARMED.pop(k, None)
                    continue
                try:
                    px = float(binance_client.get_ticker_price(
                        a["symbol"]) or 0)
                except Exception:
                    continue
                if not _trigger_pass(a, px):
                    # 💎🌀 the notified elite card is MOVING (user
                    # 2026-08-16: refire on momentum, even a little,
                    # no matter the time) — one wake-up per setup.
                    if (str(a.get("src", "")).startswith("💎")
                            and not a.get("mom_sent")
                            and _trigger_momentum(a, px)):
                        with _TRIG_LOCK:
                            a["mom_sent"] = True
                        try:
                            if store.should_alert(
                                    f"trigmom:{a['symbol']}:"
                                    f"{a['side']}", 2 * 3600) \
                                    and not _bstock_quiet(
                                        a["symbol"]):
                                _MUTE_R9(_fmt_momentum(a, px))
                        except Exception as exc:
                            print("[trigger] mom-buzz error:", exc,
                                  flush=True)
                    # 📵 🔶 NEAR TRIGGER buzz OFF (user 2026-08-31:
                    # "remove near trigger buzz from telegram
                    # notifications just strong triggers only"). The
                    # arming and near-detection still run — only the
                    # phone stays quiet until the actual 💥 BREAK,
                    # which is the validated construct (79% live).
                    # Revert: uncomment the block below.
                    # if not a.get("near_sent") and _trigger_near(a, px):
                    #     with _TRIG_LOCK:
                    #         a["near_sent"] = True
                    #     try:
                    #         if store.should_alert(
                    #                 f"trignear:{a['symbol']}:"
                    #                 f"{a['side']}", 6 * 3600) \
                    #                 and not _bstock_quiet(
                    #                     a["symbol"]):
                    #             try:
                    #                 a["conf"] = _conf_votes(
                    #                     binance_client.get_klines(
                    #                         a["symbol"], "1h",
                    #                         limit=140), a["side"])
                    #             except Exception:
                    #                 a["conf"] = None
                    #             tg.send(_fmt_near(a, px))
                    #     except Exception as exc:
                    #         print("[trigger] near-buzz error:", exc,
                    #               flush=True)
                    # 🔶 PRESSED stamp (user 2026-10-02): silent — the
                    # first time price sits within 0.4% of the number
                    # is remembered, so the eventual break can be
                    # logged as pressed-first (vs gap-through).
                    if not a.get("pressed") and _trigger_near(a, px):
                        with _TRIG_LOCK:
                            a["pressed"] = True
                            a["pressed_at"] = _now
                    continue
                # volume kick on the forming 15m bar — fetched only
                # on an actual break (rare), never in the hot loop
                vk = 0.0
                try:
                    d15 = binance_client.get_klines(a["symbol"], "15m",
                                                    limit=40)
                    v15 = d15["volume"].to_numpy()
                    vk = float(v15[-1] / max(1e-9, v15[-21:-1].mean()))
                except Exception:
                    pass
                # 🔥 burst AT the break — the A-grade tell (2026-08-18
                # validation: >=85 nearly triples expectancy). Same
                # rare path as the volume fetch, so it costs nothing
                # in the hot loop.
                try:
                    _dfb = binance_client.get_klines(a["symbol"], "1h",
                                                     limit=120)
                    _bsv, _bsd, _ = _vb_w.lane_velocity_burst(_dfb)
                    a["burst"] = (float(_bsv)
                                  if (_bsd or "").upper() == a["side"]
                                  else 0.0)
                    # 🎯 conf stamp on the break (user 2026-08-31:
                    # "for strong trigger and strong near triggers
                    # also set the confidence score") — free here,
                    # the 1h frame is already in hand.
                    a["conf"] = _conf_votes(_dfb, a["side"])
                except Exception:
                    a["burst"] = 0.0
                with _TRIG_LOCK:
                    _TRIG_ARMED.pop(k, None)
                # ⚡🔥 ARRIVAL GRADE (2026-10-05): the two closed 15m
                # bars before this break bar — stamped on every break
                # record so the ledger can split HOT / COLD arrivals.
                _arr = None
                try:
                    _arr = _arrival_grade(binance_client.get_klines(
                        a["symbol"], "15m", limit=700), a["side"])
                except Exception:
                    _arr = None
                a["arrival"] = (_arr or {}).get("grade")
                a["arr_vol2"] = (_arr or {}).get("vol2")
                a["arr_mom3"] = (_arr or {}).get("mom3")
                # 🎮 GEN 6 demo feed — every break is demo-money
                # candidate material: ⚡ → strong_trigger, 🔥 →
                # rerun, 💎 → elite entering on the break.
                _src0 = str(a.get("src", ""))
                _dsrc = ("strong_trigger" if _src0.startswith("⚡")
                         else "rerun" if _src0.startswith("🔥")
                         else None if _src0.startswith("🕵️")
                         else "elite_conv")
                if _dsrc is not None:   # 🕵️ breaks: no demo money
                                        # until their ledger earns it
                    with _TRIG_LOCK:
                        _DEMO_FIRES.append(
                            {"symbol": a["symbol"], "base": a["base"],
                             "side": a["side"], "entry": px,
                             "stop": a["stop"], "tp1": a["tp1"],
                             "tp2": a.get("tp2"),
                             "score": float(a.get("score") or 80),
                             "burst": float(a.get("burst") or 0),
                             "conf": a.get("conf"),
                             "arrival": a.get("arrival"),
                             "src": _dsrc, "fired_at": _now})
                        del _DEMO_FIRES[:-40]
                # ⚡🔥 ARRIVAL BANNER (user 2026-10-05: "these 3 are
                # solid numbers, all should go accordingly, under the
                # same banner"): every LONG break at an armed ⚡/🔥/💎
                # number rings ONCE under one banner with its tier, and
                # each tier keeps its own desk ledger (T1 inside T2
                # inside T3):
                #   T1 HOT + strong coil  86% / +0.21R (n=154)  -> trig_hot
                #   T2 HOT, any source    83% / +0.23R (n=197)  -> arr_hot
                #   T3 any long break     76% / +0.11R (n=1190) -> arr_long
                # Shorts at the number lost 58% / -0.11R: no bell, no
                # tier. Demo untouched (user: nothing deploys to demo).
                # Mute: tg.send -> _MUTE_R9 below.
                _atier = _arrival_tier(_src0, a.get("side"),
                                       a.get("arrival"))
                if _atier is not None:
                    try:
                        _sig_a = {"symbol": a["symbol"],
                                  "base": a["base"],
                                  "side": a["side"],
                                  "tier": f"T{_atier}",
                                  "score": a.get("score"),
                                  "conf": a.get("conf"),
                                  "entry": px, "stop": a["stop"],
                                  "tp1": a["tp1"],
                                  "tp2": a.get("tp2"), "src": _src0,
                                  "arrival": a.get("arrival"),
                                  "arr_vol2": a.get("arr_vol2"),
                                  "arr_mom3": a.get("arr_mom3")}
                        _tiers_a = (["arr_long"]
                                    + (["arr_hot"] if _atier <= 2 else [])
                                    + (["trig_hot"] if _atier == 1 else []))
                        for _tn in _tiers_a:
                            store.record_signal(_tn, _sig_a)
                            shadow_trader.open_from_signal(_tn, _sig_a, px)
                        if _atier == 1:
                            # 🎮 GEN 17 P2 seat feed (user 2026-10-14):
                            # the T1 fire with its own plan.
                            with _TRIG_LOCK:
                                _DEMO_T1.append(dict(
                                    _sig_a, src="arrival_t1",
                                    score=float(a.get("score") or 85),
                                    burst=float(a.get("burst") or 0),
                                    fired_at=_now))
                                del _DEMO_T1[:-12]
                        # user 2026-10-05 (same hour): "make it 1.5 hrs
                        # and remove T3, T1 and T2 works" -> the HOT
                        # tiers ring, 1.5h per coin; T3 stays a desk-only
                        # ledger (arr_long). User 2026-10-11: "remove t2
                        # notifications from telegram" -> only T1 (HOT at a
                        # ⚡ strong-coil number) rings; T2 keeps its desk
                        # ledgers (arr_hot / arr_long) and the scoreboard.
                        if (_atier == 1 and TG_ARRIVAL_T1 and store.should_alert(
                                f"arrival:{a['symbol']}:LONG",
                                int(1.5 * 3600))
                                and not _bstock_quiet(a["symbol"])
                                and _green("arrival_t1", a["symbol"], "LONG")):   # 🟢 2026-12-09
                            tg.send(_fmt_arrival(
                                a, px, _atier,
                                now=(time.time() if TG_RULES else None))
                                    + _kr_note(a))
                    except Exception as _ar_exc:
                        print("  arrival error:", _ar_exc, flush=True)
                try:
                    if store.should_alert(
                            f"trig:{a['symbol']}:{a['side']}",
                            6 * 3600):
                        # 💥🔮 TRIG×KR BELL (user 2026-09-13: "this i
                        # want"): an ⚡ strong break whose CACHED
                        # kronos read agrees at fire time sends the
                        # co-signed message at ANY conf (the
                        # construct is green in every band — 71.7%
                        # live, the system's best win rate). A break
                        # WITHOUT the co-sign keeps the plain 💥 buzz
                        # at conf>=65 (Roster-9 gate). One buzz per
                        # break, never two.
                        _kx_h = _KR_CACHE.get(a["symbol"])
                        _kx_s = (_kx_h["s"] if _kx_h and
                                 time.time() - _kx_h["t"] <= KR_TTL
                                 else None)
                        _kx_cosign = bool(
                            str(a.get("src", "")).startswith("⚡")
                            and _kx_s and (
                                (_kx_s.get("direction") == "UP"
                                 and a["side"] == "LONG")
                                or (_kx_s.get("direction") == "DOWN"
                                    and a["side"] == "SHORT")))
                        if not _bstock_quiet(a["symbol"]):
                            if _kx_cosign:
                                _kx_e = float(
                                    _kx_s.get("exp_move_pct") or 0)
                                _kx_t2 = (
                                    f" · TP2 `{float(a['tp2']):g}`"
                                    if a.get("tp2") else "")
                                # 📵 MUTED (user 2026-09-13): TRIG×KR
                                # off the phone; it KEEPS its GEN 14
                                # demo seat and its desk record.
                                # Revert: _MUTE_R9 -> tg.send.
                                _MUTE_R9(
                                    f"💥🔮 *TRIG×KR — {a['base']} "
                                    f"{a['side']}* — strong break, "
                                    f"Kronos co-signed\n"
                                    f"🔮 {_kx_s.get('direction')} "
                                    f"{_kx_e:+.1f}%/24h behind the "
                                    f"break · 🎯 conf "
                                    f"{a.get('conf')}\n"
                                    f"entry `{px:g}` · SL "
                                    f"`{float(a['stop']):g}` · TP1 "
                                    f"`{float(a['tp1']):g}`"
                                    f"{_kx_t2}\n"
                                    f"_the system's best win rate: "
                                    f"71.7% live (n=76, improving). "
                                    f"Payoffs are modest — bank at "
                                    f"TP1, no greed._")
                            elif (a.get("conf") is not None
                                    and float(a.get("conf")) >= 65):
                                # 📵 MUTED (user 2026-09-17: "remove
                                # from telegram notifications —
                                # STRONG TRIGGER"). The break keeps
                                # its GEN 16.2 demo seat #1 (conf
                                # >=65) and every record — buzz and
                                # money separate, as always.
                                # Revert: _MUTE_R9 -> tg.send.
                                _MUTE_R9(_fmt_trigger(a, px, vk))
                        store.record_signal("trigger_fire", a)
                        print(f"[trigger] 💥 {a['base']} {a['side']} "
                              f"@ {px:g}", flush=True)
                except Exception as exc:
                    print("[trigger] buzz error:", exc, flush=True)
                # 🧪 desk proof (user 2026-08-16: "strong early
                # trigger is something i am not really convinced —
                # test on decision desk separately, and with kronos
                # both"): every ⚡ STRONG trigger fire is shadow-taken
                # at the BREAK price under tier trig_strong; the
                # subset where the cached kronos read agrees at fire
                # time doubles into trig_strong_kr. Records only —
                # no money, no extra buzz; the two ledgers decide.
                # 🔥 second-leg fires build their own desk record
                # (validating construct — buzz already went out via
                # the ladder; the ledger decides its future).
                if str(a.get("src", "")).startswith("🔥"):
                    try:
                        _sig_sl = {"symbol": a["symbol"],
                                   "base": a["base"],
                                   "side": a["side"],
                                   "tier": "2NDLEG",
                                   "score": a.get("score"),
                                   "conf": a.get("conf"),
                                   "entry": px, "stop": a["stop"],
                                   "tp1": a["tp1"],
                                   "tp2": a.get("tp2")}
                        store.record_signal("second_leg", _sig_sl)
                        shadow_trader.open_from_signal(
                            "second_leg", _sig_sl, px)
                    except Exception as exc:
                        print("[trigger] 2ndleg-proof error:", exc,
                              flush=True)
                # 🕵️💥 OI-load arm broke — the fused pre-spike
                # construct completing (user 2026-08-28: "work with
                # the whole system"): its own desk tier proves what
                # a graded load's BREAK is worth live.
                if str(a.get("src", "")).startswith("🕵️"):
                    try:
                        _sig_oi = {"symbol": a["symbol"],
                                   "base": a["base"],
                                   "side": a["side"],
                                   "tier": "OILOAD",
                                   "score": a.get("score"),
                                   "conf": a.get("conf"),
                                   "entry": px, "stop": a["stop"],
                                   "tp1": a["tp1"],
                                   "tp2": a.get("tp2")}
                        store.record_signal("oi_break", _sig_oi)
                        shadow_trader.open_from_signal(
                            "oi_break", _sig_oi, px)
                    except Exception as exc:
                        print("[trigger] oi-proof error:", exc,
                              flush=True)
                # 🔶💥 PRESSED-FIRST BREAK (user 2026-10-02: "log the
                # pressing-first cases separately AND have a telegram
                # notification plus a separate board"): if this number
                # was pressed (within 0.4%) before it broke, the break
                # also opens desk tier press_break and rings its own
                # bell. The record keeps 'pressed' on EVERY break (the
                # armed dict is dumped into trigger_fire's extra), so
                # gap-through breaks are the comparison population.
                # 💎/⚡/🔥 kinds only — the board's three; 🕵️ OI loads
                # stay on their own ledger.
                try:
                    _src_pb = str(a.get("src", ""))
                    if (a.get("pressed")
                            and _src_pb[:1] in ("💎", "⚡", "🔥")):
                        _pb_min = max(
                            0.0, (_now - float(a.get("pressed_at")
                                              or _now)) / 60.0)
                        _sig_pb = {"symbol": a["symbol"],
                                   "base": a["base"],
                                   "side": a["side"],
                                   "tier": ("STRONG" if _src_pb[:1] == "⚡"
                                            else "2NDLEG"
                                            if _src_pb[:1] == "🔥"
                                            else "ELITE"),
                                   "src": _src_pb,
                                   "pressed_min": round(_pb_min, 1),
                                   "score": a.get("score"),
                                   "conf": a.get("conf"),
                                   "burst": a.get("burst"),
                                   "entry": px, "stop": a["stop"],
                                   "tp1": a["tp1"],
                                   "tp2": a.get("tp2"),
                                   "arrival": a.get("arrival"),
                                   "arr_vol2": a.get("arr_vol2"),
                                   "arr_mom3": a.get("arr_mom3")}
                        store.record_signal("press_break", _sig_pb)
                        # 🎮 GEN 16.5 (user 2026-10-04): priority-1
                        # demo seat, LONGS ONLY — same plan as the
                        # desk row, conf as stamped on the armed level.
                        if (a.get("side") or "").upper() == "LONG":
                            _DEMO_PB.append(dict(_sig_pb,
                                                 src="press_break",
                                                 fired_at=_now))
                            del _DEMO_PB[:-12]
                        shadow_trader.open_from_signal(
                            "press_break", _sig_pb, px)
                        if (not _bstock_quiet(a["symbol"])
                                and store.should_alert(
                                    f"pressbrk:{a['symbol']}:"
                                    f"{a['side']}", 6 * 3600)):
                            # 📵 MUTED (user 2026-10-04: "remove ...
                            # Pressed and broke"). Record, desk tier
                            # and board stay. Revert: _MUTE_R9 ->
                            # tg.send.
                            _MUTE_R9(_fmt_press_break(a, px, _pb_min)
                                     + _kr_note(a))
                        print(f"[trigger] 🔶💥 pressed-first break "
                              f"{a['base']} {a['side']} after "
                              f"{_pb_min:.0f} min", flush=True)
                except Exception as exc:
                    print("[trigger] press-break error:", exc,
                          flush=True)
                if str(a.get("src", "")).startswith("⚡"):
                    try:
                        _sig_t = {"symbol": a["symbol"],
                                  "base": a["base"],
                                  "side": a["side"], "tier": "STRONG",
                                  "score": a.get("score"),
                                  "conf": a.get("conf"),
                                  "entry": px, "stop": a["stop"],
                                  "tp1": a["tp1"],
                                  "tp2": a.get("tp2"),
                                  "arrival": a.get("arrival"),
                                  "arr_vol2": a.get("arr_vol2"),
                                  "arr_mom3": a.get("arr_mom3")}
                        store.record_signal("trig_strong", _sig_t)
                        # 🏆²🔔 apex_v2 CONFIRM state (certified
                        # 76.5%/+0.484R hold class): this break
                        # lands on an open v2 watch within 90min
                        # AFTER its fire — stamp it (records only).
                        try:
                            for _ew2 in _EGO_WATCH:
                                if (_ew2.get("fam") == "apexv2"
                                        and not _ew2.get("trig")
                                        and _ew2["symbol"]
                                        == a["symbol"]
                                        and _ew2["side"]
                                        == a["side"]
                                        and 0 < time.time()
                                        - _ew2["fired_at"]
                                        <= 90 * 60):
                                    _ew2["trig"] = True
                                    store.record_signal(
                                        "apex_v2_trig",
                                        {"symbol": a["symbol"],
                                         "base": a["base"],
                                         "side": a["side"],
                                         "tier": "CONFIRM",
                                         "entry": a.get("entry")
                                         or px})
                        except Exception:
                            pass
                        _seat_t = shadow_trader.open_from_signal(
                            "trig_strong", _sig_t, px)
                        # 💥 2026-12-09 the green list: the strong trigger on a tokenized stock rings in its
                        # listed windows (longs 01–05 / 05–09 / 13–17 PKT, shorts 09–13), and only when the desk
                        # opened the seat, so the bell and the tok:trig_strong record are the same trades.
                        _h2 = _KR_CACHE.get(a["symbol"])
                        _s2 = (_h2["s"] if _h2 and
                               time.time() - _h2["t"] <= KR_TTL
                               else None)
                        _kr_agree = bool(_s2 and (
                                (_s2.get("direction") == "UP"
                                 and a["side"] == "LONG")
                                or (_s2.get("direction") == "DOWN"
                                    and a["side"] == "SHORT")))
                        _kr_rang = False
                        if _kr_agree:
                            store.record_signal("trig_strong_kr",
                                                _sig_t)
                            _seat_k = shadow_trader.open_from_signal(
                                "trig_strong_kr", _sig_t, px)
                            # 💥🔮 2026-12-09 night (user: "add strong trigger x kronos bell for stocks and deploy
                            # and also for coins"): the strong trigger whose cached Kronos read points the same
                            # way rings on both classes, every hour, each class on its own switch, and only when
                            # the desk opened the trig_strong_kr seat, so the bell and the record are the same
                            # trades. On the green list for the whole day until 11 Dec; since then in its
                            # windows at 70%+ (tg_roster.GREEN "trig_kr"), a silent one joining at 70%+.
                            try:
                                if (_seat_k and (TG_TRIG_KR_STOCK if tg_roster.is_stock(a["symbol"]) else TG_TRIG_KR_COIN)
                                        and not _bstock_quiet(a["symbol"])
                                        and _green("trig_kr", a["symbol"], a["side"])):
                                    _ok_k, _m_k = tg.send(_rule_card(
                                        tg_roster.trigger_kr_card(a, px, time.time()), _sig_t, "trig_kr"))
                                    if _ok_k:
                                        _tg_rang("trig_kr", _sig_t)
                                        _kr_rang = True
                                    print(f"  [roster] trig_kr {a['symbol']} {a['side']} "
                                          f"sent={_ok_k} {_m_k}", flush=True)
                            except Exception as _tkb_exc:
                                print("[trigger] strong trigger x kronos bell error:", _tkb_exc, flush=True)
                        # the plain stock strong trigger bell, unless this same fire just rang as the 💥🔮 bell
                        # (one bell a fire: the Kronos bell is the same entry with the forecast named on it)
                        try:
                            if (_seat_t and TG_TRIG_STRONG_STOCK and tg_roster.is_stock(a["symbol"])
                                    and not _kr_rang
                                    and not _bstock_quiet(a["symbol"])
                                    and _green("trig_strong", a["symbol"], a["side"])):
                                _ok_t, _m_t = tg.send(_rule_card(
                                    tg_roster.stock_trigger_card(a, px, time.time()), _sig_t, "trig_strong"))
                                if _ok_t:
                                    _tg_rang("trig_strong", _sig_t)
                                print(f"  [roster] trig_strong {a['symbol']} {a['side']} "
                                      f"sent={_ok_t} {_m_t}", flush=True)
                        except Exception as _tsb_exc:
                            print("[trigger] stock strong trigger bell error:", _tsb_exc, flush=True)
                        if _kr_agree:
                            # 🎮 GEN 10 seat feed (user 2026-09-07
                            # order 5): the kronos-agreeing subset of
                            # ⚡ strong fires is its own demo stream —
                            # conf gate 40-54 / 65-84 in demo_account.
                            with _TRIG_LOCK:
                                _DEMO_FIRES.append(
                                    {"symbol": a["symbol"],
                                     "base": a["base"],
                                     "side": a["side"], "entry": px,
                                     "stop": a["stop"],
                                     "tp1": a["tp1"],
                                     "tp2": a.get("tp2"),
                                     "score": float(
                                         a.get("score") or 80),
                                     "burst": float(
                                         a.get("burst") or 0),
                                     "conf": a.get("conf"),
                                     "src": "strig_kr",
                                     "fired_at": time.time()})
                                del _DEMO_FIRES[:-40]
                    except Exception as exc:
                        print("[trigger] desk-proof error:", exc,
                              flush=True)
            # 🦅 EAGLE EYE fast-clock scan (user 2026-08-29: "I want
            # the signal when the coin is about to move... close to
            # trigger and can go big from there"). Up to 4 cards per
            # 60s tick, oldest-checked first — every card gets a
            # fast look every ~2-3 min. Heat = 5m burst >= 65 AND 5m
            # trend >= 55, both side-matched, price not past TP1 (no
            # chases). Watch survives falls for 48h.
            # 2026-09-03 FIX: the buzz f-string read `_b3`, a name that
            # was never assigned anywhere in this file (leftover from
            # the pre-validation 3m draft). Every eagle fire raised
            # NameError inside the try below, so the buzz never sent
            # and no desk trade ever opened — the tier had 0 rows.
            # Now reports the 5m burst the gate actually measures.
            with _TRIG_LOCK:
                _eg_items = sorted(
                    _EAGLE_WATCH.items(),
                    key=lambda kv: kv[1].get("last_chk", 0))
            _eg_done = 0
            for _ek, _ea in _eg_items:
                if _eg_done >= 4:
                    break
                if _now - float(_ea.get("added_at") or 0) \
                        > EAGLE_WATCH_H * 3600:
                    with _TRIG_LOCK:
                        _EAGLE_WATCH.pop(_ek, None)
                    continue
                if _now - float(_ea.get("last_chk") or 0) < 150:
                    continue
                _eg_done += 1
                with _TRIG_LOCK:
                    _ea["last_chk"] = _now
                try:
                    _es9 = _ea["symbol"]
                    _eside = _ea["side"]
                    _lng9 = _eside == "LONG"
                    _px9 = float(
                        binance_client.get_ticker_price(_es9) or 0)
                    if _px9 <= 0:
                        continue
                    _tp19 = float(_ea.get("tp1") or 0)
                    if _tp19 > 0 and ((_lng9 and _px9 >= _tp19)
                                      or (not _lng9
                                          and _px9 <= _tp19)):
                        continue      # move already paid — no chase
                    # VALIDATED gate (backtest_eagle, 387 fires:
                    # 63.5%/+0.221R, green both halves; MAX cell
                    # 69.7%/+0.431R): 5m burst >= 65 AND 5m trend
                    # >= 55, both side-matched — the exact studied
                    # shape, no 3m looseners.
                    _d5 = binance_client.get_klines(_es9, "5m",
                                                    limit=150)
                    _t5, _td5, _ = _et_w.detect(_d5)
                    _b5, _bd5, _ = _vb_w.lane_velocity_burst(_d5)
                    if not (_b5 >= 65
                            and (_bd5 or "").upper() == _eside
                            and _t5 >= 55 and _td5 == _eside):
                        continue
                    if _bstock_quiet(_es9):
                        continue
                    if not store.should_alert(
                            f"eagleheat:{_es9}:{_eside}", 4 * 3600):
                        continue
                    _l59 = (f"5m trend {_t5:.0f}"
                            if (_t5 >= 55 and _td5 == _eside)
                            else f"5m burst {_b5:.0f}")
                    _t29 = (f" · TP2 `{float(_ea['tp2']):g}`"
                            if _ea.get("tp2") else "")
                    ok, _ = _MUTE_R9(  # 📵 ROSTER-9 mute 2026-09-10
                        f"🦅 *EAGLE EYE — {_ea['base']} {_eside} "
                        f"HEATING NOW* (card {_ea.get('tier')} "
                        f"{float(_ea.get('score') or 0):.0f} · 🎯 "
                        f"conf {_ea.get('conf')}/100)\n"
                        f"5m burst {_b5:.0f} + {_l59} — the first "
                        f"candles of the move · live `{_px9:g}`\n"
                        f"entry `{float(_ea['entry']):g}` · SL "
                        f"`{float(_ea['stop']):g}` · TP1 "
                        f"`{float(_ea['tp1']):g}`{_t29}\n"
                        f"_the 60s eagle on every conf-70+ 🌟/💎 "
                        f"card — the about-to-move look. Earliest "
                        f"tell = smaller size; 💥 break / 🟢 confirm "
                        f"stay the full green lights._")
                    try:
                        _sig_e = {"symbol": _es9,
                                  "base": _ea.get("base"),
                                  "side": _eside,
                                  "tier": _ea.get("tier"),
                                  "score": _ea.get("score"),
                                  "entry": _px9,
                                  "stop": _ea.get("stop"),
                                  "tp1": _ea.get("tp1"),
                                  "tp2": _ea.get("tp2"),
                                  "conf": _ea.get("conf")}
                        store.record_signal("eagle_heat", _sig_e)
                        shadow_trader.open_from_signal(
                            "eagle_heat", _sig_e, _px9)
                    except Exception as exc:
                        print("[eagle] proof error:", exc, flush=True)
                    print(f"[eagle] 🦅 {_ea['base']} {_eside} heat "
                          f"@ {_px9:g}", flush=True)
                except Exception as exc:
                    print("[eagle] scan error:", exc, flush=True)
            # 🎯 SNIPER fire check (born 2026-09-06 — the ONLY fully
            # adversarially-confirmed construct: coiled → heated 55-90
            # intrabar → 24h-LOW break at the level, SHORT only,
            # verified 57.5-59.5% / +0.27-0.34R over 366d, floor
            # +0.085R). The edge lives at the LEVEL FILL, which is
            # exactly what this 60s clock exists for.
            with _TRIG_LOCK:
                _sn_items = list(_SNIPER_ARMED.items())
            for _sk, _sa in _sn_items:
                try:
                    _spx = float(
                        binance_client.get_ticker_price(_sk) or 0)
                    if _spx <= 0 or _spx > _sa["level"] * 1.0005:
                        continue
                    _plan = _sn_w.fire_check(_sk, _sa["level"])
                    if _plan is None:
                        continue
                    if not store.should_alert(f"sniper:{_sk}",
                                              4 * 3600):
                        continue
                    _sb = _sk.replace("USDT", "")
                    # 📵 MUTED AGAIN (user 2026-09-13) — records and
                    # desk tier continue. Revert: _MUTE_R9 -> tg.send.
                    ok, _ = _MUTE_R9(
                        f"🎯 *SNIPER — {_sb} SHORT* — the flagship "
                        f"fire\n"
                        f"coiled {_sa['coil']:.0f} → heated "
                        f"{_plan['heat']:.0f} → 24h-low break at "
                        f"`{_plan['entry']:g}` — ENTER AT THE LEVEL\n"
                        f"entry `{_plan['entry']:g}` · SL "
                        f"`{_plan['stop']:g}` · TP "
                        f"`{_plan['tp1']:g}` (1.5R fixed — no BE, "
                        f"no trail)\n"
                        f"_the one construct that survived full "
                        f"adversarial verification: 57.5-59.5% win · "
                        f"+0.27-0.34R/trade (366d, all thirds green)."
                        f" Honest floor +0.085R — size to the "
                        f"floor._")
                    try:
                        _plan["base"] = _sb
                        # 🎯 GEN 10: stamp the board conf like every
                        # other desk tier (was None) — the demo's
                        # 55-64 seat gate and the conf panel both
                        # need the number. Fail-soft.
                        try:
                            _plan["conf"] = best_board.confidence(
                                _sk, "SHORT")
                        except Exception:
                            _plan["conf"] = None
                        store.record_signal("sniper", _plan)
                        shadow_trader.open_from_signal(
                            "sniper", _plan, _spx)
                    except Exception as exc:
                        print("[sniper] record error:", exc,
                              flush=True)
                    with _TRIG_LOCK:
                        _SNIPER_ARMED.pop(_sk, None)
                        # 🎮 GEN 9: sniper fires take demo seats
                        _DEMO_SNIPES.append(
                            {"symbol": _sk, "base": _sb,
                             "side": "SHORT",
                             "entry": _plan["entry"],
                             "stop": _plan["stop"],
                             "tp1": _plan["tp1"], "tp2": None,
                             "score": float(_plan.get("heat") or 70),
                             "conf": _plan.get("conf"),
                             "src": "sniper",
                             "fired_at": time.time()})
                        del _DEMO_SNIPES[:-10]
                    print(f"[sniper] 🎯 {_sb} SHORT fired @ "
                          f"{_spx:g}", flush=True)
                except Exception as exc:
                    print("[sniper] fire error:", exc, flush=True)
            # 📍 USER LEVEL ALARMS (user 2026-09-06: "watch tut and
            # buzz me when it reclaims 0.02996 with momentum") — one
            # -shot, momentum-gated with the validated 15m bar.
            for _ul in getattr(config, "USER_LEVEL_WATCHES", []):
                try:
                    _uls = _ul["symbol"]
                    _ull = float(_ul["level"])
                    _ulsd = (_ul.get("side") or "LONG").upper()
                    _ulpx = float(
                        binance_client.get_ticker_price(_uls) or 0)
                    if _ulpx <= 0:
                        continue
                    if not (_ulpx >= _ull if _ulsd == "LONG"
                            else _ulpx <= _ull):
                        continue
                    _uld = binance_client.get_klines(_uls, "15m",
                                                     limit=120)
                    _ut, _utd, _ = _et_w.detect(_uld)
                    _ub, _ubd, _ = _vb_w.lane_velocity_burst(_uld)
                    if not (_ut >= 55 and _utd == _ulsd
                            and _ub >= 65
                            and (_ubd or "").upper() == _ulsd):
                        continue
                    if not store.should_alert(
                            f"ulevel:{_uls}:{_ull:g}",
                            7 * 24 * 3600):
                        continue
                    _ulb = _uls.replace("USDT", "")
                    tg.send(
                        f"📍 *{_ulb} RECLAIMED `{_ull:g}` WITH "
                        f"MOMENTUM* — the level you asked for\n"
                        f"live `{_ulpx:g}` · 15m trend {_ut:.0f} "
                        f"{_utd} · burst {_ub:.0f}\n"
                        f"_{_ul.get('note', 'user level watch')} — "
                        f"the fall-back high is taken with force. "
                        f"Your watch, your call._")
                    print(f"[ulevel] 📍 {_ulb} {_ull:g} reclaimed",
                          flush=True)
                except Exception as exc:
                    print("[ulevel] error:", exc, flush=True)
        except Exception as exc:
            print("[trigger] loop error:", exc, flush=True)


def _fmt_ign_strong(p) -> str:
    return (f"⚡🚨 *STRONG IGNITION* — {p['base']} {p['side']} "
            f"(STRONG {p['score']:.0f} · burst {p.get('burst', 0)})\n"
            f"entry `{p['entry']:g}` · SL `{p['stop']:g}` · "
            f"TP1 `{p['tp1']:g}`{_tp2(p)}{_kr_note(p)}\n"
            f"_the PIXEL catcher — STRONG at-fire + HARD burst ≥85 "
            f"same side (validated 55% · +0.24R, green both halves, "
            f"n=62). Rare by design. SIZE SMALL — desk is proving it "
            f"forward, no demo money yet._")


def _fmt_moonshot(p) -> str:
    _kr = (f"🔮 {p.get('kr_dir')} "
           f"{float(p.get('kr_exp') or 0):+.1f}% (color)"
           if p.get("kr_dir") else "🔮 no read")
    return (f"🚀 *MOONSHOT* — {p['base']} LONG "
            f"(votes {p.get('votes', 0)}/3 · break on "
            f"x{p.get('vx', 0):g} vol)\n"
            f"entry `{p['entry']:g}` · SL `{p['stop']:g}` · TP1 "
            f"`{p['tp1']:g}` — *BANK 100% AT 1R* (trail measured "
            f"worse) · `{p['tp2']:g}` = optional runner, unvalidated\n"
            f"🔥 {p.get('heat_d', '—')}\n⛽ {p.get('fuel_d', '—')}\n"
            f"{_kr}\n"
            f"_validated core (top-30 fires only): 61.5% · +0.14R "
            f"banking 1R (n=96); coiled bases 78%. Heat layer proves "
            f"forward on desk tier 🚀. Size small._")


def _fmt_conviction(p) -> str:
    # 2026-08-07 user final call: "strong and max read both" bank
    # full — EVERY 💯 fire banks 100% at TP1, no runners. That is
    # exactly the validated construct (the 88%/+0.40R cell was
    # measured banking TP1 in full).
    _geo = "BANK 100% AT TP1 — the validated win-rate geometry"
    return (f"💯 *CONVICTION* — {p['base']} {p['side']} "
            f"({p['tier']} {p['score']:.0f} · 🚀 approved · "
            f"burst {float(p.get('burst') or 0):.0f})\n"
            f"entry `{p['entry']:g}` · SL `{p['stop']:g}` · "
            f"TP1 `{p['tp1']:g}`{_tp2(p)}\n"
            f"➡️ {_geo}\n"
            f"_v2 cell (70.7% · +0.13R, green both halves): CONFIRMED "
            f"entry + 82+ + 🚀 approved + no spent thrust. Kronos "
            f"removed 2026-08-23 on the live evidence. Desk tier "
            f"`conviction` keeps the record._")


def _fmt_trend_rider(p) -> str:
    return (f"🌊 *TREND RIDER* — {p['base']} {p['side']} "
            f"(daily 20d breakout +{p.get('score', 0):g}%)\n"
            f"entry `{p['entry']:g}` · SL `{p['stop']:g}` · "
            f"TP1 `{p['tp1']:g}`{_tp2(p)}\n"
            f"_daily-breakout rider — hold {p.get('hold', 'days')}. "
            f"Validated +0.15-0.32R/trade; desk 14d form was the "
            f"hottest tier when you re-enabled this buzz (ZBT case). "
            f"Kronos is COLOR not a gate here._")


def _fmt_prime(p) -> str:
    lanes = ", ".join(p.get("early_lanes") or [])
    prog = p.get("_prog")
    zone = (f" · 🟢 IN ZONE ({prog * 100:.0f}% to TP1)"
            if prog is not None else "")
    # ⭐🚀 TITLE KEPT (user 2026-09-18, on being shown the mapping:
    # "PRIME ENTRY is equal to early lane — keep it the same,
    # retitle it again"): he knows this stream BY this name, so the
    # familiar header stays. FOR THE RECORD: ⭐🚀 PRIME ENTRY = the
    # EARLY LANE buzz (early_strong fires carrying the lanes flag),
    # ~16/day; it is NOT the 🥇 PRIME stream. ⚡ EARLY MOVER is the
    # separate, rarer non-lane remainder.
    return (f"⭐🚀 *PRIME ENTRY* — {p['base']} {p['side']} "
            f"(STRONG {p['score']:.0f}){zone}\n"
            f"entry `{p['entry']:g}` · SL `{p['stop']:g}` · "
            f"TP1 `{p['tp1']:g}`{_tp2(p)}\n"
            f"_early-lane cell ({lanes}) — 81.3% / +0.066R on 8 months. "
            f"Take while green; never chase._")


def _fmt_one(p) -> str:
    prog = p.get("_prog")
    zone = (f" · 🟢 IN ZONE ({prog * 100:.0f}% to TP1)"
            if prog is not None else "")
    return (f"👑 *ONE TRADE* — {p['base']} {p['side']} "
            f"[{p.get('_one_label', '')}]{zone}\n"
            f"entry `{p['entry']:g}` · SL `{p['stop']:g}` · "
            f"TP1 `{p['tp1']:g}`{_tp2(p)}\n"
            f"R:R *{p.get('_one_rr', 0):g}x* to TP1 · "
            f"live `{p.get('_one_live', 0):g}` · "
            f"24h {p.get('_one_c24', 0):+g}% · 6h {p.get('_one_c6', 0):+g}%\n"
            f"_THE single best clean setup on the whole board right now — "
            f"in-zone, conf 70+, not extended, pays >=1x risk. Silence "
            f"means nothing qualifies. Stop is server-side, always._")


def _fmt_ts(p) -> str:
    return (f"🎯 *TRUE SIGNAL* — {p['base']} {p['side']} "
            f"[{p.get('ts_source', '')}]\n"
            f"entry `{p['entry']:g}` · SL `{p['stop']:g}` · "
            f"TP1 `{p['tp1']:g}`{_tp2(p)}\n"
            f"R:R *{p.get('ts_rr', 0):g}x* · zone "
            f"{float(p.get('ts_prog') or 0) * 100:.0f}% · 🔮 kronos "
            f"{p.get('kr_dir')} {float(p.get('kr_exp') or 0):+.1f}%/24h\n"
            f"_ALL FIVE GATES PASSED incl the 🔮 top layer (backtest: "
            f"agree bucket 81.8% win / +0.26R vs baseline losing). "
            f"Rare by design. Desk tier 🎯 is proving it forward — "
            f"honest record on the Decision Desk._")


def _fmt_kr_approved(p) -> str:
    return (f"🔮✅ *KRONOS APPROVED* — {p['base']} {p['side']} "
            f"[{p.get('kr_src', '')}]\n"
            f"entry `{p['entry']:g}` · SL `{p['stop']:g}` · "
            f"TP1 `{p['tp1']:g}`{_tp2(p)}\n"
            f"🔮 kronos {p.get('kr_dir')} "
            f"{float(p.get('kr_exp') or 0):+.1f}%/24h — AGREES\n"
            f"_The validated agree bucket: 86% win / +0.34R on our "
            f"entries (n=138 backtest). Live desk tier 🔮 is the "
            f"binding jury. Stop server-side, always._")


def _fmt_prime_board(p) -> str:
    # ⭐ TOP BAND (user 2026-08-07 "set to the best shape/highest
    # score"): score>=85 inside the funnel went 10-for-10 (+0.77R) in
    # the mining — FLAGGED, not gated (n=10 too thin to bet the board
    # on; the 80-floor funnel is the proven 78.8%/+0.42R shape).
    _top = float(p.get("score") or 0) >= 85
    _tb = "\n⭐ *TOP BAND* — 10-for-10 in mining, size with confidence" \
        if _top else ""
    return (f"🥇 *PRIME* — {p['base']} {p['side']} "
            f"({p.get('tier', 'HIGH')} {p.get('score', 0):.0f} · "
            f"30m-confirmed)\n"
            f"entry `{p['entry']:g}` · SL `{p['stop']:g}` · "
            f"TP1 `{p['tp1']:g}` — *BANK AT TP1* (the measured "
            f"construct; riding tested worse){_tb}\n"
            f"_The winners-only board: score-80+ fire + mid-band "
            f"volatility + calm 6h ({p.get('c6', 0):+.1f}%). Measured "
            f"78.8% win · +0.42R/trade after fees (n=33/108d). Desk "
            f"tier 🥇 proving forward._")


def _fmt_preburst(p) -> str:
    return (f"🌋 *PRE-BURST* — {p['base']} {p['side']} (quiet coil + 🔮 "
            f"{p.get('kr_dir')} {float(p.get('kr_exp') or 0):+.1f}%/24h)\n"
            f"⚠️ STOP-ENTRY only: enter ON BREAK of `{p['entry']:g}` "
            f"(now `{float(p.get('last_px') or 0):g}`)\n"
            f"SL `{p['stop']:g}` (opposite edge) · TP1 `{p['tp1']:g}`"
            f"{_tp2(p)}\n"
            f"_Loaded base, caught BEFORE the burst (PORTAL construct). "
            f"Do NOT enter early — the shakeout punishes it (measured "
            f"-0.21R); the edge-break entry measured +0.12R/61%. If it "
            f"never breaks, there is no trade. Desk 🌋 proving. SIZE "
            f"SMALL._")


def _fmt_apex(p) -> str:
    edges = " · ".join(p.get("edges", []))
    return (f"🏆🔥 *APEX ×{p.get('apex', 0)}* — {p['base']} {p['side']} "
            f"({p['tier']} {p['score']:.0f})\n"
            f"entry `{p['entry']:g}` · SL `{p['stop']:g}` · "
            f"TP1 `{p['tp1']:g}`{_tp2(p)}\n"
            f"_best of the best — {edges} all agree_")


def _apex_v2_gate(sig, now=None):
    """🏆💎 APEX V2 three-rule read (user 2026-11-01), all known at the fire: BTC day within
    ±1.5% (unreadable passes, every gate's law) · stop 2–4% of entry · not fired 17–21 PKT.
    Returns (passed, line). Study: gated 61% / +0.33R (129) vs rest 50% / −0.04R (657)."""
    now = time.time() if now is None else float(now)
    try:
        btc = _btc_day_pct()
    except Exception:
        btc = None
    ok_btc = btc is None or -1.5 <= float(btc) <= 1.5
    try:
        sp = abs(float(sig["entry"]) - float(sig["stop"])) / float(sig["entry"]) * 100
    except Exception:
        sp = None
    ok_stop = sp is not None and 2.0 <= sp <= 4.0
    h = int((now // 3600 + 5) % 24)
    ok_clock = not (17 <= h < 21)
    line = (f"read: {'✅' if ok_btc else '⚠️'} BTC {('%+.2f%%' % btc) if btc is not None else '?'} today · "
            f"{'✅' if ok_stop else '⚠️'} stop {sp:.1f}%" + (" (needs 2–4%)" if not ok_stop else "") + " · "
            f"{'✅' if ok_clock else '⚠️'} {h:02d} PKT" + (" (17–21 is the weak window)" if not ok_clock else "")
            + f" — {APEX_V2_GATE_REC}")
    return (ok_btc and ok_stop and ok_clock), line


def _fmt_apex_v2_gated(sig, px, read_line, now):
    """🏆💎 APEX V2 GATED bell (user 2026-11-01): the read that let it through, the plan at the
    live price, the ladder, the hold law (the 1H VERDICT answers in this thread), the record."""
    sd = (sig.get("side") or "").upper()
    sg = 1 if sd == "LONG" else -1
    e = float(px or sig["entry"])
    st, t1 = float(sig["stop"]), float(sig["tp1"])
    t2 = float(sig["tp2"]) if sig.get("tp2") else None
    rk = max(1e-12, sg * (e - st))
    tps = f"TP1 `{t1:g}` (+{sg * (t1 - e) / rk:.1f}R)" + (f" · TP2 `{t2:g}` (+{sg * (t2 - e) / rk:.1f}R)" if t2 else "")
    try:
        fwd = rung_stats.rec(rung_stats.tier_rec("apex_v2_gated", None, now))
    except Exception:
        fwd = "record unavailable"
    # 2026-11-07 concise card: header · the read's ticks · plan · one record line (the verdict replies here)
    return (f"🏆💎 *APEX V2 GATED — {sig['base']} {sd} · TAKE · {rung_stats.pkt_hm(now)} PKT*\n"
            f"{str(read_line).split(' — ')[0]}\n"
            f"entry `{float(sig['entry']):g}` · live `{e:g}` · SL `{st:g}` · {tps} · "
            f"score {float(sig.get('score') or 0):.0f} · heat {float(sig.get('heat') or 0):.0f}\n"
            f"⏱ 1h verdict replies here · LIVE 70% / +0.54R (46) · DEAD 34% / −0.24R (79) · gated forward {fwd}\n"
            + tg_cells.stamp("apex_v2", sd, now)   # 🕐 2026-11-08: APEX V2 fires in this window, this side
            + tg_cells.tok_note(sig.get("symbol"), "apex_v2")   # 🏦 2026-11-10
            + tg_cells.gate_note("apex_v2_gated", sd, symbol=sig.get("symbol")))   # 🚦 gatekeeper


def _fmt_apex_v2_verdict(ew, prg):
    """⏱🏆 the 1H VERDICT reply under a gated APEX V2 bell (user 2026-11-01)."""
    _st = (tg_cells.stamp("apex_v2", ew.get("side"), float(ew.get("fired_at") or time.time()))   # 🕐 2026-11-08
           + tg_cells.tok_note(ew.get("symbol"), "apex_v2"))   # 🏦 2026-11-10
    if ew.get("oneh") == "LIVE":
        return (f"⏱🏆 *{ew['base']} {ew['side']} · 1H LIVE · HOLD FULL*\n"
                f"{prg * 100:+.0f}% of the path · LIVE APEX V2 70% / +0.54R (46) held · entered at the hour ≈ 0R\n{_st}")
    return (f"⏱🏆 *{ew['base']} {ew['side']} · 1H DEAD · HOLD, no add*\n"
            f"{prg * 100:+.0f}% of the path · DEAD APEX V2 34% / −0.24R held (79) · the plan's SL / TP stay\n{_st}")


def _fmt_apex_v2(sig, px=None, rec=None) -> str:
    """🏆💎 APEX V2 bell (user 2026-09-29: "keep the desk ladder for apex
    v2 so its like tp1 and tp2 in it and we should have a telegram
    notification for it"). Quotes the plan at the price the desk opens
    at, the ladder the desk runs, and the measured numbers."""
    sd = (sig.get("side") or "").upper()
    sg = 1 if sd == "LONG" else -1
    e = float(px or sig["entry"])
    st, t1 = float(sig["stop"]), float(sig["tp1"])
    t2 = float(sig["tp2"]) if sig.get("tp2") else None
    rk = max(1e-12, sg * (e - st))
    r1 = sg * (t1 - e) / rk
    tps = f"TP1 `{t1:g}` (+{r1:.1f}R)"
    if t2 is not None:
        tps += f" · TP2 `{t2:g}` (+{sg * (t2 - e) / rk:.1f}R)"
    lad = ("at +1R move SL to entry · at TP1 lock SL at TP1 and ride "
           "to TP2, trailing 1.2R behind the peak · 48h max"
           if t2 is not None else
           "at +1R move SL to entry · at TP1 lock SL at TP1 and trail "
           "1.2R behind the peak · 48h max")
    live = "desk proving live since 09-22"
    if rec and int(rec.get("n") or 0):
        live += (f": {int(rec['n'])} closed · "
                 f"{float(rec.get('win_pct') or 0):.0f}% win · "
                 f"{float(rec.get('net_r') or 0):+.1f}R")
    return (f"🏆💎 *APEX V2 — {sig['base']} {sd}*\n"
            f"the tested APEX core: STRONG · score "
            f"{float(sig.get('score') or 0):.0f} · heat "
            f"{float(sig.get('heat') or 0):.0f}\n"
            f"entry `{e:g}` · SL `{st:g}` · {tps}\n"
            f"🪜 plan: {lad}\n"
            f"⏱ 60-min read: already 10%+ of the way to TP1 after an "
            f"hour = the stronger half (59% vs 38% win); laggers still "
            f"recover often, so hold the plan and don't add\n"
            f"📊 79-day test with this ladder: 54% win · +0.16R a trade "
            f"(346 trades) · {live}")


def _kr_note(p) -> str:
    """🔮 verdict line for alert messages (user 2026-08-03 + 2026-08-09
    'it should show kronos agreed or not' — the line is now on EVERY
    buzz): cached read when fresh, ONE direct forecast at buzz time
    otherwise (buzzes are rare; ~2.3s is fine), FLAT and no-read
    states spelled out instead of silently omitted."""
    try:
        _hit = _KR_CACHE.get(p.get("symbol"))
        s = _hit["s"] if _hit and time.time() - _hit["t"] <= KR_TTL \
            else None
        if s is None:
            try:
                if kf.available():
                    s = kf.forecast(p.get("symbol"), "1h", horizon=24)
                    if s:
                        _KR_CACHE[p["symbol"]] = {"t": time.time(),
                                                  "s": s}
            except Exception:
                s = None
        if not s:
            return "\n🔮 ❔ no read"
        d = s.get("direction")
        _e = float(s.get("exp_move_pct") or 0)
        # one-glance form (user 2026-10-01; shortened 2026-11-07): verdict + read.
        if d == "FLAT":
            return f"\n🔮 ➖ flat {_e:+.1f}%"
        agree = ((d == "UP" and p.get("side") == "LONG")
                 or (d == "DOWN" and p.get("side") == "SHORT"))
        return f"\n🔮 {'✅' if agree else '❌'} {d} {_e:+.1f}%"
    except Exception:
        return "\n🔮 ❔ no read"


def _fmt_elite_early(p) -> str:
    return (f"🌟 *EARLY ELITE* — {p['base']} {p['side']} "
            f"({p['tier']} {p['score']:.0f} · {p.get('lanes', 0)} lanes)\n"
            f"entry `{p['entry']:g}` · SL `{p['stop']:g}` · "
            f"TP1 `{p['tp1']:g}`{_tp2(p)}{_kr_note(p)}\n"
            f"_ELITE MAX/HIGH + 2+ lanes + TAKE NOW 🔥 HOT — early "
            f"high-conviction entry_")


# ---------------------------------------------------------------------------
# 💎🏆 ELITE A-GRADE + SEATED-65 (user 2026-10-04: "ok build this, deploy on
# my telegram notification as well and also make it part of the decision
# desk ... seated + 65+ conf band as well but no telegram notification,
# first it needs to prove").
# The 2026-10-03 study joined every elite conviction desk trade (Sep 1-28,
# 830 clean) to the Top Conviction board's eight confirmed seats (board 2h
# before .. 30m after the fire):
#   A-GRADE   = seated + 🎯 conf >= 65 + LONG + TP1 within 1.6R
#               68.6% / +0.493R over 35, every third green, still positive
#               after dropping the 3 best days (+0.16R) and coins (+0.29R).
#   SEATED-65 = seated + conf >= 65, any side / target: 59.3% / +0.326R
#               over 59 (thirds +++). RECORDS ONLY — no bell until proven.
#   Excluded shapes: unseated MAX 32% / -0.08R, targets over 1.6R 19%
#   win, shorts 39% / -0.09R.
# Replay (Aug 24-Sep 13) holds 7 A-grade fires and they lost, so the bell
# says "unproven" and the forward ledger (tier elite_agrade) is the judge.
# ---------------------------------------------------------------------------
_SEATS: dict = {}
_AG_DIAG: dict = {"cycles": 0, "seated65_total": 0, "agrade_total": 0,
                  "last_seated65": None, "last_agrade": None,
                  "seat_cycles": 0, "last_seat_seen": None,
                  "hot_now": 0, "started": time.time()}
SEAT_MEMORY_S = 2 * 3600          # the study's "board 2h before the fire"
AGRADE_CONF = 65.0
AGRADE_MAX_RR = 1.6


def _seats_update(tn_hot_list, now=None):
    """Remember the Top Conviction board's eight seats (confirmed TAKE
    NOW + HOT, top 8 by score — the same list the desk's top_conviction
    tier records) per coin+side for SEAT_MEMORY_S."""
    now = time.time() if now is None else now
    try:
        top = sorted(list(tn_hot_list or []),
                     key=lambda p: -float(p.get("score") or 0))[:8]
    except Exception:
        top = []
    for p in top:
        k = (p.get("symbol"), (p.get("side") or "").upper())
        _SEATS[k] = {"ts": now, "score": p.get("score"),
                     "lanes": p.get("lanes")}
    for k in [k for k, v in list(_SEATS.items())
              if now - float(v.get("ts") or 0) > SEAT_MEMORY_S]:
        _SEATS.pop(k, None)


def _seat_of(symbol, side, now=None):
    """The remembered seat for coin+side, or None once it is older than
    SEAT_MEMORY_S."""
    now = time.time() if now is None else now
    v = _SEATS.get((symbol, (side or "").upper()))
    if v and now - float(v.get("ts") or 0) <= SEAT_MEMORY_S:
        return v
    return None


def _plan_rr(p):
    """TP1 distance in R of the plan's own stop, or None."""
    try:
        e = float(p.get("entry") or 0)
        s = float(p.get("stop") or 0)
        t = float(p.get("tp1") or 0)
        if e and s and t and abs(e - s) > 0:
            return abs(t - e) / abs(e - s)
    except Exception:
        pass
    return None


def _elite_grade(p, conf, seat):
    """'A' / 'S65' / None for an elite conviction card — see the block
    comment above. Pure: no I/O, tested in .agrade_test.py. Garbage conf
    (outside 0-100, the 0917 lesson) reads as unknown."""
    if not seat or conf is None:
        return None
    try:
        c = float(conf)
        if not 0 <= c <= 100 or c < AGRADE_CONF:
            return None
    except (TypeError, ValueError):
        return None
    rr = _plan_rr(p)
    if ((p.get("side") or "").upper() == "LONG" and rr is not None
            and rr <= AGRADE_MAX_RR):
        return "A"
    return "S65"


def _grade_sig(p, conf, seat, grade):
    """Desk / record payload for a graded elite fire."""
    return {"symbol": p.get("symbol"),
            "base": p.get("base") or str(p.get("symbol")).replace("USDT", ""),
            "side": p.get("side"), "entry": p.get("entry"),
            "stop": p.get("stop"), "tp1": p.get("tp1"), "tp2": p.get("tp2"),
            "conf": conf, "heat": p.get("heat"), "tier": p.get("tier"),
            "score": p.get("score"), "appr": p.get("appr"),
            "seat_score": seat.get("score"), "seat_lanes": seat.get("lanes"),
            "rr": _plan_rr(p), "grade": grade}


def _agrade_banner(seat, conf, rr, head=None, nxt=""):
    """Headline block that LEADS an A-grade elite buzz. The study numbers
    stay; the live forward ledger joins once it has 10 closes."""
    fwd = ""
    try:
        rec = next((x for x in shadow_trader.tier_records()
                    if x.get("tier") == "elite_agrade"), None)
        if rec and int(rec.get("n") or 0) >= 10:
            fwd = (f" · forward {int(rec['n'])} closed · {float(rec['win_pct']):.0f}% · "
                   f"{float(rec['net_r']):+.1f}R")
    except Exception:
        fwd = ""
    bits = []
    try:
        if seat.get("score") is not None:
            bits.append(f"score {float(seat['score']):.0f}")
        if seat.get("lanes") is not None:
            bits.append(f"{int(seat['lanes'])} lanes")
    except Exception:
        pass
    seat_txt = ("🏆 seated on Top Conviction"
                + (f" ({', '.join(bits)})" if bits else ""))
    try:
        conf_txt = f"{float(conf):.0f}"
    except Exception:
        conf_txt = "?"
    rr_txt = f"{rr:.2f}R" if rr is not None else "?"
    # 2026-11-07 concise banner: one line of evidence under the header
    return ((head or "💎🏆 *ELITE A-GRADE — the measured best cell*") + "\n"
            f"{seat_txt} · conf {conf_txt} · LONG · TP1 {rr_txt} away · Sep desk 69% / +0.49R (35){fwd}\n"
            + (nxt + "\n" if nxt else ""))


def _fmt_elite_conv(p) -> str:
    """💎 every MAX/HIGH elite conviction fire (user 2026-08-15:
    "approved or unapproved, high and max should be notified")."""
    _ap = ("🚀 approved" if p.get("appr")
           else "⚠️ unapproved BUT 🔮 KRONOS AGREES — the rescue rule"
           if p.get("kr_rescue")
           else "⚠️ unapproved — size accordingly"
           if p.get("requal") else "approval unknown")
    if p.get("requal"):
        # 🚪 SAME DOOR stamp (user 2026-08-23: "same door is good
        # lets build it") — re-fires at an UNCHANGED level measured
        # 77.8% confirmed vs ~54% when the level already moved.
        _dr = ("\n🚪 SAME DOOR — re-fired at the SAME level (the "
               "77.8% shape; desk tier same_door proves it live)"
               if p.get("same_door") else
               "\n⚠️ level already moved — later entry (the ~50% "
               "shape, be picky)"
               if p.get("same_door") is False else "")
        return (f"💎🔄 *ELITE CONVICTION — RE-QUALIFIED* — {p['base']} "
                f"{p['side']} ({p['tier']} {p['score']:.0f} · {_ap})\n"
                f"entry `{p['entry']:g}` · SL `{p['stop']:g}` · "
                f"TP1 `{p['tp1']:g}`{_tp2(p)}{_dr}{_kr_note(p)}\n"
                f"_a coin you already traded is back: it went quiet, "
                f"now it qualifies MAX/HIGH again — a NEW setup, new "
                f"plan, new stop. Fires approved or unapproved by "
                f"your order; the chip above says which._")
    return (f"💎 *ELITE CONVICTION* — {p['base']} {p['side']} "
            f"({p['tier']} {p['score']:.0f} · {_ap})\n"
            f"entry `{p['entry']:g}` · SL `{p['stop']:g}` · "
            f"TP1 `{p['tp1']:g}`{_tp2(p)}{_kr_note(p)}\n"
            f"_the board that caught ACE, 2Z and PORTAL — MAX/HIGH "
            f"the moment it fires. Approved fires win 65.5% vs 48.5% "
            f"unapproved: the chip is the tell. Approved ones also "
            f"arm the 💥 60s trigger watch._")


def _fmt_fresh(p) -> str:
    return (f"🌱 *FRESH MOVER* — {p['base']} {p['side']} "
            f"({p['tier']} {p['score']:.0f})\n"
            f"entry `{p['entry']:g}` · SL `{p['stop']:g}` · "
            f"TP1 `{p['tp1']:g}`{_tp2(p)}\n"
            f"_first signal in 72h + TAKE NOW 🔥 HOT — validated 74% · "
            f"1.5R_")


# ⭐🥇 / 💎🥇 PRIME PAIRS (user 2026-10-06: "when elite star and prime agree the
# win rate is really good … deploy this as separate notification … elite and
# prime agrees … both should have their separate spots so in case it gets noisy
# I will switch off"). Study .prime_x_elite.py on the 09-28 desk copy, overlap =
# a 🥇 PRIME signal 2h before → 30 min after the elite fire, outcome = the elite
# trade's desk result. ONE regime (September) — the forward ledgers judge it.
TG_STAR_PRIME = False  # ⭐🥇 bell OFF 2026-11-17 (the phone roster by asset class). False = silent; desk tier star_prime continues.
TG_CONV_PRIME = False  # 💎🥇 bell OFF 2026-11-17 (the phone roster by asset class). False = silent; desk tier conv_prime continues.
# user 2026-10-11 ("deploy only prime with Trig x KR and Second leg with
# Prime"): .prime_pairs_all.py — the strongest win-rate pair and the
# biggest-lift pair on the board. No band rule: every band rings and records,
# the desk splits the record by band.
TG_TRIGKR_PRIME = False  # 💥🔮🥇 bell OFF 2026-10-14 (user: "remove or mute"); tier trigkr_prime continues.
TG_LEG2_PRIME = True     # 🔥🥇 bell. False = silent; tier leg2_prime continues.
# 💥🥇 PRIME × STRONG TRIGGER (user 2026-10-19: "build the prime x strong trigger
# records tier and deploy"). Records-only desk tier prime_trig: a fresh 🥇 PRIME
# fire with a 💥 strong trigger on the same coin + side 2h before → 30 min after
# it. Study .prime_improve_study.py / .prime_pairs_detail.py on the 07 Aug → 12
# Oct desk: PRIME with the trigger 64% / +0.32R (155), without 47% / +0.04R
# (434); Aug +0.41R · Sep +0.32R · Oct +0.22R; inside the PRIME read 73% /
# +0.35R (64); LIVE at the hour 83% / +0.69R (60). The bell stays OFF until 30
# forward trades confirm; the PRIME read is stamped on every record, never gates.
TG_ARRIVAL_T1 = False    # ⚡🔥 ARRIVAL T1 bell MUTED 2026-11-01 (user: "mute t1 from the telegram notifications"; desk 5 Oct → 25 Oct 53% / −0.15R (64), last 14 days 43% / −0.34R); tiers arr_long / arr_hot / trig_hot, the demo feed and the T1 board continue. True = ring again.
TG_APEX_V2_GATED = False  # 🏆💎 APEX V2 GATED bell OFF 2026-11-17 (the 🏆🔻 APEX V2 SHORTS bell took its place on the phone); was ON 2026-11-01 (user); the ungated APEX V2 bell stays muted. False = silent, tiers continue.
APEX_V2_GATE_REC = ("gated 61% / +0.33R (129) vs rest 50% / −0.04R (657) on the APEX core "
                    "10 Sep → 24 Oct · the V2 stream itself 69% / +0.58R (29) · from the fire price")
APEX_V2_LIVE_REC = ("gated + LIVE at the hour 85% / +1.01R (48) held · TP1 usually inside 2h while "
                    "it holds above the entry · back at the entry → odds ≈ even, 8–12h more")
TG_PRIME_TRIG = True     # 💥🥇 bell ON 2026-10-24 (user: "on our telegram notifications we have this buzzed as well"); False = silent, tier + demo continue.
PRIME_TRIG_REC = ("PRIME with a 💥 strong trigger 64% / +0.32R (155) vs PRIME "
                  "without 47% / +0.04R (434) · desk replay 07 Aug → 12 Oct")
PRIME_READ_REC = ("gated 63% / +0.27R (230) vs rejected 43% / +0.02R (359) · "
                  "desk 07 Aug → 12 Oct, in-sample")
# 🏆²👑 APEX V2 × ONE TRADE (user 2026-10-19: "build the apex v2 x one trade
# records tier and deploy, and have apex v2 as 1h verdict to it"). Records-only
# desk tier apex_one: a fresh 🏆² APEX V2 fire with a 👑 ONE TRADE pick on the
# same coin + side 2h before → 30 min after it. Study .apex_v2_conv_study.py:
# desk 22 Sep → 14 Oct 48% / +0.45R (29) vs 46% / -0.08R (69) without; the
# 78-day replay core 68% / +0.39R (19) vs 58% / +0.12R (332) — thin, positive
# on both records, unproven. The hour's LIVE / DEAD verdict (ignition watch,
# fam apexv2) is recorded against the pair as stream apex_one_1h: the forward
# split LIVE vs DEAD reads off it (all APEX V2: LIVE 78% / +0.58R vs DEAD 48% /
# -0.12R on the replay). No bell until 30 forward trades say so.
TG_APEX_ONE = False      # 🏆²👑 bell OFF — records only (no send path exists).
# ⭐🤝 STAR PAIR bells (user 2026-11-07: "elite stars and strong trigger / take now hot / apex v2 …
# separate cards"): each its own standalone card + records-only desk tier seated at the second fire.
TG_STAR_TRIG = False     # OFF 2026-11-17 (the phone roster by asset class) · ⭐💥 STAR × STRONG TRIGGER — 71% / +0.18R entered (77), +0.33R held, both halves, 9 Sep → 4 Nov
TG_STAR_TAKENOW = True   # ⭐✅🔥 STAR × TAKE NOW HOT — 65% / +0.39R entered (31), Sep only, stream restarted 6 Nov — thin
TG_STAR_APEXV2 = False   # OFF 2026-11-17 (the phone roster by asset class) · ⭐🏆² STAR × APEX V2 — 83% / +0.75R entered (12), both halves — thin
TG_NEAR90 = False        # 🎯 90%-of-TP1 printed ping MUTED 2026-11-07 (user); the 🏦 TP1 HIT ping stays.
# 📱 THE PHONE ROSTER BY ASSET CLASS (user 2026-11-17; tg_roster.py holds the class rule and the new cards).
#   STOCKS: 💎✅ confirmed entry · ⭐ every star, no gate (its 1H verdict and GO fast / late reply in its thread) ·
#           💎⚡ conviction revival.
#   COINS:  🔥🥇 second leg × PRIME · ⭐ gated star, and every star 13–17 PKT (STAR_UNGATED_1317), with its replies ·
#           💎🏆 A-grade · 💥🥇 PRIME × strong trigger · ⭐✅🔥 star × take-now hot · 🏆🔻 APEX V2 shorts ·
#           💎✅⭐ confirmed entry after a gated star: built, OFF. Measured the way the bell can know it (the star
#           first, then the confirm) it ran 48% / −0.21R (33); the order that paid, a confirmed entry first and then
#           the gated star, 65% / +0.43R (55), is a mark on the star's own card.
# Off the roster (records and desk tiers go on): the ⭐🥇 ⭐💥 ⭐🏆² 💎🥇 pairs, 🏆💎 APEX V2 gated, the conviction
# revival on coins. Every flag below is a switch on the 🔔 Telegram Bells page.
TG_STAR_STOCK = True       # 🏦 ⭐ a star on a tokenized stock rings on every fire, no gate. False = stocks follow the gate like coins.
TG_CONFIRM_STOCK = True    # 🏦 💎✅ ELITE CONFIRMED ENTRY bell on tokenized stocks (the coin bell stays muted, as since 2026-09-03).
TG_CONV_REVIVAL = True     # 💎⚡ conviction revival bell; stocks only (tg_roster.STOCK_ONLY).
TG_AGRADE = False          # 💎🏆 A-GRADE bell for a non-star A-grade fire; coins only. MUTED 2026-11-23 (user, after the roster read by history showed 36% / −0.01R over 11: "remove only A grade from the telegram notification"); its tier keeps recording. It was ON from 2026-11-17 ("deploy A grade as well to the telegram crypto side"). True = back.
TG_APEX_V2_SHORT = True    # 🏆🔻 APEX V2 SHORTS bell: every APEX V2 short fire on a coin, the gate's read on one line.
TG_CONFIRM_STAR = False    # 💎✅⭐ confirmed entry after a gated star (≤6h), coins. OFF: see the note above.
# 📱 2026-11-23 (user: "Ok I want these on telegram now: For Crypto Coins: 1. Confirmed Entries 2. Conviction
# Revival (GO) 3. APEX V2 Shorts and Longs both. Both should ring with the latest information on the buzz signal
# after the stop loss rule change."). Three coin bells; each card reads the desk's closed trades since the stop rule
# live when it rings (tg_roster.since_rule_line). The long records he was shown first: confirmed entry on coins
# 49% / +0.05R (1,391) before the change, conviction revival entered at the GO 54% / −0.04R (258), APEX V2 longs
# 41% / −0.04R (123); the week after the change was a falling one (shorts paid). Each is one switch.
TG_CONFIRM_COIN = True       # 💎✅ ELITE CONFIRMED ENTRY on a coin, every confirmed entry (tg_roster.coin_confirm_card).
TG_CONV_REVIVAL_COIN = True  # 💎⚡ CONVICTION REVIVAL on a coin, every revival, as on stocks (tg_roster.coin_revival_card).
TG_APEX_V2_LONG = True       # 🏆🔺 APEX V2 LONG: every APEX V2 long fire on a coin (tg_roster.apex_v2_card).
TG_REVIVAL_DIP_LONG = True   # 💎⚡🔻 REVIVAL DIP, a stock LONG that fell a quarter of the way to its stop (2026-11-29; see REV_DIP_ON).
TG_REVIVAL_DIP_SHORT = True  # 💎⚡🔺 REVIVAL DIP, a stock SHORT that rose a quarter of the way to its stop (its own switch).
TG_KR_PREMIUM = False      # ⚡🔮 KR-STRONG PREMIUM bell MUTED 2026-11-17 (user: "Mute KR STRONG"); it rang from 2026-10-19. Records and the kr_premium_bell stamp go on. True = ring again.
# 🟢 2026-12-09 THE GREEN LIST (user: "We will only go with the ones now that are in green light … remove what we
# have right now as signal stream buzz we only have the green trading ones", then the list by class, side and PKT
# window: tg_roster.GREEN). While TG_GREEN_ONLY is on, an entry bell rings only when its own switch is on AND its
# class, side and the PKT window of the bell are on the list (_green below). The second leg × PRIME rings every hour
# on coins; the stock dip bell rings when its own live cell is at or over 75%. Off the phone as a result, their
# switches untouched and their records going on: 🏆 APEX V2 outside its windows (on the list since the night of 9 Dec:
# coins, shorts 01–05 / 09–13 / 17–21 / 21–01 PKT, longs 21–01 PKT), ⭐✅🔥 star × take-now, the coin
# confirmed entry longs, the coin star 13–17 PKT ungated ring, and every window he did not list. The stop rule, the
# TP1 HIT ping (it follows the bells that rang) and the demo are untouched. Revert: TG_GREEN_ONLY = False.
TG_GREEN_ONLY = True
# 🗓 2026-12-09 evening (user: "The worker sends it weekly"): once a week (tg_roster.CHECK_WDAY / CHECK_HOUR, Monday
# 09:00 PKT) the worker sends one message read from its own ledger: the windows on his list now under the bar
# (tg_roster.GREEN_BAR, 70% on his word: "switch to 70% instead of 75") and the windows not on his list now at the
# bar or over it with 10+ trades (tg_roster.green_check). Nothing moves by itself. Sent from cycle() (_green_weekly);
# the "already sent" mark is a row in the signals stream tg_roster.CHECK_STREAM, so a restart never sends it twice
# and a week the server was down at the slot is sent at the next cycle.
TG_GREEN_WEEKLY = True
_GREEN_WEEKLY = {"due": 0.0, "fails": 0}     # in-memory: the next time to look, and failed sends of this slot
# 📋 2026-12-09 night (user, on the table of what rings: "answer this on telegram buzz with data like winrates and
# emjis so i know"): the list itself as two messages, stocks then coins (tg_roster.green_list_card): every bell on
# the list with its ringing windows, a light and the live record on each. Sent once for the list as it stands (the
# mark is a row in the signals stream tg_roster.LIST_STREAM whose tier is tg_roster.green_list_tag(), so a restart
# sends nothing and a deploy that changes the list sends the new one). Asked whether it should also come under every
# weekly check he chose "Yes: now only", so GREEN_LIST_WEEKLY is off (True = the two messages follow each Monday
# check). It rides on TG_GREEN_ONLY: with the green list off there is no list to send.
GREEN_LIST_WEEKLY = False
_GREEN_LIST = {"done": False, "fails": 0}    # in-memory: this list is out (or given up after three failed sends)
# ➕ 2026-12-11 (user: "if the silent time stamps and no trade increases 70% and above it should be added to the
# telegram … it should have yellow if it falls under 70% this for every stream"): the 70% rule (tg_roster.AUTO_ADD).
# One look a cycle (_green_auto_tick): a silent window whose own record since the stop rule reads 70% or more won
# joins the list (one row in the signals stream tg_roster.AUTO_STREAM, which the list's gate reads), and the phone
# gets one ➕ message naming every window that joined since the last such message (the mark is a row in
# tg_roster.AUTO_TOLD, so a restart between the two never loses the message). Nothing leaves the list here.
TG_GREEN_AUTO = True
_GREEN_AUTO = {"fails": 0}                   # in-memory: failed sends of the ➕ message now due
# 💥 the strong trigger on a tokenized stock: a bell of its own since 2026-12-09 (it is on his list: longs 01–05,
# 05–09, 13–17 PKT · shorts 09–13). It had none: the 💥 TRIGGER bell was muted on 17 Sep. It rings when the desk
# opens the tok:trig_strong seat, so the bell and the record are the same trades. Coins: no bell.
TG_TRIG_STRONG_STOCK = True
# 💥🔮 the strong trigger with Kronos agreeing: a bell since the night of 2026-12-09 on his word ("add strong trigger x
# kronos bell for stocks and deploy and also for coins"), after the stream table since the stop change showed its
# desk tier (trig_strong_kr, records only since 17 Aug, stocks since 16 Oct) at stocks 88% / +0.36R (56) and coins 78% / +0.12R (221).
# One switch a class. It rings when the desk opens the trig_strong_kr seat, every hour (on the green list for the
# whole day, both sides); a stock fire that rings here does not also ring the plain 💥 stock bell.
TG_TRIG_KR_STOCK = True
TG_TRIG_KR_COIN = True
STAR_LEG2_REC = "stars with one in the 6h before 69% / +0.37R (16, thin) vs 54% / +0.10R (556) without"
STAR_CONFIRM_REC = "gated stars with one in the 6h before 65% / +0.43R (55) vs 57% / +0.07R (51) without"
ROSTER_TS = 1794872916    # the roster cut-over (17 Nov 2026): 🏦 TP1 pings for bells rung before it bridge from the old streams for 48h


DEMO_INSTANT = True      # 🎮 2026-11-18: the demo takes a seat as the desk opens it. False = end of the cycle only


def _demo_light(src, symbol, side, ts):
    """🚦 GEN 23: the window light the demo reads before a seat or an add (demo_account.try_open's light_fn): the
    cell the bell prints after "⏩ after the stop change", for this stream, class, side and the fire's PKT window."""
    return tg_roster.demo_light(src, symbol, side, ts)


def _demo_lamp(src, symbol, side, ts):
    """🚥 2026-12-11 (user: "on demo trading it should show the emoji with every opened trade … and also add the
    moji of green red signal"): the light and record of a seat's own cell on the list, stamped on the seat as it
    opens (demo_account.try_open's lamp_fn) and shown on the Demo page. Display only: it opens and refuses nothing."""
    return tg_roster.demo_lamp(src, symbol, side, ts)


def _demo_list(src, symbol, side, ts):
    """📋 GEN 25 (user 2026-12-10: "can we change the demo seats to the same as we have for telegram"): the green
    list's word on a fire, read by the demo before a seat or an add (demo_account.try_open's list_fn): the same
    class, side and PKT window that ring on the phone."""
    return tg_roster.demo_green(src, symbol, side, ts)


def _demo_instant(feed):
    """🎮 The demo's seat, taken the moment the desk opens the stock seat it is fed from (shadow_trader.DEMO_HOOK).
    User 2026-11-18: "it didnt picked signals from 01-05 elitte confirmed entry … though they were good signals".
    The demo used to look at its feed once, at the end of the worker's cycle, minutes after the signal; a seat
    whose price had by then run more than a quarter of the way to TP1 was refused (demo_account.ZONE_MAX), so
    the fast signals were the ones it missed. Same rules as the cycle's own pass (try_open: the clock book, one
    seat a name, stream adds, the 10x guard, heat, collateral). Not in a WINDOW_PICK window (13–17): there the
    seats are picked by win rate at the end of the cycle. Never inside the cycle's own demo block (lock_mine).
    Any error leaves the seat to the cycle's pass."""
    try:
        if not DEMO_INSTANT or demo_account.lock_mine():
            return
        if not demo_account.lock(timeout=3.0):
            return
        try:
            # read the clock only once the book is ours: the one-minute walk pins demo_account's clock while it runs
            if demo_account.pkt_window4() in demo_account.WINDOW_PICK:
                return
            # 🎮 GEN 23: never before the cut-over. load() gives a blank new-generation book for an old file, and
            # saving it here would overwrite the old ledger before the cycle has closed and archived its seats.
            if demo_account.cutover_pending():
                return
            _st_i = demo_account.load()
            _rk_i = demo_account.rank_candidates({str(feed.get("src")): [dict(feed)]}, {})
            _op_i, _rt_i = demo_account.try_open(_st_i, _rk_i, binance_client.get_ticker_price,
                                                 light_fn=_demo_light, list_fn=_demo_list, lamp_fn=_demo_lamp)
            _ad_i = list(demo_account.STREAM_ADDS)
            demo_account.save(_st_i)
            for _p_i in _op_i:
                print(f"[demo] 🎮 seat taken at the signal: {_p_i.get('base')} {_p_i.get('side')} via "
                      f"{_p_i.get('src')} at {_p_i.get('entry')}", flush=True)
            for _a_i in _ad_i:
                print(f"[demo] ➕ margin added at the signal: {_a_i.get('base')} {_a_i.get('side')} "
                      f"({_a_i.get('why')})", flush=True)
        finally:
            demo_account.unlock()
    except Exception as _di_exc:
        print("  demo instant seat error:", _di_exc, flush=True)


shadow_trader.DEMO_HOOK = _demo_instant


def _tp1_touch(symbol, long_side, tp1, since, now=None) -> tuple:
    """⏱ When TP1 first printed after a bell that rang at `since` -> (unix time, placed?). The 🏦 TP1 HIT watch walks
    the 1h candles that open after the bell, so it can see a print up to an hour late; this walks the 5m candles that
    opened at or after the bell and returns the close of the first one whose high / low reached TP1 (good to about
    five minutes), never later than now. placed? is False when that time is only a ceiling: the frame does not reach
    back to the bell, no candle in it printed TP1, or the fetch failed (then the time is now). The ping says 'under'
    for a ceiling. Never raises. User 2026-12-14: "for tp hit on telegram also mention what time it took to reach
    the tp that will be great. deploy that only"."""
    now = time.time() if now is None else float(now)
    try:
        since, tp1 = float(since), float(tp1)
        n = int((now - since) // 300) + 3
        if since > 0 and tp1 > 0 and now > since and n <= 1000:
            df = binance_client.get_klines(symbol, "5m", limit=max(n, 12))
            hi, lo, idx = df["high"].to_numpy(), df["low"].to_numpy(), df.index
            covered = len(df) > 0 and idx[0].timestamp() <= since + 300.0
            for i in range(len(df)):
                t0 = idx[i].timestamp()
                if t0 < since:
                    continue
                if (hi[i] >= tp1) if long_side else (lo[i] <= tp1):
                    return min(now, t0 + 300.0), bool(covered)
    except Exception:
        pass
    return now, False


def _rule_card(text, sig, key=None):
    """🛡 the entry bell's text with its SL swapped to the stop rule's (coins 4h, stocks 15m) and the 🛡 line added
    (tg_roster.rule_card on stop_rule.for_signal). The signal and its gate keep the plan stop. On any miss the
    text comes back unchanged. User 2026-11-17: "we are changing the rule of stops to 4h rule not the ones we have
    today … to our telegram notificaion streams"."""
    try:
        _rs_c = stop_rule.for_signal(sig.get("symbol"), sig.get("side"), sig.get("entry"), sig.get("stop"))
        text = tg_roster.rule_card(text, sig, _rs_c, key, time.time())
    except Exception as _rc_exc:
        print("  stop rule card error:", _rc_exc, flush=True)
    # ⏪⏩ 2026-11-23 (user: "can we have before the stop loss rule change and after the rule change and the red
    # green yellow buttons accordingly" · "dont remove other layers"): every entry bell ends with its own record
    # before and after the stop rule, by side, each with its light. Nothing else on the card is touched.
    try:
        text = tg_roster.with_record(text, sig, key, time.time())
    except Exception as _ba_exc:
        print("  before/after block error:", _ba_exc, flush=True)
    return text


def _tg_rang(key, sig):
    """📱 One row in the rang-bell log (signals stream tg_roster.BELL) for an entry bell the phone actually heard.
    The 🏦 TP1 HIT ping and the 🚦 gatekeeper's burst read follow this log. Never raises."""
    try:
        store.record_signal(tg_roster.BELL, tg_roster.bell_row(key, sig))
    except Exception as _rang_exc:
        print("  tg_bell record error:", _rang_exc, flush=True)


def _green(key, symbol, side, now=None, rang=None) -> bool:
    """🟢 The green list's word on one entry bell (see TG_GREEN_ONLY): True when the bell may ring. Called last at a
    send site, after the bell's own switch, so the log line names only bells the list itself kept off the phone.
    An error reading the list keeps the bell silent: he asked for the listed windows only. `rang` is for a bell that
    follows another (the stock dip bell): whether the bell it follows rang on the phone."""
    if not TG_GREEN_ONLY:
        return True
    try:
        ok, why = tg_roster.green_ok(key, symbol, side, now, rang=rang)
    except Exception as _gr_exc:
        ok, why = False, f"green list error: {_gr_exc}"
    if not ok:
        print(f"  [green] {key} {symbol} {side} not sent: {why}", flush=True)
        try:    # 📮 2026-12-10: the send log on the Bells page says why a bell stayed off the phone
            tg.log_event("silent", f"{tg_roster.LABEL.get(str(key), str(key))} — "
                                   f"{str(symbol or '').replace('USDT', '')} {str(side or '').upper()}", why)
        except Exception:
            pass
    return bool(ok)


def _green_weekly(now) -> bool:
    """🗓 The weekly green list check (see TG_GREEN_WEEKLY): one message a week, at the first cycle at or after the
    slot (Monday 09:00 PKT). A row in the signals stream tg_roster.CHECK_STREAM marks the slot as sent, so a restart
    or a deploy never sends it twice; a failed send is tried again at the next cycle, three times at most for one
    slot. True when a message went out. Never raises."""
    try:
        now = float(now)
        if not TG_GREEN_WEEKLY or now < _GREEN_WEEKLY["due"]:
            return False
        slot = tg_roster.check_slot(now)
        last = store.recent_by_stream(tg_roster.CHECK_STREAM, 1)
        if last and float(last[0].get("ts") or 0) >= slot:
            _GREEN_WEEKLY.update(due=slot + 7 * 86400, fails=0)       # this week's is out: look again at the next slot
            return False
        ok, msg = tg.send(tg_roster.green_check(now))
        print(f"  [green] weekly check sent={ok}" + ("" if ok else f" ({msg})"), flush=True)
        if ok:
            store.record_signal(tg_roster.CHECK_STREAM, {"tier": "weekly", "slot": slot, "bar": tg_roster.GREEN_BAR}, ts=now)
            _GREEN_WEEKLY.update(due=slot + 7 * 86400, fails=0)
            if GREEN_LIST_WEEKLY and TG_GREEN_ONLY and _green_list_send(now):     # 📋 the list under the check
                store.record_signal(tg_roster.LIST_STREAM, {"tier": tg_roster.green_list_tag(), "why": "weekly"}, ts=now)
                _GREEN_LIST.update(done=True, fails=0)
            return True
        _GREEN_WEEKLY["fails"] += 1
        if _GREEN_WEEKLY["fails"] >= 3:                               # give this slot up, in memory only
            _GREEN_WEEKLY.update(due=slot + 7 * 86400, fails=0)
        return False
    except Exception as _gw_exc:
        print("  weekly green check error:", _gw_exc, flush=True)
        return False


def _green_auto_tick(now) -> int:
    """➕ The 70% rule, one look a cycle (see TG_GREEN_AUTO): write every window tg_roster.green_auto_scan finds to
    the ledger, then send one ➕ message for the windows that joined since the last one that reached the phone. A
    failed send is tried again at the next cycle, three times, then given up (the 📋 list and the Monday check still
    show the window, and it rings either way). -> how many windows joined in this look. Never raises."""
    try:
        if not (TG_GREEN_ONLY and TG_GREEN_AUTO and tg_roster.AUTO_ADD):
            return 0
        _ga_now = float(now)
        _ga_found = tg_roster.green_auto_scan(_ga_now)
        for _ga_cls, _ga_sd, _ga_key, _ga_w, _ga_c in _ga_found:
            _ga_rec = f"{tg_roster.bar_light(_ga_c)} {tg_roster._rec(_ga_c)}"
            store.record_signal(tg_roster.AUTO_STREAM, {"tier": f"{_ga_cls}|{_ga_sd}|{_ga_key}|{_ga_w}", "side": _ga_sd,
                                                         "rec": _ga_rec, "win": round(float(_ga_c[0]), 1),
                                                         "r": round(float(_ga_c[1]), 3), "n": int(_ga_c[2])}, ts=_ga_now)
            print(f"  [green] ➕ joined: {tg_roster.green_auto_label(_ga_cls, _ga_sd, _ga_key, _ga_w)} {_ga_rec}", flush=True)
        if _ga_found:
            tg_roster._AUTO_CACHE.clear()
        _ga_last = store.recent_by_stream(tg_roster.AUTO_TOLD, 1)
        _ga_told = float(_ga_last[0].get("ts") or 0) if _ga_last else 0.0
        _ga_due = sorted((_v[0], _k, _v[1]) for _k, _v in tg_roster.green_added().items() if _v[0] > _ga_told)
        if _ga_due:
            _ga_ok, _ga_msg = tg.send(tg_roster.green_auto_card(
                [(_k[0], _k[1], _k[2], _k[3], _r) for _, _k, _r in _ga_due], _ga_now))
            print(f"  [green] ➕ message ({len(_ga_due)} window(s)) sent={_ga_ok}" + ("" if _ga_ok else f" ({_ga_msg})"), flush=True)
            if _ga_ok:
                store.record_signal(tg_roster.AUTO_TOLD, {"tier": "told", "n": len(_ga_due)}, ts=max(_ga_now, _ga_due[-1][0]))
                _GREEN_AUTO["fails"] = 0
            else:
                _GREEN_AUTO["fails"] += 1
                if _GREEN_AUTO["fails"] >= 3:
                    store.record_signal(tg_roster.AUTO_TOLD, {"tier": "gave-up", "n": len(_ga_due)}, ts=max(_ga_now, _ga_due[-1][0]))
                    _GREEN_AUTO["fails"] = 0
        return len(_ga_found)
    except Exception as _ga_exc:
        print("  green 70% rule error:", _ga_exc, flush=True)
        return 0


def _green_list_send(now) -> bool:
    """📋 Send the list messages (tg_roster.green_list_card: stocks, then coins). True when every part went out.
    Never raises."""
    try:
        parts = tg_roster.green_list_card(float(now))
        sent = bool(parts)
        for _gl_part in parts:
            ok, msg = tg.send(_gl_part)
            print(f"  [green] list message sent={ok}" + ("" if ok else f" ({msg})"), flush=True)
            if not ok:                      # the coins never go without the stocks before them
                return False
        return sent
    except Exception as _gl_exc:
        print("  green list send error:", _gl_exc, flush=True)
        return False


def _green_list_once(now) -> bool:
    """📋 The list as it stands, once (see GREEN_LIST_WEEKLY): at the first cycle where the last row of the signals
    stream tg_roster.LIST_STREAM does not carry the list's own tag. A restart finds the row and sends nothing; a
    deploy that changes the list has a new tag and sends the new list. A failed send is tried again at the next
    cycle, three times at most. True when the messages went out. Never raises."""
    try:
        if not TG_GREEN_ONLY or _GREEN_LIST["done"]:
            return False
        tag = tg_roster.green_list_tag()
        last = store.recent_by_stream(tg_roster.LIST_STREAM, 1)        # the list last sent: is it this one?
        if last and str(last[0].get("tier")) == tag:
            _GREEN_LIST.update(done=True, fails=0)
            return False
        if _green_list_send(now):
            store.record_signal(tg_roster.LIST_STREAM, {"tier": tag, "why": "the list as it stands"}, ts=float(now))
            _GREEN_LIST.update(done=True, fails=0)
            return True
        _GREEN_LIST["fails"] += 1
        if _GREEN_LIST["fails"] >= 3:                                 # give it up until the next restart
            _GREEN_LIST["done"] = True
        return False
    except Exception as _glo_exc:
        print("  green list once error:", _glo_exc, flush=True)
        return False


def _rev_dip_rang(w) -> bool:
    """💎⚡🔻 Did the conviction revival this dip follows ring on the phone? The watch carries the worker's own stamp
    ("rang", set when the revival's bell went out or stayed silent). A watch armed before the stamp existed (the
    evening of 2026-12-09) has none: the rang-bell log knows (a conv_revival row on this name and side within 15
    minutes of the revival). Never raises; unknown = did not ring."""
    try:
        if w.get("rang") is not None:
            return bool(w["rang"])
        t0 = float(w["armed_at"])
        return any(str(r.get("tier")) == "conv_revival" and str(r.get("symbol")) == str(w["symbol"])
                   and str(r.get("side") or "").upper() == str(w["side"]).upper() and abs(float(r.get("ts") or 0) - t0) <= 900
                   for r in store.recent_by_stream(tg_roster.BELL, 400))
    except Exception as _rdr_exc:
        print("  revival dip rang-read error:", _rdr_exc, flush=True)
        return False


def _rev_dip_arm(sig, now, rang=None) -> bool:
    """💎⚡🔻 Start the dip watch for one conviction revival (see REV_DIP_ON). sig = the go_revived record: the GO
    price in "entry", the plan's stop, TP1. Stocks only, never a star's revival. A newer revival on the same name
    and side replaces the older watch. `rang` = whether the revival's own bell went out on the phone: under the
    green list the dip bell rings only under a revival that rang (user 2026-12-09). Never raises."""
    try:
        sym, side = sig.get("symbol"), str(sig.get("side") or "").upper()
        if not REV_DIP_ON or sig.get("star") or side not in ("LONG", "SHORT") or not tg_roster.is_stock(sym):
            return False
        buzz, stop, tp1 = float(sig["entry"]), float(sig["stop"]), float(sig["tp1"])
        lng = side == "LONG"
        if not ((stop < buzz < tp1) if lng else (stop > buzz > tp1)):
            return False
        _REV_DIP_WATCH[:] = [w for w in _REV_DIP_WATCH if not (w.get("symbol") == sym and w.get("side") == side)]
        _REV_DIP_WATCH.append({
            "symbol": sym, "base": sig.get("base") or str(sym).replace("USDT", ""), "side": side,
            "buzz": buzz, "stop": stop, "tp1": tp1, "tp2": sig.get("tp2"), "go": str(sig.get("tier") or ""),
            "level": buzz - (1 if lng else -1) * REV_DIP_FRAC * abs(buzz - stop), "armed_at": float(now)})
        if rang is not None:
            _REV_DIP_WATCH[-1]["rang"] = bool(rang)
        return True
    except Exception as _rda_exc:
        print("  revival dip arm error:", _rda_exc, flush=True)
        return False


def _rev_dip_tick(live_fn, now) -> int:
    """💎⚡🔻 One look at every watched stock revival (called once a cycle). The watch ends, with no bell, when 24
    hours have passed, when price is at or past TP1 (it ran without the dip) or at or through the stop. When price
    is at or past the dip level: the entry is recorded (signals stream revival_dip), the desk opens tok:revival_dip
    at the live price with the revival's stop and TP1, and the bell of that side rings if its switch is on.
    Returns the number of bells sent. Never raises."""
    sent = 0
    for w in list(_REV_DIP_WATCH):
        try:
            if float(now) - float(w["armed_at"]) > REV_DIP_WAIT_S:
                _REV_DIP_WATCH.remove(w)
                continue
            px = float(live_fn(w["symbol"]) or 0)
            if px <= 0:
                continue
            lng = w["side"] == "LONG"
            stop, tp1, level = float(w["stop"]), float(w["tp1"]), float(w["level"])
            if ((px >= tp1) if lng else (px <= tp1)) or ((px <= stop) if lng else (px >= stop)):
                _REV_DIP_WATCH.remove(w)
                print(f"  [revival-dip] {w['base']} {w['side']} watch ended at {px:g}: "
                      + ("TP1 without the dip" if ((px >= tp1) if lng else (px <= tp1)) else "through the stop"), flush=True)
                continue
            if not ((px <= level) if lng else (px >= level)):
                continue
            _REV_DIP_WATCH.remove(w)                     # one dip bell a revival
            sig = {"symbol": w["symbol"], "base": w["base"], "side": w["side"], "entry": px, "stop": stop, "tp1": tp1,
                   "tp2": w.get("tp2"), "tier": w.get("go") or "", "buzz": w["buzz"], "level": level,
                   "buzz_at": w["armed_at"]}
            store.record_signal("revival_dip", sig)
            shadow_trader.open_from_signal("revival_dip", sig, px)
            bell = "muted (its switch is off)"
            if not (TG_REVIVAL_DIP_LONG if lng else TG_REVIVAL_DIP_SHORT) or _bstock_quiet(w["symbol"]):
                pass
            elif not _green("revival_dip", w["symbol"], w["side"], float(now),
                            rang=_rev_dip_rang(w) if TG_GREEN_ONLY else True):
                # 🟢 2026-12-09 evening (user: "ring under any revival that rang"): the dip bell follows its
                # revival's bell. In the morning's build it waited for its own window to be at the bar instead.
                bell = "muted (its revival did not ring: the green list)"
            else:
                ok, msg = tg.send(_rule_card(tg_roster.revival_dip_card(w, px, float(now)), sig, "revival_dip"))
                bell = "sent" if ok else f"failed: {msg}"
                if ok:
                    _tg_rang("revival_dip", sig)
                    sent += 1
            print(f"  [revival-dip] {w['base']} {w['side']} at {px:g} (the revival rang at {float(w['buzz']):g}, "
                  f"level {level:g}) bell={bell}", flush=True)
        except Exception as _rdt_exc:
            print("  revival dip watch error:", _rdt_exc, flush=True)
    return sent


def _star_marks(p, stock=False):
    """⭐ What is already on the coin when the star fires (user 2026-11-17: "second leg already on the coin … yes add
    this that is important"): a 🔥 second leg and / or a 💎✅ confirmed entry on the same coin + side in the 6 hours
    before. A mark, never a gate. The records are coin-measured, so a stock card prints the mark without them."""
    out = []
    try:
        sym, sd, now = p.get("symbol"), (p.get("side") or "").upper(), time.time()
        what = "stock" if stock else "coin"
        t = store.last_between("second_leg", sym, sd, now - 6 * 3600, now + 60)
        if t:
            out.append(f"🔥 *SECOND LEG already on the {what}* ({rung_stats.pkt_hm(t)} PKT)"
                       + ("" if stock else f" · {STAR_LEG2_REC}"))
        t = store.last_between("elite_confirm", sym, sd, now - 6 * 3600, now + 60)
        if t:
            out.append(f"💎✅ *CONFIRMED ENTRY already on the {what}* ({rung_stats.pkt_hm(t)} PKT)"
                       + ("" if stock else f" · {STAR_CONFIRM_REC}"))
    except Exception:
        pass
    return "\n".join(out)
STAR_PAIR_KINDS = ("startrig", "startn", "starv2")
STAR_PAIR_FRESH = 2.5 * 3600    # a star record stays pairable this long (the trigger / APEX V2 arrive ~47 min after it)
STAR_PAIR_BEFORE = 2 * 3600     # partner fired up to 2h before the star …
STAR_PAIR_AFTER = 2 * 3600      # … or up to 2h after it
PAIR_PARTNER = {"star": "prime", "conv": "prime", "trigkr": "prime", "leg2": "prime",
                "startrig": "trig_strong", "startn": "takenow", "starv2": "apex_v2"}
APEX_ONE_REC = ("APEX V2 with a 👑 ONE TRADE pick 48% / +0.45R (29) vs without "
                "46% / -0.08R (69) · desk 22 Sep → 14 Oct · replay core 68% / "
                "+0.39R (19) vs 58% / +0.12R (332) · thin")
PRIME_PAIR_BEFORE, PRIME_PAIR_AFTER = 2 * 3600, 30 * 60
PRIME_PAIR_FRESH = 35 * 60       # an elite record pairs only while this fresh
STAR_PRIME_BANDS = ("40-54", "55-64", "75-84", "85+")   # user: "just not 65 to 74"
CONV_PRIME_BANDS = ("40-54", "55-64", "65-74", "75-84")  # user 10-14: "40-54, 55-64, 65-74" · 10-24: "open 75 84 band as well" (85+ stays silent: 50% / −0.06R (10))
STAR_PRIME_REC = {
    "window": "desk 09 Sep → 28 Sep", "all": "76% / +0.48R (33)",
    "alone": "57% / +0.15R (171)", "40-54": "92% / +0.58R (12)",
    "55-64": "67% / +0.50R (6)", "65-74": "50% / +0.26R (4)",
    "75-84": "100% / +0.87R (3)", "85+": "62% / +0.26R (8)",
    "LONG": "73% / +0.44R (22)", "SHORT": "82% / +0.55R (11)"}
CONV_PRIME_REC = {
    "window": "desk 01 Sep → 28 Sep", "all": "60% / +0.28R (85)",
    "alone": "41% / +0.06R (750)", "40-54": "60% / +0.32R (35)",
    "55-64": "62% / +0.32R (21)", "65-74": "67% / +0.70R (6)",
    "75-84": "62% / +0.19R (13)", "85+": "50% / −0.06R (10)",
    "LONG": "61% / +0.22R (46)", "SHORT": "59% / +0.36R (39)"}
TRIGKR_PRIME_REC = {
    "window": "desk 01 Sep → 28 Sep", "all": "83% / +0.37R (23)",
    "alone": "70% / +0.05R (77)", "LONG": "86% / +0.48R (7)",
    "SHORT": "81% / +0.32R (16)"}
LEG2_PRIME_REC = {
    "window": "desk 01 Sep → 28 Sep", "all": "73% / +0.47R (37)",
    "alone": "51% / +0.10R (358)", "LONG": "65% / +0.36R (23)",
    "SHORT": "86% / +0.64R (14)"}
# PKT-window lights on the two pair bells deployed 2026-10-11 ONLY (user: the
# ⭐🥇 / 💎🥇 pair bells stay exactly as they were — "nothing we change with what
# we had previous from today"). Desk 01 Sep → 28 Sep: 🟢 5+ trades, win >= 50%
# and avg >= +0.10R · 🔴 5+ trades, avg <= 0 · 🟡 thin / flat. Labels only.
PAIR_WINDOWS = {
    "trigkr": {"05–09": ("🟢", "86% / +0.30R (7)"), "09–13": ("🟢", "83% / +0.36R (6)"),
               "13–17": ("🟡", "0% / -0.09R (1)"), "17–21": ("🟢", "83% / +0.52R (6)"),
               "21–01": ("🟡", "100% / +0.33R (1)"), "01–05": ("🟡", "100% / +0.43R (2)")},
    "leg2": {"05–09": ("🟢", "78% / +0.61R (9)"), "09–13": ("🟡", "50% / -0.10R (4)"),
             "13–17": ("🟢", "100% / +1.31R (5)"), "17–21": ("🟢", "89% / +0.72R (9)"),
             "21–01": ("🔴", "33% / -0.39R (6)"), "01–05": ("🟡", "75% / +0.34R (4)")}}
# per-kind re-fire key, hours per coin+side (user 2026-10-12: STAR × PRIME and
# ELITE × PRIME "change this time to 1h per coin"; the two 10-11 pairs keep 3h).
PAIR_KEY_H = {"star": 1.0, "conv": 1.0, "trigkr": 3.0, "leg2": 3.0}
PAIR_KINDS = {
    "star": dict(tier="star_prime", rec=STAR_PRIME_REC, head="⭐🥇 *STAR × PRIME",
                 who="⭐ star fire", alone="star", tag="⭐🥇", bands=True),
    "conv": dict(tier="conv_prime", rec=CONV_PRIME_REC, head="💎🥇 *ELITE × PRIME",
                 who="💎 elite conviction fire", alone="elite", tag="💎🥇", bands=True),
    "trigkr": dict(tier="trigkr_prime", rec=TRIGKR_PRIME_REC,
                   head="💥🔮🥇 *TRIG × KR × PRIME", who="💥🔮 TRIG × KR break",
                   alone="TRIG × KR", tag="💥🔮🥇", bands=False),
    "leg2": dict(tier="leg2_prime", rec=LEG2_PRIME_REC,
                 head="🔥🥇 *SECOND LEG × PRIME", who="🔥 second-leg fire",
                 alone="second leg", tag="🔥🥇", bands=False),
    # ⭐🤝 2026-11-07 — the three star pairs as their own cards (user). Records: desk ledger
    # 9 Sep → 4 Nov, entered at the second fire (the one you can take) and the star seat held.
    "startrig": dict(tier="star_trig", rec=None, head="⭐💥 *STAR × STRONG TRIGGER",
                     who="💥 strong trigger", alone="star", tag="⭐💥", bands=False),
    "startn": dict(tier="star_takenow", rec=None, head="⭐✅🔥 *STAR × TAKE NOW HOT",
                   who="✅🔥 TAKE NOW HOT", alone="star", tag="⭐✅🔥", bands=False),
    "starv2": dict(tier="star_apexv2", rec=None, head="⭐🏆² *STAR × APEX V2",
                   who="🏆² APEX V2", alone="star", tag="⭐🏆²", bands=False)}
PAIR_FIRST = {"star": "⭐ star", "conv": "💎 elite", "trigkr": "💥🔮 break", "leg2": "🔥 second leg",
              "startrig": "⭐ star", "startn": "⭐ star", "starv2": "⭐ star"}
PAIR_SECOND = {"star": "🥇 PRIME", "conv": "🥇 PRIME", "trigkr": "🥇 PRIME", "leg2": "🥇 PRIME",
               "startrig": "💥 trigger", "startn": "✅🔥 TAKE NOW HOT", "starv2": "🏆² APEX V2"}
PAIR_LINE = {   # the pair record, one line, entered at the second fire unless said otherwise
    "star": "62% / +0.29R entered (92) · star seat +0.29R vs +0.10R without · 9 Sep → 4 Nov",
    "conv": "57% / +0.20R held (176) vs +0.09R without · 1 Sep → 4 Nov",
    "trigkr": "83% / +0.37R (23) Sep desk — thin",
    "leg2": "73% / +0.47R (37) Sep desk — thin",
    "startrig": "71% / +0.18R entered (77) · star seat +0.33R vs +0.10R without · both halves · 9 Sep → 4 Nov",
    "startn": "65% / +0.39R entered (31) · Sep only, the stream restarted 6 Nov — thin",
    "starv2": "83% / +0.75R entered (12) · both halves — thin"}


# 🕐 2026-11-08: the window stamp each pair card carries (tg_cells table per kind; None = none)
PAIR_STAMP = {"star": "star_prime", "startrig": "star_trig", "startn": "star_takenow",
              "starv2": "star_apexv2", "conv": "conv_prime", "leg2": "leg2_prime", "trigkr": None}


def _pair_partner_ts(kind, sym, side, ts):
    """The partner fire's ts for a pair kind, or None. PRIME kinds keep their
    2h-before → 30-min-after window; the star pairs look 2h either side
    (the trigger / APEX V2 arrive ~47 min after the star on median)."""
    stream = PAIR_PARTNER.get(kind, "prime")
    if kind in STAR_PAIR_KINDS:
        lo, hi = ts - STAR_PAIR_BEFORE, ts + STAR_PAIR_AFTER
    else:
        lo, hi = ts - PRIME_PAIR_BEFORE, ts + PRIME_PAIR_AFTER
    return store.last_between(stream, sym, side, lo, hi, hot_only=(kind == "startn"))


def _fmt_pair_card(kind, sig, px, now, partner_ts=None):
    """The pair bell, concise (user 2026-11-07): header with TAKE · the two fires
    in time order · the plan · the pair record and the forward ledger."""
    kd = PAIR_KINDS[kind]
    side = (sig.get("side") or "").upper()
    head = f"{kd['head']} — {sig['base']} {side} · TAKE · {rung_stats.pkt_hm(now)} PKT*"
    t_first = float(sig.get("elite_ts") or now)
    if partner_ts:
        a, b = ((PAIR_FIRST[kind], t_first), (PAIR_SECOND[kind], float(partner_ts)))
        if b[1] < a[1]:
            a, b = b, a
        seq = f"{a[0]} {rung_stats.pkt_hm(a[1])} → {b[0]} {rung_stats.pkt_hm(b[1])} ({abs(b[1] - a[1]) / 60:.0f} min)"
    else:
        seq = f"{PAIR_FIRST[kind]} {rung_stats.pkt_hm(t_first)} · {PAIR_SECOND[kind]} on the same coin + side"
    t2 = f" · TP2 `{float(sig['tp2']):g}`" if sig.get("tp2") else ""
    cf = sig.get("conf")
    plan = (f"entry `{float(sig['entry']):g}` · live `{float(px):g}` · SL `{float(sig['stop']):g}` · "
            f"TP1 `{float(sig['tp1']):g}`{t2}" + (f" · conf {cf}" if cf is not None else ""))
    band = _conf_band(cf)
    rec = kd.get("rec")
    band_bit = f" · band {band} {rec.get(band, '—')}" if (kd.get("bands") and rec and band) else ""
    try:
        fwd = rung_stats.rec(rung_stats.tier_rec(kd["tier"], None, now))
    except Exception:
        fwd = "record unavailable"
    lines = [head, seq, plan, f"pair {PAIR_LINE[kind]}{band_bit} · forward {fwd}"]
    _tbl = PAIR_STAMP.get(kind)
    if _tbl:   # 🕐 2026-11-08: the pair's own record in this window (side-keyed where measured)
        lines.append(tg_cells.stamp(_tbl, side, now))
    _tn = tg_cells.tok_note(sig.get("symbol"), kd["tier"])   # 🏦 2026-11-10: tokenized names, their own record
    if _tn:
        lines.append(_tn.strip("\n"))
    _mn = tg_cells.gate_note(kd["tier"], side, symbol=sig.get("symbol"))   # 🚦 2026-11-13 gatekeeper line
    if _mn:
        lines.append(_mn.strip("\n"))
    return "\n".join(lines)


def _conf_band(conf):
    """'40-54' / '55-64' / '65-74' / '75-84' / '85+' — None when unreadable."""
    try:
        c = float(conf)
    except (TypeError, ValueError):
        return None
    if not 0 <= c <= 100:
        return None
    return ("40-54" if c < 55 else "55-64" if c < 65 else "65-74" if c < 75
            else "75-84" if c < 85 else "85+")


def _fmt_prime_pair(kind, sig, px, now):
    """The pair bell: action word, the two fires, the plan, the pair record
    with its window, this band's cell, the side's cell, the forward ledger."""
    kd = PAIR_KINDS[kind]
    rec, tier = kd["rec"], kd["tier"]
    band = _conf_band(sig.get("conf"))
    side = (sig.get("side") or "").upper()
    head = (kd["head"]
            + f" — {sig['base']} {side} · TAKE · {rung_stats.pkt_hm(now)} PKT*")
    who = kd["who"]
    l2 = (f"{who} + 🥇 PRIME on the same coin and side (PRIME within 2h "
          f"before → 30 min after the fire)")
    t2 = f" · TP2 `{float(sig['tp2']):g}`" if sig.get("tp2") else ""
    cf = sig.get("conf")
    plan = (f"entry `{float(sig['entry']):g}` · live `{float(px):g}` · SL "
            f"`{float(sig['stop']):g}` · TP1 `{float(sig['tp1']):g}`{t2} · "
            f"🎯 conf {cf if cf is not None else '?'} ({band or '?'} band)")
    band_cell = (f"this band {rec.get(band or '', '—')}" if kd["bands"]
                 else "every band rings; the desk splits the record by band")
    l4 = (f"pair record ({rec['window']}): {rec['all']} vs "
          f"{kd['alone']} alone {rec['alone']} · {band_cell} · "
          f"{side.lower()}s {rec.get(side, '—')}")
    lw = None
    if kind in PAIR_WINDOWS:   # 💥🔮🥇 / 🔥🥇 only; ⭐🥇 / 💎🥇 print as before
        _win = buzz_clock.window_of(rung_stats.pkt_hour(now))
        _lt, _wrec = PAIR_WINDOWS[kind].get(_win, ("🟡", "no read"))
        lw = (f"window: {_lt} {_win} PKT — this pair here {_wrec} · "
              f"{rec['window']} · 🟢 5+ trades earning · 🔴 5+ trades losing · 🟡 thin or flat")
    try:
        fwd = rung_stats.rec(rung_stats.tier_rec(tier, None, now))
    except Exception:
        fwd = "record unavailable"
    l5 = (f"forward ledger ({kd['tag']} pair): {fwd} · "
          f"{rung_stats.stamp_now(now)}")
    l6 = (("_one regime (September) behind the pair record — the forward ledger "
           "per band decides; bands outside your list record silently._")
          if kd["bands"] else
          ("_one regime (September) and a thin count behind the pair record — "
           "every band rings; the desk ledger split by band decides._"))
    return "\n".join([x for x in (head, l2, plan, lw, l4, l5, l6) if x])


_HYGIENE_DONE = False     # 🧹 the ledger sweep runs once per process
_FEED_DIAG = {"t": 0.0, "hist": []}   # 🩺 feed diagnostic: last log time + the last 48 hourly rows


def cycle() -> None:
    global _HYGIENE_DONE
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    try:   # 🕐 2026-11-18: the demo's one-minute watcher, started once (launch.py loops cycle(), never main())
        if demo_watch.start():
            print("🕐 demo watch: TP1 / stop checks every 5 minutes started", flush=True)
    except Exception as _dw_exc:
        print("  demo watch start error:", _dw_exc, flush=True)
    # 🧹 LEDGER HYGIENE (2026-11-05, floor 0.3% 2026-11-06): void the
    # thin-stop rows so no tier's Decision Desk light rides on -717R (or
    # +65R) of accounting noise. HERE, on the first cycle — not in main():
    # Render runs launch.py, which loops cycle() and never enters main(),
    # so the 45ce814 deploy restarted the worker without ever sweeping.
    if not _HYGIENE_DONE:
        _HYGIENE_DONE = True
        try:
            _vd = store.shadow_void_degenerate()
            print(f"🧹 ledger hygiene: voided {_vd['voided']} thin-stop rows "
                  f"(stop <{store.MIN_RISK_FRAC:.1%} of entry) "
                  f"({_vd['net_r_voided']:+.1f}R) · {_vd['void_total']} VOID "
                  f"in all ({_vd['void_net_r']:+.1f}R)", flush=True)
        except Exception as _vd_exc:
            print("ledger hygiene error:", _vd_exc, flush=True)
        # 🏦 2026-11-11 split records (user: tokenized results "should not impact the current
        # results for the streams"): relabel every tokenized desk row to its tok:<tier> tier,
        # once per process, idempotent. New tokenized seats open there already.
        try:
            if getattr(config, "BSTOCK_SPLIT_TIERS", False):
                _tk_n = store.shadow_split_tokenized(sorted(getattr(config, "TOKENIZED_STOCKS", ())))
                print(f"🏦 tokenized split: {_tk_n} desk rows moved to tok:<tier> tiers", flush=True)
        except Exception as _tk_exc:
            print("tokenized split error:", _tk_exc, flush=True)
    # 📈 2026-11-14 the long-term research workbook rebuilds itself once a day (user: "yes add the
    # daily automatic rebuild on the render"). maybe_rebuild() returns at once: when today's copy is
    # due (20 minutes after the 00:00 UTC close, never in the first 15 minutes after a start) it
    # builds in its own thread and writes to <STATE_DIR>/longterm. It reads public price data only,
    # touches no bell, tier, seat or plan level, and LONGTERM_REBUILD=0 switches it off.
    # 🔔 phone-side bell switches (user 2026-11-17): a flip made on the Telegram Bells page sets the
    # worker's own TG_* flag here, at the start of the cycle; nothing else about a bell changes.
    try:
        import tg_switches
        _tgsw = tg_switches.apply(sys.modules[__name__])
        if _tgsw:
            print("🔔 bell switches applied:", _tgsw, flush=True)
    except Exception as _tgsw_exc:
        print("bell switch hook error:", _tgsw_exc, flush=True)
    try:
        import longterm_build
        longterm_build.maybe_rebuild()
    except Exception as _lt_exc:
        print("long-term rebuild hook error:", _lt_exc, flush=True)
    # ⚠️ 2026-11-13 the market read for the bells (user: "marked against the market"): BTC's
    # last COMPLETED daily close vs its 50-day average, refreshed every cycle. A LONG fire bell
    # sent while BTC sits below it carries one ⚠️ line (tg_cells.market_note). Never a mute.
    try:
        _bd50 = binance_client.get_klines("BTCUSDT", "1d", limit=60)
        tg_cells.set_btc_regime(_bd50["close"].to_numpy(float)[:-1])
    except Exception as _mk_exc:
        print("market read error:", _mk_exc, flush=True)
    # 📡 CHANNEL DESK (user 2026-11-05 "yes lets do it"): outside Telegram
    # signal channels → own demo books v2/v3 + 🚦 light. Own state, own
    # switch (channel_desk.TG_CHANNEL_DESK); never raises, never touches
    # GEN 18 or any desk tier.
    try:
        _cd = channel_desk.tick()
        if _cd.get("ingested") or _cd.get("events"):
            print(f"📡 channel desk: {_cd}", flush=True)
    except Exception as _cd_exc:
        print("channel desk error:", _cd_exc, flush=True)
    # scan_n 60 -> 100 (user 2026-08-06: "30 coins is far less, it
    # should be 100") — every stream downstream (elite, fast30, PRIME,
    # 💯, ignition, takenow) now hunts the full top-100 by volume.
    # WORKER_SCAN_N env overrides if the Render cycle ever overruns.
    r = scan_core.scan_all(
        scan_n=int(getattr(config, "WORKER_SCAN_N", 100)),
        min_conv=MIN_CONV)
    # 🩺 FEED DIAGNOSTIC (2026-11-17, read-only): which Binance feed answered this process.
    # One log line after the first scan and then once an hour, and the same numbers in
    # <STATE_DIR>/.feed_status.json so the admin panel and the next state backup carry them.
    # It reads counters only: no request, no bell, no tier, no decision.
    if time.time() - _FEED_DIAG["t"] >= 3600:
        _FEED_DIAG["t"] = time.time()
        try:
            import json as _fd_json
            import os as _fd_os      # NOT _os: cycle() uses _os as a loop variable further down, which makes it a local here
            _fd = binance_client.feed_status()
            print("🩺 feed: " + binance_client.feed_line(_fd), flush=True)
            _FEED_DIAG["hist"].append(
                {k: _fd.get(k) for k in ("perp_symbols", "fut_ok", "fut_fail",
                                         "kl_perp", "kl_spot", "kl_bybit")}
                | {"ts": round(time.time())})
            del _FEED_DIAG["hist"][:-48]
            _fd_p = str(config.state_path(".feed_status.json"))
            with open(_fd_p + ".tmp", "w", encoding="utf-8") as _fd_f:
                _fd_json.dump({"ts": time.time(), "worker": _fd,
                               "hourly": _FEED_DIAG["hist"]}, _fd_f)
            _fd_os.replace(_fd_p + ".tmp", _fd_p)
        except Exception as _fd_exc:
            print("feed diagnostic error:", _fd_exc, flush=True)
    sst1, takenow = r["sst1"], r["takenow"]
    apex = r.get("apex", [])
    lb_all = r.get("leaderboard", [])
    lb = [p for p in lb_all if float(p.get("score") or 0) >= LB_MIN]
    regime = (r.get("regime") or {}).get("regime", "?")

    # 🌱 freshness — first fire in 72h (excluding the current <2h sighting
    # streak), computed from the brain's own 24/7 memory BEFORE storing.
    # Validated cell (backtest_fresh2, 40 coins): FRESH+HOT = 74.1% / 1.5R.
    # Descriptive only — alerts stay the locked four streams.
    _now = time.time()
    for p in takenow:
        try:
            p["fresh"] = not store.seen_between(
                "takenow", p["symbol"], p["side"],
                _now - 72 * 3600, _now - 2 * 3600)
        except Exception:
            p["fresh"] = False

    # 🌙 LunarCrush social capture (user-approved 2026-07-11): ONE API call
    # per cycle; galaxy score / alt rank / sentiment ride along inside each
    # stored signal's extra JSON so the desk can validate later whether
    # social predicts wins. Data capture ONLY — no gating, no alert change.
    _lc_rows: list = []
    try:
        _lc_rows = lunarcrush.coin_list()
        _lc_map = lunarcrush.top_coins(_lc_rows)
    except Exception:
        _lc_map = {}
    if _lc_map:
        for _sigs in (apex, sst1, takenow, lb_all, r.get("elite", []),
                      r.get("early_strong", []), r.get("trend", [])):
            for p in _sigs:
                _s = _lc_map.get(str(p.get("base", "")).upper())
                if _s:
                    p["social"] = _s
    # market-wide social mood — one line in the daily reports
    _mood_line = ""
    try:
        _mood = lunarcrush.crypto_social(_lc_rows) if _lc_rows else None
        if _mood:
            _g = (f" · galaxy {_mood['galaxy']:.0f}"
                  if _mood.get("galaxy") else "")
            _mood_line = (f"🌙 social: {_mood['mood']} "
                          f"(sentiment {_mood['sentiment']:.0f}{_g})")
    except Exception:
        pass
    # ⚠️ Polymarket event radar (free public API, cached 30 min): binary
    # macro/crypto events resolving within 72h — a heads-up line in the
    # daily reports. Informational only; gates nothing.
    _event_line = ""
    try:
        _event_line = polymarket_events.radar_line(72)
    except Exception:
        pass

    # Store every best-signal this cycle (history for pattern analysis).
    # 🎯 conf stamped at record time (user 2026-08-28: "win rate at
    # confidence 87 and 98") — the score was buzz-only before, so no
    # historical slice exists; from today every apex/best/elite
    # record carries it in `extra` for exact slicing.
    for p in apex:
        try:
            p["conf"] = best_board.confidence(p.get("symbol"),
                                              p.get("side"))
        except Exception:
            pass
        store.record_signal("apex", p)
    # 🏆² APEX V2 — its own decision desk (user 2026-09-22: "a v2,
    # separate, nothing changes on the current system... backtest,
    # validate, own decision desk"). CERTIFIED by the 13-agent replay
    # study (wf_6559bb2d, 3,482 fires, both assassins):
    #   ENTRY = tier STRONG + score 90-94 + 1h ATR-heat < 75 —
    #   59.0%/+0.136R n=346 (interior heat<70: 62.3%/+0.209R);
    #   kill-list at scale: score>=95 30%/-0.40R · MAX -0.22R ·
    #   x4 -0.15R · the old n=25 heat/score lead cell was noise.
    # 🏆💎 BELL since 2026-09-29 (user: "keep the desk ladder for apex
    # v2 ... and we should have a telegram notification for it") — one
    # buzz per desk record (same 2h coin+side key), plan + ladder +
    # measured numbers; still NO money. The 60m RIDE/LAG verdict (LIVE 59.2%/+0.326R vs LAG
    # 38.4%/-0.236R, corrected p=0.0002) stamps via the ignition
    # watch as stream apexv2_1h; the certified CONFIRM state (a
    # trig_strong fire on the same coin+side within 90min AFTER the
    # v2 fire = the 76.5%/+0.484R hold class vs silent 41.9%/-0.19R)
    # stamps as apex_v2_trig from the trigger fire site.
    # 🔔 2026-11-23 the cycle's bell counter starts HERE. It used to be created further down (after this loop),
    # so the 🏆🔻 APEX V2 SHORT bell's own `n_alerts += 1` raised right after the bell was sent: the bell reached
    # the phone but was never written to the rang-bell log (30 short fires, 0 rows, 17 → 23 Nov), so it got no
    # TP1 HIT ping, the gatekeeper never counted it and the 1H verdict had no thread to reply in.
    n_alerts = 0
    for _av2 in apex:
        try:
            if (_av2.get("tier") or "").upper() != "STRONG":
                continue
            _sc2 = float(_av2.get("score") or 0)
            if not 90 <= _sc2 < 95:
                continue
            if not (_av2.get("entry") and _av2.get("stop")
                    and _av2.get("tp1")):
                continue
            _sym2 = _av2["symbol"]
            _sd2 = (_av2.get("side") or "").upper()
            if not store.should_alert(f"apexv2:{_sym2}:{_sd2}",
                                      2 * 3600):
                continue        # one record per coin+side per 2h
            _ht2 = _atr_heat(binance_client.get_klines(
                _sym2, "1h", limit=160))
            if _ht2 is None or _ht2 >= 75:
                continue
            _sig2 = {"symbol": _sym2,
                     "base": _av2.get("base")
                     or _sym2.replace("USDT", ""),
                     "side": _sd2, "entry": _av2["entry"],
                     "stop": _av2["stop"], "tp1": _av2["tp1"],
                     "tp2": _av2.get("tp2"), "tier": "STRONG",
                     "score": _sc2, "heat": _ht2}
            # 🏆💎 GATED read (user 2026-11-01): stamped on every record; only a
            # pass opens the gated tier and rings. The ungated tier below is
            # untouched — the two ledgers are the comparison he asked for.
            try:
                _gok2, _grd2 = _apex_v2_gate(_sig2, time.time())
            except Exception:
                _gok2, _grd2 = False, "read unavailable"
            _sig2["gate"] = "pass" if _gok2 else "muted"
            _sig2["gate_read"] = _grd2
            store.record_signal("apex_v2", _sig2)
            _px2 = None
            try:
                _px2 = binance_client.get_ticker_price(_sym2)
            except Exception:
                pass
            shadow_trader.open_from_signal("apex_v2", _sig2, _px2)
            _ego_add(dict(_sig2), fam="apexv2")
            # 🏆🔻 APEX V2 SHORTS bell (user 2026-11-17: "Yes that will be great"): every APEX V2 short fire
            # on a coin, gated or not, with the gate's read on one line and the market side in the header.
            # Longs do not ring. A thread anchor: the 1H verdict replies under it.
            _srang2 = False
            # 🏆🔺 2026-11-23 (user: "APEX V2 Shorts and Longs both"): a long fire rings too, on its own switch
            # and its own bell key, with the same card (tg_roster.apex_v2_card reads the side from the signal).
            _v2key = "apex_v2_short" if _sd2 == "SHORT" else "apex_v2_long"
            if ((TG_APEX_V2_SHORT if _sd2 == "SHORT" else (TG_APEX_V2_LONG and _sd2 == "LONG"))
                    and tg_roster.class_ok(_v2key, _sym2) and not _bstock_quiet(_sym2)
                    and _green(_v2key, _sym2, _sd2)):   # 🟢 2026-12-09: on the green list since that night, coins: shorts 01–05 / 09–13 / 17–21 / 21–01 · longs 21–01
                try:
                    _oks2, _ms2, _ids2 = tg.send_thread(_rule_card(
                        tg_roster.apex_v2_card(_sig2, _px2, _grd2, _gok2, time.time())
                        + _kr_note(_sig2), _sig2, _v2key))
                    n_alerts += 1 if _oks2 else 0
                    _srang2 = bool(_oks2)
                    if _oks2:
                        _tg_rang(_v2key, _sig2)
                        for _ewb2 in _EGO_WATCH:
                            if (_ewb2["symbol"] == _sym2 and _ewb2["side"] == _sd2
                                    and _ewb2.get("fam") == "apexv2"):
                                _ewb2["buzzed"] = True
                                _ewb2["gated"] = bool(_gok2)
                                _ewb2["tg_ids"] = _ids2
                    print(f"  [{_v2key}] {_sig2['base']} gate={'pass' if _gok2 else 'muted'} "
                          f"bell={'sent' if _oks2 else 'failed: ' + str(_ms2)}", flush=True)
                except Exception as _sb_exc:
                    print(f"  {_v2key} bell error:", _sb_exc, flush=True)
            if _gok2:
                try:
                    store.record_signal("apex_v2_gated", _sig2)
                    shadow_trader.open_from_signal("apex_v2_gated", _sig2, _px2)
                    # 🎮 GEN 20 seat feed: the gated fire's own plan, flat 10x
                    _DEMO_V2G.append(dict(_sig2, src="apex_v2_gated",
                                          score=float(_sig2.get("score") or 90),
                                          burst=0.0, fired_at=time.time()))
                    del _DEMO_V2G[:-12]
                except Exception as _g2_exc:
                    print("  apexv2 gated tier error:", _g2_exc, flush=True)
                _gb2 = "off"
                if (TG_APEX_V2_GATED and not _srang2 and not _bstock_quiet(_sym2)   # never two bells for one fire
                        and _green("apex_v2_gated", _sym2, _sd2)):   # 🟢 2026-12-09
                    try:
                        _okg, _mg2, _idg2 = tg.send_thread(
                            _fmt_apex_v2_gated(_sig2, _px2, _grd2, time.time())
                            + _kr_note(_sig2))
                        n_alerts += 1 if _okg else 0
                        _gb2 = "sent" if _okg else f"failed: {_mg2}"
                        if _okg:   # the 1H VERDICT answers in this thread
                            for _ewb2 in _EGO_WATCH:
                                if (_ewb2["symbol"] == _sym2 and _ewb2["side"] == _sd2
                                        and _ewb2.get("fam") == "apexv2"):
                                    _ewb2["buzzed"] = True
                                    _ewb2["gated"] = True
                                    _ewb2["tg_ids"] = _idg2
                    except Exception as _gb_exc:
                        _gb2 = f"error: {_gb_exc}"
                print(f"  [apexv2-gated] {_sig2['base']} {_sd2} bell={_gb2}", flush=True)
            if not _bstock_quiet(_sym2):
                try:
                    _rv2 = next((x for x in shadow_trader.tier_records()
                                 if x.get("tier") == "apex_v2"), None)
                    # 🏆💎 APEX V2 bell BACK (user 2026-10-06: "have you
                    # closed apex v2 from telegram as well? bring it
                    # back") — the 2026-10-05 APEX mute covers the plain
                    # APEX stack bell only; V2 rings as before.
                    # 📵 muted 2026-10-14 (user: "remove or mute: Apex v2"; forward
                    # 47% / +0.07R over 98). Records / tier / board continue.
                    # Revert: _MUTE_RULES -> tg.send.
                    _MUTE_RULES(_fmt_apex_v2(_sig2, _px2, _rv2)
                                + _kr_note(_sig2))
                except Exception as _v2b_exc:
                    print("  apexv2 bell error:", _v2b_exc, flush=True)
            print(f"[apexv2] 🏆² {_sig2['base']} {_sd2} score "
                  f"{_sc2:.0f} heat {_ht2}", flush=True)
        except Exception as _v2_exc:
            print("  apexv2 error:", _v2_exc, flush=True)
    for p in sst1:
        store.record_signal("sst1", p)
    for p in takenow:
        store.record_signal("takenow", p)
    for p in lb_all:
        store.record_signal("leaderboard", p)
    for p in r.get("elite", []):
        store.record_signal("elite", p)
    # ⚡ EARLY MOVERS (STRONG + TAKE_NOW + HOT) — board-only stream
    # (user 2026-07-05): stored + displayed, never alerted.
    for p in r.get("early_strong", []):
        store.record_signal("early_strong", p)
    # 🌊 TREND RIDER — the money core (user-approved 2026-07-08)
    for p in r.get("trend", []):
        store.record_signal("trend", p)

    # 🎯 TP2 RIDES (user 2026-07-05, ADA case): after a best-signal's TP1 is
    # hit, keep tracking it while momentum stays intact (trend + hot) so the
    # runner to TP2 stays visible. Board-only; never alerted.
    try:
        _rc: dict = {}
        for _stream in ("apex", "takenow", "early_strong"):
            for row in store.recent_by_stream(_stream, 20):
                ts0 = float(row.get("ts") or 0)
                if _now - ts0 > 48 * 3600:
                    continue
                k = (row.get("symbol"), row.get("side"))
                if k not in _rc:      # rows come newest-first
                    _rc[k] = row
        rides = scan_core.tp2_rides(list(_rc.values()), max_checks=10)
        for p in rides:
            store.record_signal("tp2ride", p)
    except Exception as exc:
        rides = []
        print("  tp2ride error:", exc, flush=True)

    # Alert policy (user 2026-07-05) — EXACTLY five streams, essential-grade
    # only. One buzz per setup, richest label wins:
    #   1. 🏆 APEX
    #   2. 🌟 EARLY ELITE — ELITE MAX/HIGH + 2+ lanes + TAKE_NOW + HOT
    #   3. 🌱 FRESH — first fire 72h + TAKE_NOW + HOT
    #   4. ✅🔥 TAKE NOW + HOT (the rest)
    #   5. 🚀 EARLY MOVER big-hit — STRONG + TAKE_NOW + HOT + early lanes
    #      (validated: 22% reach 2R+, 65% win — the VANRY-hunter subset only)
    # REMOVED: Leaderboard alerts (heads-up tier, ~33-45% forward — weakest
    # link; still stored + shown in-app). SST1 standalone removed earlier.
    # (n_alerts is created above the APEX V2 loop since 2026-11-23, so that loop's bells are counted too)

    # 🟢 DESK AUTO-GATE (user 2026-07-25: "skip the ones that aren't
    # good"): each stream buzzes only while its own desk tier is GREEN.
    # Degraded tiers silence themselves; re-proven tiers speak again.
    # Fail-open when the desk is unreadable. IGNITION is exempt (the
    # user wants it while unproven, by explicit call).
    try:
        _greens_alert = {rec["tier"] for rec in
                         shadow_trader.tier_records() if rec.get("green")}
    except Exception:
        _greens_alert = None

    def _push(items, key_prefix, fmt, conf_gated=True, min_conf=None,
              tier=None, max_conf=None, cooldown=None):
        # ⏲ per-stream re-buzz window (user 2026-09-19): None ->
        # the global COOLDOWN (6h). Dedup only — volume stays
        # uncapped.
        nonlocal n_alerts
        # 📵 ROSTER-9 (2026-09-10): _push streams allowed to speak
        # are ONLY apex / moon / prime — best, one trade, early
        # lanes, ignition, true signal etc. record + desk as always
        # but stay off the phone. Revert: delete this gate.
        # (user roster 2026-09-13: apex + prime dropped from the
        # phone — records/boards/desk continue.)
        # (user 2026-09-13 later, "bring back": 🏆 APEX ×4/×5 conf>=70
        # · 🥇 PRIME conf>=55 · 💎 BEST OF THE BEST with its 🎯 conf
        # chip — all three back on the phone, gates as they were.)
        # 📵 2026-10-14: 🌙 moonshot off the phone too (user: "remove or mute:
        # moonshot"; last 14 days 40% / -0.18R over 47). Revert: (("moon",) if …
        if key_prefix not in (() if TG_RULES else
                              ("moon", "em", "emrest",
                               "apex", "prime")):
            # 📵 TG RULES 2026-10-05: 🏆 APEX, 🥇 PRIME, ⭐🚀 PRIME ENTRY
            # (em) and ⚡ EARLY MOVERS (emrest) off the phone on the
            # user's row list; records, boards, desk tiers and demo
            # feeds untouched. Revert: TG_RULES = False.
            # ("best" left the roster 2026-10-05: user replaced the
            #  BEST OF THE BEST bell with HOT ARRIVAL. Revert: add
            #  "best" back to the tuple above.)
            return
        for p in items:
            if (tier is not None and _greens_alert is not None
                    and tier not in _greens_alert):
                continue          # tier's live record not green — silent
            # 🏦 B-stock buzz gate — one shared rule (_bstock_quiet):
            # buzzes ON since 2026-08-17 (BSTOCK_BUZZ); money stays
            # gated separately in demo_account until validation.
            if _bstock_quiet(p.get("symbol")):
                continue
            # 🎯 confidence floor (user 2026-07-14): buzz only stacked
            # max-confidence setups; everything else stays board-only.
            # min_conf overrides the floor per stream (user 2026-07-18:
            # FRESH buzzes regardless of stacking — pass min_conf=0).
            if conf_gated:
                _cf = best_board.confidence(p.get("symbol"),
                                            p.get("side"))
                p["_conf"] = _cf
                _floor = ALERT_CONF_MIN if min_conf is None else min_conf
                if _cf < _floor:
                    continue
                # 📵 ROSTER-9 conf CEILING (moonshot 55-64 only —
                # the measured 75%/+0.933R cell)
                if max_conf is not None and _cf > max_conf:
                    continue
            if store.should_alert(f"{key_prefix}:{p['symbol']}:{p['side']}",
                                  cooldown or COOLDOWN):
                _msg = fmt(p)
                # 🤝🌡 conf rebuild chips (2026-09-04, display-only)
                _chips = _pair_chips(p.get("symbol"), p.get("side"))
                if p.get("_conf") is not None and "\n" in _msg:
                    _msg = _msg.replace(
                        "\n", f" · 🎯 conf {p['_conf']}/100"
                              f"{_chips}\n", 1)
                elif _chips and "\n" in _msg:
                    _msg = _msg.replace("\n", f"{_chips}\n", 1)
                ok, msg = tg.send(_msg)
                n_alerts += 1 if ok else 0
                if not ok:
                    print("  tg:", msg, flush=True)

    def _push_elite(items):
        """💎 buzzes on a 2h re-fire clock for BOTH MAX and HIGH
        (user 2026-08-23 final call: "max/high or it have reconfirm
        elite entry" — top-confidence signals should tell; the 6h
        silence is out). One shared key per (coin, side), so a
        re-fire never double-buzzes; a card quietly persisting
        re-buzzes at most every 2h.
        📵 BUZZ DIET (user 2026-08-29, amended same day: "we can go
        with 55"): elite conv buzzes need 🎯 conf >= 55 (between the
        1-vote 48% and 2-vote 74% bands — the user's chosen line;
        65 was the measured cliff). The 💎✅ confirmed re-entry buzz
        stays UNGATED but SHOWS its conf, both by explicit call.
        Revert: delete the _cf9 gate below."""
        nonlocal n_alerts
        for _pmx in items:
            try:
                if _bstock_quiet(_pmx.get("symbol")):
                    continue
                _cf9 = _pmx.get("conf")
                if _cf9 is None:
                    try:
                        _cf9 = best_board.confidence(
                            _pmx.get("symbol"), _pmx.get("side"))
                    except Exception:
                        _cf9 = None
                # 🧹 CONF SANITY CLAMP (2026-09-17): the 0917 backup
                # showed star/elite records carrying garbage conf
                # (5.5e12, 9.3e11, 4010.88 …) inherited from the
                # card's own conf field — poisoning every conf-band
                # panel that reads them. Confidence is 0-100 by
                # definition; anything else is treated as unknown.
                try:
                    if _cf9 is not None and not 0 <= float(_cf9) <= 100:
                        _cf9 = None
                except (TypeError, ValueError):
                    _cf9 = None
                # 📵 ELITE GATE — FINAL (user 2026-08-31 revert:
                # "elite conviction fires approved unapproved with
                # high and max with confidence score set to 40 and
                # above, also add edge to it"). Back to the original
                # design — EVERY MAX/HIGH fire speaks, approved or
                # not (the PORTAL lesson), with a conf FLOOR at 40
                # rather than a filter: an elite-only card scores
                # exactly 40 (W_ELITE_WATCH 0.75), so this admits the
                # whole stream and only blocks a card that somehow
                # scores beneath its own board weight. The edge-45
                # experiment is withdrawn — its 45-over-65 advantage
                # vanished in the recent half (53.1 vs 53.3), so it
                # was never both-halves validated. Both scores now
                # ride the buzz as INFORMATION: 🎯 conf (board
                # agreement) + ⚡ edge (candle heat). The validated
                # discriminator stays the 🚀 approval chip (65.5% vs
                # 48.5%). Revert: change the 40 below.
                # 💎⭐ STAR DETECTION FIRST (user 2026-09-13: "elite
                # star can be separate, it should fire on its own").
                # Measured profile (.elite_star_check): 🚀 approved +
                # HIGH + score<85 + burst<85 + TP1 within 1.2R =
                # 65.3% / +1.123R n=49, all thirds green. The star
                # is its OWN stream now: it skips the elite buzz
                # gates entirely (conf floor, kronos-agree, approved
                # — approval is already inside its profile), carries
                # its own alert key, and always records to the
                # elite_star desk tier + the GEN 12 demo seat.
                # (Bug this fixes: the 2026-09-13 kronos gate was
                # silently suppressing star buzzes AND starving the
                # demo's #1 seat.)
                _star9 = False
                try:
                    _e9s = float(_pmx.get("entry") or 0)
                    _s9s = float(_pmx.get("stop") or 0)
                    _t9s = float(_pmx.get("tp1") or 0)
                    _rr9 = None
                    if _e9s and _s9s and _t9s:
                        _rr9 = (abs(_t9s - _e9s)
                                / max(1e-12, abs(_e9s - _s9s)))
                    _b9v = _pmx.get("burst_live", _pmx.get("burst"))
                    _b9v = float(_b9v) if _b9v is not None else 999.0
                    _star9 = (bool(_pmx.get("appr"))
                              and str(_pmx.get("tier") or ""
                                      ).upper() == "HIGH"
                              and float(_pmx.get("score") or 0) < 85
                              and _b9v < 85
                              and _rr9 is not None and _rr9 < 1.2)
                except Exception:
                    _star9 = False
                # 💎🏆 A-GRADE READ (user 2026-10-04): seated on Top
                # Conviction + conf>=65 + LONG + TP1 within 1.6R. Like
                # the star it is its own stream: it skips the plain
                # gates (its conf is >=65 by definition, so only the
                # unapproved-needs-kronos gate is bypassed), carries
                # its own alert key and LEADS the buzz with its banner.
                # Desk records for elite_agrade / elite_seated65 are
                # taken in the ✳️ desk tier loop from the FULL elite
                # list, not here (buzz and ledger stay independent).
                _seat9 = _seat_of(_pmx.get("symbol"), _pmx.get("side"))
                _grade9 = _elite_grade(_pmx, _cf9, _seat9)
                _ag9 = _grade9 == "A"
                if not (_star9 or _ag9):
                    # ── the PLAIN elite buzz gates (stars exempt) ──
                    if _cf9 is not None and _cf9 < 40:
                        continue
                    # 📵 THE 55-64 BAND IS MUTED (user 2026-09-17:
                    # "mute the 55-64 conf band from the buzz, rest
                    # stays as it is"). The system-wide cursed band:
                    # elite lifetime -0.338R (n=100), negative even
                    # in the revival week (-0.193R n=17), 0-for-3 on
                    # the star, the losing half of the trigger.
                    # Records/desk/boards continue; 40-54 and 65+
                    # stay audible. Revert: delete this gate.
                    if _cf9 is not None and 55 <= _cf9 < 65:
                        continue
                    # 🔮 KRONOS GATE — UNAPPROVED ONLY (user
                    # 2026-09-13 night, two messages: "uncapped
                    # approved high and max, even kronos conflicts,
                    # buzz all of them" + the immediate refinement
                    # "elite conviction unapproved only when kronos
                    # agree"). FINAL LAW: 🚀 APPROVED fires buzz
                    # UNCONDITIONALLY at conf>=40 — agree, conflict,
                    # flat or no-read alike; an UNAPPROVED fire
                    # needs the cached forecast pointing its way
                    # (solo unapproved runs 48.5% — kronos agreement
                    # is its entry ticket). Chips unchanged.
                    # Revert to all-buzz: delete this gate.
                    if not _pmx.get("appr") and not _kr_cache_agree(
                            _pmx.get("symbol"), _pmx.get("side")):
                        continue
                _key9 = ("elitestar" if _star9
                         else "eliteagrade" if _ag9 else "eliteconv")
                if store.should_alert(
                        f"{_key9}:{_pmx['symbol']}:{_pmx['side']}",
                        int(1.0 * 3600)):   # 1h (user 2026-10-06; 1.5h since 09-19)
                    _msg9 = _fmt_elite_conv(_pmx)
                    # 🎯 board-conf + ⚡ edge-conf side by side on
                    # elite only (user 2026-08-31). Two different
                    # measures: board = how many boards agree,
                    # edge = how hot this coin's own candles are.
                    # Edge on elite peaks at 45 (hump, not ladder) —
                    # the tag says so rather than implying higher is
                    # better. Neither gates anything here.
                    _eg9 = _pmx.get("edge_conf")
                    _cbits = []
                    if _cf9 is not None:
                        _cbits.append(f"🎯 conf {_cf9}/100")
                    _ht9 = _pmx.get("heat")
                    if _ht9 is not None:
                        _cbits.append(f"🌡 heat {_ht9}")
                    if _eg9 is not None:
                        _etag = (" sweet spot" if _eg9 == 45
                                 else " hot — may be late"
                                 if _eg9 >= 85 else "")
                        _cbits.append(f"⚡ edge {_eg9}/100{_etag}")
                    # 🔮 KR-BACKED chip + the 💎🔮 cell headline
                    # (user 2026-09-12, from the Kronos×conf map):
                    # backing = KR-STRONG/TRIG×KR fire same coin+side
                    # within 45 min (kr_approved excluded — red).
                    _krb9 = False
                    try:
                        _krb9 = _kr_recent(_pmx.get("symbol"),
                                           _pmx.get("side"))
                    except Exception:
                        _krb9 = False
                    if _krb9:
                        _cbits.append("🔮 KR-backed")
                    if _cbits and "\n" in _msg9:
                        _msg9 = _msg9.replace(
                            "\n", " · " + " · ".join(_cbits) + "\n", 1)
                    if (_krb9 and _cf9 is not None
                            and 40 <= _cf9 < 55):
                        _msg9 = (
                            "💎🔮 *ELITE × KRONOS — the rider "
                            "cell*\n"
                            "_quiet elite + kronos wind: this exact "
                            "shape measured +1.141R/trade (n=21) — "
                            "28% win, the winners ride 3-10R. Few "
                            "hit, hits are huge — size for that._\n"
                            + _msg9)
                    # ⭐ STAR HEADLINE BACK (user 2026-09-18: "⭐
                    # headline back at qualification, single
                    # message, honest numbers"): a star-profile fire
                    # leads its ONE elite buzz with the banner — no
                    # second bell, no double buzz — and quotes the
                    # FORWARD ledger, never the old backtest halo
                    # (65%/+1.12R was claimed; the live record is
                    # what it is). Numbers as of 2026-09-18; the ⭐
                    # board carries the live figure.
                    if _star9:
                        _msg9 = (
                            "⭐ *ELITE STAR — qualifies now*\n"
                            "_the measured winner profile (approved "
                            "· HIGH · calm burst · TP1 <1.2R). "
                            "Forward ledger: ~57% / +9.4R net over "
                            "56 closed — regime-dependent: when its "
                            "fires ignite it runs 72-82%, silent "
                            "ones are the losers. The ⏱ 1H verdict "
                            "follows this buzz._\n" + _msg9)
                    # 💎🏆 A-GRADE BANNER leads everything (user
                    # 2026-10-04) — single buzz, no double bell.
                    if _ag9:
                        try:
                            _msg9 = _agrade_banner(
                                _seat9, _cf9, _plan_rr(_pmx),
                                head=(rung_stats.agrade_head(
                                    _pmx, time.time())
                                      if TG_RULES else None),
                                nxt=((rung_stats.next_line(time.time())
                                      + "\n"
                                      + rung_stats.stamp_now(time.time()))
                                     if TG_RULES else "")) + _msg9
                        except Exception:
                            pass
                    # 🕐 BUZZ CLOCK (user 2026-10-01: "add the times ...
                    # if it's a long buzz a tagline below accordingly,
                    # if short its own tagline — elite conviction and
                    # elite star only for now"): this stream's live
                    # desk record for THIS direction in THIS 4h PKT
                    # window, refreshed every 30 min. Label, not gate.
                    try:
                        _ck9 = buzz_clock.tagline(
                            "elite_star" if _star9 else "elite_conv",
                            _pmx.get("side"))
                        if _ck9:
                            _msg9 = _msg9 + "\n" + _ck9
                    except Exception:
                        pass
                    _ids9 = None
                    _gate9 = (True, "")
                    _w1317 = False      # 🕐 set in the star send branch below
                    _stk9 = tg_roster.is_stock(_pmx.get("symbol"))   # 🏦 roster 2026-11-17
                    if TG_RULES and (_star9 or _ag9):
                        # 🧵 TG RULES (user 2026-10-05): the rung-1 bells
                        # are thread anchors — the ⏱ verdict / ⭐⚡ GO /
                        # ❄️ freeze answer INSIDE this message. A star
                        # fire is re-set in the action format (TAKE /
                        # TAKE HALF label by PKT hour — never a gate);
                        # the A-GRADE keeps its banner + plan block.
                        if _star9:
                            try:
                                try:   # 🎯 bank zone (user 2026-10-24)
                                    _bank9 = bank_zone.compute(
                                        _pmx.get("entry"), _pmx.get("stop"),
                                        _pmx.get("tp1"), _pmx.get("side"),
                                        _sr_levels(_pmx.get("symbol"), _pmx.get("side")))
                                except Exception:
                                    _bank9 = None
                                try:   # 🤝 the partner read (2026-11-07): fires on this coin+side in the last 2h
                                    _pt9 = store.streams_between(
                                        _pmx.get("symbol"), _pmx.get("side"),
                                        time.time() - 2 * 3600, time.time() + 60)
                                    _partners9 = tuple(k for k in ("takenow", "trig_strong", "prime")
                                                       if k in _pt9 and (k != "takenow" or _pt9[k]))
                                    _sizedown9 = "one_trade" in _pt9
                                except Exception:
                                    _partners9, _sizedown9 = (), False
                                try:   # 🕐 the window stamp's light sets the size word (🟢 full · 🟡 half · 🔴 small)
                                    # 🚦 2026-11-13: the header's size word is the gatekeeper's (market side ·
                                    # stream trust · burst); the old clock-light word is the fallback
                                    _cl9 = tg_cells.light_of("elite_star", _pmx.get("side"), time.time())
                                    _size9 = {"🟢": "full", "🟡": "half", "🔴": "small"}.get(_cl9)
                                    if tg_cells.GATEKEEPER:
                                        _size9 = tg_cells.gate("elite_star", _pmx.get("side"),
                                                               symbol=_pmx.get("symbol"))["size"]
                                except Exception:
                                    _size9 = None
                                _msg9 = rung_stats.star_fire(
                                    _pmx, _cf9, time.time(), _cbits,
                                    _kr_note(_pmx), bank=_bank9,
                                    partners=_partners9, size_down=_sizedown9,
                                    size=_size9)
                                if _ag9:
                                    _msg9 = _agrade_banner(
                                        _seat9, _cf9, _plan_rr(_pmx),
                                        head=rung_stats.agrade_head(
                                            _pmx, time.time())) + _msg9
                                if _stk9:
                                    # 🏦 roster 2026-11-17: a star on a tokenized stock is its own card with
                                    # stock numbers only (the coin card built above is not sent for it)
                                    _skc9 = tg_roster.stock_star_card(
                                        _pmx, _cf9, time.time(), partners=_partners9,
                                        marks=_star_marks(_pmx, True), bank=_bank9)
                                    _krs9 = (_kr_note(_pmx) or "").strip()
                                    _msg9 = _skc9 + (("\n" + _krs9) if _krs9 else "")
                            except Exception as _rs_exc:
                                print("  star fire format error:",
                                      _rs_exc, flush=True)
                        if _star9 and TG_GATES:
                            # 🚦 the four-rule read (user 2026-10-14):
                            # muted stars keep their record / desk /
                            # board; no thread -> no replies.
                            try:
                                _gate9 = _star_gate(_pmx, time.time(),
                                                    _btc_day_pct())
                                if not _stk9:   # 🏦 a stock card keeps to stock numbers; the read is still stamped on its record
                                    _mk9 = _star_marks(_pmx, False)   # 🔥 / 💎✅ already on the coin (2026-11-17)
                                    _msg9 = _msg9.replace(
                                        "\n", "\n" + ((_mk9 + "\n") if _mk9 else "")
                                        + str(_gate9[1]).split(" — ")[0] + "\n"
                                        + tg_cells.stamp("elite_star", _pmx.get("side"), time.time())
                                        + tg_cells.tok_note(_pmx.get("symbol"), "elite_star")   # 🏦 2026-11-10
                                        + tg_cells.gate_note("elite_star", _pmx.get("side"),
                                                             symbol=_pmx.get("symbol"))   # 🚦 2026-11-13 gatekeeper
                                        + "\n", 1)   # 2026-11-08: the read's ticks + the 🕐 window stamp (68 / 60 lights)
                            except Exception as _gt_exc:
                                _gate9 = (True, f"read: error {_gt_exc}")
                        _w1317 = (_star9 and not _stk9 and STAR_UNGATED_1317
                                  and clock_cells.window_of(time.time()) == "13–17")
                        # 📱 roster 2026-11-17: a stock star rings on every fire (TG_STAR_STOCK); a non-star
                        # A-grade fire rings on coins only and has its own switch (TG_AGRADE)
                        _free9 = bool(_star9 and _stk9 and TG_STAR_STOCK)
                        if not _star9 and not (TG_AGRADE and tg_roster.class_ok(
                                "elite_agrade", _pmx.get("symbol"))):
                            ok, _m9, _ids9 = False, "roster: A-grade off or not a coin", None
                            print(f"  [roster] 💎🏆 {_pmx.get('symbol')} {_pmx.get('side')} "
                                  f"A-grade bell not sent ({_m9})", flush=True)
                        elif _star9 and TG_GATES and not _gate9[0] and not _w1317 and not _free9:
                            ok, _m9, _ids9 = False, "gated", None
                            print(f"  [gate] ⭐ {_pmx.get('symbol')} "
                                  f"{_pmx.get('side')} muted: {_gate9[1]}",
                                  flush=True)
                        elif not _green("elite_star" if _star9 else "elite_agrade",
                                        _pmx.get("symbol"), _pmx.get("side")):
                            # 🟢 2026-12-09 the green list: a star rings only in its listed windows (stocks: longs
                            # 21–01 and 09–13 · coins, gated: longs 21–01, shorts 09–13). The 13–17 ungated coin
                            # ring is not on the list. Record, desk seat, board and the gate stamp go on; no thread,
                            # so no replies, exactly as for a star its gate muted.
                            ok, _m9, _ids9 = False, "green list", None
                        else:
                            if _w1317:
                                # 🕐 the ungated window rings with a caution
                                # line first (user 2026-10-17).
                                _msg9 = _msg9.replace(
                                    "\n", "\n" + clock_cells.star_1317_caution(
                                        _pmx.get("side"))
                                    + (" · read PASSED — would have rung anyway"
                                       if (not TG_GATES or _gate9[0]) else
                                       " · read FAILED — ringing ONLY because "
                                       "13–17 PKT is ungated (unmuted star)")
                                    + "\n", 1)
                            _msg9 = _rule_card(_msg9, _pmx, "elite_star" if _star9 else "elite_agrade")   # 🛡 the stop rule
                            ok, _m9, _ids9 = tg.send_thread(_msg9)
                            if ok:
                                _tg_rang("elite_star" if _star9 else "elite_agrade", _pmx)
                        if _star9:
                            # ⭐ remember the fire read for the revived bell
                            # (user 2026-10-18); rides the watch entry.
                            try:
                                _lab9 = ((("1317-" if _w1317 else "")
                                          + ("pass" if _gate9[0] else "muted"))
                                         if TG_GATES else "off")
                                _bits9 = (_gate9[1].split(" — ")[0]
                                          .replace("read: ", "") if TG_GATES else "")
                                _key9 = (_pmx.get("symbol"),
                                         (_pmx.get("side") or "").upper())
                                _STAR_READS[_key9] = {"ts": time.time(),
                                                      "gate": _lab9, "read": _bits9}
                                for _ewb in _EGO_WATCH:
                                    if ((_ewb.get("symbol"), _ewb.get("side")) == _key9
                                            and _ewb.get("fam", "elite") == "elite"
                                            and time.time() - float(_ewb.get("fired_at")
                                                                     or 0) < 2 * 3600):
                                        _ewb["star_gate"], _ewb["star_read"] = _lab9, _bits9
                            except Exception:
                                pass
                    elif TG_RULES:
                        # 📵 plain 💎 conviction OFF the phone — Claude's
                        # call on the user's "your call" (2026-10-05):
                        # the stream is rally-only (-0.12R before the
                        # rally / +0.17R in it / -0.21R replay); its two
                        # measured subsets, ⭐ star and 💎🏆 A-grade, keep
                        # ringing and carry the thread. Records, desk,
                        # boards and 1h stamps all continue. Revert:
                        # TG_RULES = False, or route this branch to tg.send.
                        ok, _m9 = _MUTE_RULES(_msg9)
                    else:
                        ok, _m9 = tg.send(_msg9)
                    n_alerts += 1 if ok else 0
                    # ④ mark the fire BUZZED so the 1H VERDICT bell
                    # covers exactly what the phone heard (user
                    # 2026-09-18: "widen the verdict to every
                    # buzzed fire").
                    if ok:
                        try:
                            for _ewb in _EGO_WATCH:
                                if (_ewb["symbol"] == _pmx.get(
                                        "symbol")
                                        and _ewb["side"] == (
                                            _pmx.get("side") or ""
                                        ).upper()
                                        and _ewb.get("fam", "elite")
                                        == "elite"
                                        # 2026-11-07: only the watch entry of the
                                        # fire that rang — a star bell marks the
                                        # star entry, not the plain conviction
                                        # entry on the same coin (both used to reply
                                        # in the thread: one 💎⚡ GO and one ⭐⚡ GO).
                                        and bool(_ewb.get("star")) == bool(_star9)):
                                    _ewb["buzzed"] = True
                                    if _ids9:
                                        _ewb["tg_ids"] = _ids9
                            # 🧵 thread memory for a watch entry that
                            # is created after this send (star hook).
                            _TG_THREADS[(_pmx.get("symbol"),
                                         (_pmx.get("side") or "")
                                         .upper())] = {
                                "ts": time.time(), "ids": _ids9}
                        except Exception:
                            pass
                    if _star9:
                        try:
                            # 🎮 GEN 17.3 (user 2026-10-14: "embed elite
                            # star on it too with same rules"): the demo
                            # seat follows the four-rule read even when
                            # the phone gates are off.
                            try:
                                _sg9 = (_gate9 if TG_GATES else _star_gate(
                                    _pmx, time.time(), _btc_day_pct()))
                            except Exception as _sg_exc:
                                _sg9 = (False, f"read: error {_sg_exc}")
                            _st_sig = {
                                "symbol": _pmx.get("symbol"),
                                "base": _pmx.get("base")
                                or str(_pmx.get("symbol")
                                       ).replace("USDT", ""),
                                "side": _pmx.get("side"),
                                "entry": _pmx.get("entry"),
                                "stop": _pmx.get("stop"),
                                "tp1": _pmx.get("tp1"),
                                "tp2": _pmx.get("tp2"),
                                "conf": _cf9,
                                "heat": _pmx.get("heat"),
                                "tier": "HIGH",
                                "gate": ((("1317-pass" if _gate9[0] else
                                           "1317-muted") if _w1317 else
                                          ("pass" if _gate9[0] else "muted"))
                                         if TG_GATES else "off"),
                                "gate_read": _gate9[1]}
                            store.record_signal("elite_star",
                                                _st_sig)
                            _st_px = None
                            try:
                                _st_px = binance_client.\
                                    get_ticker_price(
                                        _pmx.get("symbol"))
                            except Exception:
                                _st_px = None
                            shadow_trader.open_from_signal(
                                "elite_star", _st_sig, _st_px)
                            # 🎮 GEN 11 seat feed (user 2026-09-10):
                            # star fires take the demo's top seat.
                            _DEMO_STARS.append(
                                {"symbol": _st_sig["symbol"],
                                 "base": _st_sig["base"],
                                 "side": _st_sig["side"],
                                 "entry": _st_sig["entry"],
                                 "stop": _st_sig["stop"],
                                 "tp1": _st_sig["tp1"],
                                 "tp2": _st_sig.get("tp2"),
                                 "score": float(
                                     _pmx.get("score") or 80),
                                 "conf": _cf9,
                                 # 💪 the star's own STRENGTH read —
                                 # demo_account.lev_for sizes the
                                 # seat 8x vs 6x off this (user
                                 # 2026-09-13). The star profile
                                 # already caps it under 85, so the
                                 # live split is burst 65-85 = 8x,
                                 # under 65 = 6x.
                                 "burst": (_b9v if _b9v < 900
                                           else 0.0),
                                 # GEN 19 sizing inputs (shorts' heat rule, 17–21 BTC rule)
                                 "heat": _pmx.get("heat"),
                                 "btc_day": _btc_day_pct(),
                                 "src": "elite_star",
                                 # GEN 17.3: seat only on a passed read
                                 "seat": bool(_sg9[0]),
                                 "gate_read": _sg9[1],
                                 "fired_at": time.time()})
                            del _DEMO_STARS[:-12]
                            _ego_add(dict(_st_sig,
                                          appr=True), star=True)
                        except Exception as _st_exc:
                            print("  elite_star record error:",
                                  _st_exc, flush=True)
            except Exception as _mx_exc:
                print("  elite buzz error:", _mx_exc, flush=True)

    tn_hot = [p for p in takenow if p.get("hot")]
    _seats_update(tn_hot)   # 🏆 seat memory for the elite A-grade read
    elite_early = [p for p in tn_hot
                   if p.get("tier") in ("MAX", "HIGH")
                   and int(p.get("lanes") or 0) >= 2]
    _ee_keys = {(p["symbol"], p["side"]) for p in elite_early}
    # 🌱 FRESH stream (user-approved add-on 2026-07-05): first fire in 72h +
    # TAKE_NOW + HOT (validated 74% / 1.5R). One buzz per setup — priority:
    # APEX > EARLY ELITE > FRESH > TAKE NOW rest > leaderboard.
    fresh_m = [p for p in tn_hot if p.get("fresh")
               and (p["symbol"], p["side"]) not in _ee_keys]
    _fr_keys = _ee_keys | {(p["symbol"], p["side"]) for p in fresh_m}
    tn_rest = [p for p in tn_hot
               if (p["symbol"], p["side"]) not in _fr_keys]
    # 🚀 EARLY MOVER big-hit subset (STRONG tier — no overlap with the
    # takenow stream, which is MAX/HIGH + SST1 only).
    em_big = [p for p in r.get("early_strong", [])
              if p.get("early_lanes")]

    # 💎 BEST TRADE ZONE (user 2026-07-11): ONE consolidated board — every
    # validated lane votes on the same candidate (weights = each system's
    # validated after-fee record, incl the 🌊🟢 spot-driven OI cell). Only
    # stacked confluence or a top cell qualifies. Stored + desk-taken +
    # alerted with the in-zone gate.
    try:
        best = best_board.compose(r.get("trend", []), apex, elite_early,
                                  fresh_m, tn_hot, em_big,
                                  elite_watch=r.get("elite", []))
    except Exception as exc:
        best = []
        print("  best_board error:", exc, flush=True)
    for p in best:
        try:
            p["conf"] = best_board.confidence(p.get("symbol"),
                                              p.get("side"))
        except Exception:
            pass
        store.record_signal("best", p)

    def _in_zone(p):
        """🟢 gate: alert only while <=25% of entry→TP1 is gone and the
        stop is untouched. Price-fetch failure fails open (alerts fire
        at signal birth when progression is ~0 by construction)."""
        try:
            _lv = binance_client.get_ticker_price(p["symbol"])
            _e, _t1 = float(p["entry"]), float(p["tp1"])
            _st = float(p["stop"])
            if not _lv or _t1 == _e:
                return True
            _f = ((_lv - _e) / (_t1 - _e) if p["side"] == "LONG"
                  else (_e - _lv) / (_e - _t1))
            _dd = _lv <= _st if p["side"] == "LONG" else _lv >= _st
            if _dd or _f > 0.25:
                return False
            p["_prog"] = _f
            return True
        except Exception:
            return True

    # Alert policy (user 2026-07-18): INDEPENDENT streams — every tier
    # buzzes on its own; duplicates across streams are fine ("it can
    # buzz with multiple notifications, that is ok"). 💎 BEST still
    # fires on top when systems agree. The 85-conf floor now applies
    # only where min_conf isn't overridden; 🎯 conf shown everywhere.
    # In-zone gates stay on the entry-timing-sensitive streams (no
    # chasing). 🌊 TREND RIDER entry fires RE-ENABLED 2026-08-06 by
    # explicit user call (ZBT +51% ripped with no buzz; tier was the
    # desk's hottest at +35.1R/14d) — entry fires only, the 2026-07-13
    # removal of health pings stands. The lean proven-only gating
    # stays shelved until the keyword "Lets deploy The new system".
    # 🚨 IGNITION (user 2026-07-25: "fast and early even if it fails —
    # I need that anyhow"): at-fire ELITE MAX/HIGH + validated approval
    # gate. Earliest buzz in the system; honest ~50-65% odds stated in
    # every message; desk shadow tier proves it forward; the LIVE
    # executor does NOT trade it unless it ever earns green + user go.
    try:
        _ign = ignition.scan(r.get("elite", []))
    except Exception as _ign_exc:
        _ign = []
        print("  ignition error:", _ign_exc, flush=True)
    for p in _ign:
        store.record_signal("ignition", p)
    # 2026-08-15 user order 7: IGNITION buzz muted until its desk
    # record turns GREEN (record was on a losing spree; this reverses
    # the 07-25 while-unproven exemption on his own call). The tier=
    # gate auto-unmutes the day the record goes green.
    _push([p for p in _ign if _in_zone(p)], "ignition", _fmt_ignition,
          min_conf=0, tier="ignition")
    # ⚡🚨 STRONG IGNITION (user 2026-08-14, the PIXEL case): STRONG
    # at-fire + hard burst>=85 same side — the one cell of the at-fire
    # radius study green in both halves (55.2%/+0.236R, n=62; plain
    # STRONG at-fire and even 🚀-approved STRONG are noise). Buzz +
    # desk proving tier; NO demo money until the live record is green.
    # No greens gate — like IGNITION, wanted while unproven (the whole
    # point is the early look).
    try:
        _igs = ignition.scan_strong(r.get("strong", []))
    except Exception as _igs_exc:
        _igs = []
        print("  ign_strong error:", _igs_exc, flush=True)
    for p in _igs:
        store.record_signal("ignition_strong", p)
    # 2026-08-28 user order: ⚡🚨 STRONG IGNITION buzz OFF ("I dont
    # want the telegram notification for surge and strong ignitions
    # now") — 🕵️ OI LOAD is the upgraded pre-spike layer. Board +
    # desk tier keep recording; re-enable is this one line.
    # _push([p for p in _igs if _in_zone(p)], "ignstrong",
    #       _fmt_ign_strong, min_conf=0)
    # ⏱ FAST CONFIRM 30m (user 2026-07-25: "remove 1h, 30 min confirm").
    # The proven tiers + executor STAY on 1h (his own tests measured 30m
    # as the loser twice this week); this is the sanctioned early outlet
    # — labeled stream + silent desk tier "fast30" earning its record.
    try:
        _f30 = fast_confirm.scan(r.get("elite", []))
    except Exception as _f30_exc:
        _f30 = []
        print("  fast30 error:", _f30_exc, flush=True)
    for p in _f30:
        store.record_signal("fast30", p)
    # ⏱ fast30 buzz PAUSED 2026-08-11 (user: "for 30m confirm pause it
    # for now"). Everything downstream is untouched — fast30 still
    # feeds 💯 CONVICTION and 🥇 PRIME, still records its desk tier,
    # still shows on the boards. Only the Telegram stream is quiet.
    # Restore by uncommenting on his word.
    # _push([p for p in _f30 if _in_zone(p)], "fast30", _fmt_fast30,
    #       min_conf=0)
    # 🥇 PRIME (user 2026-08-05: "deploy the board") — the winners-only
    # construct mined from 134 entries / 108 days: elite HIGH fire +
    # ATR 40-80 band + calm 6h -> 30m confirm -> bank at TP1.
    # Measured 74.5% win / +0.31R after fees (n=47); quiet-ATR,
    # already-moving and MAX-tier entries measured NEGATIVE and are
    # excluded by construction. Desk tier proves it forward.
    def _atr_pctile(sym):
        """ATR14 percentile vs its trailing 100 on 1h — the EXACT mined
        definition (backtest_elite_edge). fast30 picks carry no atr_pct
        key, so the old `p.get("atr_pct") or 0` read 0 every cycle and
        PRIME could never fire (user caught it 2026-08-06: "not a
        single fire since development")."""
        import numpy as _np
        import pandas as _pd
        d = binance_client.get_klines(sym, "1h", limit=150)
        if d is None or len(d) < 40:
            return None
        _h = d["high"].astype(float).to_numpy()
        _l = d["low"].astype(float).to_numpy()
        _c = d["close"].astype(float).to_numpy()
        _tr = _np.maximum(_h[1:] - _l[1:], _np.maximum(
            abs(_h[1:] - _c[:-1]), abs(_l[1:] - _c[:-1])))
        _atr = _pd.Series(_np.concatenate([[_tr[0]], _tr])).rolling(
            14, min_periods=1).mean().to_numpy()
        _t = len(_atr) - 1
        return float((_atr[max(0, _t - 100):_t] <= _atr[_t - 1]).mean()
                     * 100)

    _prime = []
    try:
        for p in _f30:
            # user 2026-08-06 "make it 80 not 82": floor is score>=80,
            # any tier except MAX (MAX measured +0.06R vs +0.33R).
            # .prime80.py check: the widened band added ZERO historical
            # entries inside the ATR+calm filters, so the validated
            # cell (75%/+0.33R n=28) is unchanged — live it can only
            # widen the funnel.
            if (float(p.get("score") or 0) < 80
                    or p.get("tier") == "MAX"):
                continue
            _ap = p.get("atr_pct")
            if _ap is None:
                try:
                    _ap = _atr_pctile(p["symbol"])
                except Exception:
                    _ap = None
            if _ap is None or not (40 <= float(_ap) < 80):
                continue
            try:
                _c24p, _c6p = one_trade._extension(p["symbol"])
            except Exception:
                continue
            # calm gate 3->4% (user 2026-08-06, .calm_bands.py: <4%
            # measured 78.8%/+0.42R n=33 vs <3% 75%/+0.33R n=28; the
            # added 3-4% band went 5-for-5. 4%+ tail stays out —
            # unmeasured, n=4).
            if abs(_c6p) < 4.0:
                _p2 = dict(p)
                _p2["atr_pct"] = round(float(_ap))
                _p2["c6"] = round(_c6p, 1)
                _prime.append(_p2)
    except Exception as _pr_exc:
        _prime = []
        print("  prime error:", _pr_exc, flush=True)
    for p in _prime:
        store.record_signal("prime", p)
    # 2026-08-15 user order 7: PRIME buzz muted until GREEN.
    # 📵 diet amendment (user 2026-08-29: "dont remove... prime") —
    # restored to its pre-diet form: the tier gate keeps it silent
    # until its desk record turns green, then it speaks by itself.
    # 📵 ROSTER-9 (2026-09-10): "prime only confidence score of 55
    # and above" — conf floor 55, greens gate off (the roster is the
    # user's chosen list, proving decides later). Revert: min_conf=0,
    # tier="prime".
    _push(list(_prime), "prime", _fmt_prime_board, min_conf=55,
          tier=None, cooldown=int(1.5 * 3600))
    # 📡 SURGE RADAR (user 2026-07-26, LPT case): whole-market fresh-
    # pump ignition — fires only in a pump's first ~2h, refuses
    # extended chases. Unproven: labeled stream + desk tier proving.
    try:
        _srg = surge_radar.scan()
    except Exception as _srg_exc:
        _srg = []
        print("  surge error:", _srg_exc, flush=True)
    for p in _srg:
        store.record_signal("surge", p)
    # 2026-08-28 user order: 📡 SURGE buzz OFF ("I dont want the
    # telegram notification for surge and strong ignitions now") —
    # 🕵️ OI LOAD is the upgraded pre-spike layer for this mover
    # class. Board + desk tier keep recording; re-enable is this
    # one line. (History: muted 07-26, restored 08-06 on the green
    # record, muted again today on user call.)
    # _push([p for p in _srg if _in_zone(p)], "surge", _fmt_surge,
    #       min_conf=0, tier="surge")
    # 📵 BUZZ DIET (user 2026-08-29): BEST ZONE + APEX buzz only at
    # 🎯 conf >= 70 (the measured edge zone: 73-78% win vs 38-48%
    # below; 80 was considered and rejected — it cuts the 74% band
    # for ~4pts). Revert: best had the default 85 floor (no min_conf
    # arg), apex had min_conf=0.
    # 2026-09-03 user order: "bring back the best of the best to the
    # notification on my cellphone" — the stream had gone silent NOT by
    # any conf gate but because best_board's 14d desk form turned
    # negative and the greens gate muted the tier. tier=None exempts
    # BEST from that gate (the conf>=70 floor stands); the desk tier
    # still records everything.
    # 2026-09-04 user order: "best of the best zone is still not giving
    # notification — make it live." Diagnosis: silencer #2. The _push
    # conf gate recomputes best_board.confidence from FORM-WEIGHTED
    # votes; with most tiers' 14d form red, voters are halved and a
    # qualifying 💎 card can score 55-65 at buzz time — dying on the 70
    # floor even though the card shows 85+ on the page. The stream is
    # already self-gated by its own qualification bar (and deflation
    # double-counts form), so the floor drops to 0. Revert: min_conf=70.
    # 2026-09-05 later: user order "best and one trade as per the
    # confidence score previously" — BEST floor back to 70 (the Aug 29
    # diet number). tier stays None: the form mute stays off, only the
    # conf floor gates. Same deflation note as apex applies.
    # 2026-09-05 final: same user order for BEST — audible regardless.
    # Revert: min_conf=70.
    _push([p for p in best if _in_zone(p)], "best", _fmt_best,
          min_conf=0, tier=None, cooldown=int(1.5 * 3600))
    # 2026-09-05 user order: "apex seems closed... can we have it back
    # please and best of the best and one trade as well" — same two
    # silencers as BEST: the greens gate (14d form) and the conf-70
    # floor bitten by form-deflated votes. tier=None + min_conf=0
    # restores the stream; HONEST NOTE: the 70 gate was the one
    # measured earner (it silenced a 32%/-0.228R band) on the OLD
    # undeflated scale — on today's deflated scale 70 is nearly
    # unreachable, so the floor had become a mute, not a filter.
    # Revert: min_conf=70, tier="apex".
    # 2026-09-05 later: user set the APEX floor back to 70 ("apex
    # confidence score 70 above") — the measured gate (it silenced a
    # 32%/-0.228R band). tier stays None so the 14d-form mute cannot
    # silently kill the stream again; only the conf floor gates.
    # NOTE: with form-deflated votes, 70 is a HIGH bar in red regimes
    # — fewer apex buzzes until tier forms recover, by design.
    # 2026-09-06 (user: "the confidence score for apex should be above
    # 70"): APEX floor at 70 — the measured gate (silenced a
    # 32%/-0.228R band). tier stays None (no form mute; only the conf
    # floor filters). Deflation note stands: 70 is a high bar in red
    # regimes, apex buzzes will be rare until tier forms recover.
    # Revert to audible-always: min_conf=0.
    # 📵 ROSTER-9 (2026-09-10): "apex only with x4 and x5 lanes with
    # 70+ confidence nothing else" — the ×N stack count gates the
    # buzz. Revert: drop the filter.
    # (user 2026-09-13: "×3/×4/×5 stacks only" — the floor drops to 3,
    # so a three-lane stack at conf>=70 speaks too. Revert: >= 4.)
    # (user 2026-09-13 evening: "apex isn't buzzing — it should buzz
    # no matter its red on decision desk". MEASURED: 742 stack>=3
    # fires in 7d, only 42 reached the deflated conf-70 bar — the
    # form-deflated votes were the desk-red channel muting the
    # stream. His "70 above score" now reads the card's own SCORE
    # (all 742 pass — apex scores start at 78 by construction), and
    # the 🎯 conf rides the buzz as a chip, never a gate.
    # Revert: min_conf=70 and drop the score filter.)
    _push([p for p in apex if int(p.get("apex") or 0) >= 3
           and float(p.get("score") or 0) >= 70],
          "apex", _fmt_apex, min_conf=0, tier=None,
          cooldown=int(1.5 * 3600))
    # 2026-08-15 user order: 🌟 EARLY ELITE buzzes ALWAYS — no greens
    # gate. Kronos disagreeing is fine ("if kronos dont agree thats
    # ok"): the 🔮 line on every buzz already spells out all three
    # states — AGREES / CONFLICTS / FLAT (no conviction either way).
    # 📵 diet amendment (user same day: "dont remove... early elite")
    # — 🌟 EARLY ELITE restored to its pre-diet ALWAYS form.
    _push(elite_early, "elite_early", _fmt_elite_early, min_conf=0)
    # 🦅 EAGLE EYE enrol (user 2026-08-29): every 🌟 EARLY ELITE and
    # 💎 BEST card at 🎯 conf >= 70 goes under the daemon's 60s
    # fast-clock watch for 48h — falls included. The daemon watches;
    # this just keeps the roster fresh.
    try:
        _eg_now = time.time()
        for _ep in list(elite_early) + list(best[:8]):
            if not (_ep.get("entry") and _ep.get("stop")
                    and _ep.get("tp1")):
                continue
            try:
                _ec9 = best_board.confidence(_ep.get("symbol"),
                                             _ep.get("side"))
            except Exception:
                continue
            if _ec9 < 70:
                continue
            _ekey = (_ep["symbol"], _ep["side"])
            with _TRIG_LOCK:
                _old9 = _EAGLE_WATCH.get(_ekey) or {}
                _EAGLE_WATCH[_ekey] = {
                    "symbol": _ep["symbol"],
                    "base": _ep.get("base"), "side": _ep["side"],
                    "tier": _ep.get("tier"),
                    "score": _ep.get("score"), "conf": _ec9,
                    "entry": _ep.get("entry"),
                    "stop": _ep.get("stop"),
                    "tp1": _ep.get("tp1"), "tp2": _ep.get("tp2"),
                    "added_at": _old9.get("added_at", _eg_now),
                    "last_chk": _old9.get("last_chk", 0)}
        with _TRIG_LOCK:
            _ex9 = len(_EAGLE_WATCH) - EAGLE_MAX
            if _ex9 > 0:
                for _k9 in sorted(
                        _EAGLE_WATCH,
                        key=lambda k: _EAGLE_WATCH[k]
                        .get("added_at", 0))[:_ex9]:
                    _EAGLE_WATCH.pop(_k9, None)
    except Exception as _eg_exc:
        print("  eagle enrol error:", _eg_exc, flush=True)
    # 💎 ELITE CONVICTION fires — EVERY MAX/HIGH, approved or not
    # (user 2026-08-15, the PORTAL lesson: HIGH 87 fired 47h before a
    # +50% move and no buzz existed for it). The approval verdict and
    # kronos line ride on each message; approved ones also feed the
    # demo pool and the 💥 trigger arms below. 6h per-coin cooldown.
    _ec_mh = []
    for _ec in (r.get("elite") or []):
        if (_ec.get("tier") or "").upper() not in ("MAX", "HIGH"):
            continue
        _ec_b9 = 0.0
        try:
            _ec_df = binance_client.get_klines(_ec["symbol"], "1h",
                                               limit=120)
            _ec_ok = _vb_w.lane_approved(_ec_df, _ec.get("side"))
            # the BURST edge — same read that lights the yellow ⚡
            # edge chip on the openable cards (>=78, card's own side)
            _b9, _bd9, _ = _vb_w.lane_velocity_burst(_ec_df)
            if (_bd9 or "").upper() == \
                    (_ec.get("side") or "").upper():
                _ec_b9 = float(_b9)
        except Exception:
            _ec_ok = None
        _ec2 = dict(_ec)
        _ec2["appr"] = _ec_ok
        _ec2["burst_live"] = _ec_b9
        # ⚡ EDGE-conf alongside the board-conf (user 2026-08-31:
        # "can we have the confidence score and edge confidence both
        # on elite conviction only?"). Free here — the 1h frame is
        # already fetched above for approval + burst. Measured shape
        # on elite (1,232 filled entries): it is a HUMP not a ladder
        # — edge 45 was the best cell in both entry styles (54.4%
        # at-fire / 72.8% confirmed) while edge 85 UNDERperformed it,
        # consistent with burst>=85 at an elite fire measuring
        # -0.218R: a screaming chart on a fire candle means late,
        # not early. Display only — it gates nothing.
        try:
            _ec2["edge_conf"] = _conf_votes(_ec_df,
                                            _ec.get("side"))
        except Exception:
            _ec2["edge_conf"] = None
        # 🌡 conf rebuild (2026-09-04): the continuous ATR percentile
        # — the one candle input that survived validation — rides
        # along for display next to the legacy edge chip.
        try:
            _ec2["heat"] = _atr_heat(_ec_df)
        except Exception:
            _ec2["heat"] = None
        _ec_mh.append(_ec2)
    # 🦅 EAGLE enrol #2 (user 2026-08-29 follow-up: "for every elite
    # conviction... it have its eye to monitor its movement right?"):
    # every 💎 MAX/HIGH fire joins the eagle watch — NO conf gate
    # here, because the validation universe WAS these fires (387 of
    # them, all-comers: 63.5%/+0.221R; MAX cell 69.7%/+0.431R). The
    # heat gate itself does the filtering.
    try:
        _eg_now2 = time.time()
        for _ep2 in _ec_mh:
            if not (_ep2.get("entry") and _ep2.get("stop")
                    and _ep2.get("tp1")):
                continue
            try:
                _ec92 = best_board.confidence(_ep2.get("symbol"),
                                              _ep2.get("side"))
            except Exception:
                _ec92 = None
            _ekey2 = (_ep2["symbol"], _ep2["side"])
            with _TRIG_LOCK:
                _old92 = _EAGLE_WATCH.get(_ekey2) or {}
                _EAGLE_WATCH[_ekey2] = {
                    "symbol": _ep2["symbol"],
                    "base": _ep2.get("base"), "side": _ep2["side"],
                    "tier": _ep2.get("tier"),
                    "score": _ep2.get("score"), "conf": _ec92,
                    "entry": _ep2.get("entry"),
                    "stop": _ep2.get("stop"),
                    "tp1": _ep2.get("tp1"), "tp2": _ep2.get("tp2"),
                    "added_at": _old92.get("added_at", _eg_now2),
                    "last_chk": _old92.get("last_chk", 0)}
    except Exception as _eg_exc2:
        print("  eagle elite enrol error:", _eg_exc2, flush=True)
    # 💎🔥 ELITE + BURST EDGE buzz (user 2026-08-23: "the yellow burst
    # chip on the elite conviction openable trades — apply
    # notification for it on my telegram asap"): the moment an elite
    # MAX/HIGH card carries the live BURST edge (>=78 same side — the
    # exact read behind the yellow ⚡ chip), it buzzes with the full
    # plan. Honest grade per the 2026-08-23 studies: >=85 AT the fire
    # candle measured -0.218R (thrust already spent) — those messages
    # point to the 💎✅ confirmed entry instead of the chase.
    # Notification only; boards unchanged. 6h per-coin cooldown.
    # 2026-08-28 user call ("burst edge... not necessarily for
    # notification"): 💎🔥 buzz OFF — the yellow ⚡ edge chip on the
    # cards carries the same read, approval already buzzes the same
    # coins, and the >=85 variant is a don't-act message. burst_live
    # stays stamped on cards/records. Re-enable: flip _EB_BUZZ.
    _EB_BUZZ = False
    for _p8 in (_ec_mh if _EB_BUZZ else []):
        _b8 = float(_p8.get("burst_live") or 0)
        if _b8 < 78:
            continue
        try:
            if _bstock_quiet(_p8["symbol"]):
                continue
            if not store.should_alert(
                    f"eliteburst:{_p8['symbol']}:{_p8.get('side')}",
                    6 * 3600):
                continue
            _e8 = float(_p8.get("entry") or 0)
            _s8 = float(_p8.get("stop") or 0)
            _t8 = float(_p8.get("tp1") or 0)
            if min(_e8, _s8, _t8) <= 0:
                continue
            _ap8 = ("🚀 approved" if _p8.get("appr")
                    else "approval unknown"
                    if _p8.get("appr") is None else "unapproved")
            _tag8 = ("⚠️ burst maxed AT the fire — chasing this "
                     "candle measured −0.218R; the validated way in "
                     "is the 💎✅ CONFIRMED ENTRY buzz when it prints"
                     if _b8 >= 85 else
                     "🔥 BURST edge live — stacked-edge cards ran "
                     "74-78% in the edge study")
            _t28 = (f" · TP2 `{float(_p8['tp2']):g}`"
                    if _p8.get("tp2") else "")
            # 📵 MUTE (user 2026-09-03, "mute 2"): built on the
            # burst>=78 vote that sign-flipped between halves
            # (+0.160R older / -0.182R recent). Detection + records
            # unchanged. Revert: _mute_ebe -> tg.send.
            _mute_ebe = (lambda _m: (False, "muted"))
            ok, _ = _mute_ebe(
                f"💎🔥 *ELITE + BURST EDGE* — "
                f"{_p8.get('base') or _p8['symbol'].replace('USDT', '')} "
                f"{_p8.get('side')} (elite {_p8.get('tier')} "
                f"{float(_p8.get('score') or 0):.0f} · {_ap8} · "
                f"🔥 burst {_b8:.0f})\n{_tag8}\n"
                f"entry `{_e8:g}` · SL `{_s8:g}` · "
                f"TP1 `{_t8:g}`{_t28}")
            n_alerts += 1 if ok else 0
        except Exception as _exc8:
            print("  eliteburst buzz error:", _exc8, flush=True)
    # NOTE: the buzz for these happens in the kronos section below
    # (the 2026-08-15 rescue rule needs the reads): approved → buzz;
    # unapproved → buzz only if kronos agrees; else silent.
    # 🔥 remember every elite MAX/HIGH fire for the second-leg watch —
    # the window extends while the card keeps firing.
    for _p in _ec_mh:
        _sd9 = (_p.get("side") or "").upper()
        if _sd9 in ("LONG", "SHORT"):
            # 💎🔄 was this coin quiet for RE_GAP_H+ and is now back?
            # That is a NEW setup on a coin already traded — it buzzes
            # regardless of the approval chip (user order).
            _prev9 = _SECOND_LEG.get(_p["symbol"]) or {}
            if _prev9 and (_now - float(_prev9.get("winner_at") or 0)
                           >= RE_GAP_H * 3600):
                _p["requal"] = True
                # 🚪 SAME DOOR (user 2026-08-23, validated
                # backtest_flipreq: re-fires at an UNCHANGED level =
                # 69.2%/+0.346R at-fire, 77.8%/+0.127R confirmed;
                # level moved >= ~1 risk unit = the ~50% chase).
                _lv0 = float(_prev9.get("level") or 0)
                _e9 = float(_p.get("entry") or 0)
                _rk9 = abs(_e9 - float(_p.get("stop") or 0))
                if _lv0 > 0 and _e9 > 0 and _rk9 > 0:
                    _p["same_door"] = bool(
                        abs(_e9 - _lv0) <= 0.8 * _rk9)
                if _p.get("same_door"):
                    # silent desk tier — the live ledger decides if
                    # the 78% survives (n=18 backtest is a hint, not
                    # proof; the 💯 88%->39% lesson).
                    try:
                        _px9 = float(binance_client.get_ticker_price(
                            _p["symbol"]) or 0)
                        if _px9 > 0:
                            store.record_signal("same_door", _p)
                            shadow_trader.open_from_signal(
                                "same_door", _p, _px9)
                    except Exception as _sd_exc:
                        print("  same-door proof error:", _sd_exc,
                              flush=True)
            _SECOND_LEG[_p["symbol"]] = {
                "side": _sd9,
                "base": _p.get("base")
                or _p["symbol"].replace("USDT", ""),
                "score": float(_p.get("score") or 0),
                "level": float(_p.get("entry") or 0),
                "winner_at": _now}
    # 💎✅ ELITE CONFIRMED ENTRY — separate stream, own buzz/board/
    # desk tier. Watches every MAX/HIGH fire for the validated
    # pullback+confirmation entry; elite cards/buzzes untouched.
    try:
        for _p9 in _ec_mh:
            _sd0 = (_p9.get("side") or "").upper()
            _e0 = float(_p9.get("entry") or 0)
            _s0 = float(_p9.get("stop") or 0)
            _t0 = float(_p9.get("tp1") or 0)
            if _sd0 not in ("LONG", "SHORT") \
                    or min(_e0, _s0, _t0) <= 0 or _e0 == _s0:
                continue
            _kw = (_p9["symbol"], _sd0)
            if _kw not in _EC_WATCH:
                _EC_WATCH[_kw] = {
                    "symbol": _p9["symbol"],
                    "base": _p9.get("base")
                    or _p9["symbol"].replace("USDT", ""),
                    "side": _sd0, "tier": _p9.get("tier"),
                    "score": float(_p9.get("score") or 0),
                    "appr": _p9.get("appr"), "entry": _e0,
                    "stop": _s0, "tp1": _t0,
                    "tp2": _p9.get("tp2"), "fired_at": _now,
                    "pulled": False}
        for _kw in list(_EC_WATCH):
            _w9 = _EC_WATCH[_kw]
            if _now - _w9["fired_at"] > EC_WATCH_H * 3600:
                _EC_WATCH.pop(_kw, None)
                continue
            try:
                _dfc = binance_client.get_klines(_w9["symbol"],
                                                 "1h", limit=60)
            except Exception:
                continue
            if _dfc is None or len(_dfc) < 25:
                continue
            _lng9 = _w9["side"] == "LONG"
            # judge on CLOSED candles only — the forming bar lies
            _cc = _dfc.iloc[:-1]
            if len(_cc) < 22:
                continue
            _lo9 = float(_cc["low"].iloc[-1])
            _hi9 = float(_cc["high"].iloc[-1])
            _cl9 = float(_cc["close"].iloc[-1])
            _op9 = float(_cc["open"].iloc[-1])
            _pv9 = float(_cc["close"].iloc[-2])
            if (_lng9 and _lo9 <= _w9["stop"]) or \
                    ((not _lng9) and _hi9 >= _w9["stop"]):
                _EC_WATCH.pop(_kw, None)   # stop taken pre-confirm
                continue
            # 💎📈 / 💎🔻 entry-zone follow-ups (user 2026-08-28:
            # "if the entry point is showing strength and going
            # 1-1.5% it should notify... if it falls below the
            # entry which makes my trade even better it should
            # notify"). One-shot each per fire, on live price.
            try:
                _lp9 = float(binance_client.get_ticker_price(
                    _w9["symbol"]) or 0)
            except Exception:
                _lp9 = 0.0
            if _lp9 > 0 and not _bstock_quiet(_w9["symbol"]):
                _mv9 = (_lp9 / float(_w9["entry"]) - 1) * 100 \
                    * (1 if _lng9 else -1)
                if _mv9 >= 1.2 and not _w9.get("ran_sent"):
                    _w9["ran_sent"] = True
                    # 📵 MUTE (user 2026-09-03, "mute 4"): commentary
                    # ladder, no action attached. Revert: _mute_run
                    # -> tg.send.
                    _mute_run = (lambda _m: (False, "muted"))
                    ok, _ = _mute_run(
                        f"💎📈 *RUNNING* — {_w9['base']} "
                        f"{_w9['side']} is +{_mv9:.1f}% past the "
                        f"buzz entry `{float(_w9['entry']):g}` — "
                        f"strength confirmed\n"
                        f"_the card is doing its job. SL "
                        f"`{float(_w9['stop']):g}` · TP1 "
                        f"`{float(_w9['tp1']):g}` still stand; "
                        f"chasing here adds {_mv9:.1f}% to the "
                        f"risk._")
                    n_alerts += 1 if ok else 0
                # 🔻 discount LADDER (user 2026-08-28 follow-up:
                # "discount can be even lower, 2 to 3%, or
                # re-entry") — one-shot per depth; a straight drop
                # fires only the deepest applicable tier.
                _dtiers = ((3.0, "dip3_sent", "DEEPEST DISCOUNT",
                            "⚠️ this deep sits near the plan stop "
                            "— if the stop level breaks, the setup "
                            "is DEAD, not cheap"),
                           (2.0, "dip2_sent", "DEEP DISCOUNT",
                            "a serious re-entry price IF the level "
                            "holds"),
                           (1.0, "dip_sent", "DISCOUNT",
                            "a better price IF it holds"))
                for _dt9, _df9, _lb9, _nt9 in _dtiers:
                    if _mv9 <= -_dt9 and not _w9.get(_df9):
                        for _dt8, _df8, _l8, _n8 in _dtiers:
                            if _dt8 <= _dt9:
                                _w9[_df8] = True
                        # 📵 MUTED (user roster 2026-09-13: "Drop —
                        # Discount Ladder"). Revert: _MUTE_R9 ->
                        # tg.send.
                        ok, _ = _MUTE_R9(
                            f"💎🔻 *{_lb9}* — {_w9['base']} "
                            f"{_w9['side']} now {abs(_mv9):.1f}% "
                            f"BELOW the buzz entry "
                            f"`{float(_w9['entry']):g}` (SL "
                            f"`{float(_w9['stop']):g}`)\n"
                            f"_{_nt9} — heads-up, not the green "
                            f"light: bare-dip entries measured 49% "
                            f"· −0.08R, the CONFIRMED re-entry "
                            f"67.8% · +0.03R. The 💎✅ buzz fires "
                            f"when the confirmation candle prints "
                            f"— that one is the get-in._")
                        n_alerts += 1 if ok else 0
                        break
            if (_lng9 and _lo9 <= _w9["entry"]) or \
                    ((not _lng9) and _hi9 >= _w9["entry"]):
                _w9["pulled"] = True
            if not _w9["pulled"]:
                continue
            _em9 = float(_cc["close"].ewm(span=20, adjust=False)
                         .mean().iloc[-1])
            try:
                _vm9 = float(_cc["volume"].rolling(20)
                             .mean().iloc[-1])
            except Exception:
                _vm9 = 0.0
            _vv9 = float(_cc["volume"].iloc[-1])
            _ok9 = (((_cl9 > _op9 and _cl9 > _pv9 and _cl9 > _em9)
                     if _lng9 else
                     (_cl9 < _op9 and _cl9 < _pv9 and _cl9 < _em9))
                    and _vm9 > 0 and _vv9 > 1.2 * _vm9)
            if not _ok9:
                continue
            _okp9 = (_w9["stop"] < _cl9 < _w9["tp1"]) if _lng9 \
                else (_w9["stop"] > _cl9 > _w9["tp1"])
            _EC_WATCH.pop(_kw, None)
            if not _okp9:
                continue                   # confirm landed off-plan
            # 🎯 conf on the confirmed entry too (user 2026-08-29:
            # "elite confirm entry should also hold the confidence
            # score on mobile buzz") — stamped on the buzz AND the
            # record/shadow so the band win-rates stay answerable.
            try:
                _cf0 = best_board.confidence(_w9["symbol"],
                                             _w9["side"])
            except Exception:
                _cf0 = None
            _sig9 = {"symbol": _w9["symbol"], "base": _w9["base"],
                     "side": _w9["side"], "tier": _w9.get("tier"),
                     "score": _w9.get("score"), "entry": _cl9,
                     "stop": _w9["stop"], "tp1": _w9["tp1"],
                     "tp2": _w9.get("tp2"), "conf": _cf0}
            store.record_signal("elite_confirm", _sig9)
            shadow_trader.open_from_signal("elite_confirm", _sig9,
                                           _cl9)
            # 💎✅ ROOM (user 2026-10-24: "room to the decision desk only on paper
            # trading first"): a NEW records-only tier beside the confirm — the
            # confirm whose close still leaves TP1 >= 1R away, whose fire was a
            # plain elite pick (no 💎 conviction / ⭐ star record on the coin+side
            # in the prior 48h) and on a BTC day <= +1.5%. Measured 23 Aug → 14 Oct:
            # 50% / +0.47R (166), both halves, 100th pct shuffle; what it rejects
            # 50% / -0.01R (768). Every confirm is stamped (rr / fire kind / BTC /
            # room pass-fail) on the elite_confirm record's sibling; only passes
            # open the tier. No bell, no demo seat.
            try:
                _rr_rm = (abs(float(_w9["tp1"]) - float(_cl9))
                          / max(1e-12, abs(float(_cl9) - float(_w9["stop"]))))
                _pick_rm = not (store.seen_between("elite_conv", _w9["symbol"], _w9["side"],
                                                   _now - 48 * 3600, _now + 1)
                                or store.seen_between("elite_star", _w9["symbol"], _w9["side"],
                                                      _now - 48 * 3600, _now + 1))
                try:
                    _btc_rm = _btc_day_pct()
                except Exception:
                    _btc_rm = None
                _room_ok = (_rr_rm >= 1.0 and _pick_rm
                            and (_btc_rm is None or _btc_rm <= 1.5))
                _sig_rm = dict(_sig9, rr=round(_rr_rm, 3),
                               fire_kind=("pick" if _pick_rm else "bell"),
                               btc_day=_btc_rm, room=("pass" if _room_ok else "fail"))
                if _room_ok:
                    store.record_signal("confirm_room", _sig_rm)
                    shadow_trader.open_from_signal("confirm_room", _sig_rm, _cl9)
                print(f"  [room] {_w9['symbol']} {_w9['side']} rr {_rr_rm:.2f} "
                      f"{'pick' if _pick_rm else 'bell-backed'} btc {_btc_rm} -> "
                      f"{'ROOM' if _room_ok else 'no room'}", flush=True)
            except Exception as _rm_exc:
                print("  room error:", _rm_exc, flush=True)
            _ECF_FIRES.append(dict(_sig9, fired_at=_now,
                                   burst=0.0))
            del _ECF_FIRES[:-20]
            # 2h clock (user 2026-08-23: confirmed entries break the
            # 6h silence too — "or it have reconfirm elite entry")
            if store.should_alert(
                    f"ecconf:{_w9['symbol']}:{_w9['side']}",
                    2 * 3600) and not _bstock_quiet(_w9["symbol"]):
                _ap0 = ("🚀 approved" if _w9.get("appr")
                        else "approval unknown"
                        if _w9.get("appr") is None else "unapproved")
                _t20 = (f" · TP2 `{float(_w9['tp2']):g}`"
                        if _w9.get("tp2") else "")
                _cf0s = (f" · 🎯 conf {_cf0}/100"
                         if _cf0 is not None else "")
                # ⚡ edge score on the confirmed re-entry too (user
                # 2026-08-31). Measured on the CONFIRM style, the
                # middle band is where the money is — 45 (+0.041 /
                # +0.171 both halves) and 65 (+0.006 / +0.074) are
                # green, while 25 and 85 are negative in BOTH halves.
                # Display only; the confirm stream stays ungated.
                try:
                    _eg0 = _conf_votes(_cc, _w9.get("side"))
                except Exception:
                    _eg0 = None
                if _eg0 is not None:
                    _etag0 = (" sweet spot" if _eg0 in (45, 65)
                              else " — thin edge" if _eg0 <= 25
                              else " hot — may be late")
                    _cf0s += f" · ⚡ edge {_eg0}/100{_etag0}"
                # 📵 MUTE (user 2026-09-03: "go with 1 mute elite
                # confirm now") — replaced by the 🦅 eagle as the
                # right-moment voice on elite cards (eagle validated
                # 63.5%/+0.221R vs confirm's live 42%/-19R over 174).
                # Records + desk tier keep accruing untouched.
                # Revert: _mute_ecf -> tg.send.
                _mute_ecf = (lambda _m: (False, "muted"))
                # 📱 roster 2026-11-17: the confirmed entry rings on a tokenized stock (its own stock card,
                # TG_CONFIRM_STOCK); on a coin only after a GATED star on the same coin + side in the last
                # 6h and only while TG_CONFIRM_STAR is on (off: 48% / −0.21R over 33). The old coin bell
                # below stays muted exactly as before.
                _rc_ec = None
                try:
                    if tg_roster.is_stock(_w9["symbol"]):
                        if TG_CONFIRM_STOCK:
                            _rc_ec = ("elite_confirm", tg_roster.stock_confirm_card(
                                _w9, _cl9, _now, _cf0))
                    elif TG_CONFIRM_COIN:
                        # 💎✅ 2026-11-23 (user: "For Crypto Coins: 1. Confirmed Entries"): every confirmed
                        # entry on a coin rings, on its own coin card with the record since the stop rule
                        _rc_ec = ("elite_confirm", tg_roster.coin_confirm_card(
                            _w9, _cl9, _now, _cf0))
                    elif TG_CONFIRM_STAR:
                        _gs_ec = tg_roster.gated_star_ts(store, _w9["symbol"], _w9["side"], _now)
                        if _gs_ec:
                            _rc_ec = ("confirm_star", tg_roster.confirm_star_card(
                                _w9, _cl9, _now, _gs_ec, _cf0))
                    # 🟢 2026-12-09 the green list: stocks longs 09–13 / 13–17 / 21–01, shorts 09–13 / 21–01;
                    # coins shorts 21–01 only (a coin long confirmed entry no longer rings)
                    if _rc_ec and _rc_ec[1] and _green(_rc_ec[0], _w9["symbol"], _w9["side"], _now):
                        _ok_rc, _m_rc = tg.send(_rule_card(_rc_ec[1], dict(_w9, entry=_cl9), _rc_ec[0]))
                        if _ok_rc:
                            _tg_rang(_rc_ec[0], _sig9)
                        n_alerts += 1 if _ok_rc else 0
                        print(f"  [roster] {_rc_ec[0]} {_w9['symbol']} {_w9['side']} "
                              f"sent={_ok_rc} {_m_rc}", flush=True)
                except Exception as _rc_exc:
                    print("  roster confirm bell error:", _rc_exc, flush=True)
                ok, _ = _mute_ecf(
                    f"💎✅ *ELITE CONFIRMED ENTRY* — {_w9['base']} "
                    f"{_w9['side']} (elite {_w9.get('tier')} "
                    f"{float(_w9.get('score') or 0):.0f} · {_ap0})"
                    f"{_cf0s}\n"
                    f"pulled back to the plan and CONFIRMED — the "
                    f"validated entry style (67.8% · +0.025R after "
                    f"fees, green both halves; live ledger decides)\n"
                    f"enter `{_cl9:g}` · SL `{_w9['stop']:g}` · "
                    f"TP1 `{_w9['tp1']:g}`{_t20}")
                n_alerts += 1 if ok else 0
    except Exception as _exc0:
        print("  elite-confirm error:", _exc0, flush=True)
    # 📵 BUZZ DIET (user 2026-08-29): 🌱 FRESH buzz OFF — deep
    # validation had already shown its 74% caption was window luck
    # (55.3%/−0.142R on 8 months). Board keeps it. Revert: uncomment.
    # _push(fresh_m, "fresh", _fmt_fresh, min_conf=0, tier="fresh")
    # 2026-08-15 user order: ✅🔥 TAKE NOW, 🚀 EARLY-LANE and ⚡ EARLY
    # MOVERS move to the ALWAYS list ("its green on decision desk
    # bro") — greens gates off.
    # 📵 BUZZ DIET (user 2026-08-29 "only the following"): ✅🔥 TAKE
    # NOW buzz OFF (reverses the 08-15 ALWAYS order on his own call).
    # Board + desk tier keep recording. Revert: uncomment.
    # _push(tn_rest, "takenow", _fmt_takenow, min_conf=0)
    # 📵 diet amendment (user same day: "dont remove... early lane
    # and early movers") — 🚀 EARLY-LANE (the 81.3% cell) + ⚡ EARLY
    # MOVERS restored to their pre-diet ALWAYS forms.
    # ⚡🚀 EARLY LANES — UNGATED (user 2026-09-13 amendment: "early
    # lanes as it is, kronos conflict flat or dont agree it buzzes
    # even"). Every in-zone early fire speaks, whatever the forecast
    # says — which also keeps the measured CONFLICT cell audible
    # (+0.366R n=554, the reversal rides). No conf bands, no kronos
    # gate. Revert to the agree-only form: re-add _kr_cache_agree.
    _push([p for p in em_big if _in_zone(p)], "em", _fmt_prime,
          min_conf=0, cooldown=int(1.5 * 3600))
    _em_rest = [p for p in r.get("early_strong", [])
                if not p.get("early_lanes")]
    _push([p for p in _em_rest if _in_zone(p)], "emrest",
          _fmt_early_rest, min_conf=0, cooldown=int(1.5 * 3600))
    # 🌊 TREND RIDER buzz MUTED AGAIN same day (user 2026-08-06 after
    # the honest 25%-win framing: "not effective for me") — the 3-of-4
    # loser cadence doesn't fit how he trades, even net-positive.
    # Board + desk tier keep proving silently; re-enable by restoring
    # the _push below ONLY on his explicit word.
    # _push([p for p in r.get("trend", []) if _in_zone(p)], "trendr",
    #       _fmt_trend_rider, min_conf=0, tier="trend_rider")

    # 👑 ONE TRADE (user 2026-07-28): the concierge ritual, permanent —
    # every cycle look at EVERY lane's candidates together and buzz AT
    # MOST ONE: highest conf >= 70, in-zone, not extended (LA/LPT
    # anti-chase rule), R:R >= 1 at live price. Silent when blank by
    # explicit request ("its ok if its blank when there is no clear
    # point"). No desk-tier gate — the stream is self-gated and its own
    # desk tier below builds the honest forward record of the selector.
    _one = None
    try:
        _one = one_trade.pick((("💎 BEST", best), ("🚨 IGNITION", _ign),
                               ("🏆 APEX", apex),
                               ("🌟 EARLY ELITE", elite_early),
                               ("🌱 FRESH", fresh_m),
                               ("✅🔥 TAKE NOW", tn_hot),
                               ("🚀 EARLY-LANE", em_big)))
    except Exception as _one_exc:
        print("  one_trade error:", _one_exc, flush=True)
    if _one is not None:
        store.record_signal("one_trade", _one)
        # 2026-08-15 user order: 👑 ONE TRADE is losing on the desk —
        # buzz removed behind the greens gate. The selector keeps
        # recording so the record can still earn its voice back.
        _push([_one], "one", _fmt_one, min_conf=0,
              tier=None)  # 2026-09-05 user order: greens-gate
                          # exempt, same as apex/best

    # 🔮 KRONOS capture (user 2026-07-28, validated same day: agree
    # +0.259R vs veto -0.143R on our own entries, n=81). Forecast the
    # candidates the boards are showing, cache 2h, store for the app's
    # card strips + the 🎯 gate below. Fail-soft: no torch -> no rows.
    _kr_ok = False
    try:
        _kr_ok = kf.available()
    except Exception:
        _kr_ok = False
    if _kr_ok:
        _kr_new = 0
        _kr_seen: set = set()
        for _kp in (list(best) + list(_ign) + list(apex)
                    + list(elite_early) + list(fresh_m) + list(tn_hot)
                    + list(em_big) + list(_f30)):
            _ks = _kp.get("symbol")
            if not _ks or _ks in _kr_seen:
                continue
            _kr_seen.add(_ks)
            _hit = _KR_CACHE.get(_ks)
            if _hit and _now - _hit["t"] < KR_TTL:
                continue
            if _kr_new >= KR_MAX_PER_CYCLE:
                continue
            try:
                _kv = kf.forecast(_ks, "1h", horizon=24)
            except Exception as _kexc:
                print(f"  kronos {_ks}: {_kexc}", flush=True)
                continue
            _kr_new += 1
            if not _kv:
                continue
            _KR_CACHE[_ks] = {"t": _now, "s": _kv}
            store.record_signal("kronos", {
                "symbol": _ks, "base": _kp.get("base"),
                "side": {"UP": "LONG", "DOWN": "SHORT"}.get(
                    _kv["direction"], ""),
                "kr_dir": _kv["direction"],
                "kr_exp": _kv["exp_move_pct"],
                "kr_hi": _kv["path_high_pct"],
                "kr_lo": _kv["path_low_pct"]})

    def _kr_get(sym, side):
        _hit = _KR_CACHE.get(sym)
        return _hit["s"] if _hit and _now - _hit["t"] < KR_TTL else None

    # 🔄 KRONOS FLIP WATCH (user 2026-08-06: in KAITO against the
    # veto — "when it flips please notify me"): fresh read EVERY cycle
    # for watched symbols (bypasses the 2h TTL), buzz on any direction
    # change. First cycle after a restart only sets the baseline.
    _watch_syms = [s.strip().upper() for s in
                   str(getattr(config, "WORKER_FLIP_WATCH", "")
                       ).split(",") if s.strip()]
    if _kr_ok:
        for _fs in _watch_syms:
            try:
                _fv = kf.forecast(_fs, "1h", horizon=24)
            except Exception as _fexc:
                print(f"  flipwatch {_fs}: {_fexc}", flush=True)
                _fv = None
            if not _fv:
                continue
            _KR_CACHE[_fs] = {"t": _now, "s": _fv}
            _prev = _FLIP_PREV.get(_fs)
            _FLIP_PREV[_fs] = _fv["direction"]
            # flicker debounce (user 2026-08-07: "it gives UP and then
            # FLAT in 5-10 minutes — not what I want"): UP/DOWN flips
            # buzz only with |exp| >= 2% conviction; FLAT notices only
            # after a buzzed UP/DOWN (conviction-loss on something you
            # were actually told about).
            _newd = _fv["direction"]
            _buzzable = ((_newd in ("UP", "DOWN")
                          and abs(float(_fv["exp_move_pct"] or 0)) >= 2.0)
                         or (_newd == "FLAT"
                             and _FLIP_BUZZED.get(_fs) in ("UP", "DOWN")))
            # 🔇 flip-change buzzes MUTED 2026-08-10 (user: "skip the
            # updates from the 18 coins — only tell me the entry
            # points"). Reads keep refreshing (the sentry, demo smart
            # exit and 💯 gates all consume the cache); only the
            # 🎯🔥 WATCH ENTRY buzz speaks now. Re-enable by removing
            # the False guard below on his word — note this also
            # silences the 🔴 protection buzz (the KAITO service).
            if False and _prev and _prev != _newd and _buzzable:
                if store.should_alert(
                        f"krflip:{_fs}:{_fv['direction']}", 4 * 3600):
                    # action-oriented buzz (user 2026-08-07: "when to
                    # take the trade... as soon as the signal says").
                    # Flip-test data so far: UP-flips on crypto are the
                    # validated entry (~63%/+0.13R); DOWN-flips are
                    # exit/protection, NOT short entries (-0.27R).
                    # 2026-08-07 30-coin/1161-flip verdict: flips as
                    # ENTRIES measured negative (UP-flips -0.05R) —
                    # wording is heads-up/protection, never auto-entry.
                    _fd = _fv["direction"]
                    _act = ("🟢 read turned UP — *heads-up, not an "
                            "auto-entry* (flip entries measured "
                            "~flat; strongest when a 💯/🥇 fire "
                            "agrees)" if _fd == "UP"
                            else "🔴 read turned DOWN — *protect the "
                                 "position / no fresh longs* (fresh "
                                 "shorts NOT validated)"
                            if _fd == "DOWN"
                            else "⚪ conviction gone — stand aside")
                    _lvl = ""
                    try:
                        _dk = binance_client.get_klines(_fs, "1h",
                                                        limit=30)
                        _hk = _dk["high"].astype(float).to_numpy()
                        _lk = _dk["low"].astype(float).to_numpy()
                        _ck = _dk["close"].astype(float).to_numpy()
                        _trk = [max(_hk[i] - _lk[i],
                                    abs(_hk[i] - _ck[i - 1]),
                                    abs(_lk[i] - _ck[i - 1]))
                                for i in range(len(_ck) - 14,
                                               len(_ck))]
                        _a14 = sum(_trk) / len(_trk)
                        _px = float(_ck[-1])
                        if _fd == "UP":
                            # target tier scales with momentum (user
                            # 2026-08-07: "1R 2R or 3R based on the
                            # momentum") — kronos |exp| is the gauge.
                            # 1R bank is the validated base; runners
                            # are guidance, unvalidated.
                            _ex = abs(float(_fv["exp_move_pct"] or 0))
                            _rr = 3.0 if _ex >= 5 else \
                                2.0 if _ex >= 3 else 1.0
                            _rk = _px + _rr * 1.5 * _a14
                            _run = ("" if _rr == 1.0 else
                                    f" · runner `{_rk:g}` ({_rr:g}R — "
                                    f"momentum-scaled)")
                            _lvl = (f"\nentry `{_px:g}` · SL "
                                    f"`{_px - 1.5 * _a14:g}` · TP1 "
                                    f"`{_px + 1.5 * _a14:g}` (bank "
                                    f"{'100%' if _rr == 1.0 else 'half'}"
                                    f" at 1R){_run}")
                    except Exception:
                        pass
                    # 📵 MUTE (user 2026-09-03, "mute 3"): the kronos
                    # family bleeds live (KR-APPROVED -17R); a flip is
                    # information, not an entry. Records unchanged.
                    # Revert: _mute_krf -> tg.send.
                    _mute_krf = (lambda _m: (False, "muted"))
                    ok, _ = _mute_krf(
                        f"🔄 *KRONOS FLIP* — "
                        f"{_fs.replace('USDT', '')} read changed "
                        f"{_prev} → *{_fd}* "
                        f"({_fv['exp_move_pct']:+.1f}% · path "
                        f"{_fv['path_low_pct']:+.1f}%.."
                        f"{_fv['path_high_pct']:+.1f}%)\n"
                        f"{_act}{_lvl}")
                    n_alerts += 1 if ok else 0
                    if ok:
                        _FLIP_BUZZED[_fs] = _newd

    # 🎯 WATCHLIST SENTRY (user 2026-08-07: "I need to know EXACTLY
    # when to take the trade... best entry point... 24/7 readings") —
    # the VALIDATED entry stack (score + pullback/confirmation timing,
    # the machinery under the 73-88% cells) runs on every flagged coin
    # every cycle. Buzzes on escalation to TAKE_NOW — the measured
    # entry moment — with the full plan; GET_READY sends one heads-up.
    # Kronos is color. Flip-entries were killed by the 30-coin verdict
    # (-0.05R); THIS is the honest "enter now" signal.
    _sentry_fires: list = []
    for _ss in _watch_syms:
        try:
            _d1s = binance_client.get_klines(_ss, "1h", limit=400)
            _d4s = binance_client.get_klines(_ss, "4h", limit=200)
            if _d1s is None or len(_d1s) < 60:
                continue
            _rs = es.score_from_data(_ss, _d1s, df_4h=_d4s,
                                     oi_hist=None, pct_24h=0.0,
                                     skip_deriv=True)
            _sd_s = _rs.get("side")
            _sc_s = float(_rs.get("score") or 0)
            if _sd_s not in ("LONG", "SHORT") or _sc_s < 60:
                _SENTRY_PREV[_ss] = "NONE"
                continue
            _cls = _d1s["close"].astype(float).tolist()
            _his = _d1s["high"].astype(float).tolist()
            _los = _d1s["low"].astype(float).tolist()
            _epx = float(_cls[-1])
            _trs = [max(_his[i] - _los[i],
                        abs(_his[i] - _cls[i - 1]),
                        abs(_los[i] - _cls[i - 1]))
                    for i in range(len(_cls) - 14, len(_cls))]
            _a14 = sum(_trs) / len(_trs)
            if _a14 <= 0:
                continue
            if _sd_s == "LONG":
                _stp = min(_los[-10:]) - 0.25 * _a14
                if not (0 < _epx - _stp <= 4 * _a14):
                    _stp = _epx - 1.5 * _a14
                _t1s = _epx + (_epx - _stp)
                _t2s = _epx + 2 * (_epx - _stp)
            else:
                _stp = max(_his[-10:]) + 0.25 * _a14
                if not (0 < _stp - _epx <= 4 * _a14):
                    _stp = _epx + 1.5 * _a14
                _t1s = _epx - (_stp - _epx)
                _t2s = _epx - 2 * (_stp - _epx)
            _et = entry_timing.entry_signal(_ss, _sd_s, _epx,
                                            stop=_stp, df=_d1s)
            _st_s = _et.get("status")
            _prev_s = _SENTRY_PREV.get(_ss)
            _SENTRY_PREV[_ss] = _st_s
            _kv_s = _kr_get(_ss, _sd_s) if _kr_ok else None
            _krl = (f"🔮 {_kv_s.get('direction')} "
                    f"{float(_kv_s.get('exp_move_pct') or 0):+.1f}%/24h"
                    if _kv_s else "🔮 no fresh read")
            _b_s = _ss.replace("USDT", "")
            # 🧪 desk proof (user 2026-08-11: "I want that on the
            # decision desk to be tested as well") — every sentry
            # ENTRY becomes a shadow trade so the 18-coin watch builds
            # its own honest live record, 7-day hold on the desk.
            if _st_s == "TAKE_NOW" and _prev_s != "TAKE_NOW":
                _sig_s = {"symbol": _ss, "base": _b_s, "side": _sd_s,
                          "tier": _rs.get("tier") or "SENTRY",
                          "score": _sc_s, "entry": _epx,
                          "stop": _stp, "tp1": _t1s, "tp2": _t2s,
                          "hot": bool(_et.get("hot"))}
                store.record_signal("sentry", _sig_s)
                _sentry_fires.append(_sig_s)
            if (_st_s == "TAKE_NOW" and _prev_s != "TAKE_NOW"
                    and store.should_alert(
                        f"sentry:{_ss}:{_sd_s}:tn", 4 * 3600)):
                _hot_s = " · ⚡HOT" if _et.get("hot") else ""
                # 📇 coin grade (user 2026-08-15: the deep-dive table
                # travels with every alert) — this exact signal's
                # measured 4-month record ON THIS COIN.
                _gr = getattr(config, "SENTRY_GRADES", {}).get(_ss)
                _grl = ""
                if _gr:
                    _hint = (" — history says SIZE DOWN or skip"
                             if _gr[0] == "🔴"
                             else " — unmeasured, treat as new"
                             if _gr[0] == "⚪" else "")
                    _grl = (f"\n{_gr[0]} this coin's record on this "
                            f"signal: {_gr[1]}{_hint}")
                ok, _ = _MUTE_R9(  # 📵 ROSTER-9 mute 2026-09-10
                    f"🎯🔥 *ENTRY — {_b_s} {_sd_s}* · confidence "
                    f"{_sc_s:.0f}/100{_hot_s}\n"
                    f"entry `{_epx:g}` · SL `{_stp:g}` · TP1 "
                    f"`{_t1s:g}` (bank) · TP2 `{_t2s:g}`\n{_krl}"
                    f"{_grl}\n"
                    f"_pullback + confirmation candle just completed "
                    f"— the validated entry moment on your coin. Bank "
                    f"at TP1; runner to TP2 only if ⚡HOT._")
                n_alerts += 1 if ok else 0
            # 🔇 GET_READY pre-alerts MUTED 2026-08-10 (user: entry
            # points ONLY). State machine keeps tracking so the
            # 🎯🔥 escalation still fires at the right moment.
        except Exception as _sn_exc:
            print(f"  sentry {_ss}: {_sn_exc}", flush=True)

    # 🚀 MOONSHOT DESK (user 2026-08-09 "bestest build") — the
    # SEPARATE big-move desk: 🔥 social heat (LunarCrush, one call
    # covers the universe) + ⛽ positioning fuel (Coinalyze, 12-coin
    # rotation ≈ full universe every 25 min) + 🏗 base + ⏱ confirmed
    # break, fused per coin over the top-60. Since GEN 16.4 (user
    # 2026-09-28) its conf 55-64 fires hold the demo's top seat, so
    # they ride the same ranked list run_gen10 mirrors — behind
    # GEN10_ENTRY_HOLD like every other demo stream. Watch
    # snapshots are stored so every future BMT-class runner becomes
    # measurable precursor data.
    _moon_fires, _moon_watch = [], []
    try:
        _mu = binance_client.get_top_symbols(
            moonshot_desk.UNIVERSE_N)["symbol"].tolist()
        _now_m = time.time()
        _soc = moonshot_desk.map_social(lunarcrush.coin_list())
        for _ms in _mu:
            _sv = _soc.get(_ms)
            if _sv:
                _MOON_SOC.setdefault(_ms, []).append(
                    (_now_m, _sv.get("alt_rank"), _sv.get("inter")))
                if len(_MOON_SOC[_ms]) > 320:
                    _MOON_SOC[_ms] = _MOON_SOC[_ms][-320:]
        _rot0 = _MOON_ROT[0] % max(1, len(_mu))
        _MOON_ROT[0] = (_rot0 + 12) % max(1, len(_mu))
        for _ms in _mu[_rot0:_rot0 + 12]:
            try:
                _mkt = cz.resolve_perp(_ms)
                if not _mkt:
                    continue
                _oi = cz.oi_history(_mkt, "1hour", days=2)
                _lsr = cz.long_short_history(_mkt, "1hour", days=2)
                _fu = (cz.current_funding([_mkt]) or {}).get(_mkt)
                _d_oi = _d_ls = None
                if _oi is not None and len(_oi) >= 25 and \
                        len(_oi.columns):
                    _c0 = _oi.columns[0]
                    if float(_oi[_c0].iloc[-25]) > 0:
                        _d_oi = (float(_oi[_c0].iloc[-1])
                                 / float(_oi[_c0].iloc[-25]) - 1) * 100
                if _lsr is not None and len(_lsr) >= 25 and \
                        len(_lsr.columns):
                    _c1 = _lsr.columns[0]
                    _d_ls = float(_lsr[_c1].iloc[-1]) - \
                        float(_lsr[_c1].iloc[-25])
                _MOON_POS[_ms] = {"d_oi": _d_oi, "d_ls": _d_ls,
                                  "fund": _fu, "t": _now_m}
            except Exception:
                continue
        _moon_fires, _moon_watch = moonshot_desk.scan(
            _mu, _MOON_SOC, _MOON_POS, binance_client.get_klines,
            _kr_get if _kr_ok else None)
    except Exception as _mn_exc:
        print("  moonshot error:", _mn_exc, flush=True)
    for p in _moon_fires:
        store.record_signal("moonshot", p)
    for p in _moon_watch:
        store.record_signal("moon_watch", p)
    # 2026-08-15 user order 7: MOONSHOT buzz muted until GREEN.
    # 📵 ROSTER-9 (2026-09-10): "moonshot — audible even when
    # desk-red, only conf 55-64" (the measured 75%/+0.933R n=28
    # cell). tier=None removes the greens gate; the band does the
    # judging. Revert: min_conf=0, tier="moonshot".
    _push(list(_moon_fires), "moon", _fmt_moonshot, min_conf=55,
          max_conf=64, tier=None, cooldown=3 * 3600)

    # 🔮 KRONOS APPROVED desk tier (user 2026-08-03: "can the 86% be
    # treated separately?") — every elite-stream signal where Kronos
    # agrees, REGARDLESS of the other 🎯 gates. The live forward
    # record of the backtest's agree bucket (86%/+0.34R, n=36) at its
    # natural breadth. Desk-only: no buzz, no votes.
    _kr_appr = []
    _kr_strong = []      # ⚡🔮 silent proving tier (fills under _kr_ok)
    if _kr_ok:
        _ka_seen: set = set()
        _ka_extra = [0]          # on-demand forecast budget this cycle
        # ⚡ EARLY MOVERS + 🚀 EARLY-LANE added 2026-08-11 (user:
        # "fresh movers, take now, apex, early movers with kronos
        # agreement should land on telegram immediately").
        for _ka_src, _ka_pool in (("🏆 APEX", apex),
                                  ("🌟 EARLY ELITE", elite_early),
                                  ("🌱 FRESH", fresh_m),
                                  ("✅🔥 TAKE NOW", tn_hot),
                                  ("🚀 EARLY-LANE", em_big),
                                  ("⚡ EARLY MOVERS", _em_rest)):
            for _kp in _ka_pool:
                _kk = (_kp.get("symbol"), _kp.get("side"))
                if _kk in _ka_seen or not _kk[0]:
                    continue
                _ka_seen.add(_kk)
                _kv2 = _kr_get(_kk[0], _kk[1])
                if not _kv2:
                    # 2026-08-11: don't silently skip a candidate just
                    # because the budgeted capture loop hadn't reached
                    # it — fetch a read on demand (in-zone candidates
                    # only, small extra budget) so an agreeing setup
                    # actually reaches Telegram instead of being lost
                    # to cache timing. ~2.3s each; capped per cycle.
                    if _ka_extra[0] >= KR_APPROVE_EXTRA or \
                            not _in_zone(_kp):
                        continue
                    _ka_extra[0] += 1
                    try:
                        _kv2 = kf.forecast(_kk[0], "1h", horizon=24)
                    except Exception:
                        _kv2 = None
                    if _kv2:
                        _KR_CACHE[_kk[0]] = {"t": time.time(),
                                             "s": _kv2}
                if not _kv2:
                    continue
                if ((_kv2.get("direction") == "UP"
                     and _kk[1] == "LONG")
                        or (_kv2.get("direction") == "DOWN"
                            and _kk[1] == "SHORT")):
                    _kp2 = dict(_kp)
                    _kp2["kr_dir"] = _kv2.get("direction")
                    _kp2["kr_exp"] = _kv2.get("exp_move_pct")
                    _kp2["kr_src"] = _ka_src
                    _kr_appr.append(_kp2)
        for p in _kr_appr:
            store.record_signal("kr_approved", p)
        # 💎 ELITE CONVICTION buzz rule (user 2026-08-15 refinement,
        # the PORTAL lesson): approved MAX/HIGH → always buzz;
        # UNAPPROVED MAX/HIGH → buzz ONLY when 🔮 kronos agrees (the
        # rescue — "unapproved skippable, but kronos agrees on high
        # and max should be notified"); unapproved with no agreement
        # stays SILENT (the 48.5% coin-flip junk). On-demand reads
        # capped at 2/cycle for the unapproved candidates.
        _ec_buzz = []
        _ec_extra = [0]
        for _pe in _ec_mh:
            if _pe.get("appr"):
                _ec_buzz.append(_pe)
                continue
            # 💎🔄 RE-QUALIFIED (user 2026-08-19): a coin that already
            # ran, went quiet, and now qualifies MAX/HIGH again is a
            # NEW setup — it buzzes approved OR unapproved so he knows
            # when to get back in. The message says which it is.
            if _pe.get("requal"):
                _ec_buzz.append(_pe)
                continue
            # 💎🏆 an unapproved A-GRADE fire buzzes without the kronos
            # ticket (user 2026-10-04; the study did not condition on
            # approval). Conf is stamped here so the grade can be read.
            _sa3 = _seat_of(_pe["symbol"], _pe["side"])
            if _sa3 is not None:
                if _pe.get("conf") is None:
                    try:
                        _pe["conf"] = best_board.confidence(
                            _pe.get("symbol"), _pe.get("side"))
                    except Exception:
                        pass
                if _elite_grade(_pe, _pe.get("conf"), _sa3) == "A":
                    _ec_buzz.append(_pe)
                    continue
            _kv3 = _kr_get(_pe["symbol"], _pe["side"])
            if not _kv3 and _ec_extra[0] < 2:
                _ec_extra[0] += 1
                try:
                    _kv3 = kf.forecast(_pe["symbol"], "1h",
                                       horizon=24)
                    if _kv3:
                        _KR_CACHE[_pe["symbol"]] = {
                            "t": time.time(), "s": _kv3}
                except Exception:
                    _kv3 = None
            if _kv3 and ((_kv3.get("direction") == "UP"
                          and _pe["side"] == "LONG")
                         or (_kv3.get("direction") == "DOWN"
                             and _pe["side"] == "SHORT")):
                _ec_buzz.append(dict(_pe, kr_rescue=True))
        for _pe in _ec_buzz:
            try:
                _pe["conf"] = best_board.confidence(
                    _pe.get("symbol"), _pe.get("side"))
            except Exception:
                pass
            store.record_signal("elite_conv", _pe)
            _ego_add(_pe)          # 🔬 ignition grading watch
        _push_elite(list(_ec_buzz))
        # ⚡🔮 KR-STRONG proving tier (user 2026-08-15: "testing
        # strong elite convictions with kronos") — SILENT: no buzz,
        # no board card yet. Cache-only reads, zero extra forecast
        # budget. The shadow desk tier builds the live record in
        # parallel with the backtest_krstrong verdict; a board and
        # telegram voice ship ONLY if both come back green, as a
        # SEPARATE stream. Nothing existing is touched.
        for _sp in (r.get("strong") or []):
            _sv = _kr_get(_sp.get("symbol"), _sp.get("side"))
            if not _sv:
                continue
            if ((_sv.get("direction") == "UP"
                 and _sp.get("side") == "LONG")
                    or (_sv.get("direction") == "DOWN"
                        and _sp.get("side") == "SHORT")):
                _sp2 = dict(_sp)
                _sp2["kr_dir"] = _sv.get("direction")
                _sp2["kr_exp"] = _sv.get("exp_move_pct")
                _kr_strong.append(_sp2)
        for _sp2 in _kr_strong:
            store.record_signal("kr_strong", _sp2)
        # ⚡🔮 KR-STRONG PREMIUM bell (user 2026-09-13, VALIDATED
        # .krs_cell_validate): TP1 at 1.0-1.5R + calm kronos read
        # (|exp| < 3%) + LONG = 83.1% / +1.072R live (n=83), thirds
        # all green, drop-3-best still 80.8%/+0.936R. ~3-4 fires/day
        # — buzz-worthy. Cap 2/cycle, 4h per coin.
        try:
            # (per-cycle cap REMOVED, user 2026-09-13: "can be more
            # as per needed" — every qualifying premium fire buzzes
            # immediately; the 4h per-coin cooldown stays so one
            # coin can't spam re-fires of the same trade.)
            _kp_sent = 0
            for _sp2 in _kr_strong:
                try:
                    if (_sp2.get("side") or "").upper() != "LONG":
                        continue
                    _kp_e = float(_sp2.get("entry") or 0)
                    _kp_s = float(_sp2.get("stop") or 0)
                    _kp_t = float(_sp2.get("tp1") or 0)
                    if min(_kp_e, _kp_s, _kp_t) <= 0:
                        continue
                    _kp_rr = (abs(_kp_t - _kp_e)
                              / max(1e-12, abs(_kp_e - _kp_s)))
                    _kp_x = abs(float(_sp2.get("kr_exp") or 99))
                    if not (1.0 <= _kp_rr < 1.5 and _kp_x < 3):
                        continue
                    if _bstock_quiet(_sp2.get("symbol")):
                        continue
                    if not store.should_alert(
                            f"krsprem:{_sp2['symbol']}:LONG",
                            4 * 3600):
                        continue
                    _kp_t2 = (f" · TP2 `{float(_sp2['tp2']):g}`"
                              if _sp2.get("tp2") else "")
                    # 🔔 back on the phone 2026-10-19 (user: "bring KR STRONG
                    # PREMIUM rings back"); muted 2026-10-14 → 10-19. The old
                    # 83% claim is gone: the full-ledger cell is 58% / +0.41R
                    # (114). The read below is information, never a gate.
                    try:
                        _kp_btc = _btc_day_pct()
                    except Exception:
                        _kp_btc = None
                    try:
                        _kp_scf = float(_sp2.get("score"))
                    except (TypeError, ValueError):
                        _kp_scf = None
                    _kp_bits = " · ".join([
                        (f"✅ BTC {_kp_btc:+.2f}% today" if (_kp_btc is not None and _kp_btc >= GATE_BTC_MIN)
                         else f"⚠️ BTC {_kp_btc:+.2f}% today" if _kp_btc is not None else "🟡 BTC today ?"),
                        (f"✅ score {_kp_scf:g}" if (_kp_scf is not None and _kp_scf < 90)
                         else f"⚠️ score {_kp_scf:g}" if _kp_scf is not None else "🟡 score ?")])
                    ok, _ = (tg.send if (TG_KR_PREMIUM and _green("kr_premium", _sp2.get("symbol"), "LONG"))   # 🟢 2026-12-09
                             else _MUTE_R9)(   # 2026-11-07 concise card · switch 2026-11-17
                        f"⚡🔮 *KR-STRONG PREMIUM — {_sp2.get('base')} LONG · TAKE · "
                        f"{rung_stats.pkt_hm(time.time())} PKT*\n"
                        f"entry `{_kp_e:g}` · SL `{_kp_s:g}` · TP1 `{_kp_t:g}`{_kp_t2} · "
                        f"TP1 {_kp_rr:.2f}R away · kronos {_sp2.get('kr_dir')} {_kp_x:+.1f}%\n"
                        f"{_kp_bits} · cell 58% / +0.41R (114) · both ✅ 65% / +0.56R (71) · bank at TP1")
                    n_alerts += 1 if ok else 0
                    if ok:
                        _tg_rang("kr_premium", dict(_sp2, side="LONG"))
                    # records-only stamp of the bell that rang, so the
                    # 🏦 TP1 watch can see it (user 2026-10-12); the
                    # premium bell itself is unchanged.
                    try:
                        store.record_signal("kr_premium_bell", _sp2)
                    except Exception:
                        pass
                    _kp_sent += 1
                except Exception:
                    continue
        except Exception as _kp_exc:
            print("  krs-premium buzz error:", _kp_exc, flush=True)
        # 🔮✅ buzz (user 2026-08-05: "kronos with apex / take now /
        # fresh mover / early elite approved should be on telegram") —
        # the live face of the validated agree bucket (86%/+0.34R,
        # n=138 backtest; desk tier kr_approved is the binding jury).
        # 📵 BUZZ DIET (user 2026-08-29): 🔮✅ KR-APPROVED buzz off
        # the roster. Desk tier kr_approved keeps judging silently.
        # Revert: uncomment.
        # _push([p for p in _kr_appr if _in_zone(p)], "krapp",
        #       _fmt_kr_approved, min_conf=0)

    if not _kr_ok:
        # kronos down → the rescue can't be judged; buzz the approved
        # elite conviction fires so the stream never goes fully dark.
        _ec_buzz = [p for p in _ec_mh if p.get("appr")]
        for _pe in _ec_mh:      # 💎🏆 unapproved A-grade still buzzes
            _sa4 = _seat_of(_pe["symbol"], _pe["side"])
            if _pe.get("appr") or _sa4 is None:
                continue
            if _pe.get("conf") is None:
                try:
                    _pe["conf"] = best_board.confidence(
                        _pe.get("symbol"), _pe.get("side"))
                except Exception:
                    pass
            if _elite_grade(_pe, _pe.get("conf"), _sa4) == "A":
                _ec_buzz.append(_pe)
        for _pe in _ec_buzz:
            try:
                _pe["conf"] = best_board.confidence(
                    _pe.get("symbol"), _pe.get("side"))
            except Exception:
                pass
            store.record_signal("elite_conv", _pe)
            _ego_add(_pe)          # 🔬 ignition grading watch
        _push_elite(list(_ec_buzz))

    # ⭐🥇 / 💎🥇 PRIME PAIRS — pairing pass. Runs after both elite pushes
    # so this cycle's elite_star records are already in the DB. A star fire
    # takes the ⭐🥇 bell only (never both). Records + desk open for EVERY
    # band; the bell applies the user's band list and its own switch.
    try:
        import json as _json_pp
        _now_pp = time.time()
        _paired_pp = set()
        for _kind, _stream_pp, _tier_pp, _bands_pp, _on_pp in (
                ("star", "elite_star", "star_prime", STAR_PRIME_BANDS,
                 TG_STAR_PRIME),
                ("conv", "elite_conv", "conv_prime", CONV_PRIME_BANDS,
                 TG_CONV_PRIME),
                ("trigkr", "trig_strong_kr", "trigkr_prime", None,
                 TG_TRIGKR_PRIME),
                ("leg2", "second_leg", "leg2_prime", None,
                 TG_LEG2_PRIME),
                # ⭐🤝 2026-11-07: the three star pairs, each its own card + tier
                ("startrig", "elite_star", "star_trig", None, TG_STAR_TRIG),
                ("startn", "elite_star", "star_takenow", None, TG_STAR_TAKENOW),
                ("starv2", "elite_star", "star_apexv2", None, TG_STAR_APEXV2)):
            for _sg in store.recent_by_stream(_stream_pp, 80):
                try:
                    _ts_pp = float(_sg.get("ts") or 0)
                    if _now_pp - _ts_pp > (STAR_PAIR_FRESH if _kind in STAR_PAIR_KINDS
                                           else PRIME_PAIR_FRESH):
                        continue
                    _sym_pp = _sg.get("symbol")
                    _sd_pp = (_sg.get("side") or "").upper()
                    if not _sym_pp or (_kind, _sym_pp, _sd_pp) in _paired_pp:
                        continue
                    if (_kind == "conv" and store.seen_between(
                            "elite_star", _sym_pp, _sd_pp,
                            _ts_pp - 900, _ts_pp + 900)):
                        continue
                    _pts_pp = _pair_partner_ts(_kind, _sym_pp, _sd_pp, _ts_pp)
                    if _pts_pp is None:
                        continue
                    if not (_sg.get("entry") and _sg.get("stop")
                            and _sg.get("tp1")):
                        continue
                    if not store.should_alert(
                            f"{_tier_pp}:{_sym_pp}:{_sd_pp}",
                            int(PAIR_KEY_H.get(_kind, 3.0) * 3600)):
                        continue
                    _paired_pp.add((_kind, _sym_pp, _sd_pp))
                    try:
                        _ex_pp = _json_pp.loads(_sg.get("extra") or "{}")
                    except Exception:
                        _ex_pp = {}
                    _conf_pp = _ex_pp.get("conf")
                    if _conf_pp is None:
                        try:   # the fire carried no conf — read the board now
                            _conf_pp = best_board.confidence(_sym_pp, _sd_pp)
                        except Exception:
                            _conf_pp = None
                    _band_pp = _conf_band(_conf_pp)
                    _sig_pp = {"symbol": _sym_pp,
                               "base": _sg.get("base")
                               or str(_sym_pp).replace("USDT", ""),
                               "side": _sd_pp, "entry": _sg.get("entry"),
                               "stop": _sg.get("stop"), "tp1": _sg.get("tp1"),
                               "tp2": _sg.get("tp2"), "tier": _sg.get("tier"),
                               "score": _sg.get("score"), "conf": _conf_pp,
                               "band": _band_pp, "elite_ts": _ts_pp}
                    _px_pp = None
                    try:
                        _px_pp = binance_client.get_ticker_price(_sym_pp)
                    except Exception:
                        _px_pp = None
                    store.record_signal(_tier_pp, _sig_pp)
                    shadow_trader.open_from_signal(_tier_pp, _sig_pp, _px_pp)
                    if _kind == "star":
                        # 🎮 GEN 17.2 P5 seat feed (user 2026-10-14: "elite
                        # star … if its aligned with prime"): the star
                        # fire's own plan, every band.
                        _DEMO_SP.append(dict(
                            _sig_pp, src="star_prime",
                            score=float(_sig_pp.get("score") or 85),
                            burst=0.0, fired_at=_now_pp))
                        del _DEMO_SP[:-12]
                    elif _kind == "startrig":
                        # 🎮 GEN 19 seat feed (user 2026-11-07): the star's plan, seated
                        # at the second fire (71% / +0.18R entered, 77)
                        _DEMO_ST.append(dict(
                            _sig_pp, src="star_trig",
                            score=float(_sig_pp.get("score") or 85),
                            burst=0.0, fired_at=_now_pp))
                        del _DEMO_ST[:-12]
                    elif _kind == "starv2":
                        # 🎮 GEN 19 seat feed: STAR × APEX V2 at the second fire (83% / +0.75R, 12)
                        _DEMO_SV2.append(dict(
                            _sig_pp, src="star_apexv2",
                            score=float(_sig_pp.get("score") or 85),
                            burst=0.0, fired_at=_now_pp))
                        del _DEMO_SV2[:-12]
                    _bell_pp = ("off" if not _on_pp else
                                "band-out" if (_bands_pp is not None
                                               and _band_pp not in _bands_pp) else
                                "class-out" if not tg_roster.class_ok(_tier_pp, _sym_pp) else   # 📱 roster 2026-11-17
                                "quiet" if _bstock_quiet(_sym_pp) else
                                "green-out" if not _green(_tier_pp, _sym_pp, _sd_pp, _now_pp) else "due")   # 🟢 2026-12-09: of the pairs only the second leg × PRIME is on the list (coins, every hour)
                    if _bell_pp == "due":
                        ok, _m_pp = tg.send(_rule_card(
                            _fmt_pair_card(
                                _kind, _sig_pp,
                                float(_px_pp or _sig_pp["entry"]), _now_pp, _pts_pp)
                            + _kr_note(_sig_pp), _sig_pp, _tier_pp))
                        n_alerts += 1 if ok else 0
                        _bell_pp = "sent" if ok else f"failed: {_m_pp}"
                        if ok:
                            _tg_rang(_tier_pp, _sig_pp)
                    print(f"  [prime-pair] {_kind} {_sym_pp} {_sd_pp} "
                          f"band={_band_pp} bell={_bell_pp}", flush=True)
                except Exception as _pp1:
                    print("  prime-pair item error:", _pp1, flush=True)
    except Exception as _pp_exc:
        print("  prime-pair error:", _pp_exc, flush=True)

    # 💥🥇 PRIME × STRONG TRIGGER — records-only pass (user 2026-10-19). The
    # anchor is the 🥇 PRIME fire (its own plan is the trade, as the study
    # measured); the partner is a 💥 strong trigger on the same coin + side
    # 2h before → 30 min after it. 2026-10-24 (user): the pass now also feeds
    # the demo (GEN 18.2, 5th rung, flat 10x) and rings its own 💥🥇 bell
    # (TG_PRIME_TRIG); the desk tier prime_trig records every fire as before.
    try:
        import json as _json_pt
        _now_pt = time.time()
        try:
            _btc_pt = _btc_day_pct()
        except Exception:
            _btc_pt = None
        for _sg in store.recent_by_stream("prime", 80):
            try:
                _ts_pt = float(_sg.get("ts") or 0)
                if _now_pt - _ts_pt > PRIME_PAIR_FRESH:
                    continue
                _sym_pt = _sg.get("symbol")
                _sd_pt = (_sg.get("side") or "").upper()
                if not _sym_pt or _sd_pt not in ("LONG", "SHORT"):
                    continue
                if not (_sg.get("entry") and _sg.get("stop") and _sg.get("tp1")):
                    continue
                if not store.seen_between(
                        "trig_strong", _sym_pt, _sd_pt,
                        _ts_pt - PRIME_PAIR_BEFORE,
                        _ts_pt + PRIME_PAIR_AFTER):
                    continue
                if not store.should_alert(
                        f"prime_trig:{_sym_pt}:{_sd_pt}", int(3.0 * 3600)):
                    continue
                try:
                    _ex_pt = _json_pt.loads(_sg.get("extra") or "{}")
                except Exception:
                    _ex_pt = {}
                _conf_pt = _ex_pt.get("conf")
                if _conf_pt is None:
                    try:   # PRIME carries no conf — read the board now
                        _conf_pt = best_board.confidence(_sym_pt, _sd_pt)
                    except Exception:
                        _conf_pt = None
                _sig_pt = {"symbol": _sym_pt,
                           "base": _sg.get("base")
                           or str(_sym_pt).replace("USDT", ""),
                           "side": _sd_pt, "entry": _sg.get("entry"),
                           "stop": _sg.get("stop"), "tp1": _sg.get("tp1"),
                           "tp2": _sg.get("tp2"), "tier": _sg.get("tier"),
                           "score": _sg.get("score"), "conf": _conf_pt,
                           "band": _conf_band(_conf_pt), "prime_ts": _ts_pt,
                           "atr_pct": _ex_pt.get("atr_pct"), "c6": _ex_pt.get("c6"),
                           "btc_day": _btc_pt, "partner": "trig_strong"}
                _rd_pt = _prime_read(_sig_pt, _now_pt, _btc_pt)
                _sig_pt["read"] = "pass" if _rd_pt[0] else "fail"
                _sig_pt["read_line"] = _rd_pt[1]
                _px_pt = None
                try:
                    _px_pt = binance_client.get_ticker_price(_sym_pt)
                except Exception:
                    _px_pt = None
                store.record_signal("prime_trig", _sig_pt)
                shadow_trader.open_from_signal("prime_trig", _sig_pt, _px_pt)
                # 🎮 GEN 18.2 seat feed (user 2026-10-24: "move it to demo trading
                # with full leverage") — the PRIME plan, every band, flat 10x.
                _DEMO_PT.append(dict(_sig_pt, src="prime_trig",
                                     score=float(_sig_pt.get("score") or 85),
                                     burst=0.0, fired_at=_now_pt))
                del _DEMO_PT[:-12]
                # 💥🥇 bell (user 2026-10-24: "on our telegram notifications we have
                # this buzzed as well"); the switch above silences it.
                _bell_pt = "off"
                if (TG_PRIME_TRIG and tg_roster.class_ok("prime_trig", _sym_pt)   # 📱 coins only (roster 2026-11-17)
                        and not _bstock_quiet(_sym_pt)
                        and _green("prime_trig", _sym_pt, _sd_pt, _now_pt)):   # 🟢 2026-12-09: longs 21–01 / 01–05 · shorts 01–05 / 05–09 / 09–13 / 21–01
                    try:
                        ok, _m_pt = tg.send(_rule_card(_fmt_prime_trig(
                            _sig_pt, float(_px_pt or _sig_pt["entry"]), _now_pt)
                            + _kr_note(_sig_pt), _sig_pt, "prime_trig"))
                        n_alerts += 1 if ok else 0
                        _bell_pt = "sent" if ok else f"failed: {_m_pt}"
                        if ok:
                            _tg_rang("prime_trig", _sig_pt)
                    except Exception as _pb_exc:
                        _bell_pt = f"error: {_pb_exc}"
                print(f"  [prime-trig] {_sym_pt} {_sd_pt} band={_sig_pt['band']} "
                      f"read={_sig_pt['read']} bell={_bell_pt}", flush=True)
            except Exception as _pt1:
                print("  prime-trig item error:", _pt1, flush=True)
    except Exception as _pt_exc:
        print("  prime-trig error:", _pt_exc, flush=True)

    # 🏆²👑 APEX V2 × ONE TRADE — records-only pass (user 2026-10-19). The
    # anchor is the 🏆² APEX V2 fire (its plan is the trade); the partner is a
    # 👑 ONE TRADE pick on the same coin + side 2h before → 30 min after it.
    # The hour's verdict lands later from the ignition watch (apex_one_1h).
    # No bell: TG_APEX_ONE is False and no send path exists here.
    try:
        import json as _json_ao
        _now_ao = time.time()
        try:
            _btc_ao = _btc_day_pct()
        except Exception:
            _btc_ao = None
        for _sg in store.recent_by_stream("apex_v2", 60):
            try:
                _ts_ao = float(_sg.get("ts") or 0)
                if _now_ao - _ts_ao > PRIME_PAIR_FRESH:
                    continue
                _sym_ao = _sg.get("symbol")
                _sd_ao = (_sg.get("side") or "").upper()
                if not _sym_ao or _sd_ao not in ("LONG", "SHORT"):
                    continue
                if not (_sg.get("entry") and _sg.get("stop") and _sg.get("tp1")):
                    continue
                if not store.seen_between(
                        "one_trade", _sym_ao, _sd_ao,
                        _ts_ao - PRIME_PAIR_BEFORE,
                        _ts_ao + PRIME_PAIR_AFTER):
                    continue
                if not store.should_alert(
                        f"apex_one:{_sym_ao}:{_sd_ao}", int(3.0 * 3600)):
                    continue
                try:
                    _ex_ao = _json_ao.loads(_sg.get("extra") or "{}")
                except Exception:
                    _ex_ao = {}
                _conf_ao = _ex_ao.get("conf")
                if _conf_ao is None:
                    try:   # APEX V2 carries no conf — read the board now
                        _conf_ao = best_board.confidence(_sym_ao, _sd_ao)
                    except Exception:
                        _conf_ao = None
                _sig_ao = {"symbol": _sym_ao,
                           "base": _sg.get("base")
                           or str(_sym_ao).replace("USDT", ""),
                           "side": _sd_ao, "entry": _sg.get("entry"),
                           "stop": _sg.get("stop"), "tp1": _sg.get("tp1"),
                           "tp2": _sg.get("tp2"), "tier": _sg.get("tier"),
                           "score": _sg.get("score"), "conf": _conf_ao,
                           "band": _conf_band(_conf_ao), "apex_ts": _ts_ao,
                           "heat": _ex_ao.get("heat"), "btc_day": _btc_ao,
                           "partner": "one_trade"}
                _px_ao = None
                try:
                    _px_ao = binance_client.get_ticker_price(_sym_ao)
                except Exception:
                    _px_ao = None
                store.record_signal("apex_one", _sig_ao)
                shadow_trader.open_from_signal("apex_one", _sig_ao, _px_ao)
                print(f"  [apex-one] {_sym_ao} {_sd_ao} band={_sig_ao['band']} "
                      f"heat={_sig_ao['heat']} bell=off (1h verdict follows)", flush=True)
            except Exception as _ao1:
                print("  apex-one item error:", _ao1, flush=True)
    except Exception as _ao_exc:
        print("  apex-one error:", _ao_exc, flush=True)

    # 💯 CONVICTION v2 (user 2026-08-23: "remove kronos its not even
    # proven effective anyway... make it better somehow"). Kronos is
    # OUT — the old 88.6% backtest cell collapsed to 39% live, and
    # standalone Kronos measured -26R. The v2 gate keeps ONLY
    # discriminators that measured green in BOTH history halves on
    # the 387-fire entry study (.conv_gate_pick, n=147): CONFIRMED
    # entry (fast30 pullback+confirm) + score>=82 (user's floor) +
    # 🚀 approved + burst<85 at the card (the anti-chase law: a
    # maxed thrust AT the signal measured -0.218R). Measured cell:
    # 70.7% win · +0.130R after fees (+0.076R older / +0.187R
    # recent). Bonus: no Kronos = the stream no longer goes dark
    # when the model is down. The live desk ledger outranks this
    # backtest too — 39% taught us that.
    _conv = []
    for _cp in _f30:
        if float(_cp.get("score") or 0) < 82:
            continue
        try:
            # construct fidelity: the cell banks TP1 at ~1:1 — a
            # plan whose TP1 pays < ~1R isn't the measured trade.
            _rk = abs(float(_cp["entry"]) - float(_cp["stop"]))
            _rw = abs(float(_cp["tp1"]) - float(_cp["entry"]))
            if _rk <= 0 or _rw / _rk < 0.95:
                continue
        except (KeyError, TypeError, ValueError):
            continue
        try:
            _cd9 = binance_client.get_klines(_cp["symbol"], "1h",
                                             limit=120)
            if not _vb_w.lane_approved(_cd9, _cp.get("side")):
                continue
            _cb9, _cbd9, _ = _vb_w.lane_velocity_burst(_cd9)
            _cb9 = (float(_cb9)
                    if (_cbd9 or "").upper()
                    == (_cp.get("side") or "").upper() else 0.0)
            if _cb9 >= 85:
                continue      # thrust already spent — not the cell
        except Exception:
            continue
        _conv.append(dict(_cp, burst=_cb9))
    for p in _conv:
        store.record_signal("conviction_v2", p)
    # 📵 BUZZ DIET (user 2026-08-29): 💯 v2 buzz off the roster (his
    # earlier read: "100 conviction is not worthy at all with win
    # rates") — the fresh conviction_v2 ledger keeps recording
    # silently and can earn the buzz back. Revert: uncomment.
    # _push([p for p in _conv if _in_zone(p)], "conv",
    #       _fmt_conviction, min_conf=0)

    # 🎯 TRUE SIGNAL (user 2026-07-28: "one solid system, no fuzz") —
    # five gates, Kronos on top with the last word. Desk tier proves it
    # forward from day one; NO Telegram until it earns it (~20 closed
    # positive). Kronos offline -> zero cards, and the app says so.
    _ts_rows = []
    try:
        if _kr_ok:
            _ts_form = {}
            for _tf_t in ("elite_early", "ignition", "fast30"):
                try:
                    _ts_form[_tf_t] = store.shadow_recent_net(
                        _tf_t)["net_r"]
                except Exception:
                    _ts_form[_tf_t] = 0.0
            _ts_rows = true_signal.compose(
                {"elite_early": elite_early, "ignition": _ign,
                 "fast30": _f30},
                _ts_form, (r.get("regime") or {}).get("regime"),
                binance_client.get_ticker_price,
                one_trade._extension, _kr_get)
    except Exception as _ts_exc:
        _ts_rows = []
        print("  true_signal error:", _ts_exc, flush=True)
    for p in _ts_rows:
        store.record_signal("true_signal", p)
    # 🎯 straight to Telegram (user 2026-07-28: "predictions early so I
    # can bang on the trade") — always-buzz, no desk gate: the stream
    # is already the strictest construct in the system (5 gates + 🔮),
    # fires rarely, and every message carries the honest odds. The desk
    # tier keeps scoring it in parallel.
    # 2026-08-15 user order 7: TRUE SIGNAL buzz muted until GREEN
    # (reverses the always-buzz note above — the losing record loses
    # its voice; the tier= gate restores it the day it earns green).
    _push(_ts_rows, "ts", _fmt_ts, min_conf=0, tier="true_signal")
    # 🔬 funnel audit rows — feed the page's living board (every
    # candidate + which gate it died at), even when no card qualifies.
    try:
        for _au in true_signal.LAST_AUDIT:
            store.record_signal("ts_audit", _au)
    except Exception:
        pass

    # 🌋 PRE-BURST radar (user 2026-08-03, PORTAL case: "predict before
    # they burst — do whatever it takes"): quiet coils where Kronos
    # forecasts a big move. Deployed unproven by explicit user call
    # (IGNITION precedent) — honest label in every buzz, desk tier
    # proving, backtest_coil_kronos.py recalibrating in parallel.
    _pb = []
    if _kr_ok:
        _pb_budget = [5]      # fresh coil forecasts per cycle

        def _kr_pb(sym):
            _hit = _KR_CACHE.get(sym)
            if _hit and _now - _hit["t"] < KR_TTL:
                return _hit["s"]
            if _pb_budget[0] <= 0:
                return None
            _pb_budget[0] -= 1
            _kv = kf.forecast(sym, "1h", horizon=24)
            if _kv:
                _KR_CACHE[sym] = {"t": _now, "s": _kv}
            return _kv

        try:
            import preburst as _pb_mod
            # top-100 universe (user 2026-08-03: "make it 100 with max
            # efficiency") — rotating halves: 50 coins per 5-min cycle,
            # full 100 covered every 10 min. Coils live for hours, so
            # nothing is lost; API load stays flat and the Kronos
            # budget (5 fresh/cycle) is unchanged.
            _PB_ROT[0] += 1
            _pb_syms = binance_client.get_top_symbols(
                100)["symbol"].tolist()
            _pb_half = (_pb_syms[:50] if _PB_ROT[0] % 2 == 0
                        else _pb_syms[50:])
            _pb_found = _pb_mod.scan(_pb_half, _kr_pb, max_checks=50)
        except Exception as _pb_exc:
            _pb_found = []
            print("  preburst error:", _pb_exc, flush=True)

        # 🌋 THE BREAK GATE (2026-08-11 — the fix that explains the
        # tier's -11.4R). preburst.py emits a STOP-ENTRY plan: entry
        # is the coil EDGE, price is still inside the range. But the
        # desk opens every signal AT LIVE PRICE, so recording at coil
        # time made the desk take the COIL-CLOSE entry — the construct
        # measured at -0.21R — while the module's own comment says
        # "enter ON BREAK only" (+0.122R/61%, n=59). The board said
        # one thing, the record measured another.
        # Now: a fresh coil is ARMED (stream pb_armed, board-only, no
        # trade). Only when price actually crosses the trigger in
        # Kronos's direction do we record "preburst" — so the desk
        # opens at ~the trigger and finally measures the construct we
        # validated. Unbroken coils expire after PB_ARM_H hours.
        _pb = []
        for _p in _pb_found:
            _k = _p["symbol"]
            if _k not in _PB_ARMED:
                _PB_ARMED[_k] = {"p": _p, "t": _now}
                store.record_signal("pb_armed", _p)
        for _k in list(_PB_ARMED):
            _a = _PB_ARMED[_k]
            if _now - _a["t"] > PB_ARM_H * 3600:
                del _PB_ARMED[_k]
                continue
            _ap = _a["p"]
            try:
                _apx = float(binance_client.get_ticker_price(_k) or 0)
            except Exception:
                continue
            if _apx <= 0:
                continue
            _trg = float(_ap["trigger"])
            _broke = (_apx >= _trg if _ap["side"] == "LONG"
                      else _apx <= _trg)
            if _broke:
                del _PB_ARMED[_k]
                _pb.append(_ap)
        for p in _pb:
            store.record_signal("preburst", p)
        # 🌋 buzzes SILENCED (user 2026-08-05: "useless and losing
        # money") — the SURGE precedent: desk tier keeps proving
        # silently, boards stay visible, no Telegram. Re-enable by
        # restoring the _push line ONLY if the desk record earns it.
        # _push(list(_pb), "preburst", _fmt_preburst, min_conf=0)

    # 🧭 BTC 2H PULSE (user 2026-09-29: "every 2 hrs ... lean up, lean
    # down or remain sideways ... the point is to know the BTC
    # movements and take trades accordingly"; then "full pulse with
    # lean, state and conditions"). News-style, no TP/SL, every even
    # UTC hour. btc2h dedupes per closed hour itself; the lean's
    # measured hit rate rides on every message and each lean is
    # graded 2h later. The tests behind every line are in btc2h.py.
    try:
        _pz = datetime.now(timezone.utc)
        if _pz.hour % 2 == 0 and _pz.minute < 30:
            if btc2h.run(binance_client.get_klines, tg.send):
                print("[btc2h] pulse sent", flush=True)
    except Exception as _pz_exc:
        print("  btc2h pulse error:", _pz_exc, flush=True)
    # 🧭⚡ BTC FLIP (user 2026-10-06: "if it flips please have an additional
    # notification when it flips, else keep it 2h"): between pulses, every
    # cycle, the same 2h read at 15m cadence; rings only on a confirmed
    # change vs the last sent message. btc2h.run_flip dedupes itself.
    try:
        if btc2h.run_flip(binance_client.get_klines, tg.send):
            print("[btc2h] flip sent", flush=True)
    except Exception as _pf_exc:
        print("  btc2h flip error:", _pf_exc, flush=True)

    # 🗞 NEWS RADAR (user 2026-09-30: "if something big happened to any
    # coin or some partnership ... we should have it as soon as it lands
    # on our telegram ... CPI data ... all the important events"):
    # exchange listings/delistings, big coin news, unusual moves, US
    # high-impact macro in PKT, a 09:00 PKT digest. Information and risk
    # prompts only — our studies found listing pumps and coin surges are
    # priced before any alert lands (every bell says so).
    try:
        _nr_t = _NR["thread"]
        if _nr_t is None or not _nr_t.is_alive():
            def _nr_job():
                try:
                    if time.time() - _NR["syms_t"] > 1800 or not _NR["syms"]:
                        _NR["syms"] = binance_client.get_top_symbols(
                            150)["symbol"].tolist()
                        _NR["syms_t"] = time.time()
                    _nr_sent = news_radar.run(
                        binance_client.get_klines, _NR["syms"], tg.send,
                        record=lambda _st, _pl: store.record_signal(
                            _st, _pl),
                        coin_ctx=_nr_coin_ctx)   # 👁 COIN WATCH context
                    if _nr_sent:
                        print(f"[news_radar] 🗞 {len(_nr_sent)} bell(s)",
                              flush=True)
                except Exception as _nr_exc:
                    print("  news_radar error:", _nr_exc, flush=True)
            _NR["thread"] = threading.Thread(target=_nr_job, daemon=True)
            _NR["thread"].start()
    except Exception as _nr_exc2:
        print("  news_radar start error:", _nr_exc2, flush=True)

    # 🌊 SHOCK WATCH (user 2026-10-03: "catch the coins catching momentum
    # again after a BTC dump / pump-then-dump ... agents measuring 24/7,
    # board, validate"): the replay said the re-ignition detector sorts
    # but does not earn (-0.2%/trade, ~40% win), so this is a RECORDS-ONLY
    # instrument — desk tier shock_reignite + the AFTER THE SHOCK board.
    # No Telegram, no money. Own daemon thread; the coin scan only runs
    # while a post-shock window is open.
    try:
        _sw_t = _SW["thread"]
        if _sw_t is None or not _sw_t.is_alive():
            def _sw_job():
                try:
                    if time.time() - _NR["syms_t"] > 1800 or not _NR["syms"]:
                        _NR["syms"] = binance_client.get_top_symbols(
                            150)["symbol"].tolist()
                        _NR["syms_t"] = time.time()
                    _sw_st = shock_watch.run(
                        binance_client.get_klines, _NR["syms"],
                        record=store.record_signal,
                        open_trade=shadow_trader.open_from_signal)
                    if (_sw_st.get("shock") or {}).get("phase") == "window":
                        print(f"[shock] 🌊 {shock_watch.describe(_sw_st)} · "
                              f"{len(_sw_st.get('board') or [])} coins on "
                              f"the board", flush=True)
                except Exception as _sw_exc:
                    print("  shock_watch error:", _sw_exc, flush=True)
            _SW["thread"] = threading.Thread(target=_sw_job, daemon=True)
            _SW["thread"].start()
    except Exception as _sw_exc2:
        print("  shock_watch start error:", _sw_exc2, flush=True)

    # 🌊⬆️ BOTTOM WATCH (user 2026-10-09: "BTC dumped to 80.3k ... all the
    # alts bounced ... be more active with telegram notifications"): ONE
    # factual message at the first higher close after a >= 2% BTC dump
    # (re-printed after a new low, max 3 per dump) with the measured odds
    # from that print and the SHORT bells rung into the low. The 13-month
    # study (.bottom_study.py) found no entry edge at any confirmation, so
    # this is a read, never a bell to enter on. bottom_watch dedupes itself.
    def _recent_short_bells(_since):
        _out = []
        try:
            for _a in store.recent_alerts(300):
                _aid = str(_a.get("alert_id") or "")
                if float(_a.get("last_ts") or 0) < _since:
                    continue
                if (_aid.startswith(("elitestar:", "eliteagrade:"))
                        and _aid.endswith(":SHORT")):
                    _out.append(_aid.split(":")[1].replace("USDT", "") + " ⭐")
        except Exception:
            pass
        try:
            import json as _json_bw
            for _stream in ("star_go", "elite_go"):
                for _g in store.recent_by_stream(_stream, 60):
                    if (float(_g.get("ts") or 0) < _since
                            or (_g.get("side") or "").upper() != "SHORT"):
                        continue
                    try:
                        _ex = _json_bw.loads(_g.get("extra") or "{}")
                    except Exception:
                        _ex = {}
                    if str(_ex.get("bell") or "").startswith("sent"):
                        _out.append((_g.get("base")
                                     or str(_g.get("symbol")).replace("USDT", ""))
                                    + " ⚡GO")
        except Exception:
            pass
        _seen, _res = set(), []
        for _x in _out:
            if _x not in _seen:
                _seen.add(_x)
                _res.append(_x)
        return _res
    try:
        _bw = bottom_watch.run(binance_client.get_klines, tg.send,
                               recent_shorts=_recent_short_bells)
        if _bw:
            print(f"[bottom] 🌊⬆️ print {_bw.get('prints_n')} · low "
                  f"{_bw.get('low'):.0f} · depth {_bw.get('depth', 0) * 100:+.1f}%",
                  flush=True)
    except Exception as _bw_exc:
        print("  bottom_watch error:", _bw_exc, flush=True)

    # 🟢 GREEN LIGHT announcements stay (desk reports, rare + informative)
    # 🩹 2026-12-10: this set was named _green. A name assigned anywhere in a function is local to the whole
    # function, so from the 9 Dec green list build (the module's function _green, the list's word on a bell) every
    # call of that function inside cycle() raised instead of asking the list: above this line "cannot access local
    # variable", below it "'set' object is not callable". Each send site caught the error and went on without
    # its bell, so from 9 Dec 16:08 PKT no entry bell sent from cycle() rang or left a row in the send log (star,
    # confirmed entry, conviction revival, the PRIME pairs, APEX V2); only the trigger watch's bells and the dip
    # bell's check, which live in other functions, worked. Guard: .tg_green_test.py section 13.
    try:
        _green_tiers = {rec["tier"] for rec in shadow_trader.tier_records()
                        if rec.get("green")}
    except Exception:
        _green_tiers = set()
    for _gt in _green_tiers:
        if store.should_alert(f"green:{_gt}", 30 * 24 * 3600):
            ok, _ = _MUTE_R9(f"🟢 GREEN LIGHT — `{_gt}` "  # 📵 R9 mute
                            f"profitable after fees in its live forward "
                            f"record on the Decision Desk.")
            n_alerts += 1 if ok else 0

    # ✳️ DECISION DESK — the brain TAKES every tier's signal itself as a
    # forward shadow trade (live entry price, real fees, ladder + 48h
    # time-stop) and manages open ones each cycle. This builds the per-tier
    # LIVE track record; a tier earns 🟢 GREEN LIGHT only when its own
    # record is profitable after fees. (User 2026-07-08: forward proof.)
    n_shadow_open = n_shadow_closed = 0
    try:
        # user 2026-07-08: SST1 tier cut from the desk — purge any rows the
        # brief earlier deploy created (idempotent, cheap).
        store.shadow_purge_tier("sst1")
    except Exception:
        pass
    try:
        def _live(sym):
            try:
                return binance_client.get_ticker_price(sym)
            except Exception:
                return None
        # 🩸 LIQ FLUSH (2026-07-17): long-liquidation snapback — validated
        # provisionally on 60d of 1h data (57.4% / +0.084R vs -0.087R
        # baseline, both halves positive). SILENT proving tier: desk
        # shadow record only — no alerts, no 💎 votes, no live trading
        # until it earns its own 🟢 GREEN LIGHT.
        try:
            _lf = liq_flush.scan(
                binance_client.get_top_symbols(40)["symbol"].tolist())
        except Exception as _lf_exc:
            _lf = []
            print("  liq_flush error:", _lf_exc, flush=True)
        for p in _lf:
            store.record_signal("liq_flush", p)
        # 🏆 TOP CONVICTION desk tier (user 2026-07-28: "I clearly can't
        # see it on the desk") — worker-side mirror of the app's
        # size-up board: confirmed TAKE_NOW + HOT picks ranked by
        # score, top 8. (The app board adds page-side injections the
        # worker can't see; this tracks the core construct honestly.)
        _topc = sorted(tn_hot,
                       key=lambda p: -float(p.get("score") or 0))[:8]
        for p in _topc:
            store.record_signal("top_conviction", p)
        # 💎🏆 ELITE × TOP CONVICTION AGREE (user 2026-08-23,
        # screenshot order — the GALA case): an elite conviction card
        # that ALSO earns a seat on the confirmed size-up board is the
        # double stamp — buzz it with the full confirmed plan and
        # every chip. Notification only; both boards unchanged.
        _ec_by_key = {(p.get("symbol"), (p.get("side") or "").upper()):
                      p for p in _ec_mh}
        for _tc in _topc:
            _ep9 = _ec_by_key.get(
                (_tc.get("symbol"), (_tc.get("side") or "").upper()))
            if not _ep9 or _bstock_quiet(_tc["symbol"]):
                continue
            try:
                if not store.should_alert(
                        f"elitetop:{_tc['symbol']}:{_tc['side']}",
                        6 * 3600):
                    continue
                _ap9 = ("🚀 approved" if _ep9.get("appr")
                        else "approval unknown"
                        if _ep9.get("appr") is None
                        else "unapproved — size accordingly")
                _t29 = (f" · TP2 `{float(_tc['tp2']):g}`"
                        if _tc.get("tp2") else "")
                # 📵 MUTE (user 2026-09-03, "mute 6" — the GREEN
                # LIGHT half of #6 STAYS live per the same message).
                # Revert: _mute_etc -> tg.send.
                _mute_etc = (lambda _m: (False, "muted"))
                ok, _ = _mute_etc(
                    f"💎🏆 *ELITE × TOP CONVICTION AGREE* — "
                    f"{_tc['base']} {_tc['side']}\n"
                    f"💎 elite {_ep9.get('tier')} "
                    f"{float(_ep9.get('score') or 0):.0f} ({_ap9}) · "
                    f"🏆 top conviction "
                    f"{float(_tc.get('score') or 0):.0f} · "
                    f"{int(_tc.get('lanes') or 0)} lanes · "
                    f"confirmed entry\n"
                    f"entry `{float(_tc['entry']):g}` · SL "
                    f"`{float(_tc['stop']):g}` · TP1 "
                    f"`{float(_tc['tp1']):g}`{_t29}\n"
                    f"_the double stamp — the elite board fired it "
                    f"AND the confirmed size-up board seated it_")
                n_alerts += 1 if ok else 0
            except Exception as _exc9:
                print("  elitetop buzz error:", _exc9, flush=True)
        # 🩸 LIQ FLUSH RETIRED (2026-07-28, its own pre-registered rule:
        # still negative past ~50 closed — final record -22.6R/110).
        # Signals stay recorded above for the archive; the desk stops
        # taking them. Re-add here only if a NEW validation earns it.
        # 💎🏆 A-GRADE + SEATED-65 desk tiers (user 2026-10-04): read
        # off the FULL elite list (approved or not, buzzed or not) so
        # the ledger judges the exact cells the study measured.
        # open_from_signal dedupes one open per (tier, symbol).
        _ag_list, _s65_list = [], []
        for _pq in _ec_mh:
            try:
                _sq = _seat_of(_pq.get("symbol"), _pq.get("side"))
                if _sq is None:
                    continue
                if _pq.get("conf") is None:
                    try:
                        _pq["conf"] = best_board.confidence(
                            _pq.get("symbol"), _pq.get("side"))
                    except Exception:
                        pass
                _gq = _elite_grade(_pq, _pq.get("conf"), _sq)
                if not _gq:
                    continue
                _gs = _grade_sig(_pq, _pq.get("conf"), _sq, _gq)
                _s65_list.append(_gs)
                store.record_signal("elite_seated65", _gs)
                if _gq == "A":
                    _ag_list.append(_gs)
                    store.record_signal("elite_agrade", _gs)
            except Exception as _gq_exc:
                print("  elite grade error:", _gq_exc, flush=True)
        # 🏆 A-GRADE WATCH status (user 2026-10-05: "where does this
        # A-grade lie?") — one small file per cycle the page can show.
        try:
            _AG_DIAG["cycles"] += 1
            _AG_DIAG["seated65_total"] += len(_s65_list)
            _AG_DIAG["agrade_total"] += len(_ag_list)
            if _s65_list:
                _AG_DIAG["last_seated65"] = time.time()
            if _ag_list:
                _AG_DIAG["last_agrade"] = time.time()
            # base rate: how often the worker even HAS a seat to pair with
            _AG_DIAG["hot_now"] = len(tn_hot)
            if tn_hot:
                _AG_DIAG["seat_cycles"] += 1
                _AG_DIAG["last_seat_seen"] = time.time()
            # conf for every elite card (unseated ones were never stamped)
            for _q in _ec_mh:
                if _q.get("conf") is None:
                    try:
                        _q["conf"] = best_board.confidence(
                            _q.get("symbol"), _q.get("side"))
                    except Exception:
                        pass

            def _cf_ok(_v):
                try:
                    return 65 <= float(_v) <= 100
                except (TypeError, ValueError):
                    return False
            _seated_now = [f"{q.get('symbol')} {q.get('side')}"
                           for q in _ec_mh
                           if _seat_of(q.get("symbol"), q.get("side"))]
            _diag = dict(_AG_DIAG, ts=time.time(),
                         seats=sorted(f"{s} {d}" for (s, d) in _SEATS),
                         elite_cards=len(_ec_mh),
                         elite_conf65=sum(1 for q in _ec_mh
                                          if _cf_ok(q.get("conf"))),
                         elite_seated_now=_seated_now,
                         seated65_now=[g["symbol"] for g in _s65_list],
                         agrade_now=[g["symbol"] for g in _ag_list])
            import json as _json_ag   # json is not a module-level name here
            with open(str(config.state_path(".agrade_status.json")), "w",
                      encoding="utf-8") as _fd:
                _json_ag.dump(_diag, _fd, default=str)
        except Exception as _dg_exc:
            print("  agrade diag error:", _dg_exc, flush=True)
            try:   # make the failure visible on the page, not only in the log
                import json as _json_ag2
                with open(str(config.state_path(".agrade_status.json")), "w",
                          encoding="utf-8") as _fd2:
                    _json_ag2.dump({"ts": time.time(),
                                    "error": f"{type(_dg_exc).__name__}: {_dg_exc}"},
                                   _fd2)
            except Exception:
                pass
        _tiers = (("top_conviction", _topc),
                  # 💎 ELITE CONVICTION desk tier (user 2026-08-31:
                  # "confidence score should be recorded for elite
                  # conviction"). It was the ONE requested stream with
                  # no desk tier at all — recorded as a signal but
                  # never shadow-taken, so it could never appear on
                  # the desk or in the conf panel. RECORDS ONLY: the
                  # elite board, scoring, approval and buzz are
                  # untouched (standing rule). open_from_signal
                  # dedupes one open per (tier, symbol), so a card
                  # persisting across cycles is taken once.
                  ("elite_conv", _ec_mh),
                  ("elite_agrade", _ag_list),      # 💎🏆 proving
                  ("elite_seated65", _s65_list),   # records only
                  ("best_board", best),
                  ("apex", apex), ("takenow_hot", tn_hot),
                  ("elite_early", elite_early),
                  ("fresh", fresh_m), ("early_movers",
                                       r.get("early_strong", [])),
                  ("early_lane", em_big),
                  ("ignition", _ign),
                  ("ignition_strong", _igs),
                  ("fast30", _f30),
                  ("surge", _srg),
                  ("one_trade", [_one] if _one else []),
                  ("true_signal", _ts_rows),
                  ("preburst", _pb),
                  ("kr_approved", _kr_appr),
                  ("kr_strong", _kr_strong),
                  ("prime", _prime),
                  # 💯 v2 gets a FRESH ledger (user 2026-08-23:
                  # "restart conviction v2 from new entries now,
                  # leave the trades taken before") — the kronos-era
                  # record stays archived under `conviction`.
                  ("conviction_v2", _conv),
                  # 💯↩️ REVERSED (user 2026-11-06: "reverse the signals
                  # with it... tp considered as sl and sl as tp — only
                  # for this one, nothing else"): the SAME v2 fires seated
                  # the other way (shadow_trader.mirror_signal), records
                  # only, no bell, no demo seat. Flipped in the loop below
                  # AFTER v2 stamped conf/heat on the fire.
                  ("conviction_v2_rev", _conv),
                  ("moonshot", _moon_fires),
                  ("sentry", _sentry_fires),
                  ("trend_rider", r.get("trend", [])))
        for _tname, _sigs in _tiers:
            for p in _sigs:
                if _tname == "conviction_v2_rev":   # 💯↩️ the mirror
                    p = shadow_trader.mirror_signal(p)
                # 🎯 conf on EVERY desk trade (user 2026-08-28: "the
                # confidence on telegram... I want to know their win
                # rates") — stamped at open, stored in the trade row,
                # so the desk answers win-rate-by-band directly.
                if p.get("conf") is None:
                    try:
                        p["conf"] = best_board.confidence(
                            p.get("symbol"), p.get("side"))
                    except Exception:
                        pass
                # 🌡 heat stamp on EVERY desk trade (user 2026-09-05:
                # "have the confidence score on them because in this
                # way we can measure") — klines are cycle-cached, so
                # this is mostly a cache hit. Fail-soft.
                if p.get("heat") is None:
                    try:
                        p["heat"] = _atr_heat(binance_client.get_klines(
                            p.get("symbol"), "1h", limit=120))
                    except Exception:
                        pass
                if shadow_trader.open_from_signal(_tname, p,
                                                  _live(p.get("symbol"))):
                    n_shadow_open += 1
        # 🎯 SNIPER v2 — THE BEST-CELL SELECTOR (user 2026-09-06:
        # "sniper will be a board which goes both ways and its for the
        # entire universe... the trades that hits the most in tp, be
        # it from any system we have"). Both directions, every stream,
        # every coin: each cycle it looks at EVERY candidate the
        # streams produced, computes its (tier x cluster) cell, and
        # buzzes ONLY the ones landing in GOLDEN CELLS — cells the
        # LIVE LEDGER says hit TP the most (win >= 58%, n >= 25, net
        # positive). The gate re-mines itself from the ledger hourly,
        # so as records grow the board sharpens on its own. Gen-3
        # research note: regime-gated long breakouts measured dead
        # (30/30 cells negative) — the long side lives HERE, through
        # the streams' live winners, not a new price pattern.
        try:
            global _GOLDEN_CELLS, _GOLDEN_TS
            if _now - _GOLDEN_TS > 3600 or not _GOLDEN_CELLS:
                _GOLDEN_CELLS = {
                    (g["tier"], g["bucket"]): g
                    for g in store.golden_cells(min_n=25, min_win=58)}
                _GOLDEN_TS = _now
                if _GOLDEN_CELLS:
                    print(f"[sniper2] golden cells: "
                          f"{sorted((k, v['win_pct']) for k, v in _GOLDEN_CELLS.items())}",
                          flush=True)
            _s2_hits = []
            for _tname2, _sigs2 in _tiers:
                for _p2 in _sigs2:
                    try:
                        if not (_p2.get("entry") and _p2.get("stop")
                                and _p2.get("tp1")):
                            continue
                        _cl2 = store.live_cluster(
                            _p2.get("symbol"), _p2.get("side"))
                        _bk2 = ("solo" if len(_cl2) <= 1 else
                                "duo" if len(_cl2) == 2 else "crowd")
                        _g2 = _GOLDEN_CELLS.get((_tname2, _bk2))
                        if _g2 is None:
                            continue
                        _s2_hits.append((_g2, _tname2, _bk2, _p2))
                    except Exception:
                        continue
            _s2_hits.sort(key=lambda x: -x[0]["win_pct"])
            for _g2, _tn2, _bk2, _p2 in _s2_hits[:2]:
                _sy2 = _p2.get("symbol")
                if _bstock_quiet(_sy2):
                    continue
                if not store.should_alert(
                        f"sniper2:{_sy2}:{_p2.get('side')}",
                        4 * 3600):
                    continue
                _b2 = str(_p2.get("base") or
                          _sy2.replace("USDT", ""))
                _t22 = (f" · TP2 `{float(_p2['tp2']):g}`"
                        if _p2.get("tp2") else "")
                _ht2 = _p2.get("heat")
                # 🔊 UNMUTED FOR SHORTS ONLY (user 2026-09-10:
                # "unmute the sniper and sniper v2 but only for
                # shorts") — LONG golden-cell fires keep recording
                # + desk + demo feeds, phone silent. Revert to both
                # ways: drop the side check.
                if (_p2.get("side") or "").upper() == "SHORT":
                    # 📵 MUTED (user roster 2026-09-13: "Drop —
                    # Sniper v2"); gen-1 sniper bell stays. Revert:
                    # _MUTE_R9 -> tg.send.
                    _MUTE_R9(
                        f"🎯 *SNIPER — {_b2} {_p2.get('side')}* — "
                        f"golden cell fire\n"
                        f"via {_tn2} ({_bk2}) — this cell hits "
                        f"{_g2['win_pct']:.0f}% on {_g2['n']} live "
                        f"closed trades ({_g2['net_r']:+.1f}R)\n"
                        f"entry `{float(_p2['entry']):g}` · SL "
                        f"`{float(_p2['stop']):g}` · TP1 "
                        f"`{float(_p2['tp1']):g}`{_t22}"
                        f"{' · 🌡 heat ' + str(_ht2) if _ht2 is not None else ''}\n"
                        f"_the best-cell selector: only shots the "
                        f"LIVE ledger says land. Cells re-mine "
                        f"hourly from your own records._")
                    n_alerts += 1
                try:
                    _s2_sig = dict(_p2)
                    _s2_sig["tier"] = f"{_tn2}/{_bk2}"
                    store.record_signal("sniper2", _s2_sig)
                    shadow_trader.open_from_signal(
                        "sniper2", _p2, _live(_sy2))
                    # 🎮 GEN 10 (user 2026-09-07 order 2): sniper
                    # golden-cell fires join the demo sniper seat —
                    # the 55-64 conf gate in demo_account is exactly
                    # this family's measured-green band (5/6 live).
                    with _TRIG_LOCK:
                        _DEMO_SNIPES.append(
                            {"symbol": _sy2, "base": _b2,
                             "side": (_p2.get("side") or "").upper(),
                             "entry": _p2.get("entry"),
                             "stop": _p2.get("stop"),
                             "tp1": _p2.get("tp1"),
                             "tp2": _p2.get("tp2"),
                             "score": float(_g2.get("win_pct") or 70),
                             "conf": _p2.get("conf"),
                             "src": "sniper",
                             "fired_at": time.time()})
                        del _DEMO_SNIPES[:-10]
                except Exception as _s2e:
                    print("[sniper2] record error:", _s2e,
                          flush=True)
                print(f"[sniper2] 🎯 {_b2} {_p2.get('side')} via "
                      f"{_tn2}/{_bk2} ({_g2['win_pct']:.0f}%)",
                      flush=True)
        except Exception as _s2_exc:
            print("  sniper2 error:", _s2_exc, flush=True)
        _open_syms = {t["symbol"] for t in store.shadow_open_trades()}
        _pxs = {s: _live(s) for s in _open_syms}
        _sh_closed = shadow_trader.manage(
            {k: v for k, v in _pxs.items() if v})
        n_shadow_closed = len(_sh_closed)
    except Exception as exc:
        _sh_closed = []
        _pxs = {}
        print("  shadow error:", exc, flush=True)

    # 🤝 DUO 85+ (user 2026-09-03: "when 2 streams fire with conf 85+
    # buzz me that one") — the measured winner cell from the live
    # confluence panel: EXACTLY 2 elite-family streams on the same
    # coin+side within 30 min at conf 85+ ran 50% / +0.218R, while the
    # 3+ swarm ran 31% / -0.167R. Exactly-two is the construct — if a
    # third stream joins, the cluster leaves this cell and no buzz
    # fires. Own desk tier `duo85` proves it forward from day one.
    try:
        for _du in store.fresh_duo_clusters(1800.0):
            if _bstock_quiet(_du["symbol"]):
                continue
            # NAMED PAIRS — buzz at ANY conf, each on its own desk
            # tier so its record is judged separately:
            #   💎👑 kingpair (user 2026-09-03): BEST + ONE TRADE —
            #   the measured best pair, 51% / +0.540R over 86 closed.
            #   🔥💎 tnelite (user 2026-09-04: "take hot and elite
            #   conviction both agree... their win rate is high") —
            #   HONEST NOTE: this pair has almost NO record yet
            #   (elite_conv desk born Sep 1; its pair cells are n=2).
            #   Ships on the user's call, proves on tier `tnelite`;
            #   the MEASURED strong TN pair is apex+takenow_hot
            #   (52% / +0.354R, n=142), covered by DUO 85+.
            #   🏆🔥 apextn (user go 2026-09-04): APEX + TAKE NOW HOT
            #   — the strongest measured pair not yet named: 52% /
            #   +0.354R over 142 closed, second only to the king pair.
            _NAMED_PAIRS = {
                frozenset(("best_board", "one_trade")): "kingpair",
                frozenset(("takenow_hot", "elite_conv")): "tnelite",
                frozenset(("apex", "takenow_hot")): "apextn",
            }
            _du_key = _NAMED_PAIRS.get(frozenset(_du["tiers"]))
            if _du_key is None:
                # 🤝 DUO gate at 85 — the measured winner cell (50% /
                # +0.218R at conf 85+; user briefly set 80 on
                # 2026-09-03 and reverted to 85 the same minute).
                if (_du.get("conf") or 0) < 85:
                    continue
                _du_key = "duo85"
            _du_king = _du_key == "kingpair"
            if not store.should_alert(
                    f"{_du_key}:{_du['symbol']}:{_du['side']}",
                    4 * 3600):
                continue
            _du_b = _du["symbol"].replace("USDT", "")
            _du_names = {"apex": "🏆 APEX", "best_board": "💎 BEST",
                         "one_trade": "👑 ONE TRADE",
                         "elite_conv": "💎 ELITE CONV",
                         "elite_confirm": "💎✅ ELITE CONFIRM",
                         "elite_early": "🌟 EARLY ELITE",
                         "takenow_hot": "✅🔥 TAKE NOW HOT"}
            _du_t = " + ".join(_du_names.get(t, t) for t in _du["tiers"])
            _du_t2 = (f" · TP2 `{float(_du['tp2']):g}`"
                      if _du.get("tp2") else "")
            _du_cf = (f"{float(_du['conf']):.0f}"
                      if _du.get("conf") is not None else "—")
            if _du_king:
                _du_msg = (
                    f"💎👑 *KING PAIR — {_du_b} {_du['side']}* — "
                    f"BEST + ONE TRADE together\n"
                    f"both fired within 30 min · 🎯 conf "
                    f"{_du_cf}/100\n"
                    f"entry `{float(_du['entry']):g}` · SL "
                    f"`{float(_du['stop']):g}` · TP1 "
                    f"`{float(_du['tp1']):g}`{_du_t2}\n"
                    f"_the measured best pair on the board: 51% / "
                    f"+0.540R over 86 closed (57% at conf 85+)._")
            elif _du_key == "apextn":
                _du_msg = (
                    f"🏆🔥 *APEX × TN — {_du_b} {_du['side']}* — "
                    f"APEX + TAKE NOW HOT agree\n"
                    f"both fired within 30 min · 🎯 conf "
                    f"{_du_cf}/100\n"
                    f"entry `{float(_du['entry']):g}` · SL "
                    f"`{float(_du['stop']):g}` · TP1 "
                    f"`{float(_du['tp1']):g}`{_du_t2}\n"
                    f"_measured pair: 52% / +0.354R over 142 closed "
                    f"— second only to the king pair._")
            elif _du_key == "tnelite":
                _du_msg = (
                    f"🔥💎 *TN × ELITE — {_du_b} {_du['side']}* — "
                    f"TAKE NOW HOT + ELITE CONV agree\n"
                    f"both fired within 30 min · 🎯 conf "
                    f"{_du_cf}/100\n"
                    f"entry `{float(_du['entry']):g}` · SL "
                    f"`{float(_du['stop']):g}` · TP1 "
                    f"`{float(_du['tp1']):g}`{_du_t2}\n"
                    f"_user-picked pair, record still PROVING (desk "
                    f"tier tnelite). Conf benchmark from the panel: "
                    f"2-stream clusters at 85+ ran 50% / +0.218R; "
                    f"below 85 the duo bands measured red — weight "
                    f"the 🎯 number accordingly._")
            else:
                _du_msg = (
                    f"🤝 *DUO 85+ — {_du_b} {_du['side']}* — the "
                    f"measured winner cell\n"
                    f"{_du_t} both fired within 30 min · 🎯 conf "
                    f"{_du_cf}/100\n"
                    f"entry `{float(_du['entry']):g}` · SL "
                    f"`{float(_du['stop']):g}` · TP1 "
                    f"`{float(_du['tp1']):g}`{_du_t2}\n"
                    f"_2 streams + conf 85+ = 50% / +0.218R live "
                    f"(n=28). A 3rd stream joining downgrades the "
                    f"cell — don't chase re-fires._")
            # 🔊 UNMUTED (user 2026-09-13: "duo 85+ bring it back") —
            # the conf>=85 duo cell only (named pairs stay silent via
            # their own keys). Revert: tg.send -> _MUTE_R9.
            # 📵 MUTED (user 2026-10-04: "remove these from buzzes:
            # DUO 85+"). Desk tier + demo seat feed unchanged.
            # Revert: tg.send(_du_msg) if _du_key == "duo85" else
            # _MUTE_R9(_du_msg).
            ok, _ = _MUTE_R9(_du_msg)
            n_alerts += 1 if ok else 0
            try:
                _du_sig = {"symbol": _du["symbol"], "base": _du_b,
                           "side": _du["side"], "entry": _du["entry"],
                           "stop": _du["stop"], "tp1": _du["tp1"],
                           "tp2": _du["tp2"], "conf": _du["conf"],
                           "tier": "+".join(_du["tiers"])}
                store.record_signal(_du_key, _du_sig)
                try:
                    _du_px = binance_client.get_ticker_price(
                        _du["symbol"])
                except Exception:
                    _du_px = None
                shadow_trader.open_from_signal(
                    _du_key, _du_sig, _du_px)
            except Exception as _du_exc2:
                print(f"  {_du_key} record error:", _du_exc2,
                      flush=True)
            print(f"[{_du_key}] 🤝 {_du_b} {_du['side']} "
                  f"({_du_t})", flush=True)
            # 🎮 GEN 10 pair feeds (user 2026-09-07: "remove king
            # pair"): ONLY duo85 takes a demo seat now. kingpair /
            # apextn / tnelite keep their buzzes and desk records —
            # no demo money. Revert: restore the kingpair/apextn ->
            # pair_king mapping.
            _du_seat = {"duo85": "duo_band"}.get(_du_key)
            if _du_seat:
                _DEMO_DUOS.append(
                    {"symbol": _du["symbol"], "base": _du_b,
                     "side": _du["side"], "entry": _du["entry"],
                     "stop": _du["stop"], "tp1": _du["tp1"],
                     "tp2": _du.get("tp2"),
                     "score": float(_du.get("conf") or 90),
                     "conf": _du.get("conf"),
                     "src": _du_seat, "fired_at": time.time()})
                del _DEMO_DUOS[:-20]
    except Exception as _du_exc:
        print("  duo85 error:", _du_exc, flush=True)

    # 🤖💸 AGENTIC LIVE EXECUTOR (user go 2026-07-13, after the desk gate
    # was met on live forward records). Real Bybit orders from the PROVEN
    # tiers only (early_lane > apex > fresh > early_movers, deduped,
    # in-zone). Armed ONLY when LIVE_EXECUTOR=1 + Bybit keys are set in
    # the environment; every rail lives in live_executor/live_broker
    # (1% risk, max 3 open, daily -3% halt, -15% kill switch, exchange-
    # side stops, 48h policy parity with the desk).
    try:
        def _live_px(sym):
            try:
                return binance_client.get_ticker_price(sym)
            except Exception:
                return None
        _lx = live_executor.run_cycle(
            {"early_lane": em_big, "apex": apex, "fresh": fresh_m,
             "early_movers": r.get("early_strong", [])}, _live_px)
        for _po in _lx.get("opened", []):
            # 📵 TG RULES 2026-10-05: live receipts off the phone; the
            # 🛑 kill switch, ⛔ daily halt and ⚠️ Bybit-unreachable
            # alerts below stay live (real-money safety).
            ok, _ = _MUTE_RULES(
                f"💸 *LIVE OPENED* — {_po.get('base')} {_po.get('side')} "
                f"({_po.get('tier')})\n"
                f"qty `{_po.get('qty')}` @ `{_po.get('entry'):g}` · "
                f"SL `{_po.get('stop'):g}` · TP1 `{_po.get('tp1'):g}` · "
                f"ride to `{_po.get('target'):g}` · {_po.get('leverage')}x\n"
                f"_exchange stop set · BE at +1R · TP1 locks the win · "
                f"trail rides · 48h max_")
            n_alerts += 1 if ok else 0
        for _pc in _lx.get("closed", []):
            _pu = float(_pc.get("pnl_usd") or 0)
            ok, _ = _MUTE_RULES(
                f"💸 *LIVE CLOSED* — {_pc.get('base')} "
                f"{_pc.get('exit_reason')} · "
                f"${_pu:+,.2f} ({float(_pc.get('pnl_pct') or 0):+.2f}%)")
            n_alerts += 1 if ok else 0
        if _lx.get("killed"):
            ok, _ = tg.send(
                "🛑 *KILL SWITCH FIRED* — live equity hit the max-drawdown "
                "floor. Everything closed at market; live trading is "
                "HALTED and stays halted until you and Claude review.")
            n_alerts += 1 if ok else 0
        for _note in _lx.get("notes", []):
            if ("loss limit" in _note.lower()
                    and store.should_alert("live_daily_halt", 20 * 3600)):
                ok, _ = tg.send(
                    "⛔ *LIVE DAILY HALT* — the -"
                    f"{live_executor.DAILY_LOSS_PCT:g}% daily loss cap "
                    "was hit. No new live entries for the next 24h; open "
                    "positions keep their exchange stops and ladder. "
                    "This is the seatbelt working, not a malfunction.")
                n_alerts += 1 if ok else 0
            if ("adopted external" in _note
                    and store.should_alert(f"live_adopt:{_note[:60]}",
                                           12 * 3600)):
                ok, _ = _MUTE_RULES(f"👀 *LIVE* — {_note}")
                n_alerts += 1 if ok else 0
            # ⚠️ the executor lost its Bybit connection (expired key,
            # revoked key, API outage) — buzz at most once per 20h so
            # a dead key can never die silently for days.
            if ("cannot read bybit equity" in _note.lower()
                    and store.should_alert("live_dry", 20 * 3600)):
                ok, _ = tg.send(
                    "⚠️ *LIVE EXECUTOR CAN'T REACH BYBIT* — the "
                    "equity read is failing (expired/revoked API key "
                    "or Bybit outage). NO live trades are being "
                    "placed while this lasts; open positions keep "
                    "their exchange-side SL/TP. Check "
                    "BYBIT_API_KEY/SECRET in the Render environment.")
                n_alerts += 1 if ok else 0
            if "ARMED" in _note:
                if live_executor.GEN10:
                    _hold_line = (
                        "\n⏸ ENTRY HOLD is ON — no trades will open "
                        "until you give the word."
                        if live_executor.GEN10_ENTRY_HOLD else "")
                    ok, _ = _MUTE_RULES(
                        f"🤖💸 *LIVE EXECUTOR {_note}* — 🎮→💸 GEN 10 "
                        f"MODE: trading the demo's seven streams in "
                        f"their conf bands, real money. "
                        f"{live_executor.GEN10_SLOTS} seats · "
                        f"equity/{live_executor.GEN10_SLOTS} per seat "
                        f"× 10x/8x/6x · SL-or-TP1-bank · 72h "
                        f"time-stop · daily "
                        f"-{live_executor.GEN10_DAILY_LOSS_PCT:g}% "
                        f"halt · -{live_executor.KILL_PCT:g}% kill "
                        f"switch.{_hold_line}")
                else:
                    ok, _ = _MUTE_RULES(
                        f"🤖💸 *LIVE EXECUTOR {_note}* — trading the "
                        f"proven "
                        f"tiers (early-lane, apex, fresh, early movers) at "
                        f"{live_executor.RISK_PCT:g}% risk/trade, max "
                        f"{live_executor.MAX_CONCURRENT} open, daily "
                        f"-{live_executor.DAILY_LOSS_PCT:g}% halt, "
                        f"-{live_executor.KILL_PCT:g}% kill switch.")
                n_alerts += 1 if ok else 0
            print(f"  live_exec: {_note}", flush=True)
    except Exception as exc:
        print("  live_exec error:", exc, flush=True)

    # 🌊 TREND HEALTH pings (🔴 exit / 🟡 caution) REMOVED entirely per
    # user 2026-07-13 ("I don't want the trend rider notification") —
    # the desk shadow record keeps building silently on the app.

    # 📟 ELITE PULSE (user 2026-08-25 v2: "i want it for every coin —
    # if this happens on elite conviction or elite confirm you should
    # watch every move of them"). Every coin with a LIVE 💎 elite
    # MAX/HIGH card or an active 💎✅ confirm watch gets the 15m
    # fast-clock check each cycle: a turn with strength (early-trend
    # >= 80 side-matched) or a 15m burst ignition (>= 78) buzzes
    # IMMEDIATELY. Pulse WITH the card's side = igniting NOW; pulse
    # AGAINST it = the fast clock turning on the card — the warning.
    # The FF lesson made general (his coin ran +7.5% in ~90 min while
    # the 1h clock was silent; the 15m tells had it 90 min early).
    # Info alarm, honestly labeled. 2h per (coin, side) cooldown.
    try:
        _pl_cards = {}
        for _p9 in _ec_mh:
            _sd0 = (_p9.get("side") or "").upper()
            if _sd0 in ("LONG", "SHORT"):
                _pl_cards[_p9["symbol"]] = (
                    _sd0, f"💎 {_p9.get('tier')} "
                          f"{float(_p9.get('score') or 0):.0f}")
        for _kw9, _w9 in list(_EC_WATCH.items()):
            _pl_cards.setdefault(_kw9[0], (
                _kw9[1], f"💎✅ watch · {_w9.get('tier')} "
                         f"{float(_w9.get('score') or 0):.0f}"))
        for _hp_sym, (_pl_side, _pl_tag) in _pl_cards.items():
            try:
                _hp_df = binance_client.get_klines(_hp_sym, "15m",
                                                   limit=200)
            except Exception:
                continue
            if _hp_df is None or len(_hp_df) < 60:
                continue
            try:
                _hp_ts, _hp_td, _ = _et_w.detect(_hp_df)
            except Exception:
                _hp_ts, _hp_td = 0.0, ""
            try:
                _hp_bs, _hp_bd, _ = _vb_w.lane_velocity_burst(_hp_df)
            except Exception:
                _hp_bs, _hp_bd = 0.0, ""
            _hp_td = (_hp_td or "").upper()
            _hp_bd = (_hp_bd or "").upper()
            _hp_side = None
            if _hp_bs >= 78 and _hp_bd in ("LONG", "SHORT"):
                _hp_side = _hp_bd
            elif _hp_ts >= 80 and _hp_td in ("LONG", "SHORT"):
                _hp_side = _hp_td
            if not _hp_side:
                continue
            # 2026-08-28 user call: 🟢 with-the-card pulse OFF (the
            # 💥 trigger ladder owns the igniting moment, with a
            # plan attached). Only the 🔴 AGAINST-the-card warning
            # buzzes — the one read no other stream provides.
            if _hp_side == _pl_side:
                continue
            if _bstock_quiet(_hp_sym):
                continue
            if not store.should_alert(
                    f"pulse:{_hp_sym}:{_hp_side}", 2 * 3600):
                continue
            _hp_c = _hp_df["close"].to_numpy()
            _hp_v = _hp_df["volume"].to_numpy()
            _hp_mv = (float(_hp_c[-1]) / float(_hp_c[-7]) - 1) * 100 \
                if len(_hp_c) > 7 else 0.0
            _hp_vk = (float(_hp_v[-1])
                      / max(1e-9, float(_hp_v[-21:-1].mean())))
            _hp_b = _hp_sym.replace("USDT", "")
            _hp_word = (f"🔴 15m turning AGAINST the card "
                        f"({_pl_tag}) — caution")
            # 📵 BUZZ DIET 2 (user 2026-08-29: "rest mute") — 📟
            # pulse red warnings off Telegram. Detection + records
            # unchanged. Revert: uncomment the tg.send below.
            # ok, _ = tg.send(
            #     f"📟 *ELITE PULSE* — {_hp_b} {_hp_word}\n"
            #     f"trend {_hp_ts:.0f} {_hp_td or '-'} · 15m burst "
            #     f"{_hp_bs:.0f} {_hp_bd or '-'} · last 90m "
            #     f"{_hp_mv:+.1f}% · vol x{_hp_vk:.1f}\n"
            #     f"_the fast clock on every elite-family coin — "
            #     f"moves start here ~30-90 min before the 1h engine "
            #     f"speaks. Info alarm, not a sized entry._")
            print(f"  📟 pulse (muted): {_hp_b} {_hp_word}",
                  flush=True)
    except Exception as _hp_exc:
        print("  elite-pulse error:", _hp_exc, flush=True)

    # 🕵️ OI LOAD — the PRE-SPIKE radar (user 2026-08-26: "strong
    # ignition is shown when the candles show a spike... i want to
    # sense and know the trade BEFORE the spike"). Every price-based
    # early construct measured red — candles cannot precede
    # themselves. The ONE validated pre-spike tell is POSITIONING:
    # futures OI building >= 3% in the trailing 8h while price is
    # still quiet ran at 2.19x the base rate before >=10% runs
    # (backtest_insider, 206 events vs 778 controls). This buzzes
    # the loading and records it for the capture ledger; it never
    # sizes a trade itself (the direct entry construct measured
    # -0.21R — the alarm plus the armed-levels ladder IS the play).
    global _OI_LAST
    if _now - _OI_LAST >= 900:
        _OI_LAST = _now
        try:
            _oi_syms = binance_client.get_top_symbols(
                100)["symbol"].tolist()
            for _os in _oi_syms:
                try:
                    _oh = _dv_w._fapi_get(
                        "/futures/data/openInterestHist",
                        {"symbol": _os, "period": "1h",
                         "limit": 10})
                    if not _oh or len(_oh) < 9:
                        continue
                    _o0 = float(_oh[0]["sumOpenInterestValue"])
                    _o1 = float(_oh[-1]["sumOpenInterestValue"])
                    if _o0 <= 0:
                        continue
                    _bld = (_o1 / _o0 - 1) * 100
                    # ⚡ FAST LANE (user 2026-08-28: "why is it 8h —
                    # silent coins... short time stamps"): a 15m OI
                    # read catches a sudden load in ~90 min instead
                    # of hours. Measured WEAKER alone (the short
                    # window ran 1.27x vs 2.19x for the slow build),
                    # so fast-only detections need grade A
                    # corroboration before they may buzz.
                    _kick = 0.0
                    try:
                        _oh15 = _dv_w._fapi_get(
                            "/futures/data/openInterestHist",
                            {"symbol": _os, "period": "15m",
                             "limit": 8}) or []
                        if len(_oh15) >= 6:
                            _k0 = float(
                                _oh15[0]["sumOpenInterestValue"])
                            _k1 = float(
                                _oh15[-1]["sumOpenInterestValue"])
                            if _k0 > 0:
                                _kick = (_k1 / _k0 - 1) * 100
                    except Exception:
                        pass
                    _slow = _bld >= 3.0
                    _fast = _kick >= 2.0
                    if not (_slow or _fast):
                        continue
                    _dfq = binance_client.get_klines(_os, "1h",
                                                     limit=130)
                    if _dfq is None or len(_dfq) < 40:
                        continue
                    _cq = _dfq["close"].to_numpy()
                    _chq = (float(_cq[-1]) / float(_cq[-25]) - 1) \
                        * 100
                    if abs(_chq) >= 5.0:
                        continue    # already moving — not pre-spike
                    _hq = _dfq["high"].to_numpy()
                    _lq = _dfq["low"].to_numpy()
                    _atrq = float((_hq[-14:] - _lq[-14:]).mean())
                    _pxq = float(_cq[-1])
                    # ── v2 FUSION (user 2026-08-28: "make this with
                    # pulse and candles and movement... work with the
                    # whole system"): grade every load with every
                    # validated tell the system owns. More agreeing
                    # tells = earlier + stronger; graded honestly,
                    # never called certain.
                    _gp, _gn = 0, []
                    # 1) 📟 the 15m pulse — earliest candles stirring
                    try:
                        _d15q = binance_client.get_klines(
                            _os, "15m", limit=120)
                        _t15, _t15d, _ = _et_w.detect(_d15q)
                        _b15, _b15d, _ = _vb_w.lane_velocity_burst(
                            _d15q)
                        if (_t15 >= 60 and _t15d == "LONG") or \
                                (_b15 >= 55 and (_b15d or "").upper()
                                 == "LONG"):
                            _gp += 1
                            _gn.append("📟 15m stirring")
                    except Exception:
                        pass
                    # 2) 🌀 tight coil — the one pre-burst shape that
                    # ever measured green (armed-coil break +0.12R)
                    try:
                        _r24 = (float(_hq[-24:].max())
                                - float(_lq[-24:].min())) / _pxq
                        _rpr = (float(_hq[-120:-24].max())
                                - float(_lq[-120:-24].min())) / _pxq
                        if _rpr > 0 and _r24 / (_rpr / 4) < 0.9:
                            _gp += 1
                            _gn.append("🌀 tight coil")
                    except Exception:
                        pass
                    # 3) 🏗 loaded spring — sitting AT the high, not
                    # the bottom of a dump
                    if _pxq >= float(_hq[-24:].max()) * 0.985:
                        _gp += 1
                        _gn.append("🏗 at the high")
                    # 4) 💸 funding jump — the rare 4.2x tell
                    try:
                        _fr9 = _dv_w._fapi_get(
                            "/fapi/v1/fundingRate",
                            {"symbol": _os, "limit": 6}) or []
                        if len(_fr9) >= 4:
                            _fnew = float(_fr9[-1]["fundingRate"])
                            _fold = sum(
                                float(x["fundingRate"])
                                for x in _fr9[:-1]) / (len(_fr9) - 1)
                            if (_fnew - _fold) * 1e4 >= 2.0:
                                _gp += 1
                                _gn.append("💸 funding jump")
                    except Exception:
                        pass
                    # 5) 💎 a card already sniffing it
                    if _os in {p9.get("symbol") for p9 in _ec_mh} or \
                            _os in {p9.get("symbol")
                                    for p9 in (r.get("strong") or [])}:
                        _gp += 1
                        _gn.append("💎 card live")
                    # 6) ⚡ the fast kick corroborating the slow build
                    if _fast:
                        _gp += 1
                        _gn.append(f"⚡ fast kick "
                                   f"+{_kick:.1f}%/90m")
                    _grade = ("A" if _gp >= 3 else
                              "B" if _gp == 2 else "C")
                    _hi24 = float(_hq[-24:].max())
                    _sigq = {"symbol": _os,
                             "base": _os.replace("USDT", ""),
                             "side": "LONG",
                             "build": round(_bld, 1),
                             "kick": round(_kick, 1),
                             "lane": ("slow+fast" if _slow and _fast
                                      else "slow" if _slow
                                      else "fast"),
                             "ch24": round(_chq, 1),
                             "grade": _grade, "tells": _gp,
                             "notes": " · ".join(_gn)}
                    if _atrq > 0 and _pxq > 0:
                        _sigq.update(
                            entry=_pxq, stop=_pxq - 1.5 * _atrq,
                            tp1=_pxq + 1.5 * _atrq,
                            tp2=_pxq + 3.0 * _atrq)
                    store.record_signal("oi_load", _sigq)
                    # 🧪 desk proving tier — one per coin, ATR plan
                    # at detection; the live ledger grades the alarm.
                    try:
                        if _sigq.get("entry"):
                            shadow_trader.open_from_signal(
                                "oi_load", _sigq, _pxq)
                    except Exception:
                        pass
                    # 💥 A/B loads ARM the trigger ladder at the 24h
                    # high — the whole system takes over: 🔶 near and
                    # 💥 break buzzes, desk fire on the break. The
                    # earliest tell feeding the proven machinery.
                    if _grade in ("A", "B") and _atrq > 0 \
                            and _hi24 > _pxq:
                        with _TRIG_LOCK:
                            _k_oi = (_os, "LONG")
                            if _k_oi not in _TRIG_ARMED:
                                _TRIG_ARMED[_k_oi] = {
                                    "symbol": _os,
                                    "base": _os.replace("USDT", ""),
                                    "side": "LONG",
                                    "trigger": _hi24,
                                    "entry": _hi24,
                                    "stop": _hi24 - 1.5 * _atrq,
                                    "tp1": _hi24 + 1.5 * _atrq,
                                    "tp2": _hi24 + 3.0 * _atrq,
                                    "score": 60 + 10 * _gp,
                                    "src": f"🕵️ OI LOAD {_grade}",
                                    "armed_at": _now,
                                    "near_sent": False,
                                    "mom_sent": False}
                    if _bstock_quiet(_os):
                        continue
                    if _grade == "C":
                        continue    # C = OI alone — board + records
                                    # only (the buzz diet holds)
                    if not _slow and _grade != "A":
                        continue    # ⚡ fast-only lane is the weaker
                                    # measured tell — it must earn an
                                    # A (3+ tells) to buzz
                    if not store.should_alert(f"oiload:{_os}",
                                              4 * 3600):
                        continue
                    _ld9 = (f"positioning +{_bld:.1f}%/8h"
                            if _slow else
                            f"⚡ sudden load +{_kick:.1f}%/90m")
                    # 📵 BUZZ DIET 2 (user 2026-08-29: "rest mute")
                    # — 🕵️ OI LOAD detection buzz off Telegram. The
                    # ARMING stays: breaks still fire through the 💥
                    # trigger ladder (roster item), and oi_load /
                    # oi_break desk tiers keep recording. Revert:
                    # uncomment the tg.send below.
                    # ok, _ = tg.send(
                    #     f"🕵️ *OI LOAD {_grade} — PRE-SPIKE* — "
                    #     f"{_os.replace('USDT', '')} "
                    #     f"({_gp + 1} tells)\n"
                    #     f"{_ld9} · price "
                    #     f"{_chq:+.1f}%/24h · {_sigq['notes']}\n"
                    #     f"💥 armed at `{_hi24:g}` — the ladder "
                    #     f"buzzes 🔶 near and 💥 on the break\n"
                    #     f"_money loading BEFORE the spike; grade "
                    #     f"{_grade} = OI + "
                    #     f"{_gp} system tells agreeing. Early, "
                    #     f"graded, never guaranteed._")
                    print(f"  🕵️ load (muted): {_os} {_grade} "
                          f"{_ld9}", flush=True)
                except Exception:
                    continue
                time.sleep(0.12)
        except Exception as _oi_exc:
            print("  oi-load radar error:", _oi_exc, flush=True)

    # 🎮 DEMO ZONE — the $1,200 one-week live-fire test (user
    # 2026-08-09): the worker auto-picks the HIGHEST-QUALITY signals
    # (💯>🥇>🎯>🔮✅>🚀>elite, boosted by live 14d form + score) under
    # REAL-account constraints: 3 slots, one per coin, 2% risk off the
    # current balance, taker fees both sides, TP1 half-bank + BE,
    # TP2/48h exits. Simulated only — no real orders; buzzes every
    # move so the user watches it trade.
    try:
        # 🎮 GEN 19 cut-over (user 2026-11-07; GEN 18's on 2026-10-22): the previous
        # generation's seats close at the live price into their own ledger (archived
        # beside the state file), then load() starts the fresh $2,000 book. Runs once.
        try:
            for _ev18, _rec18 in demo_account.cutover_fresh_book(_live):
                print(f"[gen{demo_account.GEN}] cut-over close {_rec18['base']} "
                      f"{_rec18['side']} {_rec18['pnl']:+.2f}$", flush=True)
        except Exception as _c18_exc:
            print("  demo cut-over error:", _c18_exc, flush=True)
        try:
            # 🎮 GEN 23: while the cut-over waits (a seat's price could not be read) the old book stays as it is:
            # demo_account.save refuses to write the new generation over it. This line is the trace of that.
            if demo_account.cutover_pending():
                print(f"[gen{demo_account.GEN}] cut-over waiting: an old seat's price could not be read; "
                      f"the old book is untouched and nothing is saved this cycle", flush=True)
        except Exception as _cp23_exc:
            print("  demo cut-over check error:", _cp23_exc, flush=True)
        demo_account.lock()      # 🔒 2026-11-18: held to the save below; the fast paths wait or skip
        _dz = demo_account.load()
        # GEN 6 (user 2026-08-23: "we only go with Strong triggers
        # and Re Run, and Elite conviction max... nothing else should
        # be a part of demo trading except the ones i told"): exactly
        # three streams. Form boosts come from each stream's own live
        # desk ledger.
        # GEN 8 form boosts: each pool's own live desk ledger (duo
        # form = the duo85 tier; young tiers just read ~0 = neutral).
        _dz_form = {}
        for _dt, _sh in (("elite_confirm", "elite_confirm"),       # GEN 23: coins and stocks (GEN 21–22: the tok: tiers)
                         ("go_revived", "go_revived"),
                         ("elite_star", "elite_star"),
                         ("apex_v2", "apex_v2"),
                         ("star_takenow", "star_takenow"),
                         ("leg2_prime", "leg2_prime"),
                         ("trig_strong", "tok:trig_strong")):
            try:
                _dz_form[_dt] = store.shadow_recent_net(_sh)["net_r"]
            except Exception:
                _dz_form[_dt] = 0.0
        # 💎 ELITE CONVICTION (SECONDARY, max 2 of 6 seats — capped
        # in demo_account.MAX_PER_SRC): only the CREAM spends (user
        # 2026-08-23: "max or approved and calculated trades that
        # have the best outcomes not some that are bleh") — 🚀
        # approved (65.5% vs 48.5%, the proven gate) AND top grade:
        # MAX tier, a 90+ score, or (user follow-up the same day)
        # 2+ lanes agreeing with a score of 85+. Approved HIGH in
        # the low 80s with no lane agreement keeps its buzz and its
        # board; it just doesn't spend demo money.
        _dz_elite = [dict(p, lane_approved=True) for p in _ec_mh
                     if p.get("appr")
                     and ((p.get("tier") or "").upper() == "MAX"
                          or float(p.get("score") or 0) >= 90
                          or (int(p.get("lanes") or 0) >= 2
                              and float(p.get("score") or 0) >= 85))]
        # 💎🔄 RE-QUALIFIED cards are re-runs by definition (user
        # 2026-08-19: a coin already traded that qualifies again is a
        # NEW setup, approved or unapproved) — they take the TOP seat.
        _dz_requal = [dict(p) for p in _ec_mh if p.get("requal")]
        # 💥 fresh BREAKS from the 60s watch (<=30 min old — the zone
        # gate in try_open rejects anything that already ran away).
        with _TRIG_LOCK:
            _DEMO_FIRES[:] = [f for f in _DEMO_FIRES
                              if _now - f["fired_at"]
                              <= DEMO_FIRE_TTL_S]
            _dz_fires = list(_DEMO_FIRES)
        # 💎✅ confirmed entries (user follow-up: elite family seats
        # are elite cards + confirmed entries together, capped in
        # demo_account.ELITE_FAMILY_CAP)
        _ECF_FIRES[:] = [f for f in _ECF_FIRES
                         if _now - f["fired_at"] <= DEMO_FIRE_TTL_S]
        # 🎯 GEN 7 BEST-OF-BEST seats (user 2026-08-26: "best of the
        # best... confidence score 98/100 or above, above 80/100 as
        # we have it on telegram — 3 slots"): 💎 BEST ZONE cards
        # carrying the telegram 🎯 confidence read >= 80, ranked by
        # it — the 98+ ones outrank everything in the lane.
        _dz_best = []
        for _bp7 in best:
            try:
                _cf7 = float(best_board.confidence(
                    _bp7.get("symbol"), _bp7.get("side")) or 0)
            except Exception:
                _cf7 = 0.0
            if _cf7 >= 80:
                _dz_best.append(dict(_bp7, conf=_cf7, score=_cf7))
        # 🎮 GEN 8 POOLS (user 2026-09-05): exactly the named three,
        # in priority order — 💥 strong triggers (P1, includes 🔄
        # re-run breaks: same construct re-firing), 🤝 the measured
        # duo/pair buzzes (P2), ⚡ the 20-coin waking lane (P3). The
        # GEN 7 best_conf / elite pools retire with their generation.
        _DEMO_DUOS[:] = [d for d in _DEMO_DUOS
                         if _now - d["fired_at"] <= DEMO_FIRE_TTL_S]
        _DEMO_WAKE[:] = [d for d in _DEMO_WAKE
                         if _now - d["fired_at"] <= DEMO_FIRE_TTL_S]
        # 🔁 momentum re-entries from last cycle's TP1 banks
        _dz_reo = [d for d in _DEMO_REOPEN
                   if _now - d["fired_at"] <= 900]
        _DEMO_REOPEN[:] = []
        # 🎮 GEN 9 POOLS (user 2026-09-06): the named seven, open
        # seating — no family caps, no rotation, best rank wins a
        # free slot.
        with _TRIG_LOCK:
            _DEMO_SNIPES[:] = [d for d in _DEMO_SNIPES
                               if _now - d["fired_at"]
                               <= DEMO_FIRE_TTL_S]
            _dz_snipes = list(_DEMO_SNIPES)
        # 🎮 GEN 12 POOLS (user 2026-09-12): one seat per measured
        # family — ⭐ star (every band) · 💎🔮 elite_kr (elite card +
        # KR-STRONG/TRIG×KR backing; the +1.141R n=21 cell, band
        # gate 40-54 lives in demo_account) · my-watch confirm +
        # waking · moonshot · kr_strong · TRIG×KR · sniper2. Plain
        # strong trigger benched from money (68% win, ~0R lately)
        # until its 14d expectancy re-greens — buzz unchanged.
        _DEMO_CONFIRMS[:] = [d for d in _DEMO_CONFIRMS
                             if _now - d["fired_at"]
                             <= DEMO_FIRE_TTL_S]
        _DEMO_STARS[:] = [d for d in _DEMO_STARS
                          if _now - d["fired_at"] <= DEMO_FIRE_TTL_S]
        _DEMO_PB[:] = [d for d in _DEMO_PB
                       if _now - d["fired_at"] <= DEMO_FIRE_TTL_S]
        with _TRIG_LOCK:   # GEN 17 feeds
            _DEMO_T1[:] = [d for d in _DEMO_T1
                           if _now - d["fired_at"] <= DEMO_FIRE_TTL_S]
            _dz_t1 = list(_DEMO_T1)
        # 💎🔮 elite_kr candidates: live elite MAX/HIGH cards whose
        # coin+side has a fresh KR-STRONG/TRIG×KR fire behind it
        _dz_ekr = []
        for _ek12 in list(_ec_mh):
            try:
                if not (_ek12.get("entry") and _ek12.get("stop")
                        and _ek12.get("tp1")):
                    continue
                _sd12 = (_ek12.get("side") or "").upper()
                if not _kr_recent(_ek12.get("symbol"), _sd12):
                    continue
                _cf12 = best_board.confidence(
                    _ek12.get("symbol"), _sd12)
                _dz_ekr.append(dict(_ek12, conf=_cf12,
                                    src="elite_kr"))
            except Exception:
                continue
        # ⚡🔮 kr_strong candidates (desk loop already stamped conf).
        # GEN 12.1 (user 2026-09-13 "this is solid", VALIDATED
        # .krs_cell_validate: rr 1.0-1.5 = 76.4%/+0.764R n=225, ALL
        # thirds green, drop-3-best +0.689R still green, 79/97 coins
        # positive): the seat takes ONLY plans whose TP1 sits
        # 1.0-1.5R away — under 1R measured 30%/-0.09R, over 1.5R
        # measured 11%/-0.58R.
        _dz_krs = []
        # ⚡🔮 GEN 13 KR-STRONG PREMIUM seat (user 2026-09-13): the
        # bell's exact cell — LONG + TP1 1.0-1.5R + calm kronos read
        # (|exp| < 3%) = 83.1% / +1.07R n=83. Top of the ladder, the
        # biggest risk share (RISK_PCT). A coin qualifying for both
        # premium and plain kr_strong seats once — premium ranks
        # first, one-per-coin in try_open drops the twin.
        _dz_krp = []
        for p in list(_kr_strong):
            try:
                if not (p.get("entry") and p.get("stop")
                        and p.get("tp1")):
                    continue
                _rr13 = (abs(float(p["tp1"]) - float(p["entry"]))
                         / max(1e-12, abs(float(p["entry"])
                                          - float(p["stop"]))))
                if 1.0 <= _rr13 < 1.5:
                    _dz_krs.append(dict(p, src="kr_strong"))
                    if ((p.get("side") or "").upper() == "LONG"
                            and abs(float(p.get("kr_exp") or 99))
                            < 3):
                        _dz_krp.append(dict(p, src="kr_premium"))
            except Exception:
                continue
        # 🔬⏱ ELITE IGNITION GRADER (user 2026-09-13: "wire it on
        # decision desk" + the same evening's roster). Runs every
        # cycle (~5 min) over _EGO_WATCH; stamps SILENT signal
        # records for the boards and rings the two certified bells.
        # 5-min close-only sampling slightly undercounts intrabar
        # touches vs the study's 15m highs — consistent and
        # conservative. Watch drops at stop-cross or 24h. Nothing
        # here touches a trade: SL/TP stay the only exits.
        try:
            _ew_now = time.time()
            for _ew in list(_EGO_WATCH):
                try:
                    _ew_px = _live(_ew["symbol"])
                    if not _ew_px or float(_ew_px) <= 0:
                        continue
                    _ew_px = float(_ew_px)
                    if _ew.get("entry0") is None:
                        _ew["entry0"] = _ew_px
                        continue
                    _sgn = 1 if _ew["side"] == "LONG" else -1
                    _e0 = float(_ew["entry0"])
                    _pth = (float(_ew["tp1"]) - _e0) * _sgn
                    if _pth <= 0:
                        _EGO_WATCH.remove(_ew)
                        continue
                    _prg = (_ew_px - _e0) * _sgn / _pth
                    _age = _ew_now - _ew["fired_at"]
                    _stopped = ((_ew_px <= float(_ew["stop"]))
                                if _sgn == 1 else
                                (_ew_px >= float(_ew["stop"])))
                    # ⏱ 1H VERDICT — certified grading law: LIVE
                    # (>= +10% of path at 60m) finishes 60.9% /
                    # +0.485R FROM FIRE ENTRY; DEAD ~zero forward.
                    if _ew.get("oneh") is None and _age >= 3600:
                        _ew["oneh"] = ("LIVE" if _prg >= 0.10
                                       else "DEAD")
                        store.record_signal(
                            ("elite_1h"
                             if _ew.get("fam", "elite") == "elite"
                             else "apexv2_1h"), {
                            "symbol": _ew["symbol"],
                            "base": _ew["base"],
                            "side": _ew["side"],
                            "tier": _ew["oneh"],
                            "score": round(max(-99.0, min(
                                _prg * 100, 999.0)), 1),
                            "entry": _e0, "stop": _ew["stop"],
                            "tp1": _ew["tp1"]})
                        # 🏆²👑 APEX V2 × ONE TRADE (user 2026-10-19: "have
                        # apex v2 as 1h verdict to it"): the same hour read
                        # is recorded against the pair tier when this
                        # APEX V2 fire opened an apex_one record — stream
                        # apex_one_1h, records only, nothing sent.
                        if _ew.get("fam") == "apexv2":
                            try:
                                if store.seen_between(
                                        "apex_one", _ew["symbol"], _ew["side"],
                                        _ew["fired_at"] - 60,
                                        _ew["fired_at"] + PRIME_PAIR_FRESH + 1200):
                                    store.record_signal("apex_one_1h", {
                                        "symbol": _ew["symbol"], "base": _ew["base"],
                                        "side": _ew["side"], "tier": _ew["oneh"],
                                        "score": round(max(-99.0, min(_prg * 100, 999.0)), 1),
                                        "entry": _e0, "stop": _ew["stop"],
                                        "tp1": _ew["tp1"], "fired_at": _ew["fired_at"]})
                                    print(f"  [apex-one] 1h verdict {_ew['base']} "
                                          f"{_ew['side']} {_ew['oneh']} recorded", flush=True)
                            except Exception as _ao1h_exc:
                                print("  apex-one 1h stamp error:", _ao1h_exc, flush=True)
                        # buzz: approved fires, HIGH and MAX, no
                        # cap (user item 2). One verdict per fire
                        # by construction — no cooldown needed.
                        if _ew.get("buzzed") and _ew.get("fam") == "apexv2":
                            # (2026-11-06 fix: this branch used to be an elif chained to
                            # `if TG_RULES:` below, so with the rules on it never ran —
                            # no gated APEX V2 fire ever got its promised verdict.)
                            # 🏆💎 the gated APEX V2 bell's verdict answers in its
                            # thread (user 2026-11-01); ungated APEX V2 never
                            # buzzes, so it never lands here.
                            try:
                                _okv2, _mv2, _ = tg.send_thread(
                                    _fmt_apex_v2_verdict(_ew, _prg),
                                    reply_to=_ew.get("tg_ids"))
                                n_alerts += 1 if _okv2 else 0
                                print(f"  [thread] apexv2 verdict {_ew['base']} "
                                      f"{_ew['side']} {_ew['oneh']} sent={_okv2} {_mv2}", flush=True)
                            except Exception as _v2t_exc:
                                print("  apexv2 verdict thread error:", _v2t_exc, flush=True)
                        elif TG_RULES:
                            # 🧵 the verdict answers in the fire's thread,
                            # only for fires the phone heard (star /
                            # A-grade anchors). HOLD FULL (LIVE) ·
                            # HOLD — no add, no cut (DEAD).
                            if (_ew.get("buzzed")
                                    and _ew.get("fam", "elite") == "elite"):
                                try:
                                    _okv, _mv, _ = tg.send_thread(tg_roster.rule_reply(
                                        (tg_roster.stock_verdict(_ew, _prg, _ew_now)   # 🏦 roster 2026-11-17
                                         if tg_roster.is_stock(_ew.get("symbol")) else
                                         rung_stats.verdict_text(
                                             _ew, _prg, _ew_now)), _ew.get("symbol"), _ew.get("side")),
                                        reply_to=_ew.get("tg_ids"))
                                    print(f"  [thread] verdict {_ew['base']} "
                                          f"{_ew['side']} {_ew['oneh']} "
                                          f"sent={_okv} {_mv}", flush=True)
                                    n_alerts += 1
                                except Exception as _vt_exc:
                                    print("  verdict thread error:",
                                          _vt_exc, flush=True)
                        elif _ew.get("buzzed") or _ew.get("appr"):
                            # 🔊 1H VERDICT — WIDENED (user
                            # 2026-09-18: "widen the verdict to
                            # every buzzed fire"): every fire the
                            # phone actually heard — approved,
                            # unapproved-with-kronos, stars — gets
                            # its LIVE/DEAD follow-up, no cap.
                            # (appr kept as a fallback for fires
                            # graded before the buzzed flag lands.)
                            # Forward while proving: LIVE
                            # 69%/+1.008R vs DEAD 43%/-0.101R.
                            if _ew["oneh"] == "LIVE":
                                tg.send(
                                    f"⏱💎 *{_ew['base']} "
                                    f"{_ew['side']} — 1H VERDICT: "
                                    f"🟢 LIVE* ({_ew['tier']})\n"
                                    f"covered {_prg * 100:.0f}% of "
                                    f"the path to TP1 in the first "
                                    f"hour.\n"
                                    f"_this grade finishes 61% / "
                                    f"+0.49R measured — FROM THE "
                                    f"FIRE PRICE. In from the fire? "
                                    f"Ride the plan. Not in? Late "
                                    f"entry here measured NEGATIVE "
                                    f"— don't chase._")
                            else:
                                tg.send(
                                    f"⏱💎 *{_ew['base']} "
                                    f"{_ew['side']} — 1H VERDICT: "
                                    f"🔴 DEAD* ({_ew['tier']})\n"
                                    f"flat/under water at the hour "
                                    f"({_prg * 100:+.0f}% of "
                                    f"path).\n"
                                    f"_remaining value ≈ zero "
                                    f"measured. Capital parked "
                                    f"here is doing nothing; the "
                                    f"plan's SL/TP stay in "
                                    f"charge._")
                            n_alerts += 1
                    # ⭐ GO — certified HOLD bell: +25% of path,
                    # FAST <=4h (71.6%/+0.335R) or LATE after
                    # (+0.10R measured, weaker).
                    # (user 2026-10-06: GO for the whole elite family, not
                    # just stars — desk 13-28 Sep: DEAD-then-ignited non-star
                    # elite 59% / +0.63R (86), stars 68% / +0.35R (56).)
                    if (_ew.get("fam", "elite") == "elite"
                            and _ew.get("go") is None
                            and not _stopped and _prg >= 0.25):
                        _ew["go"] = ("FAST" if _age <= 4 * 3600
                                     else "LATE")
                        _bell9 = "old-path"   # what the phone got
                        # ⭐⚡ GO IS THE REVIVAL BELL NOW (user
                        # 2026-09-18 final roster): it rings ONLY
                        # when a fire the phone heard was graded
                        # 🔴 DEAD at the 1h verdict and THEN
                        # ignites to +25% of its path — the
                        # verdict's one measured blind spot
                        # (median ignition ~90-100min sits AFTER
                        # the 60m grade). Replay: dead-then-ignited
                        # = 55.1%/+0.196R (n=345) pulled out of a
                        # graveyard running 1%/-1.08R; star subset
                        # 57.3%/+0.143R (n=89). Fast igniters need
                        # no bell — the 🟢 LIVE verdict already
                        # names them. GO-FAST/TOP-PICK buzzes
                        # retire (stamps + chase tier continue).
                        if TG_RULES:
                            # 🧵 GO answers in the thread for EVERY heard
                            # star that ignites (+25% of the path), fast
                            # or late. PROTECT — a hold bell with the
                            # honest "not in it" line (R left to TP1 +
                            # the GO-entry control record).
                            _bell9 = "not-buzzed (LIVE fire not on the phone)"
                            if True:
                                try:
                                    try:   # 🎯 bank zone (user 2026-10-24)
                                        _bank_go = bank_zone.compute(
                                            _ew.get("entry0"), _ew.get("stop"),
                                            _ew.get("tp1"), _ew.get("side"),
                                            _sr_levels(_ew.get("symbol"), _ew.get("side")))
                                    except Exception:
                                        _bank_go = None
                                    _go9 = rung_stats.go_text(
                                        _ew, _prg, _age, _ew_px,
                                        _ew_now, bank=_bank_go)
                                    # 🏦 roster 2026-11-17: a stock star's GO reply is its own stock card
                                    _stk_go = bool(_ew.get("star")) and tg_roster.is_stock(_ew.get("symbol"))
                                    if _stk_go:
                                        _go9 = tg_roster.stock_go_card(
                                            _ew, _prg, _age, _ew_px, _ew_now) or _go9
                                    _go9 = tg_roster.rule_reply(_go9, _ew.get("symbol"), _ew.get("side"))   # 🛡 the bell's stop
                                    if _ew.get("oneh") == "LIVE" and _ew.get("star") and not _stk_go:
                                        # 🕐 ELITE GO clock line (user
                                        # 2026-10-17), by the fire's window.
                                        _go9 = _go9.replace(
                                            "\n", "\n" + clock_cells.elite_go_line(
                                                _ew["side"],
                                                float(_ew.get("fired_at") or _ew_now))
                                            + "\n", 1)
                                    if _ew.get("star") and not _stk_go:
                                        # 🕐 GO FAST / LATE timing read by the GO's own
                                        # window, with the entry call (user 2026-11-04).
                                        try:
                                            _go9 = _go9.replace(
                                                "\n", "\n" + clock_cells.go_timing_line(
                                                    "LATE" if _age > 4 * 3600 else "FAST",
                                                    _ew["side"], float(_ew.get("fired_at") or _ew_now),
                                                    go_at=_ew_now) + "\n", 1)
                                        except Exception:
                                            pass
                                    if _ew.get("oneh") == "DEAD" and _ew.get("star"):
                                        # ⭐ 2026-11-07 (user: "for go revived … lets remove that"):
                                        # a star's DEAD-then-GO is a reply under its own fire bell,
                                        # never a standalone; un-rung stars keep board + ledger.
                                        if _ew.get("buzzed") and _ew.get("tg_ids"):
                                            _ok9, _m9x, _ = tg.send_thread(
                                                _go9, reply_to=_ew.get("tg_ids"))
                                            _bell9 = ("sent-thread (revived)" if _ok9
                                                      else f"failed: {_m9x}")
                                        else:
                                            _bell9 = "off: star revival of an un-rung fire (board + ledger only)"
                                    elif (_ew.get("oneh") == "DEAD" and not (
                                            TG_CONV_REVIVAL if tg_roster.is_stock(_ew.get("symbol"))
                                            else TG_CONV_REVIVAL_COIN)):
                                        # 📱 each class on its own switch (2026-11-23): TG_CONV_REVIVAL for a
                                        # tokenized stock, TG_CONV_REVIVAL_COIN for a coin. Before, from the
                                        # 17 Nov roster, the bell was stocks only (tg_roster.STOCK_ONLY).
                                        _bell9 = "off: conviction revival switched off for this class"
                                    elif _ew.get("oneh") == "DEAD" and not _green(
                                            "conv_revival", _ew.get("symbol"), _ew.get("side"), _ew_now):
                                        # 🟢 2026-12-09 the green list: stocks longs 01–05 / 05–09 / 13–17, shorts
                                        # 01–05 / 13–17 / 21–01 · coins longs 13–17 / 21–01, shorts 09–13 / 21–01.
                                        # The desk seat, the record and the stock dip watch go on below.
                                        _bell9 = "off: not on the green list (class, side, window)"
                                    elif _ew.get("oneh") == "DEAD" and not tg_roster.is_stock(_ew.get("symbol")):
                                        # 💎⚡ 2026-11-23 (user: "For Crypto Coins: … 2. Conviction Revival (GO)"):
                                        # EVERY coin revival rings, as on stocks, on its own coin card with the
                                        # record since the stop rule. The desk tier go_revived opens a seat for
                                        # every one, so the card's record is the bell's own population. The
                                        # gated coin bell further down (the fire read + the entry cell, 14 / 19
                                        # Oct) is no longer reached; it is kept for a revert.
                                        _ok9, _m9x = tg.send(_rule_card(tg_roster.coin_revival_card(
                                            _ew, _prg, _age, _ew_px, _ew_now),
                                            dict(_ew, entry=_ew_px), "conv_revival"))
                                        _bell9 = ("sent-standalone-coin" if _ok9
                                                  else f"failed: {_m9x}")
                                        if _ok9:
                                            _tg_rang("conv_revival", dict(_ew, entry=_ew_px))
                                    elif _ew.get("oneh") == "DEAD" and tg_roster.is_stock(_ew.get("symbol")):
                                        # 🏦 its own stock card for every revival: the desk tier tok:go_revived
                                        # records every one, and the coin gates below were fit on coins
                                        _ok9, _m9x = tg.send(_rule_card(tg_roster.stock_revival_card(
                                            _ew, _prg, _age, _ew_px, _ew_now),
                                            dict(_ew, entry=_ew_px), "conv_revival"))
                                        _bell9 = ("sent-standalone-stock" if _ok9
                                                  else f"failed: {_m9x}")
                                        if _ok9:
                                            _tg_rang("conv_revival", dict(_ew, entry=_ew_px))
                                    elif _ew.get("oneh") == "DEAD":
                                        # 💎 CONVICTION REVIVAL — its own bell (user 2026-11-07: "we will keep it")
                                        # for EVERY elite-family fire,
                                        # heard or not (user 2026-10-05
                                        # "separate one"; 2026-10-06
                                        # "for elite also, separate
                                        # notification").
                                        # stars + APPROVED elite only (user
                                        # 2026-10-06: "keep it to elite
                                        # approved and stars only"; measured
                                        # all-elite 10.3/day, approved 8.9/day).
                                        if ((_ew.get("star") or _ew.get("appr"))
                                                and REVIVED_LONG_FAST
                                                and not (_ew["side"] == "LONG"
                                                         and _ew["go"] == "FAST")):
                                            _bell9 = ("skipped (revived "
                                                      f"{_ew['side'].lower()} "
                                                      f"{_ew['go'].lower()}: shorts "
                                                      "-1.9% / late -1.7% measured; "
                                                      "records only)")
                                        else:
                                            # 🚦 revived gate (user 2026-10-14):
                                            # the fire read decides the bell;
                                            # the entry-cell read rides on it.
                                            # 2026-10-15: unapproved elite fires
                                            # ring too, tagged (user: "do both").
                                            _rg9 = (True, "", "")
                                            if TG_GATES:
                                                try:
                                                    _rg9 = _revived_gate(
                                                        _ew, _ew_px, _ew_now,
                                                        _btc_day_pct())
                                                except Exception as _rg_exc:
                                                    _rg9 = (True, f"read: error {_rg_exc}", "")
                                            if TG_GATES and not _rg9[0]:
                                                _bell9 = f"gated: {_rg9[1]}"
                                            elif (TG_GATES and not _ew.get("star")
                                                  and not str(_rg9[2]).startswith("✅")):
                                                # 💎 conviction revivals ring only inside
                                                # the entry cell (user 2026-10-19): at the
                                                # GO the class is breakeven everywhere else.
                                                _bell9 = f"gated: entry cell not met — {_rg9[2]}"
                                            else:
                                                _un9 = not (_ew.get("star")
                                                            or _ew.get("appr"))
                                                _go9x = _fmt_conv_revival(
                                                    _ew, _prg, _age, _ew_px, _ew_now,
                                                    (_rg9 if TG_GATES else (True, "", "")), _un9)
                                                _ok9, _m9x = tg.send(_go9x)
                                                _bell9 = ((("sent-standalone-unapproved"
                                                            if _un9 else "sent-standalone")
                                                           if _ok9
                                                           else f"failed: {_m9x}"))
                                    elif _ew.get("buzzed"):
                                        # ⭐⚡ GO FAST and GO LATE both reply in the thread
                                        # (user 2026-11-07: "bring go late after live back too";
                                        # the 2026-10-19 LATE skip is withdrawn).
                                        _ok9, _m9x, _ = tg.send_thread(
                                            _go9,
                                            reply_to=_ew.get("tg_ids"))
                                        _bell9 = ("sent-thread" if _ok9
                                                  else f"failed: {_m9x}")
                                    elif (_ew.get("oneh") == "LIVE"
                                          and not _ew.get("star")):
                                        # 💎⚡ LIVE then GO, elite conviction
                                        # with no thread (fire bell muted):
                                        # its own message (user 2026-10-12).
                                        if not TG_GO_LIVE or not _green(
                                                "go_live", _ew.get("symbol"), _ew.get("side"), _ew_now):   # 🟢 2026-12-09
                                            _bell9 = "muted (TG_GO_LIVE off, or not on the green list)"
                                        else:
                                            _cl9 = GO_LIVE_LINE + (
                                                "" if _ew.get("appr")
                                                else GO_LIVE_UNAPPR)
                                            # 🚦 GO LIVE gate (user 2026-10-14)
                                            _gl9 = (True, "")
                                            if TG_GATES:
                                                try:
                                                    _gl9 = _golive_gate(
                                                        _ew, _btc_day_pct())
                                                except Exception as _gl_exc:
                                                    _gl9 = (True, f"read: error {_gl_exc}")
                                            if TG_GATES and not _gl9[0]:
                                                _bell9 = f"gated: {_gl9[1]}"
                                            else:
                                                if TG_GATES:
                                                    _cl9 = _gl9[1] + "\n" + _cl9
                                                _ok9, _m9x = tg.send(_go9.replace(
                                                    "\n", "\n" + _cl9 + "\n", 1))
                                                _bell9 = ("sent-standalone" if _ok9
                                                          else f"failed: {_m9x}")
                                    if _bell9.startswith("sent"):
                                        n_alerts += 1
                                except Exception as _go_exc:
                                    _bell9 = f"error: {_go_exc}"
                                    print("  GO thread error:", _go_exc,
                                          flush=True)
                            print(f"  [thread] GO {_ew['base']} "
                                  f"{_ew['side']} {_ew['go']} "
                                  f"1h={_ew.get('oneh')} bell={_bell9}",
                                  flush=True)
                        elif (_ew.get("buzzed") and _ew.get("star")
                                and _ew.get("oneh") == "DEAD"):
                            tg.send(
                                f"⭐⚡ *GO — {_ew['base']} "
                                f"REVIVED*\n"
                                f"graded 🔴 DEAD at the 1h verdict "
                                f"— just ignited to +25% of its "
                                f"path at {_age / 60:.0f} min.\n"
                                f"entry `{_e0:g}` · SL "
                                f"`{float(_ew['stop']):g}` · TP1 "
                                f"`{float(_ew['tp1']):g}`\n"
                                f"_dead-then-ignited fires measured "
                                f"55% / +0.20R — the verdict's "
                                f"blind spot corrected. HOLD "
                                f"signal: the plan rides; still "
                                f"not an entry._")
                            n_alerts += 1
                        # the stamp carries what the phone got (user
                        # 2026-10-06: "I haven't heard any GO revived")
                        # — the ⭐ board chip shows it.
                        store.record_signal(
                            "star_go" if _ew.get("star") else "elite_go", {
                            "symbol": _ew["symbol"],
                            "base": _ew["base"],
                            "side": _ew["side"],
                            "tier": _ew["go"],
                            "score": round(_age / 60.0, 1),
                            "entry": _e0, "stop": _ew["stop"],
                            "tp1": _ew["tp1"], "oneh": _ew.get("oneh"),
                            "star": bool(_ew.get("star")),
                            "tp2": _ew.get("tp2"),
                            "star_gate": _ew.get("star_gate"),
                            "star_read": _ew.get("star_read"),
                            "bell": _bell9})
                        # 🎮➕ GEN 23 (user 2026-11-23: "Elite Stars Gated, Add on if go fast and go late bell
                        # rings" · "Elite Confirmed Entry, Add on if we have elite star or go to it"): the GO of a
                        # star the phone heard is offered to the demo as an add-only fire (star_go). It opens no
                        # seat; demo_account adds one seat of margin to a star or confirmed-entry seat it holds
                        # on this name and side, once, if the star's window light is not 🔴.
                        if _ew.get("star") and _ew.get("buzzed"):
                            try:
                                shadow_trader.demo_offer({
                                    "symbol": _ew["symbol"], "base": _ew["base"], "side": _ew["side"],
                                    "entry": _ew_px, "stop": float(_ew["stop"]), "tp1": float(_ew["tp1"]),
                                    "tp2": _ew.get("tp2"), "conf": None, "heat": None, "score": 85.0,
                                    "burst": 0.0, "src": "star_go", "fired_at": _ew_now,
                                    "go_tier": str(_ew.get("go") or "").upper(), "star": True})
                            except Exception as _sg23_exc:
                                print("  demo star GO offer error:", _sg23_exc, flush=True)
                        if (_ew.get("oneh") == "DEAD"
                                and (not REVIVED_LONG_FAST
                                     or (_ew["side"] == "LONG"
                                         and _ew["go"] == "FAST"))):
                            # 📥 go_revived desk tier (user 2026-10-06, the
                            # GO REVIVED board): the forward record of
                            # ENTERING at the revived GO — opened at the
                            # GO price for every revived GO that rings.
                            # Records only; the board quotes it.
                            try:
                                _rv_sig = {
                                    "symbol": _ew["symbol"],
                                    "base": _ew["base"],
                                    "side": _ew["side"],
                                    "entry": _ew_px, "stop": _ew["stop"],
                                    "tp1": _ew["tp1"], "tp2": _ew.get("tp2"),
                                    "tier": _ew["go"],
                                    "star": bool(_ew.get("star")),
                                    "appr": bool(_ew.get("appr")),
                                    "fire_entry": _e0}
                                store.record_signal("go_revived", _rv_sig)
                                shadow_trader.open_from_signal(
                                    "go_revived", _rv_sig, _ew_px)
                                # 💎⚡🔻 2026-11-29: a conviction revival on a stock starts its dip watch
                                # (stocks only, never a star's revival; _rev_dip_arm checks both)
                                # 🟢 2026-12-09: the watch is stamped with whether this revival's own bell
                                # went out, so the dip bell rings only under a revival that rang
                                _rev_dip_arm(dict(_rv_sig, base=_ew["base"]), _ew_now,
                                             rang=str(_bell9) == "sent-standalone-stock")
                                # 🎮 GEN 17 P1 seat feed (user 2026-10-14):
                                # the same entry the tier takes — at the
                                # GO price with the fire's plan, star or
                                # approved elite, FAST or LATE.
                                # 🎮 GEN 17.3 (user 2026-10-14: the demo
                                # "as per the telegram notifications"):
                                # the seat needs the same fire read the
                                # bell needs.
                                try:
                                    _rgd = _revived_gate(
                                        _ew, _ew_px, _ew_now,
                                        _btc_day_pct())
                                except Exception as _rgd_exc:
                                    _rgd = (True, f"read: error {_rgd_exc}", "")
                                # 🎮 GEN 18 (user 2026-10-22): only 💎 CONVICTION
                                # REVIVALS seat — the bell's own rule (not a star,
                                # fire read passed, GO inside the entry cell). A
                                # star's GO FAST is the ⭐➕ add-on on its open
                                # star seat instead; star revivals seat nothing.
                                if (_rgd[0] and not _ew.get("star")
                                        and str(_rgd[2]).startswith("✅")):
                                    _DEMO_GO.append(dict(
                                        _rv_sig, src="conv_revival",
                                        score=85.0, burst=0.0, conf=None,
                                        go_tier=str(_ew.get("go") or "").upper(),   # GEN 19: LATE seats, FAST no
                                        fired_at=_ew_now))
                                    del _DEMO_GO[:-12]
                                else:
                                    print(f"  [gen18] revival {_ew['symbol']} "
                                          f"{_ew['side']} no seat — "
                                          + ("star revival (add-on law)" if _ew.get("star")
                                             else f"{_rgd[1]} / {str(_rgd[2])[:48]}"),
                                          flush=True)
                            except Exception as _rv_exc:
                                print("  go_revived tier error:", _rv_exc,
                                      flush=True)
                        if _ew.get("oneh") == "LIVE" and not _ew.get("star"):
                            # 📥 go_live desk tier (user 2026-10-12, the GO
                            # LIVE section of the board): the forward record
                            # of ENTERING at an elite conviction GO after a
                            # LIVE verdict — opened at the GO price. Records
                            # only; the board quotes it.
                            try:
                                _lv_sig = {
                                    "symbol": _ew["symbol"],
                                    "base": _ew["base"],
                                    "side": _ew["side"],
                                    "entry": _ew_px, "stop": _ew["stop"],
                                    "tp1": _ew["tp1"], "tp2": _ew.get("tp2"),
                                    "tier": _ew["go"],
                                    "star": False,
                                    "appr": bool(_ew.get("appr")),
                                    "fire_entry": _e0}
                                store.record_signal("go_live", _lv_sig)
                                shadow_trader.open_from_signal(
                                    "go_live", _lv_sig, _ew_px)
                            except Exception as _lv_exc:
                                print("  go_live tier error:", _lv_exc,
                                      flush=True)
                        if _ew["go"] == "FAST" and _ew.get("star"):
                            # control tier: forward-test that the
                            # chase really is worthless.
                            _ch9 = {"symbol": _ew["symbol"],
                                    "base": _ew["base"],
                                    "side": _ew["side"],
                                    "entry": _ew_px,
                                    "stop": _ew["stop"],
                                    "tp1": _ew["tp1"],
                                    "tp2": _ew.get("tp2"),
                                    "tier": "FAST"}
                            store.record_signal("star_go_chase",
                                                _ch9)
                            shadow_trader.open_from_signal(
                                "star_go_chase", _ch9, _ew_px)
                    # ⭐❄️ freeze note — silent star at 4h (2.2%
                    # win measured). Informational; never a cut.
                    if (_ew.get("star") and _ew.get("go") is None
                            and not _ew.get("froze")
                            and _age >= 4 * 3600 and not _stopped):
                        _ew["froze"] = True
                        if (TG_RULES and TG_FREEZE and _ew.get("buzzed")
                                and _ew.get("fam", "elite") == "elite"):
                            # 🧵 ❄️ FREEZE reply (new on the phone
                            # 2026-10-05): night fire -> free the seat;
                            # day fire -> hold, no adds. Never a cut.
                            try:
                                _okf, _mf, _ = tg.send_thread(
                                    rung_stats.freeze_text(_ew, _ew_now),
                                    reply_to=_ew.get("tg_ids"))
                                print(f"  [thread] freeze {_ew['base']} "
                                      f"{_ew['side']} sent={_okf} {_mf}",
                                      flush=True)
                                n_alerts += 1
                            except Exception as _fz_exc:
                                print("  freeze thread error:", _fz_exc,
                                      flush=True)
                        _MUTE_R9(          # 📵 muted 2026-09-14
                            f"⭐❄️ *{_ew['base']} star — 4h, no "
                            f"ignition.*\n"
                            f"_freeze: no adds, expectations down "
                            f"(silent stars measured 2% win). Not "
                            f"cut — 4 in 10 still come back; the "
                            f"SL keeps the risk._")
                        n_alerts += 1
                    if _stopped or _age > 24 * 3600:
                        _EGO_WATCH.remove(_ew)
                except Exception:
                    continue
        except Exception as _ew_exc:
            print("  ignition-watch error:", _ew_exc, flush=True)
        # 💎⚡🔻 2026-11-29: the stock conviction revival dip watch, one look a cycle (see REV_DIP_ON)
        try:
            n_alerts += _rev_dip_tick(_live, time.time())
        except Exception as _rd29_exc:
            print("  revival dip tick error:", _rd29_exc, flush=True)
        _green_auto_tick(time.time())   # ➕ 2026-12-11: the 70% rule, a silent window joins the list (never raises)
        _green_weekly(time.time())      # 🗓 2026-12-09: the weekly green list check (never raises)
        _green_list_once(time.time())   # 📋 2026-12-09 night: the list itself, once for the list as it stands
        _ego_save()
        # 🎮 GEN 16 POOLS (user 2026-09-14: "we are taking trades
        # only on the following: 1. Early Lanes and Early Movers ·
        # 2. Best Zone · 3. TRIG×KR"). The desk's three highest-
        # volume POSITIVE tiers plus the kronos-co-signed break.
        # early_lane = early_strong carrying the lanes flag (desk
        # tier early_lane); early_movers = the rest of early_strong
        # (desk tier early_movers); best_zone = the 💎 BEST TRADE
        # ZONE board. All plans come straight from the scanner rows
        # the desk already trades — no new geometry anywhere.
        def _g16(rows, src):
            out = []
            for _p16 in (rows or []):
                try:
                    if not (_p16.get("entry") and _p16.get("stop")
                            and _p16.get("tp1")):
                        continue
                    _c16 = _p16.get("conf")
                    if _c16 is None:
                        try:
                            _c16 = best_board.confidence(
                                _p16.get("symbol"), _p16.get("side"))
                        except Exception:
                            _c16 = None
                    out.append(dict(_p16, conf=_c16, src=src))
                except Exception:
                    continue
            return out

        # 🎮 GEN 17 POOLS (user 2026-10-14): exactly the three, in his order.
        _DEMO_GO[:] = [d for d in _DEMO_GO
                       if _now - d["fired_at"] <= DEMO_FIRE_TTL_S]
        # 🎮 GEN 21 POOLS (user 2026-11-17): stock names only, four streams — every seat the desk
        # opened under tok:elite_confirm / tok:go_revived / tok:elite_star / tok:trig_strong
        # (shadow_trader.DEMO_FEED), with the desk's own plan. (GEN 20 fed elite_star from the
        # gated star list, star_prime, apex_v2_gated, prime_trig and star_apexv2 here.)
        _dz_feed = [d for d in shadow_trader.DEMO_FEED
                    if _now - d["fired_at"] <= shadow_trader.DEMO_FEED_TTL_S
                    and d.get("entry") and d.get("stop") and d.get("tp1")]
        # 🎮 GEN 23 POOLS (user 2026-11-23): coins and stocks, every stream on demo_account's ladder, the star's
        # GO (star_go, add-only) among them. demo_account's two rosters decide which class each one seats on.
        _dz_pools = {_s21: ([dict(d) for d in _dz_feed if d["src"] == _s21]
                            + [d for d in _dz_reo if d["src"] == _s21])
                     for _s21 in demo_account.CLASS_W}
        # 🔄 GEN 7 rotation input: every (coin, side) with a LIVE
        # signal this cycle — positions outside this set are the
        # rotation candidates ("a losing trade stands only while
        # its signals are healthy").
        _dz_active = set()
        for _pl7 in _dz_pools.values():
            for _p7 in _pl7:
                _dz_active.add((_p7.get("symbol"),
                                (_p7.get("side") or "").upper()))
        def _dz_kr(sym, side):
            """Cached kronos read; force-fetch for the demo's few open
            positions so the smart exit always has a fresh view."""
            _h = _KR_CACHE.get(sym)
            if _h and _now - _h["t"] < KR_TTL:
                return _h["s"]
            if not _kr_ok:
                return None
            try:
                _v = kf.forecast(sym, "1h", horizon=24)
                if _v:
                    _KR_CACHE[sym] = {"t": _now, "s": _v}
                return _v
            except Exception:
                return None
        _dz_events = demo_account.manage(_dz, _live, _dz_kr)   # GEN 19 / 20: no ⭐➕ add-on
        # 🔁 GEN 8 MOMENTUM RE-ENTRY (user 2026-09-05: "let it ride
        # to tp1 and close it. if the momentum is still there open
        # the trade again"): every TP1 bank gets a 1h-burst check —
        # still >= 65 on the trade's side -> the same plan geometry
        # re-anchors at the live price and queues for the next
        # cycle's seats. Chain-capped at 2 re-entries per trade.
        for _ev8, _rec8 in _dz_events:
            try:
                if _ev8 != "close" or "TP1" not in str(
                        _rec8.get("reason", "")):
                    continue
                _rp8 = _rec8.get("replan") or {}
                if int(_rp8.get("chain") or 0) >= 2:
                    continue
                _d8 = binance_client.get_klines(
                    _rec8["symbol"], "1h", limit=120)
                _b8, _bd8, _ = _vb_w.lane_velocity_burst(_d8)
                if not (_b8 >= 65 and (_bd8 or "").upper()
                        == _rec8["side"]):
                    continue
                _px8 = float(_rec8.get("exit") or 0)
                _sd8 = float(_rp8.get("stop_d") or 0)
                _t18 = float(_rp8.get("tp1_d") or 0)
                if _px8 <= 0 or _sd8 <= 0 or _t18 <= 0:
                    continue
                _sgn8 = 1 if _rec8["side"] == "LONG" else -1
                _DEMO_REOPEN.append(
                    {"symbol": _rec8["symbol"],
                     "base": _rec8["base"], "side": _rec8["side"],
                     "entry": _px8,
                     "stop": _px8 - _sgn8 * _sd8,
                     "tp1": _px8 + _sgn8 * _t18,
                     "tp2": (_px8 + _sgn8 * float(_rp8["tp2_d"])
                             if _rp8.get("tp2_d") else None),
                     "score": float(_rp8.get("score") or 80),
                     "src": (_rec8.get("src")
                             if _rec8.get("src") in
                             ("elite_confirm", "go_revived", "elite_star",
                              "trig_strong", "elite_conv")
                             else "elite_star"),   # GEN 22 (dormant: REENTRY_ON is off)
                     "chain": int(_rp8.get("chain") or 0) + 1,
                     "fired_at": _now})
                print(f"[gen8] 🔁 momentum re-entry queued "
                      f"{_rec8['base']} {_rec8['side']} "
                      f"(burst {_b8:.0f})", flush=True)
            except Exception as _re8_exc:
                print("  gen8 reopen error:", _re8_exc, flush=True)
        _dz_ranked = demo_account.rank_candidates(_dz_pools, _dz_form)
        # ➕ GEN 22.2: stream adds made inside try_open below are logged after it
        # 🕐 GEN 22.7 (user 2026-11-17: "for 13-17 all four streams we choose the one with highest win rates in it
        # those get the seat"): in a WINDOW_PICK window the demo is handed each stream's win rate over its closed
        # stock seats opened in that PKT window, so the window's seats go to the best one first
        _dz_wrank = None
        try:
            _dz_win = demo_account.pkt_window4(_now)
            if _dz_win in demo_account.WINDOW_PICK:
                _dz_wrank = {}
                for _s227 in ("elite_confirm", "go_revived", "elite_star", "trig_strong"):
                    _r227 = [_x[2] for _x in tg_roster._stock_rows(_s227, _now)
                             if demo_account.pkt_window4(_x[1]) == _dz_win]
                    if len(_r227) >= demo_account.WINDOW_PICK_MIN:
                        _dz_wrank[_s227] = sum(1 for _v in _r227 if _v > 0) / len(_r227)
        except Exception as _wr_exc:
            _dz_wrank = None
            print("  demo window rank error:", _wr_exc, flush=True)
        _dz_opened, _dz_rot = demo_account.try_open(
            _dz, _dz_ranked, _live, active=_dz_active, window_rank=_dz_wrank,
            light_fn=_demo_light, list_fn=_demo_list, lamp_fn=_demo_lamp)   # 📋 GEN 25: only what is on the Telegram list (🚦 the light rule is off)
        for _sa22 in list(demo_account.STREAM_ADDS):
            print(f"[demo] ➕ margin added {_sa22.get('base')} {_sa22.get('side')}: "
                  f"${_sa22.get('margin'):,.0f} at {_sa22.get('px')} ({_sa22.get('why')}); "
                  f"position ${_sa22.get('notional_total'):,.0f}", flush=True)
        demo_account.save(_dz)
        demo_account.unlock()
        # 💸 GEN 10 LIVE (user 2026-09-07: "move from demo trading to
        # my real money with the same gen 10 demo", $1,500, full
        # sizing by explicit choice): the SAME ranked list the demo
        # just ate goes to the real-money executor — armed only when
        # LIVE_EXECUTOR=1 + LIVE_GEN10=1 + Bybit keys are set in the
        # Render dashboard. Every open buzzes a receipt.
        try:
            _g10 = live_executor.run_gen10(_dz_ranked, _live)
            for _po in _g10.get("opened", []):
                ok, _ = _MUTE_RULES(
                    f"💸 *GEN10 LIVE OPENED* — {_po.get('base')} "
                    f"{_po.get('side')} via {_po.get('src')}\n"
                    f"entry `{float(_po.get('entry') or 0):g}` · SL "
                    f"`{float(_po.get('stop') or 0):g}` · TP1 "
                    f"`{float(_po.get('tp1') or 0):g}` (bank 100%)\n"
                    f"{_po.get('leverage')}x · margin "
                    f"${float(_po.get('margin') or 0):,.2f} · notional "
                    f"${float(_po.get('notional') or 0):,.2f}\n"
                    f"_real money, demo law: SL or TP1, 72h "
                    f"time-stop, exchange-side stops._")
                n_alerts += 1 if ok else 0
            for _nt in _g10.get("notes", []):
                print(f"  gen10 live: {_nt}", flush=True)
        except Exception as _g10_exc:
            print("  gen10 live error:", _g10_exc, flush=True)
        # 📵 GEN7 demo buzzes OFF (user 2026-08-31: "remove gen7
        # notifications from my telegram notifications"). The demo
        # keeps trading and its ledger + board keep updating — only
        # the phone goes quiet. Revert: _DZ_BUZZ = True.
        _DZ_BUZZ = False

        def _dz_tg(_m):
            return tg.send(_m) if _DZ_BUZZ else (False, "muted")

        for _rr in _dz_rot:
            ok, _ = _dz_tg(
                f"🎮🔄 *DEMO $2,000 GEN19* — ROTATED OUT "
                f"{_rr['base']} {_rr['side']} ({_rr['reason']}) → "
                f"{'+' if _rr['pnl'] >= 0 else ''}"
                f"${_rr['pnl']:,.2f}\n"
                f"_seat freed for a stronger live signal_ · balance "
                f"`${_dz['balance']:,.2f}`")
            n_alerts += 1 if ok else 0
        for _po in _dz_opened:
            _agr = int(_po.get("agree", 1))
            ok, _ = _dz_tg(
                f"🎮 *DEMO $2,000 GEN19* — OPENED {_po['base']} "
                f"{_po['side']} "
                f"({'🤝 ' + str(_agr) + ' SYSTEMS AGREE · ' if _agr > 1 else ''}"
                f"src `{_po.get('srcs', _po['src'])}` · score "
                f"{_po['score']:.0f}"
                f"{' · 🔥 burst ' + format(_po['burst'], '.0f') if float(_po.get('burst') or 0) >= 85 else ''})\n"
                f"entry `{_po['entry']:g}` · SL `{_po['stop']:g}` · "
                f"TP1 `{_po['tp1']:g}` · notional "
                f"${_po['notional']:,.0f} "
                f"(${_po.get('margin', 0):,.0f} margin × "
                f"{_po.get('lev', '?')}x · {_po.get('size') or 'full'} seat)\n"
                f"balance `${_dz['balance']:,.2f}`")
            n_alerts += 1 if ok else 0
        for _ev, _rec in _dz_events:
            if _ev == "guard":
                # 🧠🛡 strength-aware guard — position still open, the
                # brain gave a STRONG signal room instead of banking
                ok, _ = _dz_tg(
                    f"🎮🧠 *DEMO $2,000 GEN19* — RIDING THROUGH THE "
                    f"FLIP {_rec['base']} {_rec['side']}\n"
                    f"{_rec['reason']}\nstop now "
                    f"`{_rec['stop']:g}` · balance "
                    f"`${_dz['balance']:,.2f}`")
                n_alerts += 1 if ok else 0
                continue
            if _ev == "add":
                print(f"[gen18] ⭐➕ add-on {_rec['base']} {_rec['side']} "
                      f"+${_rec['margin']:,.0f} margin at {_rec['px']:g} "
                      f"({_rec['why']}) → notional ${_rec['notional_total']:,.0f}",
                      flush=True)
                ok, _ = _dz_tg(
                    f"🎮⭐➕ *DEMO GEN18* — ADDED {_rec['base']} {_rec['side']} "
                    f"+${_rec['margin']:,.0f} margin at `{_rec['px']:g}` ({_rec['why']}) · "
                    f"avg entry `{_rec['entry_avg']:g}` · notional "
                    f"${_rec['notional_total']:,.0f}")
                n_alerts += 1 if ok else 0
                continue
            _tag = ("💰 HALF BANKED" if _ev == "tp1"
                    else "CLOSED")
            ok, _ = _dz_tg(
                f"🎮 *DEMO $2,000 GEN19* — {_tag} {_rec['base']} "
                f"{_rec['side']} ({_rec['reason']}) → "
                f"{'+' if _rec['pnl'] >= 0 else ''}"
                f"${_rec['pnl']:,.2f}\n"
                f"balance `${_dz['balance']:,.2f}`")
            n_alerts += 1 if ok else 0
    except Exception as _dz_exc:
        print("  demo error:", _dz_exc, flush=True)

    # 💥 arm the trigger watch (user 2026-08-15): every 💎 approved
    # elite conviction card + every ⚡ STRONG watch coil not already
    # burst-firing gets a trigger at its 24-bar high/low; the 60s
    # thread below buzzes the moment one breaks.
    try:
        _arm_pool = [("💎 ELITE CONV", _p)
                     for _p in (locals().get("_dz_elite") or [])]
        _ig_keys = {(q.get("symbol"), (q.get("side") or "").upper())
                    for q in _igs}
        for _p in (r.get("strong") or []):
            _k2 = (_p.get("symbol"), (_p.get("side") or "").upper())
            if _k2 not in _ig_keys:
                _arm_pool.append(("⚡ STRONG", _p))
        _now_arm = time.time()
        _armed_n = 0
        _new_arms = []
        with _TRIG_LOCK:
            for _lbl, _p in _arm_pool[:16]:
                _sd2 = (_p.get("side") or "").upper()
                _sy2 = _p.get("symbol")
                if not _sy2 or _sd2 not in ("LONG", "SHORT") \
                        or not (_p.get("entry") and _p.get("stop")
                                and _p.get("tp1")):
                    continue
                try:
                    _dfa = binance_client.get_klines(_sy2, "1h",
                                                     limit=30)
                    _trg = (float(_dfa["high"].tail(24).max())
                            if _sd2 == "LONG"
                            else float(_dfa["low"].tail(24).min()))
                except Exception:
                    continue
                _kk2 = (_sy2, _sd2)
                _old = _TRIG_ARMED.get(_kk2) or {}
                _TRIG_ARMED[_kk2] = {
                    "symbol": _sy2,
                    "base": _p.get("base") or _sy2.replace("USDT", ""),
                    "side": _sd2, "trigger": _trg,
                    "entry": float(_p.get("entry") or 0),
                    "stop": float(_p.get("stop") or 0),
                    "tp1": float(_p.get("tp1") or 0),
                    "tp2": float(_p.get("tp2") or 0) or None,
                    "score": float(_p.get("score") or 0),
                    "src": _lbl,
                    "armed_at": _old.get("armed_at", _now_arm),
                    # arming is SILENT (user 2026-08-15 middle-ground
                    # call) — the 🔶 near-trigger warning in the 60s
                    # watch is the one early buzz; preserve the
                    # one-shot flags across cycle re-arms.
                    "near_sent": _old.get("near_sent", False),
                    "mom_sent": _old.get("mom_sent", False)}
                _armed_n += 1
                if not _old:
                    _new_arms.append(_kk2)
        # 🔥 SECOND-LEG arms (user 2026-08-17, the ACE case): recent
        # elite winners whose cards expired stay armed at their
        # consolidation high/low for SECOND_LEG_DAYS — the composite's
        # anti-chase suppression can't blind the watch to a re-
        # ignition anymore. ATR plan built at the level; live cards
        # keep priority (skip if already armed).
        _sl_cut = _now_arm - SECOND_LEG_DAYS * 86400
        _sl_n = 0
        with _TRIG_LOCK:
            for _sy3 in list(_SECOND_LEG):
                _sl = _SECOND_LEG[_sy3]
                if _sl["winner_at"] < _sl_cut:
                    _SECOND_LEG.pop(_sy3, None)
                    continue
                _k3 = (_sy3, _sl["side"])
                if _k3 in _TRIG_ARMED or _sl_n >= 12:
                    continue
                try:
                    _df3 = binance_client.get_klines(_sy3, "1h",
                                                     limit=40)
                    _h3 = _df3["high"].astype(float)
                    _l3 = _df3["low"].astype(float)
                    _c3 = _df3["close"].astype(float)
                    _tr3 = (_h3 - _l3).tail(14)
                    _atr3 = float(_tr3.mean())
                    _hi3 = float(_h3.tail(24).max())
                    _lo3 = float(_l3.tail(24).min())
                except Exception:
                    continue
                if _atr3 <= 0:
                    continue
                if _sl["side"] == "LONG":
                    _trg3 = _hi3
                    _stp3 = _trg3 - 1.5 * _atr3
                    _t13 = _trg3 + 1.5 * _atr3
                    _t23 = _trg3 + 3.0 * _atr3
                else:
                    _trg3 = _lo3
                    _stp3 = _trg3 + 1.5 * _atr3
                    _t13 = _trg3 - 1.5 * _atr3
                    _t23 = _trg3 - 3.0 * _atr3
                _old3 = _TRIG_ARMED.get(_k3) or {}
                _TRIG_ARMED[_k3] = {
                    "symbol": _sy3, "base": _sl["base"],
                    "side": _sl["side"], "trigger": _trg3,
                    "entry": _trg3, "stop": _stp3,
                    "tp1": _t13, "tp2": _t23,
                    "score": _sl.get("score", 0),
                    "src": "🔥 2ND LEG",
                    "armed_at": _old3.get("armed_at", _now_arm),
                    "near_sent": _old3.get("near_sent", False),
                    "mom_sent": _old3.get("mom_sent", False)}
                _sl_n += 1
        if _armed_n or _sl_n:
            print(f"  💥 trigger watch armed: {_armed_n} "
                  f"(+{len(_new_arms)} new, silent) · 🔥 second-leg "
                  f"arms: {_sl_n}", flush=True)
    except Exception as _tw_exc:
        print("  trigger-arm error:", _tw_exc, flush=True)
    # 🎯 SNIPER arming pass (5-min clock): coiled midcaps get their
    # 24h-low level armed for the 60s clock. Fail-soft per coin.
    try:
        _sn_now = time.time()
        _sn_new = {}
        for _sn_sym in _sn_w.SNIPER_COINS:
            _sa9 = _sn_w.arm_check(_sn_sym)
            if _sa9 is not None:
                _sa9["armed_at"] = _sn_now
                _sn_new[_sn_sym] = _sa9
        with _TRIG_LOCK:
            _SNIPER_ARMED.clear()
            _SNIPER_ARMED.update(_sn_new)
        if _sn_new:
            print(f"[sniper] armed: "
                  f"{', '.join(k.replace('USDT','') for k in _sn_new)}",
                  flush=True)
        try:
            import json as _json_sn
            with open(str(config.state_path('.sniper_armed.json')),
                      "w", encoding="utf-8") as _f_sn:
                _json_sn.dump({"ts": _sn_now,
                               "armed": list(_sn_new.values())}, _f_sn)
        except Exception:
            pass
    except Exception as _sn_exc:
        print("  sniper arm error:", _sn_exc, flush=True)

    # 💀→🚀 REVIVAL WATCH (user 2026-09-06, the ASTER case — RECORDS
    # ONLY). Study wf_a7633390 on 387 real elite fires: 173 stopped
    # out; only 19.7% of corpses ever reached the original TP1, blind
    # re-entry measured -0.248R (all thirds red). The ONE near-miss
    # rule — RV-BREAK, re-enter when price takes out the entire
    # fire-to-stop extreme — measured +0.215R / 50.7% (n=69) with
    # thirds improving [-0.016, +0.291, +0.370] but T1 < 0, so it
    # FAILED the thirds-green bar and ships as a silent desk tier
    # `revival` to prove forward. NO buzz until its live record earns
    # one. One watch per stopped trade, 72h window.
    try:
        _rv_now = time.time()
        import sqlite3 as _sq_rv
        _rvc = _sq_rv.connect(store.DB_PATH, timeout=10)
        try:
            # 2026-09-09 EXTENSION (user: "not only elite... apex or
            # any other one trade... strong trigger as well; some
            # coin that hit sl but now its moving back again")
            # VALIDATED FIRST on the full-history backup
            # (.rv_split_study.py, 1,364 stop-outs -> 524 reclaims):
            # entry-reclaim-after-stop is GREEN across ALL these
            # tiers and ALL dip causes — coin-alone +0.341R n=189
            # (all thirds green), BTC-flush +0.247R n=72. Once a
            # coin fully stops and still comes back through its
            # entry, the round trip itself is the proof.
            _rv_rows = _rvc.execute(
                "SELECT id, symbol, side, entry, opened_at, closed_at,"
                " tier FROM shadow_trades WHERE tier IN "
                "('apex','best_board','one_trade','takenow_hot',"
                "'elite_conv','trig_strong') AND "
                "status='CLOSED' AND exit_reason LIKE '%stop%' AND "
                "closed_at >= ?", (_rv_now - 72 * 3600,)).fetchall()
        finally:
            _rvc.close()
        for (_rvid, _rvs, _rvside, _rve, _rvo, _rvcl,
             _rvtier) in _rv_rows[:12]:
            try:
                _rvd = binance_client.get_klines(_rvs, "1h", limit=160)
                _rvh = _rvd["high"].to_numpy()
                _rvl = _rvd["low"].to_numpy()
                _rvts = [ts.timestamp() for ts in _rvd.index]
                _idx = [k for k, ts in enumerate(_rvts)
                        if _rvo - 3600 <= ts <= _rvcl]
                if not _idx:
                    continue
                _lng_rv = (_rvside or "").upper() == "LONG"
                _ext = (max(float(_rvh[k]) for k in _idx) if _lng_rv
                        else min(float(_rvl[k]) for k in _idx))
                _rvpx = float(
                    binance_client.get_ticker_price(_rvs) or 0)
                if _rvpx <= 0:
                    continue
                # 2026-09-06 USER SPEC (the TUT correction: "0.02996
                # is not the entry point... it should be what elite
                # conviction shared and it was above the SL and making
                # its comeback"): the trigger is the ORIGINAL ELITE
                # ENTRY reclaimed WITH momentum — the earliest valid
                # re-entry, not the late range-high. Honest note: the
                # bare entry-reclaim measured +0.05R in the study; the
                # 15m momentum gate is the user's addition and the
                # proving tier judges the combination. The range-high
                # (_ext) is still reported on the buzz as the
                # confirmation level above.
                _took = ((_rvpx > float(_rve)) if _lng_rv
                         else (_rvpx < float(_rve)))
                if not _took:
                    continue          # keep watching next cycle
                try:
                    _rvd15 = binance_client.get_klines(_rvs, "15m",
                                                       limit=120)
                    _rvt, _rvtd, _ = _et_w.detect(_rvd15)
                    _rvb, _rvbd, _ = _vb_w.lane_velocity_burst(_rvd15)
                except Exception:
                    continue
                _rv_want = "LONG" if _lng_rv else "SHORT"
                if not (_rvt >= 55 and _rvtd == _rv_want
                        and _rvb >= 65
                        and (_rvbd or "").upper() == _rv_want):
                    continue          # back above entry but limp —
                                      # wait for the momentum
                # one record per stopped trade — key consumed only on
                # an actual trigger
                if not store.should_alert(f"revival:{_rvid}",
                                          96 * 3600):
                    continue
                _rvtr = _rvh - _rvl
                _rvatr = float(_rvtr[-15:-1].mean())
                if _rvatr <= 0:
                    continue
                if _lng_rv:
                    _rvsl = float(_rvl[-11:-1].min()) - 0.25 * _rvatr
                    if not (0 < _rvpx - _rvsl <= 4 * _rvatr):
                        _rvsl = _rvpx - 1.5 * _rvatr
                    _rvrisk = _rvpx - _rvsl
                    _rvtp = _rvpx + 1.5 * _rvrisk
                else:
                    _rvsl = float(_rvh[-11:-1].max()) + 0.25 * _rvatr
                    if not (0 < _rvsl - _rvpx <= 4 * _rvatr):
                        _rvsl = _rvpx + 1.5 * _rvatr
                    _rvrisk = _rvsl - _rvpx
                    _rvtp = _rvpx - 1.5 * _rvrisk
                if _rvrisk <= 0:
                    continue
                try:
                    _rv_conf = best_board.confidence(_rvs, _rvside)
                except Exception:
                    _rv_conf = None
                try:
                    _rv_heat = _atr_heat(_rvd)
                except Exception:
                    _rv_heat = None
                _rv_sig = {"symbol": _rvs,
                           "base": _rvs.replace("USDT", ""),
                           "side": _rvside, "entry": _rvpx,
                           "stop": _rvsl, "tp1": _rvtp, "tp2": None,
                           "conf": _rv_conf, "heat": _rv_heat,
                           "tier": _rvtier}
                store.record_signal("revival", _rv_sig)
                shadow_trader.open_from_signal("revival", _rv_sig,
                                               _rvpx)
                # 🔊 BUZZ (user 2026-09-06: "when the coin re-enters
                # with its momentum and its above its sl we should
                # check and notify it") — honest label: near-miss
                # cell, proving on its own desk tier. The blind
                # above-SL version measured -0.25R; only this full
                # range-reclaim earned a look.
                # 🛡 guard chip (user 2026-09-09): is an elite card
                # still live on this coin+side at the revival moment?
                _rv_guard = ""
                try:
                    for _eg2 in _ec_mh:
                        if (_eg2.get("symbol") == _rvs
                                and (_eg2.get("side") or "").upper()
                                == _rv_want):
                            _rv_guard = (
                                f"🛡 elite {_eg2.get('tier')} "
                                f"{float(_eg2.get('score') or 0):.0f}"
                                f" still LIVE — lanes guard it\n")
                            break
                except Exception:
                    _rv_guard = ""
                # 📵 MUTED (user roster 2026-09-13: "Drop —
                # revival"). Records + desk tier continue; revert:
                # _MUTE_R9 -> tg.send.
                ok, _ = _MUTE_R9(
                    f"💀→🚀 *REVIVAL — {_rv_sig['base']} "
                    f"{_rvside}* — back through the ORIGINAL ENTRY "
                    f"with momentum\n"
                    f"{_rv_guard}"
                    f"the stopped {_rvtier} coin reclaimed its "
                    f"original "
                    f"entry `{float(_rve):g}` · live `{_rvpx:g}` · "
                    f"15m trend {_rvt:.0f} · burst {_rvb:.0f}\n"
                    f"entry `{_rvpx:g}` · SL `{_rvsl:g}` · TP "
                    f"`{_rvtp:g}` (1.5R) · full-range confirm above "
                    f"at `{_ext:g}`\n"
                    f"_the round trip is the proof: on the full "
                    f"desk history, entry-reclaim-after-stop "
                    f"measured +0.341R / 52% (n=189, all thirds "
                    f"green) even without a BTC flush. The ADA/WLD "
                    f"shape. Proving tier `revival` keeps the "
                    f"forward score — size small._")
                n_alerts += 1 if ok else 0
                print(f"[revival] 💀→🚀 {_rvs} {_rvside} extreme "
                      f"reclaimed @ {_rvpx:g} (buzzed)",
                      flush=True)
            except Exception as _rv_e2:
                print("  revival check error:", _rv_e2, flush=True)
    except Exception as _rv_exc:
        print("  revival watch error:", _rv_exc, flush=True)

    # 🪂 COMEBACK WATCH (user 2026-09-09, the NEAR case: "near was
    # giving signals of 2.44 and above but market fell short and it
    # went to somewhere close around 2.2, now this was the time when
    # to enter"). MEASURED FIRST (.launchpad_study/.launchpad_study2,
    # 242 coins · 183d · ~4,000 events): the GENERIC buy-the-dip-
    # reclaim after a breakout fire is DEAD — -0.09..-0.22R in every
    # dressing (shelf quality, spring wick, volume reclaim, depth,
    # TP-at-the-top all negative; chasing the fire close was -0.04R).
    # The ONE version that measured green is anchored to OUR OWN
    # fires: the revival study's reclaim-with-momentum on real elite
    # signals (+0.215R / 50.7% n=69, thirds improving). This block
    # generalizes THAT form: a watched-tier desk trade that FADED
    # >=1 ATR below its entry WITHOUT stopping (still OPEN = still
    # above its SL) and now trades back ABOVE the original entry
    # with the 15m momentum gates -> one 🪂 buzz + its own proving
    # tier `comeback`. No demo/live seats until the ledger earns it.
    # 🌊 THE FLUSH DISCRIMINATOR (user 2026-09-09: "btc movements are
    # impt too" — VALIDATED on the fresh full-history DB backup,
    # .cb_btc_split.py, 2,300 pooled events -> 373 bottom-turns):
    # dips caused by a REAL BTC flush (BTC <= -1.5% over the coin's
    # fire->dip window) reclaim profitably — 55.8% / +0.252R at 1.5R,
    # n=43, ALL THIRDS GREEN [+0.11, +0.16, +0.50]. Coin-alone dips
    # are the measured trap (n=292, red in all thirds), and a mild
    # -1.0..-1.5% drag is still red — the threshold is real panic.
    # Tier map: comeback_f (flush, THE measured cell) > comeback_g
    # (guarded, hypothesis) > comeback (plain watchlist).
    try:
        _cb_now = time.time()
        import sqlite3 as _sq_cb
        _cbc = _sq_cb.connect(store.DB_PATH, timeout=10)
        try:
            _cb_rows = _cbc.execute(
                "SELECT id, tier, symbol, side, entry, opened_at "
                "FROM shadow_trades WHERE status='OPEN' AND tier IN "
                "('apex','best_board','one_trade','takenow_hot',"
                "'elite_conv','trig_strong') AND opened_at BETWEEN "
                "? AND ?",
                (_cb_now - 72 * 3600, _cb_now - 6 * 3600)).fetchall()
        finally:
            _cbc.close()
        _cb_btc_ts, _cb_btc_cl = None, None
        if _cb_rows:
            try:
                _cb_btcd = binance_client.get_klines("BTCUSDT", "1h",
                                                     limit=160)
                _cb_btc_cl = _cb_btcd["close"].to_numpy()
                _cb_btc_ts = [ts.timestamp()
                              for ts in _cb_btcd.index]
            except Exception:
                _cb_btc_ts = None
        _cb_checked = 0
        for _cbid, _cbt, _cbs, _cbside, _cbe, _cbo in _cb_rows:
            if _cb_checked >= 12:
                break
            try:
                _cbe = float(_cbe or 0)
                if _cbe <= 0:
                    continue
                _lng_cb = (_cbside or "").upper() == "LONG"
                _cbpx = float(
                    binance_client.get_ticker_price(_cbs) or 0)
                if _cbpx <= 0:
                    continue
                # cheap price screen first: reclaimed, but FRESHLY —
                # past the entry yet within ~1 ATR of it (no chasing
                # a comeback that already ran away). ATR needs the
                # klines, so screen roughly by % first (0-4%).
                _cb_gain = ((_cbpx / _cbe - 1) if _lng_cb
                            else (1 - _cbpx / _cbe))
                if not (0 < _cb_gain <= 0.04):
                    continue
                _cb_checked += 1
                _cbd = binance_client.get_klines(_cbs, "1h",
                                                 limit=160)
                _cbh = _cbd["high"].to_numpy()
                _cbl = _cbd["low"].to_numpy()
                _cbts = [ts.timestamp() for ts in _cbd.index]
                _cbtr = _cbh - _cbl
                _cbatr = float(_cbtr[-15:-1].mean())
                if _cbatr <= 0:
                    continue
                _idx_cb = [k for k, ts in enumerate(_cbts)
                           if ts >= _cbo - 3600]
                if not _idx_cb:
                    continue
                # the dip: >=1 ATR beyond the entry, against the trade
                if _lng_cb:
                    _dip_k = min(_idx_cb, key=lambda k: float(_cbl[k]))
                    _dip = float(_cbl[_dip_k])
                else:
                    _dip_k = max(_idx_cb, key=lambda k: float(_cbh[k]))
                    _dip = float(_cbh[_dip_k])
                _faded = ((_cbe - _dip) >= 1.0 * _cbatr if _lng_cb
                          else (_dip - _cbe) >= 1.0 * _cbatr)
                if not _faded:
                    continue
                # freshness in ATR terms too
                if abs(_cbpx - _cbe) > 1.0 * _cbatr:
                    continue
                # the momentum gates (same as revival — the user's
                # validated trigger form)
                try:
                    _cbd15 = binance_client.get_klines(_cbs, "15m",
                                                       limit=120)
                    _cbtv, _cbtd, _ = _et_w.detect(_cbd15)
                    _cbbv, _cbbd, _ = _vb_w.lane_velocity_burst(
                        _cbd15)
                except Exception:
                    continue
                _cb_want = "LONG" if _lng_cb else "SHORT"
                if not (_cbtv >= 55 and _cbtd == _cb_want
                        and _cbbv >= 65
                        and (_cbbd or "").upper() == _cb_want):
                    continue
                if not store.should_alert(f"comeback:{_cbid}",
                                          96 * 3600):
                    continue
                # 🛡 THE GUARD (user 2026-09-09: "that is where elite
                # conviction is effecting because it have lanes that
                # guard it" + follow-up "not only elite... any other
                # stream that we measure have a best success and win
                # rate ratios"): at the RECLAIM MOMENT, is the coin
                # still held by (a) a live 💎 elite MAX/HIGH card, or
                # (b) a candidate from any tier that is GREEN on the
                # desk (>=20 closed, >=+2R net — the proven-stream
                # bar)? A guarded comeback is a different cell than
                # one on a dead signal — separate desk tiers, the
                # ledger decides which earns the money buzz.
                _cb_guard = None
                _cb_glabel = ""
                try:
                    for _eg in _ec_mh:
                        if (_eg.get("symbol") == _cbs
                                and (_eg.get("side") or "").upper()
                                == _cb_want):
                            _cb_guard = _eg
                            _cb_glabel = (
                                f"💎 elite {_eg.get('tier')} "
                                f"{float(_eg.get('score') or 0):.0f}"
                                + (" · 🚀 approved"
                                   if _eg.get("appr") else "")
                                + (f" · {int(_eg.get('lanes') or 0)}"
                                   f" lanes"
                                   if _eg.get("lanes") else ""))
                            break
                except Exception:
                    _cb_guard = None
                if _cb_guard is None:
                    # (b) any GREEN-tier live candidate on coin+side
                    try:
                        _cb_greens = {
                            _r.get("tier")
                            for _r in shadow_trader.tier_records()
                            if _r.get("green")}
                        for _tn9, _sg9 in _tiers:
                            if _tn9 not in _cb_greens:
                                continue
                            for _p9g in _sg9 or []:
                                if (_p9g.get("symbol") == _cbs
                                        and (_p9g.get("side") or "")
                                        .upper() == _cb_want):
                                    _cb_guard = _p9g
                                    _cb_glabel = (
                                        f"{_tn9} still firing — "
                                        f"tier GREEN on the desk")
                                    break
                            if _cb_guard is not None:
                                break
                    except Exception:
                        pass
                # 🌊 flush classification: BTC's move from the fire
                # to the coin's dip bar (side-mirrored)
                _cb_flush = False
                _cb_btcmv = None
                try:
                    if _cb_btc_ts:
                        import bisect as _bi_cb
                        _b_i0 = max(0, min(
                            len(_cb_btc_cl) - 1,
                            _bi_cb.bisect_left(_cb_btc_ts, _cbo)))
                        _b_i1 = max(0, min(
                            len(_cb_btc_cl) - 1,
                            _bi_cb.bisect_left(_cb_btc_ts,
                                               _cbts[_dip_k])))
                        if _b_i1 > _b_i0:
                            _cb_btcmv = (float(_cb_btc_cl[_b_i1])
                                         / float(_cb_btc_cl[_b_i0])
                                         - 1)
                            _cb_flush = ((_cb_btcmv <= -0.015)
                                         if _lng_cb
                                         else (_cb_btcmv >= 0.015))
                except Exception:
                    _cb_flush = False
                _cb_tier2 = ("comeback_f" if _cb_flush
                             else "comeback_g" if _cb_guard
                             else "comeback")
                if _lng_cb:
                    _cbsl = _dip - 0.25 * _cbatr
                    if not (0 < _cbpx - _cbsl <= 4 * _cbatr):
                        _cbsl = _cbpx - 1.5 * _cbatr
                    _cbrisk = _cbpx - _cbsl
                    _cbtp = _cbpx + 1.5 * _cbrisk
                else:
                    _cbsl = _dip + 0.25 * _cbatr
                    if not (0 < _cbsl - _cbpx <= 4 * _cbatr):
                        _cbsl = _cbpx + 1.5 * _cbatr
                    _cbrisk = _cbsl - _cbpx
                    _cbtp = _cbpx - 1.5 * _cbrisk
                if _cbrisk <= 0:
                    continue
                # 🎯 conf + 🌡 heat stamps (user 2026-09-09: "history
                # record and confidence score etc everything should
                # be intact with it") — same stamps every desk tier
                # carries, so the conf/heat panels price these lanes
                # too. Fail-soft.
                try:
                    _cb_conf = best_board.confidence(_cbs, _cbside)
                except Exception:
                    _cb_conf = None
                try:
                    _cb_heat = _atr_heat(_cbd)
                except Exception:
                    _cb_heat = None
                _cb_sig = {"symbol": _cbs,
                           "base": _cbs.replace("USDT", ""),
                           "side": _cbside, "entry": _cbpx,
                           "stop": _cbsl, "tp1": _cbtp, "tp2": None,
                           "conf": _cb_conf, "heat": _cb_heat,
                           "tier": _cbt}
                store.record_signal(_cb_tier2, _cb_sig)
                shadow_trader.open_from_signal(_cb_tier2, _cb_sig,
                                               _cbpx)
                if _cb_flush:
                    _fg = (f"\n🛡 plus: {_cb_glabel}"
                           if _cb_guard else "")
                    # 📵 MUTED (user 2026-10-04: "mute from telegram
                    # ... Comeback family") — all three 🪂 bells.
                    # Desk tiers comeback / comeback_g / comeback_f
                    # and the board keep recording. Revert: _MUTE_R9
                    # -> tg.send at the three sends.
                    ok, _ = _MUTE_R9(
                        f"🌊🪂 *FLUSH COMEBACK — {_cb_sig['base']} "
                        f"{_cbside}* — BTC dragged it down, and the "
                        f"dip is over\n"
                        f"BTC fell {abs(_cb_btcmv or 0) * 100:.1f}% "
                        f"during this coin's fade — a MARKET flush, "
                        f"not coin weakness — and the coin just "
                        f"reclaimed its entry with momentum{_fg}\n"
                        f"original entry `{_cbe:g}` · dip `{_dip:g}` "
                        f"· live `{_cbpx:g}` · 15m trend "
                        f"{_cbtv:.0f} · burst {_cbbv:.0f}\n"
                        f"entry `{_cbpx:g}` · SL `{_cbsl:g}` (under "
                        f"the dip) · TP `{_cbtp:g}` (1.5R — the "
                        f"measured peak)\n"
                        f"_THE measured cell (your BTC hypothesis, "
                        f"validated on the full desk history): "
                        f"55.8% / +0.252R per trade, n=43, all "
                        f"thirds green. Coin-alone dips measured the "
                        f"trap — this is not one of them. Proving "
                        f"tier `comeback_f` keeps the forward "
                        f"score._")
                elif _cb_guard:
                    ok, _ = _MUTE_R9(            # 📵 muted 2026-10-04
                        f"🛡🪂 *GUARDED COMEBACK — {_cb_sig['base']} "
                        f"{_cbside}* — the dip is over and the "
                        f"lanes still guard it\n"
                        f"the {_cbt} fire faded "
                        f"{abs(_cbe - _dip) / _cbatr:.1f} ATR below "
                        f"entry WITHOUT stopping, reclaimed it with "
                        f"momentum, AND the thesis is still "
                        f"LIVE: {_cb_glabel}\n"
                        f"original entry `{_cbe:g}` · dip `{_dip:g}` "
                        f"· live `{_cbpx:g}` · 15m trend "
                        f"{_cbtv:.0f} · burst {_cbbv:.0f}\n"
                        f"entry `{_cbpx:g}` · SL `{_cbsl:g}` (under "
                        f"the dip) · TP `{_cbtp:g}` (1.5R)\n"
                        f"_the NEAR/CHIP shape WITH the thesis "
                        f"intact — your hypothesis, now measuring on "
                        f"its own tier. Unguarded comebacks ping "
                        f"separately; whichever cell proves green "
                        f"earns the money call._")
                else:
                    ok, _ = _MUTE_R9(            # 📵 muted 2026-10-04
                        f"🪂 *COMEBACK — {_cb_sig['base']} "
                        f"{_cbside}* — the panic dip is over "
                        f"(unguarded)\n"
                        f"the {_cbt} fire faded "
                        f"{abs(_cbe - _dip) / _cbatr:.1f} ATR below "
                        f"its entry WITHOUT stopping, and just "
                        f"reclaimed it with momentum — but no elite "
                        f"card guards it right now\n"
                        f"original entry `{_cbe:g}` · dip `{_dip:g}` "
                        f"· live `{_cbpx:g}` · 15m trend "
                        f"{_cbtv:.0f} · burst {_cbbv:.0f}\n"
                        f"entry `{_cbpx:g}` · SL `{_cbsl:g}` (under "
                        f"the dip) · TP `{_cbtp:g}` (1.5R)\n"
                        f"_watchlist ping, not a money call: the "
                        f"July replay of unguarded reclaims was thin "
                        f"and RED (n=14, -0.16R). The guarded cell "
                        f"is the one being hunted._")
                n_alerts += 1 if ok else 0
                print(f"[comeback] 🪂 {_cbs} {_cbside} reclaimed "
                      f"{_cbe:g} after {abs(_cbe - _dip) / _cbatr:.1f}"
                      f" ATR dip (buzzed)", flush=True)
            except Exception as _cb_e2:
                print("  comeback check error:", _cb_e2, flush=True)
    except Exception as _cb_exc:
        print("  comeback watch error:", _cb_exc, flush=True)

    # 💥 THE NUMBERS (user 2026-08-23: "a point where it can burst if
    # it hit that number... that is something we need to catch") —
    # publish every armed trigger level to the page, so the exact
    # burst prices are visible in advance, not just buzzed at break.
    try:
        import json as _json_al
        import os as _os_al
        with _TRIG_LOCK:
            _al_snap = [{"symbol": a.get("symbol"),
                         "base": a.get("base"),
                         "side": a.get("side"),
                         "src": str(a.get("src", "")),
                         "trigger": a.get("trigger"),
                         "stop": a.get("stop"),
                         "tp1": a.get("tp1"), "tp2": a.get("tp2"),
                         "score": a.get("score"),
                         "armed_at": a.get("armed_at"),
                         "pressed": bool(a.get("pressed")),
                         "pressed_at": a.get("pressed_at")}
                        for a in _TRIG_ARMED.values()]
        _al_path = str(config.state_path(".armed_levels.json"))
        with open(_al_path + ".tmp", "w", encoding="utf-8") as _f_al:
            _json_al.dump({"ts": time.time(), "armed": _al_snap},
                          _f_al)
        _os_al.replace(_al_path + ".tmp", _al_path)
    except Exception as _al_exc:
        print("  armed-levels publish error:", _al_exc, flush=True)
    global _TRIG_STARTED
    if not _TRIG_STARTED:
        _TRIG_STARTED = True
        threading.Thread(target=_trigger_watch, daemon=True).start()
        print("  💥 trigger watch thread started (60s)", flush=True)

    # 🧭 24H BATTLE PLAN (user 2026-08-29: digests STAY, upgraded —
    # "what the situation looks like for next 24 hours... concrete
    # plan on the things happening as news... best trades... how btc
    # will behave"). Shared by the morning + evening reports.
    def _brief24():
        _bl = []
        try:
            _b1 = binance_client.get_klines("BTCUSDT", "1h", limit=30)
            _bpx = float(_b1["close"].iloc[-1])
            _bch = (_bpx / float(_b1["close"].iloc[-25]) - 1) * 100
        except Exception:
            _bpx, _bch = 0.0, 0.0
        try:
            import statistics as _st
            _alt9 = [float(p.get("pct_24h") or 0) for p in
                     (best or []) + (apex or [])
                     if p.get("pct_24h") is not None]
            _amed = _st.median(_alt9) if _alt9 else 0.0
        except Exception:
            _amed = 0.0
        _a4 = _a1d = _a1w = None
        try:
            _a4 = _sig_w.analyze(
                binance_client.get_klines("BTCUSDT", "4h", limit=300))
        except Exception:
            pass
        try:
            _a1d = _sig_w.analyze(
                binance_client.get_klines("BTCUSDT", "1d", limit=400))
        except Exception:
            pass
        try:
            _a1w = _sig_w.analyze(
                binance_client.get_klines("BTCUSDT", "1w", limit=200))
        except Exception:
            pass
        try:
            _fg9 = _sent_w.fear_greed().get("value")
        except Exception:
            _fg9 = None
        try:
            _mc9 = _mc_w.global_market().get("market_cap_change_24h")
        except Exception:
            _mc9 = None
        _nd = None
        _np = None
        try:
            _nd = _news_w.fetch_news()
            if _nd is not None and len(_nd):
                _bm = _nd["title"].str.contains(
                    r"\b(?:bitcoin|btc)\b", case=False, na=False,
                    regex=True)
                _np = {"btc": {"count": int(_bm.sum()),
                               "sentiment": (float(
                                   _nd[_bm]["sentiment"].mean())
                                   if _bm.any() else 0.0)},
                       "macro": _news_w.category_mood(
                           _nd, "Macro / Politics"),
                       "crypto": _news_w.category_mood(_nd, "Crypto")}
        except Exception:
            pass
        try:
            _o9 = btc_outlook.compute(_a4, _a1d, None, _fg9, _mc9,
                                      _bch, _amed, btc_1w=_a1w,
                                      news=_np)
            _ar9 = {"Up": "🟢▲", "Down": "🔴▼"}.get(
                _o9["direction"], "🟡◆")
            _bl.append(f"₿ *BTC NEXT 24H:* {_ar9} {_o9['takeaway']}")
            _bl.append(
                f"conf {_o9['confidence']}% · "
                f"{_o9['aligned_categories']}/"
                f"{_o9['total_categories']} categories agree · "
                f"expected range ±{_o9['expected_range_pct']:.1f}% "
                f"· BTC {_bpx:,.0f} ({_bch:+.1f}%/24h)")
            _st9 = (_o9.get("briefing") or {}).get("next_steps")
            if isinstance(_st9, (list, tuple)):
                _st9 = " ".join(str(x) for x in _st9[:2])
            if _st9:
                _bl.append(f"📋 *the plan:* {str(_st9)[:350]}")
        except Exception as _o_exc:
            print("  brief24 outlook error:", _o_exc, flush=True)
        try:
            if kf.available():
                _k9 = kf.forecast("BTCUSDT", "1h", horizon=24)
                if _k9:
                    _bl.append(
                        f"🔮 kronos on BTC: {_k9['direction']} "
                        f"{float(_k9.get('exp_move_pct') or 0):+.1f}%"
                        f"/24h (secondary voice)")
        except Exception:
            pass
        try:
            _imp = _ni_w.detect_impactful(_nd, max_count=3) \
                if _nd is not None else []
            if _imp:
                _bl.append("📰 *moving the tape right now:*")
                for _n9 in _imp:
                    _e9 = {"Bullish": "🟢", "Bearish": "🔴"}.get(
                        _n9.get("direction"), "⚪")
                    _bl.append(
                        f"{_e9} {_n9.get('source')}: "
                        f"{str(_n9.get('title'))[:110]} "
                        f"(impact {_n9.get('score')})")
        except Exception:
            pass
        return _bl

    # 📰 NARRATIVE RECORDER (user go 2026-09-04, validation-first
    # design): every hour, store the impactful headlines as per-coin
    # event flags. RECORDS ONLY — nothing reads event_flags to gate or
    # buzz. Pre-registered judgment: after ~2-3 weeks, flags join to
    # desk outcomes; the veto/boost claim must be green in both halves
    # of the window before any flag touches a buzz.
    try:
        if store.should_alert("evflag_hourly", 3600):
            _ef_df = _news_w.fetch_news()
            _ef_imp = _ni_w.detect_impactful(_ef_df, max_count=8) \
                if _ef_df is not None else []
            _ef_bases = {s.replace("USDT", "")
                         for s in getattr(config, "PERSONAL_WATCH", [])}
            try:
                _ef_bases |= {str(p.get("base") or "") for p in apex}
                _ef_bases |= {str(p.get("base") or "") for p in best}
            except Exception:
                pass
            _ef_n = 0
            for _ef in _ef_imp:
                _ef_t = str(_ef.get("title") or "")
                # word-boundary tagger (the old substring match tagged ENA
                # in "SENATE", XPL in "EXPLOIT", NEAR from the word "near")
                _ef_syms = news_radar.tag_coins(_ef_t, _ef_bases) or [None]
                for _ef_s in _ef_syms[:3]:
                    store.record_event_flag(
                        (_ef_s + "USDT") if _ef_s else None,
                        _ef.get("direction"), _ef.get("category"),
                        _ef.get("score"), _ef_t)
                    _ef_n += 1
            if _ef_n:
                print(f"[evflag] 📰 {_ef_n} event flags recorded",
                      flush=True)
    except Exception as _ef_exc:
        print("  evflag error:", _ef_exc, flush=True)

    # 📊🌅 DAILY MORNING REPORT — the 24h battle plan + best trades
    # (user 2026-07-08, upgraded 2026-08-29). Default 04:00 UTC =
    # 09:00 Pakistan; override with WORKER_DIGEST_HOUR_UTC.
    try:
        _dh_utc = int(getattr(config, "WORKER_DIGEST_HOUR_UTC", 4))
        _hr_now = datetime.now(timezone.utc).hour
        # 🔬 NIGHTLY AUDITOR (user go 2026-09-04, validated 5/5 on the
        # week's real defects — commit 9125e84): rides the same clock
        # window as the morning digest, its own 20h key so neither can
        # double-fire the other. One message: findings (or all-clear)
        # + yesterday-in-numbers + decision-ready tiers. Deterministic
        # SQL findings; Fable only phrases the headline, fail-soft.
        if (_dh_utc <= _hr_now < _dh_utc + 3
                and store.should_alert("auditor_daily", 20 * 3600)):
            try:
                import auditor as _aud
                _aud.run_daily(send=True)
                print("[auditor] daily report sent", flush=True)
            except Exception as _aud_exc:
                print("[auditor] error:", _aud_exc, flush=True)
        # 📊 RUNG-1 SCOREBOARD (user 2026-10-05 thread design): yesterday's
        # ⭐ / ⚡🔥 T1-T2 / 💎🏆 fires and how they resolved, once a day in
        # the morning window. Its own key; fail-soft.
        if (TG_RULES and _dh_utc <= _hr_now < _dh_utc + 3
                and store.should_alert("rung_scoreboard", 20 * 3600)):
            try:
                _sb9 = rung_stats.scoreboard(time.time())
                if _sb9:
                    ok, _sbm = tg.send(_sb9)
                    print(f"  rung scoreboard sent={ok}"
                          + ("" if ok else f" ({_sbm})"), flush=True)
            except Exception as _sb_exc:
                print("  rung scoreboard error:", _sb_exc, flush=True)
        if (_dh_utc <= _hr_now < _dh_utc + 3
                and store.should_alert("daily_digest", 20 * 3600)):
            recs = shadow_trader.tier_records()
            lines = ["🌅 *MORNING REPORT* — the next 24 hours"]
            lines += _brief24()
            # -- best picks of the morning, ranked by validated quality ----
            _picks = []
            for p in best[:3]:
                _picks.append(("💎 BEST ZONE", p))
            for p in em_big[:2]:
                _picks.append(("🚀 EARLY-LANE (81% cell)", p))
            for p in apex[:2]:
                _picks.append(("🏆 APEX", p))
            for p in elite_early[:2]:
                _picks.append(("🌟 EARLY ELITE", p))
            _seen_pk: set = set()
            _picks = [(_l, _p) for _l, _p in _picks
                      if not (_p.get("symbol") in _seen_pk
                              or _seen_pk.add(_p.get("symbol")))][:5]
            if _picks:
                lines.append("*Best setups right now:*")
                for _lbl, p in _picks:
                    lines.append(
                        f"• {_lbl} — *{p['base']} {p['side']}* · entry "
                        f"`{p['entry']:g}` · SL `{p['stop']:g}` · TP1 "
                        f"`{p['tp1']:g}`")
            else:
                lines.append("_No fresh qualifying setups this morning — "
                             "patience is a position._")
            # -- desk record ----------------------------------------------
            lines.append("*Desk record (live, after fees):*")
            for rec in recs:
                dot = "🟢" if rec["green"] else "🧪"
                lines.append(
                    f"{dot} `{rec['tier']}` — {rec['n']} closed · "
                    f"win {rec['win_pct']:.0f}% · net {rec['net_r']:+.1f}R "
                    f"· {rec['open']} open")
            try:
                _lst = live_executor.status()
                if _lst.get("enabled"):
                    _lmode = ("🛑 HALTED" if _lst.get("halted") else
                              ("LIVE" if _lst.get("ready")
                               else "waiting for keys"))
                    lines.append(
                        f"💸 live: {_lmode} · bal ${_lst['balance']:,.2f}"
                        f" · {_lst['open']} open · {_lst['closed']} closed")
            except Exception:
                pass
            if _event_line:
                lines.append(_event_line)
            if _mood_line:
                lines.append(_mood_line)
            lines.append(f"regime: {regime}")
            ok, _dmsg = _MUTE_RULES("\n".join(lines))   # 📵 TG RULES: reports off
            print(f"  digest sent={ok}" + ("" if ok else f" ({_dmsg})"),
                  flush=True)
            n_alerts += 1 if ok else 0
    except Exception:
        pass

    # 🌆 EVENING REPORT — pre-US-session day-trade briefing (user
    # 2026-07-08). Default 13:00 UTC = 18:00 Pakistan (US opens ~18:30
    # PKT); override with WORKER_EVENING_HOUR_UTC. Day-trade lanes first.
    try:
        _eh_utc = int(getattr(config, "WORKER_EVENING_HOUR_UTC", 13))
        _hr_now2 = datetime.now(timezone.utc).hour
        if (_eh_utc <= _hr_now2 < _eh_utc + 3
                and store.should_alert("evening_digest", 20 * 3600)):
            lines = ["🌆 *EVENING REPORT* — US session ahead, "
                     "the next 24 hours"]
            lines += _brief24()
            _picks = []
            for p in best[:3]:
                _picks.append(("💎 BEST ZONE", p))
            for p in em_big[:2]:
                _picks.append(("🚀 EARLY-LANE (81% cell)", p))
            _pk_syms = {p.get("symbol") for _, p in _picks}
            for p in r.get("early_strong", []):
                if p.get("symbol") not in _pk_syms and len(_picks) < 4:
                    _picks.append(("⚡ EARLY MOVERS", p))
            for p in apex[:2]:
                _picks.append(("🏆 APEX", p))
            for p in elite_early[:1]:
                _picks.append(("🌟 EARLY ELITE", p))
            _seen_pk2: set = set()
            _picks = [(_l, _p) for _l, _p in _picks
                      if not (_p.get("symbol") in _seen_pk2
                              or _seen_pk2.add(_p.get("symbol")))][:5]
            if _picks:
                lines.append("*Best setups for the session:*")
                for _lbl, p in _picks:
                    lines.append(
                        f"• {_lbl} — *{p['base']} {p['side']}* · entry "
                        f"`{p['entry']:g}` · SL `{p['stop']:g}` · TP1 "
                        f"`{p['tp1']:g}`")
            else:
                lines.append("_No qualifying setups into the US session — "
                             "sit tight._")
            try:
                _lst = live_executor.status()
                if _lst.get("enabled"):
                    _lmode = ("🛑 HALTED" if _lst.get("halted") else
                              ("LIVE" if _lst.get("ready")
                               else "waiting for keys"))
                    lines.append(
                        f"💸 live: {_lmode} · bal ${_lst['balance']:,.2f}"
                        f" · {_lst['open']} open · {_lst['closed']} closed")
            except Exception:
                pass
            if _event_line:
                lines.append(_event_line)
            if _mood_line:
                lines.append(_mood_line)
            lines.append(f"regime: {regime}")
            ok, _dmsg = _MUTE_RULES("\n".join(lines))   # 📵 TG RULES: reports off
            print(f"  digest sent={ok}" + ("" if ok else f" ({_dmsg})"),
                  flush=True)
            n_alerts += 1 if ok else 0
    except Exception:
        pass

    # 🔴 INVERSE RISK — the red signal (user 2026-08-29 final word:
    # "red mark remove and replace with inverse risk caution"). The
    # stop-break IT'S GONE buzz is REMOVED — the exchange stop is the
    # exit and needs no announcement. Red now means: momentum died
    # and the trade is turning inverse (underwater + 1h closed back
    # through ema20 + 15m trending against). One-shot per entry,
    # caution framing — measured (backtest_greenred): exiting on this
    # signature lost money vs holding, so the SL stays the exit per
    # let-it-ride. 🏦 TP1 bank buzz rides the same watch.
    try:
        _rg_watch = []
        # 📱 roster 2026-11-17 (user: "for tp1 hit only have on for the streams that are active on telegram no
        # other ones"): the watch is the rang-bell log (tg_roster.BELL: one row per entry bell the phone heard),
        # cut to tg_roster.TP1_PING. For the 48h after the cut-over, bells rung before it bridge from their old
        # streams (stars by their gate stamp). Before: every record of every TP1_STREAMS key.
        try:
            _rg_watch += [(r, str(r.get("tier") or ""))
                          for r in store.recent_by_stream(tg_roster.BELL, 150)
                          if str(r.get("tier") or "") in tg_roster.TP1_PING]
        except Exception:
            pass
        for _rg_stream in ("elite_star", "elite_agrade", "leg2_prime", "prime_trig", "kr_premium_bell"):
            try:
                for _rgr in store.recent_by_stream(_rg_stream, 8):
                    if float(_rgr.get("ts") or 0) >= ROSTER_TS:
                        continue
                    if _rg_stream == "elite_star" and not any(
                            _g in str(_rgr.get("extra") or "")
                            for _g in ('"gate": "pass"', '"gate": "1317-pass"')):
                        continue
                    _rg_watch.append((_rgr, "kr_premium" if _rg_stream == "kr_premium_bell"
                                      else _rg_stream))
            except Exception:
                pass
        _rg_now = time.time()
        # every live stream that had the coin+side in the window — the
        # "from:" line under the TP1 bell
        _rg_by: dict = {}
        for _rg, _rg_src in _rg_watch:
            try:
                _rgt = float(_rg.get("ts") or 0)
                if _rgt and _rg_now - _rgt <= 48 * 3600 and _rg.get("symbol"):
                    _rg_by.setdefault(
                        (_rg["symbol"], (_rg.get("side") or "").upper()),
                        []).append((_rgt, _rg_src))
            except Exception:
                pass
        if len(_RG_DONE) > 2000:
            _RG_DONE.clear()
        for _rg, _rg_src in _rg_watch:
            _rg_ts = float(_rg.get("ts") or 0)
            if not _rg_ts or _rg_now - _rg_ts > 48 * 3600:
                continue
            _rg_sym = _rg.get("symbol")
            _rg_side = (_rg.get("side") or "").upper()
            if (_rg_src, _rg_sym, _rg_side, int(_rg_ts)) in _RG_DONE:
                continue                  # walked once already
            _rg_ent = float(_rg.get("entry") or 0)
            _rg_stp = float(_rg.get("stop") or 0)
            _rg_tp1 = float(_rg.get("tp1") or 0)
            if not (_rg_sym and _rg_ent > 0 and _rg_stp > 0):
                continue
            _rg_px = float(
                binance_client.get_ticker_price(_rg_sym) or 0)
            if _rg_px <= 0:
                continue
            _rg_long = _rg_side == "LONG"
            # walk the 1h candles since the buzz — which came first,
            # TP1 or the stop? (also catches a TP1 spike between
            # worker polls)
            _rg_banked = False
            _rg_stopped = False
            _rg_n90 = False      # 🎯 90% of the TP1 path printed (2026-10-24)
            _rg_l90 = (_rg_ent + 0.9 * (_rg_tp1 - _rg_ent)) if _rg_tp1 > 0 else 0.0
            try:
                _rgd = binance_client.get_klines(_rg_sym, "1h",
                                                 limit=60)
                _rg_hi = _rgd["high"].to_numpy()
                _rg_lo = _rgd["low"].to_numpy()
                _rg_idx = _rgd.index
                for _ri in range(len(_rgd)):
                    if _rg_idx[_ri].timestamp() < _rg_ts:
                        continue
                    _hit_stop = (_rg_lo[_ri] <= _rg_stp) if _rg_long \
                        else (_rg_hi[_ri] >= _rg_stp)
                    _hit_tp = (_rg_tp1 > 0 and
                               ((_rg_hi[_ri] >= _rg_tp1) if _rg_long
                                else (_rg_lo[_ri] <= _rg_tp1)))
                    if _hit_stop:
                        _rg_stopped = True
                        break
                    if _rg_l90 and ((_rg_hi[_ri] >= _rg_l90) if _rg_long
                                    else (_rg_lo[_ri] <= _rg_l90)):
                        _rg_n90 = True
                    if _hit_tp:
                        _rg_banked = True
                        break
            except Exception:
                pass
            if _rg_banked:
                _RG_DONE.add((_rg_src, _rg_sym, _rg_side, int(_rg_ts)))
                # 🏦 TP1 buzz — the plan banks 100% here. One ping per
                # coin+side+TP1 level (7d); the line names every live
                # stream that had it (user 2026-10-12).
                if store.should_alert(
                        f"tp1hit:{_rg_sym}:{_rg_side}:{_rg_tp1:g}",
                        7 * 24 * 3600):
                    _rg_b2 = _rg.get("base") or \
                        _rg_sym.replace("USDT", "")
                    _rg_from = " · ".join(
                        f"{tg_roster.LABEL.get(_s) or TP1_STREAMS.get(_s, _s)} fired "
                        f"{rung_stats.pkt_hm(_t)} PKT"
                        for _t, _s in sorted(
                            _rg_by.get((_rg_sym, _rg_side), [])))
                    # 2026-11-23 (user: "tp1 hit notificaitons on the telegram should have the streams and time as
                    # it used to have before only for tp1 hit telegram notifications"): the streams with their fire
                    # times are on their own "from:" line again, and the plan on the line under it, as the ping read
                    # before the 7 Nov concise pass squeezed both into one line. Header and record line unchanged.
                    # ⏱ 2026-12-14 (user: "for tp hit on telegram also mention what time it took to reach the tp that
                    # will be great. deploy that only"): one line under the header, how long after THIS bell (the one
                    # whose plan is on the "fire entry" line) TP1 first printed, read on 5m candles (_tp1_touch), and
                    # the bell's PKT time. Nothing else on the ping moves; a miss leaves the ping as it was.
                    _rg_took = ""
                    try:
                        _rg_hit_at, _rg_hit_ok = _tp1_touch(_rg_sym, _rg_long, _rg_tp1, _rg_ts)
                        _rg_took = tg_roster.ping_took(_rg_ts, _rg_hit_at, _rg_hit_ok)
                    except Exception as _rg_took_exc:
                        print("  tp1 took line error:", _rg_took_exc, flush=True)
                    ok, _ = tg.send(
                        f"🏦 *{_rg_b2} {_rg_side} · TP1 HIT `{_rg_tp1:g}` · BANK 100%*{_rg_took}\n"
                        f"from: {_rg_from or tg_roster.LABEL.get(_rg_src) or TP1_STREAMS.get(_rg_src, _rg_src)}\n"
                        f"fire entry `{_rg_ent:g}` · SL `{_rg_stp:g}` · TP1 `{_rg_tp1:g}`"
                        + tg_roster.ping_stamp(_rg_src, _rg_sym, _rg_side, _rg_ts))   # 🕐 the bell's own cell: the stock line for a stock, the coin cell for a coin (2026-11-17); a coin bell with no cell of its own prints its live ⏪ / ⏩ record (2026-11-23)
                    n_alerts += 1 if ok else 0
                continue
            if _rg_stopped:
                _RG_DONE.add((_rg_src, _rg_sym, _rg_side, int(_rg_ts)))
                continue    # stop did its job — silent by user rule
            # 🎯 90% PRINTED (user 2026-10-24: "one more number close to TP,
            # 80-90%"): the plan printed 90% of the way to TP1 and has not
            # banked or stopped — the bank-zone ping, once per plan.
            if TG_NEAR90 and _rg_n90 and store.should_alert(   # 📵 muted 2026-11-07 (TG_NEAR90)
                    f"near90:{_rg_sym}:{_rg_side}:{_rg_tp1:g}", 7 * 24 * 3600):
                try:
                    _rg_b3 = _rg.get("base") or _rg_sym.replace("USDT", "")
                    _rg_from3 = " · ".join(
                        f"{TP1_STREAMS.get(_s, _s)} fired {rung_stats.pkt_hm(_t)} PKT"
                        for _t, _s in sorted(_rg_by.get((_rg_sym, _rg_side), [])))
                    ok, _ = tg.send(
                        f"🎯 *{_rg_b3} {_rg_side} — 90% OF TP1 PRINTED* "
                        f"`{_rg_l90:g}` — the bank zone; TP1 `{_rg_tp1:g}` is the plan. "
                        f"Bank here or trail the stop — {bank_zone.REC}.\n"
                        f"from: {_rg_from3 or TP1_STREAMS.get(_rg_src, _rg_src)}\n"
                        f"fire entry `{_rg_ent:g}` · SL `{_rg_stp:g}` · "
                        f"TP1 `{_rg_tp1:g}` · live `{_rg_px:g}`")
                    n_alerts += 1 if ok else 0
                except Exception as _n90_exc:
                    print("  near90 ping error:", _n90_exc, flush=True)
            # 🔴 INVERSE RISK — the red signal: momentum died, trade
            # turning inverse. One-shot per entry, caution framing.
            _rg_uw = (_rg_px < _rg_ent) if _rg_long \
                else (_rg_px > _rg_ent)
            if not _rg_uw:
                continue
            try:
                _rd1 = binance_client.get_klines(_rg_sym, "1h",
                                                 limit=30)
                _rc1 = _rd1["close"].to_numpy()
                _re1 = (_rd1["close"]
                        .ewm(span=20, adjust=False)
                        .mean().to_numpy())
                _lost = ((_rc1[-2] < _re1[-2]) if _rg_long
                         else (_rc1[-2] > _re1[-2]))
                if not _lost:
                    continue
                _rd15 = binance_client.get_klines(_rg_sym, "15m",
                                                  limit=120)
                _rt15, _rtd15, _ = _et_w.detect(_rd15)
                _agn = "SHORT" if _rg_long else "LONG"
                if not (_rt15 >= 65 and _rtd15 == _agn):
                    continue
                if not store.should_alert(
                        f"momdied:{_rg_sym}:{_rg_side}:"
                        f"{int(_rg_ts)}", 7 * 24 * 3600):
                    continue
                _rg_b3 = _rg.get("base") or \
                    _rg_sym.replace("USDT", "")
                # 📵 muted (user 2026-10-06: "mute 🔴 inverse risk");
                # the 🏦 TP1 ping above stays. Revert: _MUTE_R9 -> tg.send.
                ok, _ = _MUTE_R9(
                    f"🔴 *{_rg_b3} {_rg_side} — INVERSE RISK: the "
                    f"momentum has died.* Live `{_rg_px:g}` under "
                    f"the entry `{_rg_ent:g}`, the 1h closed back "
                    f"through its ema20 and the 15m trends "
                    f"{_agn.lower()} ({_rt15:.0f}).\n"
                    f"_The wind changed — your call on the early "
                    f"door. Measured honesty: cutting on this "
                    f"signature lost money vs holding; the plan "
                    f"rides to SL `{_rg_stp:g}`._")
                n_alerts += 1 if ok else 0
            except Exception:
                pass
    except Exception as _rg_exc:
        print("  🔴 red-exit error:", _rg_exc, flush=True)

    # 👁 PERSONAL WATCH (user 2026-08-29): round-the-clock eye on a
    # hand-picked list (config.PERSONAL_WATCH — ZEC, INJ, VIRTUAL).
    # One job: buzz the phone the moment a 1h pullback-confirmation
    # candle prints — the exact ENA shape the user asked to reproduce
    # (green close above prev close + ema20 on 1.2x volume), and only
    # after a real dip so there is actually a pullback to be over.
    # Additive stream — touches nothing else. 6h cooldown per coin.
    # 🔬 SILENT FORWARD TAGS (user 2026-09-13: "do it if its not
    # changing anything"): the 26-agent waking/confirm study's two
    # survivors + three split cells ride the RECORDS as leg values so
    # the forward ledger can score them in DAYS. ZERO behaviour
    # change — no buzz, no gate, no seat, nothing reads these. Units
    # match the study harness: 1h ATR14 = the live _pw_atr slice;
    # 4h/1d ema20 on CLOSED bars carried one step with the live px.
    #   uq   waking union_quiet: ((tf4h<-0.5 & tf1d>=-4) or
    #        (tf4h_above==0 & tf1d>=1)) & quiet — 71.7%/+0.37R n=99
    #   c4   confirm: uw>=0.731 & runex>=0.466 — 65%/+0.19R n=181
    #   s5   waking: clip>=1 & uw>=0.149 & lw<0.298 & b15<90 &
    #        btc6h>=-0.4% — 65%/+0.32R n=130 (split verdict)
    #   c1   confirm: vacc>=3.131 & runex>=0.594 — 62%/+0.15R (split)
    #   htfq confirm: tf4h<-0.5 & tf1d>=-4 & quiet (split)
    # Promotion law (pre-registered): info chip after 60 fire-days
    # with day-weighted exp > 0 AND drop-3-best-days > 0; a demo seat
    # only after ~120. Scored offline from signals.extra["fx"].
    _fx_btc6 = [None]          # BTC 6h change, fetched once per cycle

    def _fx_htf(sym, px, atr):
        """(tf4h_dist_atr, tf1d_dist_atr, tf4h_above) — Nones on any
        failure. Fetched lazily, only when a lane actually fires."""
        out = [None, None, None]
        try:
            for k, tf in ((0, "4h"), (1, "1d")):
                d = binance_client.get_klines(sym, tf, limit=80)
                if d is None or len(d) < 25 or not atr or atr <= 0:
                    continue
                e = float(d["close"].iloc[:-1]           # closed only
                          .ewm(span=20, adjust=False).mean().iloc[-1])
                e = e + (2.0 / 21.0) * (float(px) - e)   # carry 1 step
                out[k] = round((float(px) - e) / float(atr), 3)
                if k == 0:
                    out[2] = 1 if float(px) > e else 0
        except Exception:
            pass
        return out

    for _pw_sym in list(getattr(config, "PERSONAL_WATCH", [])):
        try:
            _pwd = binance_client.get_klines(_pw_sym, "1h", limit=160)
            if _pwd is None or len(_pwd) < 30:
                continue
            _pc = _pwd["close"].to_numpy()
            _po = _pwd["open"].to_numpy()
            _pv = _pwd["volume"].to_numpy()
            _pe = (_pwd["close"].ewm(span=20, adjust=False)
                   .mean().to_numpy())
            _pvma = float(_pv[-21:-1].mean())
            # confirm candle = last CLOSED 1h bar
            _pw_conf = (_pc[-2] > _po[-2] and _pc[-2] > _pc[-3]
                        and _pc[-2] > _pe[-2] and _pvma > 0
                        and _pv[-2] > 1.2 * _pvma)
            # ...resolving a real dip: 2+ of the 5 bars before it
            # closed red or under ema20 (no dip → nothing to confirm)
            _pw_dip = sum(
                1 for _pi in range(-7, -2)
                if _pc[_pi] < _po[_pi] or _pc[_pi] < _pe[_pi]) >= 2
            if not _pw_dip:
                continue
            _pw_px = float(_pc[-1]) if _pc[-1] > 0 else float(_pc[-2])
            _pwh = _pwd["high"].to_numpy()
            _pwl = _pwd["low"].to_numpy()
            _pw_atr = float((_pwh[-15:-1] - _pwl[-15:-1]).mean())
            # 🛡️ the ELITE structural stop, verbatim (user 2026-08-29:
            # "sl should be also based on strength like we have for
            # elite convictions — its soo good"): same smart_stop
            # engine the elite cards use (validated GIGGLE fix —
            # swing low − 0.25×true-range-ATR, 4×ATR cap, plan-stop
            # fallback). Structure decides the stop and it breathes
            # with volatility on its own; widening beyond structure
            # measured flat-or-worse (backtest_stops).
            _pw_plan = _pw_px - 1.5 * _pw_atr
            _pw_sl = float(_ss_w.structural_stop(
                _pwd, "LONG", _pw_px, _pw_plan,
                _pw_px + (_pw_px - _pw_plan)))
            _pw_r = _pw_px - _pw_sl
            _pw_base = _pw_sym.replace("USDT", "")
            # 🎯 BENCHMARK TP, strength-scaled (user 2026-08-29:
            # "TP should be according to the benchmark and race to
            # it... according to its strength" — VALIDATED same day,
            # backtest_bench on 245 confirmed entries: level-anchored
            # targets beat both 1:1 and the x1.25 stretch — bench
            # 61.2%/+0.037R, bench+strength +0.041R best-in-test,
            # green both halves; plain x1.25 was RED in the older
            # half here and is out). Target = the 24h-high benchmark,
            # clipped by strength: STRONG (hot ATR top-40% or 1h
            # burst >= 65 long) -> [1.0R, 2.5R]; quiet -> [0.75R,
            # 1.25R]. Blind ratio stretches beyond structure stay
            # banned (2R cell 22% win).
            _pw_strong = False
            _pw_tell = ""
            try:
                _tr9 = _pwh - _pwl
                _atr_now = float(_tr9[-15:-1].mean())
                _hist9 = [float(_tr9[j - 14:j].mean())
                          for j in range(max(15, len(_tr9) - 100),
                                         len(_tr9))]
                _hot9 = (len(_hist9) >= 30 and
                         sum(1 for x in _hist9 if x < _atr_now)
                         / len(_hist9) >= 0.6)
                _bs9, _bd9, _ = _vb_w.lane_velocity_burst(_pwd)
                _brst9 = (_bs9 >= 65
                          and (_bd9 or "").upper() == "LONG")
                _pw_strong = _hot9 or _brst9
                if _pw_strong:
                    _pw_tell = " + ".join(
                        [t for t, on in (("HOT ATR", _hot9),
                                         (f"burst {_bs9:.0f}",
                                          _brst9)) if on])
            except Exception:
                pass
            # 🎯 CONFIDENCE on the personal watch (user 2026-08-31,
            # VALIDATED same day on 197 resolved confirms). Computed
            # from candles via _conf_votes so it works on any coin.
            _pw_cf = _conf_votes(_pwd, "LONG")
            # 🌡🤝 conf-rebuild chips on the watch (user 2026-09-05:
            # "have the confidence score on them because in this way
            # we can measure") — heat stamps into the desk records so
            # the heat-band panel judges it; cluster shows which elite
            # streams agree with your coin right now. Fail-soft.
            try:
                _pw_heat = _atr_heat(_pwd)
            except Exception:
                _pw_heat = None
            _pw_chip = (f" · 🌡 heat {_pw_heat}"
                        if _pw_heat is not None else "")
            try:
                _pw_cl = store.live_cluster(_pw_sym, "LONG")
                if _pw_cl:
                    _pw_chip += (" · 🤝 with "
                                 + "+".join(t.replace("_", " ")
                                            for t in _pw_cl[:3]))
            except Exception:
                pass
            _pw_bench = float(_pwh[-25:-1].max())
            _pw_br = (_pw_bench - _pw_px) / _pw_r if _pw_r > 0 else 0
            _lo9, _hi9 = (1.0, 2.5) if _pw_strong else (0.75, 1.25)
            _pw_clip = min(max(_pw_br, _lo9), _hi9) \
                if _pw_br > 0 else _lo9
            # (1R cap REVERTED same day it shipped — user: "it
            # depends on the movements... my watch is proving
            # itself, we don't need to change anything on it." The
            # geometry stays the user's benchmark race, UNTOUCHED.
            # The measured TP1-distance law (.pw_autopsy: <1R =
            # 82.4%/75.0% all-thirds-green; >=1R = 12.5% all red)
            # rides the buzz as an honest CHIP below instead of a
            # change to the plans.)
            _pw_tp1 = _pw_px + _pw_clip * _pw_r
            _pw_tp2 = _pw_px + max(2.0, _pw_clip + 0.5) * _pw_r
            _pw_why = (f"🎯 racing the benchmark `{_pw_bench:g}` "
                       f"(24h high) → TP1 at {_pw_clip:.2f}R · "
                       + (f"💪 STRONG ({_pw_tell})" if _pw_strong
                          else "quiet confirm — tight race")
                       + (" · 🎯 close TP1 — the 82% band"
                          if _pw_clip < 1.0 else
                          " · ⚠️ far TP1 — this shape measured "
                          "12.5% win live; +1R is the measured "
                          "bank"))
            # ⚡ EARLY lane (user 2026-08-29: "on the go... instead of
            # waiting 1h"): fire when the turn is already MOVING —
            # price reclaims the 1h ema20 intra-candle while the 15m
            # trend AND burst are both LONG. Honest framing baked into
            # the buzz: early entries measured ~49% vs 67.8% for the
            # confirmed shape, so this is the smaller-size heads-up
            # and 🟢 CONFIRMED stays the green light.
            if not _pw_conf and _pw_px > float(_pe[-1]):
                try:
                    _pw15 = binance_client.get_klines(
                        _pw_sym, "15m", limit=120)
                    _ts15, _td15, _ = _et_w.detect(_pw15)
                    _bs15, _bd15, _ = _vb_w.lane_velocity_burst(_pw15)
                    if (_ts15 >= 55 and _td15 == "LONG"
                            and _bs15 >= 65
                            and (_bd15 or "").upper() == "LONG"
                            and store.should_alert(
                                f"pwatch_early:{_pw_sym}", 6 * 3600)):
                        # 📵 MUTED (user 2026-09-18: "remove the my
                        # list waking now and confirmed from
                        # telegram"). Records, desk tier, fx tags
                        # and demo feeds all continue.
                        # Revert: _MUTE_R9 -> tg.send.
                        ok, _pw_err = _MUTE_R9(
                            f"⚡ *{_pw_base} WAKING NOW* — moving "
                            f"before the 1h confirm.\n"
                            f"15m trend {_ts15:.0f} LONG · burst "
                            f"{_bs15:.0f} LONG · price back above the "
                            f"1h ema20\n"
                            f"💰 entry `{_pw_px:g}` · SL `{_pw_sl:g}` "
                            f"({(_pw_sl / _pw_px - 1) * 100:+.1f}%) · "
                            f"TP1 `{_pw_tp1:g}` "
                            f"(+{(_pw_tp1 / _pw_px - 1) * 100:.1f}%) "
                            f"· TP2 `{_pw_tp2:g}`\n"
                            f"{_pw_why}\n"
                            f"🎯 conf {_pw_cf}/100"
                            f"{' 💪 EDGE ZONE' if (_pw_cf or 0) >= 65 else ' — below the 65 line'}"
                            f"{_pw_chip}"
                            f"{' · 🌿 gentle wake — the 85% band' if float(_bs15) < 80 else ' · ⚠️ already bursting — the late band (22% measured)'}\n"
                            f"⚠️ early read — smaller size; 🟢 the 1h "
                            f"confirm candle is still the green light\n"
                            f"👁 personal watch")
                        n_alerts += 1 if ok else 0
                        if not ok:
                            print("  👁 tg:", _pw_err, flush=True)
                        _pw_sig_e = {
                            "symbol": _pw_sym, "base": _pw_base,
                            "side": "LONG", "entry": _pw_px,
                            "stop": _pw_sl, "tp1": _pw_tp1,
                            "tp2": _pw_tp2,
                            "tp_r": round(float(_pw_clip), 2),
                            "conf": _pw_cf,
                            "heat": _pw_heat,
                            "t15": round(float(_ts15)),
                            "b15": round(float(_bs15))}
                        # 🔬 forward tags (waking): partial-bar shape
                        # at the cut + HTF context + BTC 6h. Fail-soft.
                        try:
                            _fx4, _fxd, _fxa = _fx_htf(
                                _pw_sym, _pw_px, _pw_atr)
                            _fx_uw = ((float(_pwh[-1])
                                       - max(float(_po[-1]),
                                             float(_pc[-1])))
                                      / _pw_atr)
                            _fx_lw = ((min(float(_po[-1]),
                                           float(_pc[-1]))
                                       - float(_pwl[-1])) / _pw_atr)
                            if _fx_btc6[0] is None:
                                _bd6 = binance_client.get_klines(
                                    "BTCUSDT", "1h", limit=12)
                                _bc6 = _bd6["close"].to_numpy()
                                _fx_btc6[0] = float(
                                    _bc6[-2] / _bc6[-8] - 1)
                            _fx_b6 = _fx_btc6[0]
                            _fx_q = not _pw_strong
                            _pw_sig_e["fx"] = {
                                "tf4h": _fx4, "tf1d": _fxd,
                                "tf4h_above": _fxa,
                                "strong": int(bool(_pw_strong)),
                                "clip": round(float(_pw_clip), 3),
                                "uw": round(_fx_uw, 3),
                                "lw": round(_fx_lw, 3),
                                "b15": round(float(_bs15)),
                                "btc6h": (round(_fx_b6, 4)
                                          if _fx_b6 is not None
                                          else None),
                                "uq": (int(_fx_q and (
                                    (_fx4 < -0.5 and _fxd >= -4)
                                    or (_fxa == 0 and _fxd >= 1)))
                                       if (_fx4 is not None
                                           and _fxd is not None)
                                       else None),
                                "s5": (int(_pw_clip >= 1.0
                                           and _fx_uw >= 0.149
                                           and _fx_lw < 0.298
                                           and float(_bs15) < 90
                                           and _fx_b6 >= -0.004)
                                       if _fx_b6 is not None
                                       else None)}
                        except Exception as _fx_exc:
                            print(f"  🔬 fx tag {_pw_sym}: {_fx_exc}",
                                  flush=True)
                        store.record_signal("personal_watch_early",
                                            _pw_sig_e)
                        # 🧪 desk tier (user 2026-08-31: "have this on
                        # decision desk as well on paper trading") —
                        # the ⚡ early lane now builds its own live
                        # record, carrying its EDGE-conf so the
                        # confidence panel can price that dimension
                        # too. Records only; the buzz is unchanged.
                        shadow_trader.open_from_signal(
                            "personal_watch_early", _pw_sig_e, _pw_px)
                        # 🎮 GEN 8 P3 feed (user 2026-09-05: "and the
                        # waking on our coins"): every ⚡ waking buzz
                        # is a demo candidate.
                        _DEMO_WAKE.append(
                            {"symbol": _pw_sym, "base": _pw_base,
                             "side": "LONG", "entry": _pw_px,
                             "stop": _pw_sl, "tp1": _pw_tp1,
                             "tp2": _pw_tp2,
                             "score": float(_pw_cf or 55),
                             "conf": _pw_cf,
                             "src": "pw_waking",
                             "fired_at": time.time()})
                        del _DEMO_WAKE[:-20]
                except Exception as _pw_exc:
                    print(f"  👁 early {_pw_sym}: {_pw_exc}",
                          flush=True)
            if not _pw_conf:
                continue
            # 🎯 CONF GATE at 45 (user 2026-09-06, the MUBARAK case:
            # "ungate my confirms and make it 50 and above"). The
            # score is QUANTIZED to 25/45/65/85, so a literal 50 bar
            # behaves exactly like 65 and would have kept muting the
            # MUBARAK-class one-vote confirms the order exists to
            # free — 45 is the step that fulfills the intent. Only
            # zero-vote dead-tape confirms (25) stay silent; the
            # conf/heat/🤝 chips on the buzz do the judging now.
            # History: the old 65 gate's 197-fire validation did not
            # hold at year scale (48.4% at >=65). Revert: < 65.
            if _pw_cf is not None and _pw_cf < 45:
                print(f"  👁 {_pw_sym} confirm muted — conf "
                      f"{_pw_cf} < 45", flush=True)
                continue
            if not store.should_alert(f"pwatch:{_pw_sym}", 6 * 3600):
                continue
            _pw_vx = _pv[-2] / _pvma if _pvma > 0 else 0.0
            # 📵 MUTED (user 2026-09-18, same order as the waking
            # bell). Records/desk/fx tags continue.
            # Revert: _MUTE_R9 -> tg.send.
            ok, _pw_err = _MUTE_R9(
                f"🟢 *{_pw_base} JUST CONFIRMED* — the pullback is "
                f"over.\n"
                f"1h confirmation candle: green · above ema20 · "
                f"vol {_pw_vx:.1f}x\n"
                f"💰 `{_pw_px:g}` · SL `{_pw_sl:g}` "
                f"({(_pw_sl / _pw_px - 1) * 100:+.1f}%) · TP1 "
                f"`{_pw_tp1:g}` (+{(_pw_tp1 / _pw_px - 1) * 100:.1f}%) "
                f"· TP2 `{_pw_tp2:g}`\n"
                f"{_pw_why}\n"
                f"🎯 conf {_pw_cf}/100{_pw_chip}\n"
                f"👁 personal watch")
            n_alerts += 1 if ok else 0
            if not ok:
                print("  👁 tg:", _pw_err, flush=True)
            _pw_sig = {
                "symbol": _pw_sym, "base": _pw_base, "side": "LONG",
                "entry": _pw_px, "stop": _pw_sl,
                "tp1": _pw_tp1, "tp2": _pw_tp2,
                "tp_r": round(float(_pw_clip), 2),
                "conf": _pw_cf,
                "heat": _pw_heat,
                "vol_x": round(float(_pw_vx), 2)}
            # 🔬 forward tags (confirm): the confirm bar is index -2
            # (the last CLOSED 1h bar); shape + prior run + volume
            # shape + HTF context. Fail-soft.
            try:
                # the study's ATR = the 14 bars BEFORE the confirm bar
                # (frame[-16:-2]); the live _pw_atr slice includes the
                # confirm bar and runs ~3-10% larger, which would put
                # the tags on the wrong side of the fitted thresholds
                # (.fx_tag_check parity). Plan geometry untouched.
                _fx_atr = float((_pwh[-16:-2] - _pwl[-16:-2]).mean())
                _fx4, _fxd, _fxa = _fx_htf(_pw_sym, _pw_px, _fx_atr)
                _fx_uw = ((float(_pwh[-2])
                           - max(float(_po[-2]), float(_pc[-2])))
                          / _fx_atr)
                _fx_body = (float(_pc[-2]) - float(_po[-2])) / _fx_atr
                _fx_ru3 = (float(_pc[-2]) - float(_pc[-5])) / _fx_atr
                _fx_rex = _fx_ru3 - _fx_body
                _fx_vmp = float(_pv[-22:-2].mean())
                _fx_vxp = (float(_pv[-3]) / _fx_vmp
                           if _fx_vmp > 0 else 0.0)
                _fx_vacc = ((float(_pw_vx) / _fx_vxp)
                            if _fx_vxp > 0 else None)
                _pw_sig["fx"] = {
                    "tf4h": _fx4, "tf1d": _fxd, "tf4h_above": _fxa,
                    "strong": int(bool(_pw_strong)),
                    "uw": round(_fx_uw, 3),
                    "runex": round(_fx_rex, 3),
                    "vacc": (round(_fx_vacc, 3)
                             if _fx_vacc is not None else None),
                    "c4": int(_fx_uw >= 0.731 and _fx_rex >= 0.466),
                    "c1": (int(_fx_vacc >= 3.131 and _fx_rex >= 0.594)
                           if _fx_vacc is not None else None),
                    "htfq": (int(_fx4 < -0.5 and _fxd >= -4
                                 and not _pw_strong)
                             if (_fx4 is not None and _fxd is not None)
                             else None)}
            except Exception as _fx_exc:
                print(f"  🔬 fx tag {_pw_sym}: {_fx_exc}", flush=True)
            store.record_signal("personal_watch", _pw_sig)
            # 🧪 desk tier (user 2026-08-31): the 🟢 confirm builds
            # its own live record on the Decision Desk, carrying its
            # EDGE-conf. This is the stream whose backtest says
            # 63.9%/+0.241R at conf>=65 — now it gets to prove that
            # forward with real forward prices. Records only.
            shadow_trader.open_from_signal("personal_watch",
                                           _pw_sig, _pw_px)
            # 🎮 GEN 10 seat feed (user 2026-09-07 order 3): 🟢 my
            # watch confirms are demo candidates — the 65-84 conf
            # gate in demo_account seats only the measured-green
            # band (62% / +0.446R live).
            _DEMO_CONFIRMS.append(
                {"symbol": _pw_sym, "base": _pw_base,
                 "side": "LONG", "entry": _pw_px,
                 "stop": _pw_sl, "tp1": _pw_tp1, "tp2": _pw_tp2,
                 "score": float(_pw_cf or 55), "conf": _pw_cf,
                 "src": "pw_confirm", "fired_at": time.time()})
            del _DEMO_CONFIRMS[:-20]
        except Exception as _pw_exc:
            print(f"  👁 watch {_pw_sym}: {_pw_exc}", flush=True)

    store.record_cycle(regime, len(sst1), len(takenow), n_alerts)
    print(f"[{stamp}] regime={regime} · 🌊TREND={len(r.get('trend', []))} · "
          f"APEX={len(apex)} · EARLY_ELITE={len(elite_early)} · "
          f"TN_HOT={len(tn_hot)} · EM🚀={len(em_big)} · "
          f"SST1≥{MIN_CONV:.0f}={len(sst1)}(stored) · "
          f"alerts_sent={n_alerts} · "
          f"shadow +{n_shadow_open}/-{n_shadow_closed}", flush=True)


def main() -> None:
    tg_status = ("ON" if tg.enabled()
                 else "OFF — set TELEGRAM_BOT_TOKEN + TELEGRAM_CHAT_ID")
    print("=" * 64)
    print("  24/7 SIGNAL WORKER — alert-only")
    print(f"  interval={INTERVAL // 60}min · cooldown={COOLDOWN // 60}min · "
          f"SST1 min conv={MIN_CONV:.0f}")
    print(f"  Telegram: {tg_status}")
    print(f"  DB: {store.stats().get('db')}")
    print("=" * 64, flush=True)
    if tg.enabled():
        tg.send("🟢 *24/7 worker online* — watching for ✅🔥 TAKE NOW HOT and "
                "💠 SST1 conv≥70. I ping you only for the best.", silent=True)
    while True:
        try:
            cycle()
        except Exception as exc:
            print("cycle error:", exc, flush=True)
            traceback.print_exc()
        time.sleep(INTERVAL)


if __name__ == "__main__":
    main()
