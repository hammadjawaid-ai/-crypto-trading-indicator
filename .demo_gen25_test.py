"""Guard — 🎮 DEMO GEN 25 (user 2026-12-10: "can we change the demo seats to the same as we have for telegram and rest
the bank to 5000 again"): the demo seats exactly what the green list rings (class × side × PKT window of the fire,
tg_roster.demo_green on tg_roster.GREEN), its two rosters and the desk feed are every desk tier with a bell on the
list, the light rule is off, APEX V2 seats on both sides as the list says, and the cut-over closes the GEN 24 seats,
archives that ledger and starts a fresh $5,000 book that carries the earlier trades as history.
No network, no Telegram. Run: .venv/Scripts/python.exe .demo_gen25_test.py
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
TMP = tempfile.mkdtemp(prefix="demogen25_")
os.environ["WORKER_DB_PATH"] = os.path.join(TMP, "worker.db")
import config                  # noqa: E402
import demo_account as da      # noqa: E402
import shadow_trader as sh     # noqa: E402
import tg_cells                # noqa: E402
import tg_roster as tr         # noqa: E402

da.STATE_FILE = os.path.join(TMP, "demo.json")
PASS, FAIL = 0, []


def check(name, cond, detail=""):
    global PASS
    if cond:
        PASS += 1
        print("  ✅", name)
    else:
        FAIL.append(name)
        print("  ❌", name, detail)


def at(h_pkt, m=0, d=11):
    return float(calendar.timegm((2026, 12, d, 0, 0, 0))) + (h_pkt - 5) * 3600 + m * 60


HOUR = {"01–05": 2, "05–09": 6, "09–13": 10, "13–17": 14, "17–21": 18, "21–01": 22}
STK, STK2, STK3 = sorted(config.BSTOCK_PERP)[:3]
COIN, COIN2, COIN3 = "SOLUSDT", "NEARUSDT", "WLDUSDT"
px = {}
live = lambda s: px.get(s, 0.0)
RED = lambda src, sym, side, ts: ("🔴", "40% (10)")
CLOCK = [at(10)]
da._clock = lambda: CLOCK[0]


def fresh():
    return {"gen": da.GEN, "balance": 5000.0, "start": 5000.0, "started_at": CLOCK[0], "open": [], "closed": [], "equity_hist": []}


def sig(sym, side="LONG", t=None, entry=100.0, stop=None, tp1=None, **kw):
    lng = side == "LONG"
    d = {"symbol": sym, "base": sym.replace("USDT", ""), "side": side, "entry": entry,
         "stop": stop if stop is not None else (96.0 if lng else 104.0),
         "tp1": tp1 if tp1 is not None else (106.0 if lng else 94.0), "tp2": 110.0 if lng else 90.0,
         "score": 90.0, "conf": 80.0, "burst": 0.0, "fired_at": (CLOCK[0] if t is None else t) - 5}
    d.update(kw)
    px[sym] = entry
    return d


def ranked(pools):
    return da.rank_candidates(pools, {})


def opened(pools, t, st=None, list_fn=tr.demo_green, light_fn=None):
    CLOCK[0] = t
    st = fresh() if st is None else st
    da.try_open(st, ranked(pools), live, now=t, light_fn=light_fn, list_fn=list_fn)
    return st


print("1. the book: the Telegram list, a fresh $5,000")
check("GEN 25 on a fresh $5,000 book, cut over on 10 Dec", da.GEN == 25 and da.START_BAL == 5000.0 and da.CUTOVER_DATE == "2026-12-10" and da.STOCKS_ONLY is False)
check("the list rule is on, the light rule is off, no clock book", da.LIST_RULE is True and da.LIGHT_RULE is False and da.NO_ENTRY_WINDOWS == set()
      and da.WINDOW_PICK == set() and da.WINDOW_LEV == {} and da.STREAM_OFF == set())
ROST = tr.demo_roster()
check("the two rosters are every desk tier with a bell on the green list, by class", {k: set(v) for k, v in da.ROSTER.items()} == ROST, (da.ROSTER, ROST))
check("… which today is: stocks revival · strong trigger · star · confirmed entry · strong trigger × Kronos",
      set(da.ROSTER["stock"]) == {"go_revived", "trig_strong", "elite_star", "elite_confirm", "trig_strong_kr"})
check("… coins second leg × PRIME · PRIME × strong trigger · confirmed entry · revival · star · APEX V2 · strong trigger × Kronos, and star × take-now (11 Dec: the one bell the 70% rule can add that he never listed)",
      set(da.ROSTER["coin"]) == {"leg2_prime", "prime_trig", "elite_confirm", "go_revived", "elite_star", "apex_v2", "trig_strong_kr", "star_takenow"}
      and da.CLASS_W["star_takenow"] == min(da.CLASS_W[s_] for s_ in da.CLASS_W if s_ not in da.ADD_ONLY)
      and all(tr.BELL_TIER["apex_v2_short" if n_ == "apex_v2" else n_] in ROST[c_] for c_, names_ in tr.CHECK_BELLS.items() for n_ in names_))
check("the desk feed offers exactly the rosters", sh.DEMO_FEED_COIN == set(da.ROSTER["coin"]) and sh.DEMO_FEED_STOCK == set(da.ROSTER["stock"]))
_seat = [s for s in da.CLASS_W if s not in da.ADD_ONLY]
check("the ladder is the rosters plus the star's GO as an add-only fire, the GEN 24 five first in his order",
      set(_seat) == ROST["coin"] | ROST["stock"] and set(da.CLASS_W) - set(_seat) == {"star_go"}
      and sorted(_seat, key=lambda s: -da.CLASS_W[s])[:5] == ["go_revived", "trig_strong", "elite_star", "leg2_prime", "prime_trig"], da.CLASS_W)
check("every stream is one full seat at 10x, closes at 85% of the way to TP1 and has no Kronos exit",
      all(da.lev_for(s) == 10.0 and da.seat_size({"src": s})[0] == 1.0 and s in da.NEAR_TP_TOUCH_SRC and s in da.NEAR_TP_SRC and s in da.SMART_EXIT_SKIP
          for s in _seat) and da.NEAR_TP_TOUCH == 0.85 and da.WIDE_STOP_PCT == 0.078 and da.WIDE_STOP_LEV == 8.0 and da.REENTRY_ON is False)
check("the adds are as they were written", da.ADD_MAP == {"elite_star": {"star_go"}, "elite_confirm": {"elite_star", "star_go", "go_revived"}}
      and da.ADD_ONLY == {"star_go"} and da.ADD_MAX == 2)
check("APEX V2 is no longer shorts only on the demo; the coin star is still the gated star; a star's revival opens no seat",
      da.SIDE_ONLY == {} and da.STAR_GATED_COIN is True and da.REVIVAL_CONV_ONLY is True)
check("every stream names its bell on the list", all((s == "apex_v2" or tr.DEMO_GREEN.get(s) in tr.LABEL) for s in _seat)
      and all(tr.BELL_TIER[tr.DEMO_GREEN[s]] == s for s in tr.DEMO_GREEN) and tr.BELL_TIER["apex_v2_short"] == tr.BELL_TIER["apex_v2_long"] == "apex_v2")

print("2. the list's word: the same class, side and window that ring")
bad, n_on, n_off = [], 0, 0
for cls, sym in (("stock", STK), ("coin", COIN)):
    for side in ("LONG", "SHORT"):
        bells = tr.GREEN[(cls, side)]
        for tier in da.ROSTER[cls]:
            key = ("apex_v2_short" if side == "SHORT" else "apex_v2_long") if tier == "apex_v2" else tr.DEMO_GREEN[tier]
            for win, h in HOUR.items():
                want = win in bells.get(key, ())
                got = tr.demo_green(tier, sym, side, at(h))
                ring = tr.green_ok(key, sym, side, at(h))
                n_on, n_off = n_on + (1 if want else 0), n_off + (0 if want else 1)
                if got[0] is not want or got != ring or tg_cells.window_of(at(h)) != win:
                    bad.append((cls, side, tier, win, got, want))
check(f"every stream × class × side × window: the demo seats exactly where the bell rings ({n_on} on the list, {n_off} off)", not bad and n_on > 30 and n_off > 30, bad[:4])
check("the window is the fire's: a 00:55 fire is a 21–01 fire, a 01:00 fire is 01–05",
      tr.demo_green("elite_star", STK, "LONG", at(0, 55))[0] is True and tr.demo_green("elite_star", STK, "LONG", at(1, 0))[0] is False)
check("a tier of the other class is refused by the list too (no coin strong trigger bell, no stock APEX V2 bell)",
      tr.demo_green("trig_strong", COIN, "LONG", at(2))[0] is False and tr.demo_green("apex_v2", STK, "SHORT", at(2))[0] is False)
check("the star's GO passes (the worker offers it only for a star the phone heard)", tr.demo_green("star_go", STK, "LONG", at(18))[0] is True)
try:
    tr.demo_green("early_lane", COIN, "LONG", at(22))
    _raised = False
except KeyError:
    _raised = True
check("a stream with no bell on the list raises, so the demo refuses rather than guesses", _raised)
_keep = tr.GREEN[("stock", "LONG")]["trig_strong"]
tr.GREEN[("stock", "LONG")]["trig_strong"] = frozenset({"17–21"})
_moved = tr.demo_green("trig_strong", STK, "LONG", at(18))[0] is True and tr.demo_green("trig_strong", STK, "LONG", at(2))[0] is False
tr.GREEN[("stock", "LONG")]["trig_strong"] = _keep
check("the list is read live: a window moved on the list moves on the demo with no change to the demo", _moved and tr.demo_green("trig_strong", STK, "LONG", at(2))[0] is True)

print("3. who takes a seat")
st = opened({"trig_strong": [sig(STK, t=at(2))]}, at(2))
check("a listed fire opens a full seat at 10x and the seat says it is on the list", len(st["open"]) == 1 and st["open"][0]["src"] == "trig_strong" and st["open"][0]["lev"] == 10.0
      and st["open"][0]["size"] == "full" and str(st["open"][0].get("light")).startswith("📋") and "01–05" in st["open"][0]["light"], (st["open"], st.get("skip_log")))
st = opened({"trig_strong": [sig(STK, t=at(18))]}, at(18))
check("a fire outside its windows opens nothing and the book says why", not st["open"] and "not on the Telegram list" in st["skip_log"][0]["why"]
      and "17–21" in st["skip_log"][0]["why"], st.get("skip_log"))
st = opened({"trig_strong": [sig(STK, "SHORT", t=at(2))]}, at(2))
check("the side matters: the stock strong trigger short rings 09–13 only", not st["open"]
      and len(opened({"trig_strong": [sig(STK, "SHORT", t=at(10))]}, at(10))["open"]) == 1)
st = opened({"trig_strong": [sig(STK, t=at(18))], "trig_strong_kr": [sig(STK, t=at(18))]}, at(18))
check("the same fire with Kronos agreeing seats where its 💥🔮 bell rings (17–21 is one of its windows; every hour until 11 Dec)", len(st["open"]) == 1 and st["open"][0]["src"] == "trig_strong_kr", (st["open"], st.get("skip_log")))
check("strong trigger × Kronos seats where its bell rings (11 Dec, after \"remove these three\"): coins longs all but 09–13, coins shorts all but 13–17, stocks all but 21–01 on both sides",
      [len(opened({"trig_strong_kr": [sig(COIN, t=at(h))]}, at(h))["open"]) for h in (2, 6, 10, 14, 18, 22)] == [1, 1, 0, 1, 1, 1]
      and [len(opened({"trig_strong_kr": [sig(COIN, "SHORT", t=at(h))]}, at(h))["open"]) for h in (2, 6, 10, 14, 18, 22)] == [1, 1, 1, 0, 1, 1]
      and all([len(opened({"trig_strong_kr": [sig(STK, sd, t=at(h))]}, at(h))["open"]) for h in (2, 6, 10, 14, 18, 22)] == [1, 1, 1, 1, 1, 0] for sd in ("LONG", "SHORT")))
# ➕ 2026-12-11 (user: "also these changes to demo seats and demo trading as well"): a window the 70% rule added seats too
check("star × take-now, not on his list, opens nothing on the demo at any hour", all(opened({"star_takenow": [sig(COIN, sd, t=at(h))]}, at(h))["open"] == []
      for sd in ("LONG", "SHORT") for h in HOUR.values()) and tr.demo_green("star_takenow", COIN, "SHORT", at(10))[0] is False)
_keep_added = tr.green_added
tr.green_added = lambda: {("coin", "SHORT", "star_takenow", "09–13"): (0.0, "🟢 100% / +0.56R (4, thin)"), ("coin", "LONG", "leg2_prime", "13–17"): (0.0, "🟢 75% / +0.12R (4, thin)")}
st_j = opened({"star_takenow": [sig(COIN, "SHORT", t=at(10))]}, at(10))
check("a window the 70% rule added seats on the demo as it rings: star × take-now shorts 09–13, and only that side and window",
      len(st_j["open"]) == 1 and st_j["open"][0]["src"] == "star_takenow" and tr.demo_green("star_takenow", COIN, "SHORT", at(10)) == tr.green_ok("star_takenow", COIN, "SHORT", at(10))
      and "➕ joined at 70%+" in tr.demo_green("star_takenow", COIN, "SHORT", at(10))[1]
      and opened({"star_takenow": [sig(COIN, "SHORT", t=at(14))]}, at(14))["open"] == [] and opened({"star_takenow": [sig(COIN, "LONG", t=at(10))]}, at(10))["open"] == []
      and opened({"star_takenow": [sig(STK, "SHORT", t=at(10))]}, at(10))["open"] == [], (st_j["open"], st_j.get("skip_log")))
check("… and a joined window of a bell he did list: second leg × PRIME longs 13–17 seats, 09–13 still does not",
      len(opened({"leg2_prime": [sig(COIN, t=at(14))]}, at(14))["open"]) == 1 and opened({"leg2_prime": [sig(COIN, t=at(10))]}, at(10))["open"] == [])
tr.green_added = _keep_added
check("APEX V2 on a coin: shorts 01–05 / 09–13 / 17–21 / 21–01, longs 21–01 only",
      [len(opened({"apex_v2": [sig(COIN, "SHORT", t=at(h))]}, at(h))["open"]) for h in (2, 6, 10, 14, 18, 22)] == [1, 0, 1, 0, 1, 1]
      and [len(opened({"apex_v2": [sig(COIN, "LONG", t=at(h))]}, at(h))["open"]) for h in (2, 6, 10, 14, 18, 22)] == [0, 0, 0, 0, 0, 1])
check("APEX V2 takes no seat on a stock, the plain strong trigger none on a coin", ranked({"apex_v2": [sig(STK, "SHORT")]}) == [] and ranked({"trig_strong": [sig(COIN)]}) == [])
check("the coin star seats only when its gate passed it, and only in its listed window (longs 21–01, shorts 09–13)",
      ranked({"elite_star": [sig(COIN)]}) == [] and len(opened({"elite_star": [sig(COIN, t=at(22), gate="pass")]}, at(22))["open"]) == 1
      and not opened({"elite_star": [sig(COIN, t=at(10), gate="pass")]}, at(10))["open"]
      and len(opened({"elite_star": [sig(COIN, "SHORT", t=at(10), gate="pass")]}, at(10))["open"]) == 1)
check("the stock star seats on every fire in its listed windows (longs 21–01 / 09–13)", len(opened({"elite_star": [sig(STK, t=at(10))]}, at(10))["open"]) == 1
      and not opened({"elite_star": [sig(STK, t=at(14))]}, at(14))["open"] and not opened({"elite_star": [sig(STK, "SHORT", t=at(10))]}, at(10))["open"])
check("the confirmed entry is back: stocks longs 09–13 / 13–17 / 21–01 and shorts 09–13 / 21–01, coins shorts 21–01 only",
      [len(opened({"elite_confirm": [sig(STK, t=at(h))]}, at(h))["open"]) for h in (2, 6, 10, 14, 18, 22)] == [0, 0, 1, 1, 0, 1]
      and [len(opened({"elite_confirm": [sig(STK, "SHORT", t=at(h))]}, at(h))["open"]) for h in (2, 6, 10, 14, 18, 22)] == [0, 0, 1, 0, 0, 1]
      and [len(opened({"elite_confirm": [sig(COIN, "SHORT", t=at(h))]}, at(h))["open"]) for h in (2, 6, 10, 14, 18, 22)] == [0, 0, 0, 0, 0, 1]
      and not any(opened({"elite_confirm": [sig(COIN, t=at(h))]}, at(h))["open"] for h in HOUR.values()))
check("the conviction revival seats on coins again in its windows (longs 13–17 / 21–01), and a star's revival opens no seat on either class",
      [len(opened({"go_revived": [sig(COIN, t=at(h))]}, at(h))["open"]) for h in (2, 6, 10, 14, 18, 22)] == [0, 0, 0, 1, 0, 1]
      and ranked({"go_revived": [sig(COIN, star=True)]}) == [] and ranked({"go_revived": [sig(STK, star=True)]}) == [])
check("second leg × PRIME seats in its listed windows (11 Dec: longs 01–05 / 05–09 / 17–21 / 21–01, shorts 09–13 / 13–17 / 21–01), PRIME × strong trigger in its own (longs 21–01 / 01–05)",
      [len(opened({"leg2_prime": [sig(COIN, t=at(h))]}, at(h))["open"]) for h in (2, 6, 10, 14, 18, 22)] == [1, 1, 0, 0, 1, 1]
      and [len(opened({"leg2_prime": [sig(COIN, "SHORT", t=at(h))]}, at(h))["open"]) for h in (2, 6, 10, 14, 18, 22)] == [0, 0, 1, 1, 0, 1]
      and [len(opened({"prime_trig": [sig(COIN, t=at(h))]}, at(h))["open"]) for h in (2, 6, 10, 14, 18, 22)] == [1, 0, 0, 0, 0, 1])
check("the fire's window decides, not the clock: a 00:50 fire offered at 01:10 keeps its 21–01 window",
      len(opened({"elite_star": [sig(STK, t=at(0, 50))]}, at(1, 10))["open"]) == 1)
st = opened({"trig_strong": [sig(STK, t=at(2))]}, at(2), light_fn=RED)
check("the light rule is off: a 🔴 window light does not stop a listed fire", len(st["open"]) == 1 and "🔴" not in str(st["open"][0].get("light")))
da.LIGHT_RULE = True
st = opened({"trig_strong": [sig(STK, t=at(2))]}, at(2), light_fn=RED)
da.LIGHT_RULE = False
check("LIGHT_RULE = True puts the light back on top of the list (the switch)", not st["open"] and "🔴 window" in st["skip_log"][0]["why"])
da.LIST_RULE = False
st = opened({"trig_strong": [sig(STK, t=at(18))]}, at(18))
da.LIST_RULE = True
check("LIST_RULE = False: the list is not read (the switch)", len(st["open"]) == 1)
st = opened({"trig_strong": [sig(STK, t=at(2))]}, at(2), list_fn=lambda *a: (_ for _ in ()).throw(RuntimeError("db locked")))
check("a list that cannot be read opens nothing", not st["open"] and "could not be read" in st["skip_log"][0]["why"])
st = opened({"trig_strong": [sig(STK, t=at(2), stop=91.5)]}, at(2))
check("a stop 8.5% away still opens at 8x on the same margin", len(st["open"]) == 1 and st["open"][0]["lev"] == 8.0)
st = opened({"trig_strong": [sig(STK, t=at(2))]}, at(2))
px[STK] = 105.2
da.manage(st, live, lambda *_a: None)
check("the seat still closes in full at 85% of the way to TP1, booked at the level", not st["open"] and len(st["closed"]) == 1
      and abs(st["closed"][0]["exit"] - 105.1) < 1e-6, st["closed"])

print("4. added margin follows the list too")
st = opened({"elite_confirm": [sig(COIN, "SHORT", t=at(22))]}, at(22))
m0 = st["open"][0]["margin"] if st["open"] else 0
st = opened({"go_revived": [sig(COIN, "SHORT", t=at(22, 30))]}, at(22, 30), st=st)
check("a listed conviction revival adds one seat of margin to a confirmed-entry seat on the same name and side",
      len(st["open"]) == 1 and st["open"][0]["src"] == "elite_confirm" and len(st["open"][0].get("adds") or []) == 1 and st["open"][0]["margin"] > m0, st["open"])
st = opened({"elite_confirm": [sig(COIN2, "SHORT", t=at(22))]}, at(22))
st = opened({"go_revived": [sig(COIN2, "SHORT", t=at(2, d=12))]}, at(2, d=12), st=st)
check("a revival outside its windows adds nothing", len(st["open"]) == 1 and not st["open"][0].get("adds"), st["open"])
st = opened({"elite_star": [sig(STK2, t=at(22))]}, at(22))
st = opened({"star_go": [sig(STK2, t=at(23))]}, at(23), st=st)
check("the star's GO still adds to its star seat", len(st["open"]) == 1 and len(st["open"][0].get("adds") or []) == 1, st["open"])
check("the star's GO alone opens nothing", not opened({"star_go": [sig(STK3, t=at(23))]}, at(23))["open"])

print("5. the desk feed")
calls = []
_keep_store, _keep_hook = sh.store, sh.DEMO_HOOK
sh.store = types.SimpleNamespace(MIN_RISK_FRAC=0.003, desk_tier=lambda tier, sym: ("tok:" + tier) if sym in config.TOKENIZED_STOCKS else tier,
                                 shadow_has_open=lambda tier, sym: False, shadow_open=lambda *a, **k: None)
sh.DEMO_HOOK = lambda feed: calls.append(dict(feed))
del sh.DEMO_FEED[:]
base = {"side": "LONG", "stop": 96.0, "tp1": 106.0, "tp2": 110.0, "score": 91}
for tier in ("elite_star", "elite_confirm", "go_revived", "apex_v2", "star_takenow", "leg2_prime", "trig_strong", "trig_strong_kr", "elite_conv",
             "apex_v2_gated", "prime_trig", "revival_dip"):
    sh.open_from_signal(tier, dict(base, symbol=COIN, gate="pass"), 100.0)
    sh.open_from_signal(tier, dict(base, symbol=STK), 100.0)
got = sorted((c["symbol"] == STK, c["src"]) for c in calls)
check("the desk offers the demo exactly the listed tiers of each class, the moment it opens the seat",
      got == sorted([(False, s) for s in ROST["coin"]] + [(True, s) for s in ROST["stock"]]), got)
check("each offer carries the fire time, the star's gate stamp and the stop the desk took", all(c.get("fired_at") and "gate" in c and c.get("stop") for c in calls))
sh.store, sh.DEMO_HOOK = _keep_store, _keep_hook
del sh.DEMO_FEED[:]

print("6. the cut-over: GEN 24 seats closed, its ledger archived, a fresh $5,000 book, the history kept")
T0 = at(10)
CLOCK[0] = T0
G23 = [{"symbol": COIN, "base": "SOL", "side": "LONG", "entry": 100.0, "exit": 92.0, "qty": 25.0, "pnl": -200.0, "reason": "stop", "src": "elite_star",
        "opened_at": T0 - 20 * 86400, "closed_at": T0 - 19 * 86400, "gen": 23}]
G24_CLOSED = [{"symbol": STK, "base": "X", "side": "SHORT", "entry": 440.0, "exit": 431.0, "qty": 4.5, "pnl": 42.57, "reason": "🎯 closed at 85% of the way to TP1",
               "src": "go_revived", "opened_at": T0 - 86400, "closed_at": T0 - 80000},
              {"symbol": COIN2, "base": "NEAR", "side": "LONG", "entry": 100.0, "exit": 92.0, "qty": 25.0, "pnl": -2400.0, "reason": "stop",
               "src": "prime_trig", "opened_at": T0 - 7200, "closed_at": T0 - 600}]
G24_OPEN = [dict(sig(COIN3, entry=100.0), qty=25.0, notional=2500.0, lev=10.0, margin=250.0, src="leg2_prime", opened_at=T0 - 3600, fees=1.4, adds=[]),
            dict(sig(STK2, "SHORT", entry=50.0, stop=52.0, tp1=47.0), qty=50.0, notional=2500.0, lev=10.0, margin=250.0, src="trig_strong", opened_at=T0 - 1800, fees=1.4, adds=[])]
old = {"gen": 24, "balance": 5089.70, "start": 5000.0, "started_at": T0 - 9 * 86400, "open": G24_OPEN, "closed": list(G24_CLOSED),
       "equity_hist": [[T0 - 60, 5044.0]], "skip_log": [{"ts": T0, "why": "x"}], "history": list(G23)}
io.open(da.STATE_FILE, "w", encoding="utf-8").write(json.dumps(old))
check("the GEN 24 book is seen as pending, and nothing may write over it", da.cutover_pending() is True and da.load()["closed"] == []
      and (da.save(fresh()) or json.load(io.open(da.STATE_FILE, encoding="utf-8"))["gen"] == 24))
px[COIN3], px[STK2] = 101.0, 0.0
ev = da.cutover_fresh_book(live)
_mid = json.load(io.open(da.STATE_FILE, encoding="utf-8"))
check("a seat whose price cannot be read makes the cut-over wait, with the old book kept", len(ev) == 1 and _mid["gen"] == 24 and len(_mid["open"]) == 1
      and da.cutover_pending() is True and not [f for f in os.listdir(TMP) if ".gen24_" in f])
px[STK2] = 49.0
ev = da.cutover_fresh_book(live)
bk = da.load()
arch = [f for f in os.listdir(TMP) if ".gen24_" in f]
_ar = json.load(io.open(os.path.join(TMP, arch[0]), encoding="utf-8")) if arch else {}
check("the open seats are closed at the live price with the cut-over reason, and the GEN 24 ledger is archived whole",
      len(ev) == 1 and ev[0][1]["exit"] == 49.0 and "GEN 25 cut-over" in ev[0][1]["reason"] and "$5,000" in ev[0][1]["reason"] and "2026-12-10" in ev[0][1]["reason"]
      and len(arch) == 1 and _ar.get("gen") == 24 and not _ar.get("open") and len(_ar.get("closed") or []) == 4, (ev, arch))
check("the fresh book: GEN 25, $5,000, nothing open, nothing closed, a new start, its own empty curve",
      bk["gen"] == 25 and bk["balance"] == 5000.0 and bk["start"] == 5000.0 and not bk["open"] and not bk["closed"] and not bk["equity_hist"]
      and bk["started_at"] > old["started_at"] and "skip_log" not in bk and bk["from"].endswith(arch[0]))
H = bk.get("history") or []
check("the history is kept: the GEN 23 row it was carrying, then GEN 24's two closes and two cut-over closes, each stamped with its book",
      [h.get("gen") for h in H] == [23, 24, 24, 24, 24] and {k: v for k, v in H[0].items()} == G23[0]
      and [{k: v for k, v in h.items() if k != "gen"} for h in H[1:3]] == G24_CLOSED and all("cut-over" in h["reason"] for h in H[3:]), H)
check("the cut-over runs once", da.cutover_fresh_book(live) == [] and da.cutover_pending() is False and len(da.load()["history"]) == 5)
st = da.load()
da.try_open(st, ranked({"go_revived": [sig(STK, t=at(14))]}), live, now=at(14), list_fn=tr.demo_green)
check("the old book's $2,400 loss does not trip the new book's daily rail: a listed fire seats", len(st["open"]) == 1 and not st.get("skip_log"), st.get("skip_log"))
check("a book with no file starts blank at $5,000", not os.remove(da.STATE_FILE) and da.load()["balance"] == 5000.0 and da.load()["gen"] == 25)

print("7. the worker and the page")
W = io.open(os.path.join(ROOT, "agent_worker.py"), encoding="utf-8").read()
check("the worker hands the list to both demo paths, the seat at the signal and the cycle's pass",
      "def _demo_list(src, symbol, side, ts):" in W and "return tg_roster.demo_green(src, symbol, side, ts)" in W and W.count("list_fn=_demo_list") == 2
      and W.count("light_fn=_demo_light") == 2 and "demo_account.cutover_fresh_book(_live)" in W and W.count("demo_account.cutover_pending()") == 2
      and "for _s21 in demo_account.CLASS_W}" in W)
check("the desk still opens the strong trigger × Kronos seat the demo is fed from", 'shadow_trader.open_from_signal(\n                                "trig_strong_kr", _sig_t, px)' in W.replace("\r\n", "\n"))
A = io.open(os.path.join(ROOT, "app.py"), encoding="utf-8").read()
check("the page says GEN 25, the Telegram list, what is not seated and that the light rule is off",
      "🎮 DEMO $5,000 — GEN 25 · THE TELEGRAM LIST" in A and "GEN 24 · FIVE STREAMS" not in A and "<b>The seats are the Telegram list.</b>" in A
      and "<b>The light rule is off</b>" in A and "the stock dip bell" in A and "🏆 APEX V2, both sides" in A and "the 85% close" in A
      and "roster history (GEN 17 → 24)" in A and "its first forward test" in A)
B = io.open(os.path.join(ROOT, "tg_bells_page.py"), encoding="utf-8").read()
check("the Bells page says the Demo book seats this list", "Since 10 Dec the Demo book seats this list" in B and "the dip bell takes no seat of its own" in B)
D = "\n".join(ln.split("#")[0] for ln in io.open(os.path.join(ROOT, "demo_account.py"), encoding="utf-8").read().splitlines())
_cut = D[D.index("def cutover_fresh_book"):D.index("def cutover_pending")]
check("the engine still never reads the history", D.count('"history"') == _cut.count('"history"') >= 2)
check("the demo engine does not import the Telegram roster: the worker hands it the list", "import tg_roster" not in D)

print(f"\n{PASS} passed, {len(FAIL)} failed")
if FAIL:
    print("FAILED:", FAIL)
    sys.exit(1)
