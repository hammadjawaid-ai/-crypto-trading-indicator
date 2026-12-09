"""Guard — 💎⚡🔻 the conviction revival DIP bell (user 2026-11-29: "just do this for stocks please, I just want to check
we will mute it. Just have this for stocks only but make sure you have this seperately for both longs and shorts" ·
"by dips i meant both ways"): stocks only, never a star's revival; the level is a quarter of the way from the GO
price to the plan's stop, down for a long and up for a short; the watch ends at TP1, at the stop or after 24 hours;
one bell a revival; a switch a side, a muted side still records; the watch survives a restart; the card, the record
line by side, the Bells page rows; nothing reaches the demo. No network, no Telegram.
Run: .venv/Scripts/python.exe .revival_dip_test.py
"""
import calendar
import io
import json
import os
import sys
import tempfile
import types

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
TMP = tempfile.mkdtemp(prefix="revdip_")
os.environ["WORKER_DB_PATH"] = os.path.join(TMP, "worker.db")
import config                  # noqa: E402
import shadow_trader as sh     # noqa: E402
import tg_roster as tr         # noqa: E402
import tg_switches as ts       # noqa: E402
import worker_store as ws      # noqa: E402
import agent_worker as aw      # noqa: E402

aw.TG_GREEN_ONLY = False      # 🟢 2026-12-09: the green list is guarded in .tg_green_test.py; this guard pins the dip bell's own mechanism
tr.INFO_SIMPLE = False        # and the card and ping text as they printed before the one-block record

PASS, FAIL = 0, []


def check(name, cond, detail=""):
    global PASS
    if cond:
        PASS += 1
        print("  ✅", name)
    else:
        FAIL.append(name)
        print("  ❌", name, detail)


def at(y, mo, d, h_pkt, m=0):
    return float(calendar.timegm((y, mo, d, 0, 0, 0))) + (h_pkt - 5) * 3600 + m * 60


NOW = at(2026, 11, 30, 22)
STK = sorted(config.BSTOCK_PERP)[0]
STK2 = sorted(config.BSTOCK_PERP)[1]
COIN = "SOLUSDT"
px = {}
live = lambda s: px.get(s, 0.0)
sent, recs, seats, rang = [], [], [], []
aw.tg = types.SimpleNamespace(send=lambda text: (sent.append(text) or (True, "ok")))
aw.store = types.SimpleNamespace(record_signal=lambda stream, p, ts=None: recs.append((stream, dict(p))))
aw.shadow_trader = types.SimpleNamespace(open_from_signal=lambda tier, p, live_px: seats.append((tier, dict(p), live_px)) or True)
aw._rule_card = lambda text, sig, key=None: text + f"\n[rule card key={key}]"
aw._tg_rang = lambda key, sig: rang.append((key, sig.get("symbol"), sig.get("side")))


def clear():
    del sent[:], recs[:], seats[:], rang[:]
    del aw._REV_DIP_WATCH[:]


def rev(sym=STK, side="LONG", entry=100.0, stop=None, tp1=None, star=False):
    lng = side == "LONG"
    return {"symbol": sym, "base": sym.replace("USDT", ""), "side": side, "entry": entry,
            "stop": stop if stop is not None else (92.0 if lng else 108.0), "tp1": tp1 if tp1 is not None else (104.0 if lng else 96.0),
            "tp2": 106.0 if lng else 94.0, "tier": "FAST", "star": star, "appr": True, "fire_entry": 99.0 if lng else 101.0}


print("1. what is watched")
clear()
check("on by default, a quarter of the way, for 24 hours; a switch a side", aw.REV_DIP_ON is True and aw.REV_DIP_FRAC == 0.25 and aw.REV_DIP_WAIT_S == 86400.0
      and aw.TG_REVIVAL_DIP_LONG is True and aw.TG_REVIVAL_DIP_SHORT is True)
