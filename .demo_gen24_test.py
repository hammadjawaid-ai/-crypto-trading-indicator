"""Guard — 🎮 DEMO GEN 24 (user 2026-12-01: "keep the history as it is · reset the balance to 5000 again and we are
going to have following streams only now · 1. Stocks, conviction revival · 2. Stocks strong triggers · 3. Stock elite
star · 4. Coins second leg x prime · 5. Coins Strong trigger x prime · Rest the timing methids remain what we have
today" · "close the ones that are open right now"): the five streams and his order, what left the demo, PRIME × strong
trigger wired end to end (feed, light, 85% close), the cut-over (open seats closed at the live price, the old ledger
archived, a fresh $5,000 book that carries the earlier closed trades as history the engine never reads), and the page.
No network, no Telegram. Run: .venv/Scripts/python.exe .demo_gen24_test.py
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
TMP = tempfile.mkdtemp(prefix="demogen24_")
os.environ["WORKER_DB_PATH"] = os.path.join(TMP, "worker.db")
import config                  # noqa: E402
import demo_account as da      # noqa: E402
import shadow_trader as sh     # noqa: E402
import tg_roster as tr         # noqa: E402
import worker_store as ws      # noqa: E402

da.STATE_FILE = os.path.join(TMP, "demo.json")
# 🎮 GEN 25 (2026-12-10) made the Telegram list the demo's gate, widened the rosters to every listed bell and switched
# the light rule off; .demo_gen25_test.py guards that. This guard keeps exercising the GEN 24 MECHANISMS (the five
# streams' ranking, the light rule, the cut-over that keeps the history) on the GEN 24 constants, pinned here.
da.ROSTER = {"coin": ("leg2_prime", "prime_trig"), "stock": ("go_revived", "trig_strong", "elite_star")}
da.CLASS_W = {"go_revived": 110, "trig_strong": 109, "elite_star": 108, "leg2_prime": 107, "prime_trig": 106, "star_go": 100}
sh.DEMO_FEED_COIN = {"leg2_prime", "prime_trig"}
sh.DEMO_FEED_STOCK = {"elite_star", "go_revived", "trig_strong"}
da.LIGHT_RULE = True
da.SIDE_ONLY = {"apex_v2": "SHORT"}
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


NOW = at(2026, 12, 2, 10)                        # 10:00 PKT, the 09–13 window
STK, STK2 = sorted(config.BSTOCK_PERP)[0], sorted(config.BSTOCK_PERP)[1]
COIN, COIN2, COIN3 = "SOLUSDT", "NEARUSDT", "WLDUSDT"
px = {}
live = lambda s: px.get(s, 0.0)
GREEN = lambda src, sym, side, ts: ("🟢", "09–13 PKT 80% (5, thin)")
RED = lambda src, sym, side, ts: ("🔴", "09–13 PKT 40% (10)")
da._clock = lambda: NOW


def fresh():
    return {"gen": da.GEN, "balance": 5000.0, "start": 5000.0, "started_at": NOW, "open": [], "closed": [], "equity_hist": []}


def sig(sym=COIN, side="LONG", entry=100.0, stop=None, tp1=None, **kw):
    lng = side == "LONG"
    d = {"symbol": sym, "base": sym.replace("USDT", ""), "side": side, "entry": entry,
         "stop": stop if stop is not None else (96.0 if lng else 104.0),
         "tp1": tp1 if tp1 is not None else (106.0 if lng else 94.0), "tp2": 110.0 if lng else 90.0,
         "score": 90.0, "conf": 80.0, "burst": 0.0, "fired_at": NOW - 5}
    d.update(kw)
    px.setdefault(sym, entry)
    return d


def ranked(pools):
    return da.rank_candidates(pools, {})


def opened(pools, light=GREEN, st=None, now=NOW):
    st = fresh() if st is None else st
    da.try_open(st, ranked(pools), live, now=now, light_fn=light)
    return st


print("1. the book and the five streams")
check("a fresh $5,000 book, coins and stocks (GEN 25 today; the GEN 24 roster is pinned above)", da.GEN == 25 and da.START_BAL == 5000.0 and da.STOCKS_ONLY is False)
check("stocks, in his order: conviction revival · strong trigger · elite star", da.ROSTER["stock"] == ("go_revived", "trig_strong", "elite_star"))
check("coins, in his order: second leg × PRIME · PRIME × strong trigger", da.ROSTER["coin"] == ("leg2_prime", "prime_trig"))
_seat = [s for s in da.CLASS_W if s not in da.ADD_ONLY]
check("the ladder is exactly the five, in his order, plus the star's GO as an add-only fire",
      sorted(_seat, key=lambda s: -da.CLASS_W[s]) == ["go_revived", "trig_strong", "elite_star", "leg2_prime", "prime_trig"]
      and set(da.CLASS_W) - set(_seat) == {"star_go"} and da.STREAM_OFF == set(), da.CLASS_W)
check("the timing methods are as they were: the light rule on, no clock book, the 8x seat on a wide stop, the 85% close",
      da.LIGHT_RULE is True and da.NO_ENTRY_WINDOWS == set() and da.WINDOW_PICK == set() and da.WINDOW_LEV == {} and da.WIDE_STOP_PCT == 0.078
      and da.WIDE_STOP_LEV == 8.0 and da.NEAR_TP_TOUCH == 0.85 and da.REENTRY_ON is False)
_all5 = {"go_revived", "trig_strong", "elite_star", "leg2_prime", "prime_trig"}
check("every one of the five closes at 85% of the way to TP1 and has a 10x seat and a light",
      _all5 <= da.NEAR_TP_TOUCH_SRC and _all5 <= da.NEAR_TP_SRC and _all5 <= da.SMART_EXIT_SKIP and all(da.lev_for(s) == 10.0 for s in _all5)
      and all(s in tr.DEMO_BELL and tr.DEMO_BELL[s] in tr.BELL_TIER for s in _all5) and tr.DEMO_BELL["prime_trig"] == "prime_trig" and "star_go" in tr.DEMO_BELL)
check("the star's GO still adds to a star seat (the one add left on this roster)", da.ADD_MAP.get("elite_star") == {"star_go"} and da.ADD_ONLY == {"star_go"})

print("2. who takes a seat")
for s in ("go_revived", "trig_strong", "elite_star"):
    check(f"stock {s}: seats on a stock, not on a coin", len(ranked({s: [sig(STK)]})) == 1 and ranked({s: [sig(COIN, gate='pass')]}) == [])
for s in ("leg2_prime", "prime_trig"):
    check(f"coin {s}: seats on a coin, not on a stock", len(ranked({s: [sig(COIN)]})) == 1 and ranked({s: [sig(STK)]}) == [])
check("off the demo: the coin star (even gate-passed), coin confirmed entry, coin conviction revival, APEX V2 shorts, star × take-now",
      ranked({"elite_star": [sig(COIN, gate="pass")]}) == [] and ranked({"elite_confirm": [sig(COIN)], "go_revived": [sig(COIN2)]}) == []
      and ranked({"apex_v2": [sig(COIN, side="SHORT")], "star_takenow": [sig(COIN2)]}) == [] and ranked({"elite_confirm": [sig(STK)]}) == [])
check("a star's revival still opens no seat; a conviction revival on a stock does", ranked({"go_revived": [sig(STK, star=True)]}) == []
      and len(ranked({"go_revived": [sig(STK, star=False)]})) == 1)
check("a stream that is on neither roster takes no seat", ranked({"elite_conv": [sig(STK)], "apex_v2_gated": [sig(COIN)], "star_prime": [sig(COIN2)]}) == [])
_o = ranked({"prime_trig": [sig(COIN)], "elite_star": [sig(STK)], "leg2_prime": [sig(COIN2)], "trig_strong": [sig(STK2)],
             "go_revived": [sig(sorted(config.BSTOCK_PERP)[2])]})
check("offered together, the seats are filled in his order", [c["src"] for c in _o] == ["go_revived", "trig_strong", "elite_star", "leg2_prime", "prime_trig"], [c["src"] for c in _o])

print("3. PRIME × strong trigger on the demo")
st = opened({"prime_trig": [sig(COIN)]})
check("🟢 opens a full seat at 10x and the seat remembers its light", len(st["open"]) == 1 and st["open"][0]["src"] == "prime_trig" and st["open"][0]["lev"] == 10.0
      and st["open"][0]["size"] == "full" and str(st["open"][0].get("light")).startswith("🟢"), st.get("skip_log"))
st = opened({"prime_trig": [sig(COIN)]}, RED)
check("🔴 opens nothing and says why", not st["open"] and "🔴 window" in st["skip_log"][0]["why"], st.get("skip_log"))
st = opened({"prime_trig": [sig(COIN, stop=91.5)]})
check("a stop 8.5% away opens at 8x on the same margin", len(st["open"]) == 1 and st["open"][0]["lev"] == 8.0, st["open"])
st = opened({"prime_trig": [sig(COIN)]})
px[COIN] = 105.2                                 # 85% of the way from 100 to 106 is 105.1
ev = da.manage(st, live, lambda *_a: None)
check("the seat closes in full at 85% of the way to TP1, booked at the level", not st["open"] and len(st["closed"]) == 1
      and abs(st["closed"][0]["exit"] - 105.1) < 1e-6 and "85% of the way to TP1" in st["closed"][0]["reason"], st["closed"])
px[COIN] = 100.0
con = ws._open()
T10 = at(2026, 11, 25, 10)
for tier, sym, side, o, r in [*[("prime_trig", COIN, "LONG", T10 + i * 600, 0.5 if i < 4 else -1.0) for i in range(5)],        # 4 of 5 → 🟢
                              *[("prime_trig", COIN2, "SHORT", T10 + i * 600, 0.3 if i < 1 else -1.0) for i in range(3)],      # 1 of 3 → 🔴
                              ("tok:prime_trig", STK, "LONG", T10, -1.0), ("prime_trig", COIN, "LONG", at(2026, 11, 10, 10), -1.0)]:
    con.execute("INSERT INTO shadow_trades (tier, symbol, side, entry, stop, opened_at, status, closed_at, pnl_r) VALUES (?,?,?,?,?,?,?,?,?)",
                (tier, sym, side, 100.0, 96.0, o, "CLOSED", o + 3600, r))
con.commit()
con.close()
tr._BELL_CACHE.clear()
check("its light is the bell's own cell: coin seats of this side since the stop change, in the fire's window",
      tr.demo_light("prime_trig", COIN, "LONG", NOW, NOW) == ("🟢", "09–13 PKT longs 80% (5, thin)")
      and tr.demo_light("prime_trig", COIN, "SHORT", NOW, NOW) == ("🔴", "09–13 PKT shorts 33% (3, thin)")
      and tr.demo_light("prime_trig", COIN, "LONG", at(2026, 12, 2, 18), NOW)[0] == "⚪", tr.demo_light("prime_trig", COIN, "LONG", NOW, NOW))
st = opened({"prime_trig": [sig(COIN2, side="SHORT")]}, tr.demo_light)
check("end to end on the desk's rows: the short in a 🔴 window opens nothing, the long opens", not st["open"]
      and len(opened({"prime_trig": [sig(COIN)]}, tr.demo_light)["open"]) == 1, st.get("skip_log"))

print("4. the desk feed")
calls = []
_keep_store, _keep_hook = sh.store, sh.DEMO_HOOK
sh.store = types.SimpleNamespace(MIN_RISK_FRAC=0.003, desk_tier=lambda tier, sym: ("tok:" + tier) if sym in config.TOKENIZED_STOCKS else tier,
                                 shadow_has_open=lambda tier, sym: False, shadow_open=lambda *a, **k: None)
sh.DEMO_HOOK = lambda feed: calls.append(dict(feed))
del sh.DEMO_FEED[:]
base = {"side": "LONG", "stop": 96.0, "tp1": 106.0, "tp2": 110.0, "score": 91}
for tier in ("elite_star", "elite_confirm", "go_revived", "apex_v2", "star_takenow", "leg2_prime", "trig_strong", "elite_conv", "apex_v2_gated", "prime_trig"):
    sh.open_from_signal(tier, dict(base, symbol=COIN, gate="pass"), 100.0)
    sh.open_from_signal(tier, dict(base, symbol=STK), 100.0)
got = sorted((c["symbol"] == STK, c["src"]) for c in calls)
check("the desk offers the demo coin seats of the two coin streams and stock seats of the three stock streams, nothing else",
      got == sorted([(False, "leg2_prime"), (False, "prime_trig"), (True, "elite_star"), (True, "go_revived"), (True, "trig_strong")])
      and sh.DEMO_FEED_COIN == set(da.ROSTER["coin"]) and sh.DEMO_FEED_STOCK == set(da.ROSTER["stock"]), got)
sh.store, sh.DEMO_HOOK = _keep_store, _keep_hook

print("5. the cut-over: open seats closed, the old ledger archived, a fresh $5,000 book with the history kept")
OLD_CLOSED = [{"symbol": STK, "base": "X", "side": "SHORT", "entry": 440.0, "exit": 431.0, "qty": 4.5, "pnl": 42.57, "reason": "🎯 closed at 85% of the way to TP1",
               "src": "go_revived", "opened_at": NOW - 86400, "closed_at": NOW - 80000},
              {"symbol": COIN, "base": "SOL", "side": "LONG", "entry": 100.0, "exit": 92.0, "qty": 25.0, "pnl": -2400.0, "reason": "stop",
               "src": "elite_star", "opened_at": NOW - 7200, "closed_at": NOW - 600}]            # a large loss minutes before the reset
OLD_OPEN = [dict(sig(COIN2, entry=100.0), qty=25.0, notional=2500.0, lev=10.0, margin=250.0, src="elite_confirm", opened_at=NOW - 3600, fees=1.4, adds=[]),
            dict(sig(STK2, side="SHORT", entry=50.0, stop=52.0, tp1=47.0), qty=50.0, notional=2500.0, lev=10.0, margin=250.0, src="elite_star", opened_at=NOW - 1800, fees=1.4, adds=[])]
old = {"gen": 23, "balance": 4871.06, "start": 5000.0, "started_at": NOW - 7 * 86400, "open": OLD_OPEN, "closed": list(OLD_CLOSED),
       "equity_hist": [[NOW - 60, 4459.05]], "skip_log": [{"ts": NOW, "why": "x"}]}
io.open(da.STATE_FILE, "w", encoding="utf-8").write(json.dumps(old))
check("the old book is seen as pending", da.cutover_pending() is True and da.load()["closed"] == [])
px[COIN2], px[STK2] = 101.0, 0.0                 # the stock seat's price cannot be read yet
ev = da.cutover_fresh_book(live)
_mid = json.load(io.open(da.STATE_FILE, encoding="utf-8"))
check("a seat whose price cannot be read makes the whole cut-over wait: the readable seat is closed into the OLD book, nothing is archived, the book is still GEN 23",
      len(ev) == 1 and ev[0][1]["symbol"] == COIN2 and _mid["gen"] == 23 and len(_mid["open"]) == 1 and len(_mid["closed"]) == 3
      and da.cutover_pending() is True and not [f for f in os.listdir(TMP) if ".gen23_" in f], (ev, _mid.get("gen")))
da.save(fresh())
check("… and a save of the new generation in that state leaves the old book alone", json.load(io.open(da.STATE_FILE, encoding="utf-8"))["gen"] == 23)
px[STK2] = 49.0
ev = da.cutover_fresh_book(live)
bk = da.load()
arch = [f for f in os.listdir(TMP) if ".gen23_" in f]
_ar = json.load(io.open(os.path.join(TMP, arch[0]), encoding="utf-8")) if arch else {}
check("every open seat is closed at the live price with the cut-over reason, and the GEN 23 ledger is archived whole",
      len(ev) == 1 and ev[0][1]["symbol"] == STK2 and ev[0][1]["exit"] == 49.0 and f"GEN {da.GEN} cut-over" in ev[0][1]["reason"] and "$5,000" in ev[0][1]["reason"]
      and len(arch) == 1 and _ar.get("gen") == 23 and not _ar.get("open") and len(_ar.get("closed") or []) == 4, (ev, arch))
check("the fresh book: this generation, $5,000, nothing open, nothing closed, a new start time, its own empty curve",
      bk["gen"] == da.GEN and bk["balance"] == 5000.0 and bk["start"] == 5000.0 and not bk["open"] and not bk["closed"] and not bk["equity_hist"]
      and bk["started_at"] > old["started_at"] and bk["cutover_closed"] == 1 and "skip_log" not in bk and bk["from"].endswith(arch[0]))
H = bk.get("history") or []
check("the history is kept as it was: the two earlier closes and the two cut-over closes, every row stamped GEN 23, nothing altered",
      len(H) == 4 and all(h.get("gen") == 23 for h in H) and [{k: v for k, v in h.items() if k != "gen"} for h in H[:2]] == OLD_CLOSED
      and {h["symbol"] for h in H[2:]} == {COIN2, STK2} and all("cut-over" in h["reason"] for h in H[2:]), H)
check("the cut-over runs once, and nothing is pending after it", da.cutover_fresh_book(live) == [] and da.cutover_pending() is False and len(da.load()["history"]) == 4)
st = da.load()
da.try_open(st, ranked({"go_revived": [sig(STK)]}), live, now=NOW, light_fn=GREEN)
check("the history funds nothing and blocks nothing: the $2,400 loss booked minutes before the reset does not trip the new book's daily rail",
      len(st["open"]) == 1 and st["open"][0]["src"] == "go_revived" and not st.get("skip_log") and da.window_new_seats(bk, NOW) == 0, st.get("skip_log"))
da.save(st)
bk2 = da.load()
check("the book saves as always after the cut-over and keeps carrying the history", len(bk2["open"]) == 1 and len(bk2["history"]) == 4 and bk2["balance"] < 5000.0)
# the next reset, whenever it comes, keeps both layers
_next = dict(bk2, gen=23.5, open=[], closed=[dict(OLD_CLOSED[0], pnl=7.0)])
io.open(da.STATE_FILE, "w", encoding="utf-8").write(json.dumps(_next))
da.cutover_fresh_book(live)
H2 = da.load().get("history") or []
check("a later reset adds that book's closes after the history it was carrying", len(H2) == 5 and [h["gen"] for h in H2] == [23, 23, 23, 23, 23.5] and H2[-1]["pnl"] == 7.0, H2)
check("a book with no file starts blank, with no history", not os.remove(da.STATE_FILE) and da.load().get("history") is None and da.load()["balance"] == 5000.0)

print("6. the worker and the page")
W = io.open(os.path.join(ROOT, "agent_worker.py"), encoding="utf-8").read()
check("the worker runs the cut-over first, fills the pools from the ladder and hands the light to both paths",
      "demo_account.cutover_fresh_book(_live)" in W and "for _s21 in demo_account.CLASS_W}" in W and W.count("light_fn=_demo_light") == 2
      and 'shadow_trader.open_from_signal("prime_trig", _sig_pt, _px_pt)' in W and W.count("demo_account.cutover_pending()") == 2)
A = io.open(os.path.join(ROOT, "app.py"), encoding="utf-8").read()
check("the page keeps GEN 24 in its roster history (the header is GEN 25's now)",
      "GEN 24 (1 → 10 Dec): five streams on the light rule" in A and "GEN 23 · COINS + STOCKS" not in A and "the 85% close" in A
      and "roster history (GEN 17 → 24)" in A)
i_h = A.index("📜 Earlier trades (before this reset)")
check("the page lists the earlier trades under the new book's own, from the history the cut-over carried, and counts them in nothing",
      '_dz.get("history")' in A[i_h - 400:i_h] and A.index("#### 📋 Closed trades") < i_h and '"book"' in A[i_h:i_h + 900]
      and "history" not in A[A.index('_closedp = _dz.get("closed") or []'):A.index("#### 📋 Closed trades")].replace("roster history", ""))
D = "\n".join(ln.split("#")[0] for ln in io.open(os.path.join(ROOT, "demo_account.py"), encoding="utf-8").read().splitlines())      # code, comments cut
_cut = D[D.index("def cutover_fresh_book"):D.index("def cutover_pending")]
check("the engine never reads the history: the only code that names it is the cut-over that carries it", D.count('"history"') == _cut.count('"history"') >= 2,
      (D.count('"history"'), _cut.count('"history"')))

print(f"\n{PASS} passed, {len(FAIL)} failed")
if FAIL:
    print("FAILED:", FAIL)
    sys.exit(1)