check("a conviction revival on a stock starts the watch", aw._rev_dip_arm(rev(), NOW) is True and len(aw._REV_DIP_WATCH) == 1)
w = aw._REV_DIP_WATCH[0]
check("a long's level is a quarter of the way DOWN from the GO price to the stop (100 → 92: 98)", w["level"] == 98.0 and w["buzz"] == 100.0 and w["stop"] == 92.0 and w["tp1"] == 104.0 and w["armed_at"] == NOW)
aw._rev_dip_arm(rev(STK2, "SHORT"), NOW)
check("a short's level is a quarter of the way UP (100 → 108: 102)", aw._REV_DIP_WATCH[1]["level"] == 102.0 and aw._REV_DIP_WATCH[1]["side"] == "SHORT")
check("a coin is never watched", aw._rev_dip_arm(rev(COIN), NOW) is False and len(aw._REV_DIP_WATCH) == 2)
check("a star's revival is never watched", aw._rev_dip_arm(rev(star=True), NOW) is False and len(aw._REV_DIP_WATCH) == 2)
check("a plan that makes no sense is refused", aw._rev_dip_arm(rev(stop=101.0), NOW) is False and aw._rev_dip_arm(dict(rev(), side="FLAT"), NOW) is False)
aw._rev_dip_arm(rev(entry=101.0, stop=93.0, tp1=105.0), NOW + 600)
check("a newer revival on the same name and side replaces the older watch", len(aw._REV_DIP_WATCH) == 2 and [x for x in aw._REV_DIP_WATCH if x["symbol"] == STK][0]["buzz"] == 101.0)
aw.REV_DIP_ON = False
check("REV_DIP_ON = False: nothing is watched", aw._rev_dip_arm(rev(sorted(config.BSTOCK_PERP)[2]), NOW) is False)
aw.REV_DIP_ON = True

print("2. the long: a dip rings once")
clear()
aw._rev_dip_arm(rev(), NOW)
px[STK] = 99.0
check("price above the level: no bell, the watch stays", aw._rev_dip_tick(live, NOW + 600) == 0 and not sent and len(aw._REV_DIP_WATCH) == 1 and not recs)
px[STK] = 97.6
n = aw._rev_dip_tick(live, NOW + 1200)
check("price at or under the level: one bell", n == 1 and len(sent) == 1 and not aw._REV_DIP_WATCH)
check("the entry is the live price, the stop and TP1 are the revival's", recs == [("revival_dip", recs[0][1])] and recs[0][1]["entry"] == 97.6 and recs[0][1]["stop"] == 92.0
      and recs[0][1]["tp1"] == 104.0 and recs[0][1]["buzz"] == 100.0 and recs[0][1]["level"] == 98.0 and recs[0][1]["side"] == "LONG", recs)
check("the desk opens its own tier at the live price", len(seats) == 1 and seats[0][0] == "revival_dip" and seats[0][2] == 97.6 and seats[0][1]["symbol"] == STK)
check("the bell is logged as rung, under its own key", rang == [("revival_dip", STK, "LONG")] and "[rule card key=revival_dip]" in sent[0])
check("the card: header, what happened, the plan from the new entry", "💎⚡🔻 *REVIVAL DIP · STOCK — " in sent[0] and " LONG · " in sent[0]
      and "the conviction revival fired at `100` (22:00 PKT) · price is now 2.4% under it: a cheaper entry for the long, same stop and TP1" in sent[0]
      and "entry `97.6` · SL `92` · TP1 `104` (+1.1R)" in sent[0], sent[0])
check("the card: this side's live record (none yet) and this side's replay, marked as replay", "📊 this bell, stock longs, live: ⚪ no closed trade yet" in sent[0]
      and "🧪 replay on candles, before this bell existed: 80% / +0.48R (5, thin) since the stop change · 48% / −0.09R (23) before it" in sent[0])
px[STK] = 96.0
check("one bell a revival: a deeper dip rings nothing more", aw._rev_dip_tick(live, NOW + 1800) == 0 and len(sent) == 1)

print("3. the short: the same thing the other way up")
clear()
aw._rev_dip_arm(rev(STK2, "SHORT"), NOW)
px[STK2] = 101.0
check("price under the level: no bell", aw._rev_dip_tick(live, NOW + 600) == 0 and not sent)
px[STK2] = 102.5
n = aw._rev_dip_tick(live, NOW + 1200)
check("price at or over the level: the short's bell", n == 1 and len(sent) == 1 and rang == [("revival_dip", STK2, "SHORT")] and recs[0][1]["entry"] == 102.5 and recs[0][1]["stop"] == 108.0)
check("the short's card says higher entry, and prints the shorts' record and replay", "💎⚡🔺 *REVIVAL DIP · STOCK — " in sent[0] and " SHORT · " in sent[0]
      and "price is now 2.5% over it: a higher entry for the short, same stop and TP1" in sent[0] and "entry `102.5` · SL `108` · TP1 `96` (+1.2R)" in sent[0]
      and "📊 this bell, stock shorts, live: ⚪ no closed trade yet" in sent[0] and "100% / +1.01R (15) since the stop change · 54% / +0.13R (11) before it" in sent[0], sent[0])

print("4. when the watch ends with no bell")
for nm, p_, why in (("TP1 printed first (a long at 104)", 104.2, "ran"), ("the stop (a long at 92)", 91.9, "stop")):
    clear()
    aw._rev_dip_arm(rev(), NOW)
    px[STK] = p_
    check(f"{nm}: the watch ends, nothing rings, nothing is recorded", aw._rev_dip_tick(live, NOW + 600) == 0 and not sent and not recs and not seats and not aw._REV_DIP_WATCH)
clear()
aw._rev_dip_arm(rev(STK2, "SHORT"), NOW)
px[STK2] = 95.9
check("a short at its TP1: the watch ends", aw._rev_dip_tick(live, NOW + 600) == 0 and not sent and not aw._REV_DIP_WATCH)
clear()
aw._rev_dip_arm(rev(), NOW)
px[STK] = 97.0
check("after 24 hours the watch is over, even with price at the level", aw._rev_dip_tick(live, NOW + 86400 + 60) == 0 and not sent and not aw._REV_DIP_WATCH)
clear()
aw._rev_dip_arm(rev(), NOW)
px[STK] = 0.0
check("no live price: the watch waits", aw._rev_dip_tick(live, NOW + 600) == 0 and len(aw._REV_DIP_WATCH) == 1)

print("5. a switch a side; a muted side still records")
clear()
aw.TG_REVIVAL_DIP_LONG = False
aw._rev_dip_arm(rev(), NOW)
aw._rev_dip_arm(rev(STK2, "SHORT"), NOW)
px[STK], px[STK2] = 97.5, 102.5
n = aw._rev_dip_tick(live, NOW + 600)
check("longs muted, shorts on: only the short rings", n == 1 and len(sent) == 1 and "SHORT" in sent[0] and rang == [("revival_dip", STK2, "SHORT")])
check("the muted long is still recorded and still takes its desk seat", sorted(r[1]["side"] for r in recs) == ["LONG", "SHORT"] and len(seats) == 2)
aw.TG_REVIVAL_DIP_LONG = True
clear()
aw.TG_REVIVAL_DIP_SHORT = False
aw._rev_dip_arm(rev(), NOW)
aw._rev_dip_arm(rev(STK2, "SHORT"), NOW)
n = aw._rev_dip_tick(live, NOW + 600)
check("shorts muted, longs on: only the long rings", n == 1 and "LONG" in sent[0] and len(recs) == 2)
aw.TG_REVIVAL_DIP_SHORT = True
flags = dict((r[0], r) for r in ts.REGISTRY if r[0])
check("both switches are on the Telegram Bells page, each with its own side's record key", flags["TG_REVIVAL_DIP_LONG"][2] == "revival_dip:long" and flags["TG_REVIVAL_DIP_SHORT"][2] == "revival_dip:short"
      and "stocks" in flags["TG_REVIVAL_DIP_LONG"][1] and "stocks" in flags["TG_REVIVAL_DIP_SHORT"][1]
      and ts.code_defaults().get("TG_REVIVAL_DIP_LONG") is True and ts.code_defaults().get("TG_REVIVAL_DIP_SHORT") is True)

print("6. the watch survives a restart")
clear()
aw._EGO_FILE = os.path.join(TMP, "ego.json")
aw._rev_dip_arm(rev(), NOW)
_keep_time = aw.time.time
aw.time.time = lambda: NOW + 300
try:
    aw._ego_save()
    saved = json.load(io.open(aw._EGO_FILE, encoding="utf-8"))
    del aw._REV_DIP_WATCH[:]
    del aw._EGO_WATCH[:]
    aw._ego_load()
    back = list(aw._REV_DIP_WATCH)
    del aw._REV_DIP_WATCH[:]
    aw.time.time = lambda: NOW + 86400 + 600
    aw._ego_load()
    stale = list(aw._REV_DIP_WATCH)
finally:
    aw.time.time = _keep_time
check("saved with the ignition watch and restored with its numbers", len(saved.get("rev_dip") or []) == 1 and len(back) == 1 and back[0]["level"] == 98.0 and back[0]["armed_at"] == NOW and back[0]["side"] == "LONG", (saved.get("rev_dip"), back))
check("a watch older than 24 hours is not restored", stale == [])

print("7. the record by side, read from the desk")
con = ws._open()
for sym, side, o, r in [(STK, "LONG", at(2026, 11, 29, 22), 0.6), (STK, "LONG", at(2026, 11, 29, 10), -1.0), (STK2, "LONG", at(2026, 11, 28, 22, 30), 0.8),
                        (STK, "SHORT", at(2026, 11, 29, 14), 1.1), (STK2, "SHORT", at(2026, 11, 29, 15), 0.9)]:
    con.execute("INSERT INTO shadow_trades (tier, symbol, side, entry, stop, opened_at, status, closed_at, pnl_r) VALUES ('tok:revival_dip',?,?,?,?,?,?,?,?)",
                (sym, side, 100.0, 92.0, o, "CLOSED", o + 3600, r))
con.execute("INSERT INTO shadow_trades (tier, symbol, side, entry, stop, opened_at, status, closed_at, pnl_r) VALUES ('revival_dip',?, 'LONG',100,92,?, 'CLOSED',?,-1.0)", (COIN, NOW - 9000, NOW - 5000))
con.commit()
tr._STOCK_CACHE.clear()
check("the long card line reads the longs only, with this window's cell", tr.revival_dip_line("LONG", NOW) == "📊 this bell, stock longs, live: 🟡 67% / +0.13R (3, thin) · 21–01 PKT 🟢 100% (2, thin)", tr.revival_dip_line("LONG", NOW))
check("the short card line reads the shorts only", tr.revival_dip_line("SHORT", NOW) == "📊 this bell, stock shorts, live: 🟢 100% / +1.00R (2, thin)", tr.revival_dip_line("SHORT", NOW))
rr = ts.records(con)
con.close()
check("the Bells page records: longs and shorts apart, stocks in the stock row", rr["revival_dip:long"]["tok"]["n"] == 3 and abs(rr["revival_dip:long"]["tok"]["win"] - 2 / 3) < 1e-9
      and rr["revival_dip:short"]["tok"]["n"] == 2 and rr["revival_dip:short"]["tok"]["win"] == 1.0 and rr["revival_dip:long"]["all"]["n"] == 1, (rr["revival_dip:long"], rr["revival_dip:short"]))
check("the TP1 ping follows this bell and prints its stock record", "revival_dip" in tr.TP1_PING and tr.LABEL["revival_dip"] == "💎⚡🔻 REVIVAL DIP"
      and tr.ping_stamp("revival_dip", STK, "LONG", NOW).startswith("\n🏦 ") and "💎⚡🔻 revival dip entries on stocks" in tr.ping_stamp("revival_dip", STK, "LONG", NOW), tr.ping_stamp("revival_dip", STK, "LONG", NOW))
check("the card carries no before / after block of another bell", tr.before_after("revival_dip", STK, "LONG", NOW) == "")

print("8. nothing else moves")
check("the demo is not offered this tier", "revival_dip" not in sh.DEMO_FEED_STOCK and "revival_dip" not in sh.DEMO_FEED_COIN)
W = io.open(os.path.join(ROOT, "agent_worker.py"), encoding="utf-8").read()
i_arm = W.index('_rev_dip_arm(dict(_rv_sig, base=_ew["base"]), _ew_now)')
check("the watch starts where the revival's own desk seat opens", 'shadow_trader.open_from_signal(\n                                    "go_revived", _rv_sig, _ew_px)' in W[i_arm - 700:i_arm])
i_tick = W.index("n_alerts += _rev_dip_tick(_live, time.time())")
check("one look a cycle, just before the watch is saved, inside its own try", i_tick < W.index("\n        _ego_save()\n", i_tick) < i_tick + 400 and "except Exception as _rd29_exc:" in W[i_tick:i_tick + 200]
      and W.count("_rev_dip_tick(") == 2 and W.count("_rev_dip_arm(") == 2)

print(f"\n{PASS} passed, {len(FAIL)} failed")
for f in FAIL:
    print("FAIL:", f)
sys.exit(1 if FAIL else 0)
