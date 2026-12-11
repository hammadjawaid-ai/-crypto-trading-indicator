"""Guard: what the Demo page prints about a seat (user 2026-12-11: "on demo trading it should show the emoji with
every opened trade and closed histroy should also mentione dwhat time it got closed after the signal like how much
time it took to hit tp or sl and also add the moji of green red signal into it as welll").
Run: .venv/Scripts/python.exe .demo_view_test.py"""
import ast
import calendar
import io
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.abspath(__file__))
TMP = tempfile.mkdtemp(prefix="demo_view_")
sys.path.insert(0, ROOT)
sys.stdout.reconfigure(encoding="utf-8")
os.environ["WORKER_DB_PATH"] = os.path.join(TMP, "worker.db")
import config                  # noqa: E402
import demo_account as da      # noqa: E402
import demo_view as dv         # noqa: E402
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


STK = sorted(config.BSTOCK_PERP)[0]
COIN = "SOLUSDT"

print("1. the stream's name is its bell's name on the phone")
for src, key in tr.DEMO_GREEN.items():
    check(f"{src} → {tr.demo_name(src)}", tr.demo_name(src) == tr.LIST_NAME[key].replace("*", ""))
check("apex_v2 → 🏆 APEX V2", tr.demo_name("apex_v2") == tr.LIST_NAME["apex_v2_short"].replace("*", "") == dv.name("apex_v2"))
roster = tr.demo_roster()
check("every stream the demo seats has a name with its emoji (none falls back to the raw key)",
      all(tr.demo_name(s) != s and not tr.demo_name(s)[0].isascii() for cls in roster.values() for s in cls), str(roster))
check("a stream with no bell keeps its raw key; nothing raises on None", tr.demo_name("early_lane") == "early_lane" and tr.demo_name(None) == "" and dv.name(None) == "")

print("2. the seat's light is the light and record of its own bell's line")
T22, T10 = at(22), at(10)
ROWS = ([("SHORT", at(22, d=1), +0.5)] * 8 + [("SHORT", at(23, d=2), -1.0)] * 2      # 21–01: 80% / +0.20R (10)
        + [("SHORT", at(10, d=3), -1.0)] * 3 + [("SHORT", at(11, d=3), +0.4)]         # 09–13: 25% / −0.65R (4)
        + [("LONG", at(22, d=4), +0.3)] * 2)
_keep = (tr._own_rows, tr._bell_rows)
tr._own_rows = lambda key, stock, now: list(ROWS)
tr._bell_rows = lambda key, stock, now: list(ROWS)
try:
    l22 = tr.demo_lamp("elite_confirm", COIN, "SHORT", T22, T22)
    check("a windowed bell: the cell of the fire's PKT window", l22 == "🟢 80% / +0.20R (10)", l22)
    check("… and it is the 🕐 line of the bell itself", ("🕐 21–01 PKT · on your list: " + l22) in tr.record_block("elite_confirm", COIN, "SHORT", T22), tr.record_block("elite_confirm", COIN, "SHORT", T22))
    l10 = tr.demo_lamp("elite_confirm", COIN, "SHORT", T10, T10)
    check("another window of the same bell reads its own cell", l10 == "🔴 25% / -0.65R (4, thin)", l10)
    lk = tr.demo_lamp("trig_strong_kr", COIN, "SHORT", T10, T10)
    check("strong trigger × Kronos is a windowed bell since 11 Dec: the seat's light is its own window's cell, the bell's 🕐 line",
          lk == "🔴 25% / -0.65R (4, thin)" and ("🕐 09–13 PKT · on your list: " + lk) in tr.record_block("trig_kr", COIN, "SHORT", T10), (lk, tr.record_block("trig_kr", COIN, "SHORT", T10)))
    check("the side is the seat's side", tr.demo_lamp("elite_confirm", COIN, "LONG", T22, T22) == "🟢 100% / +0.30R (2, thin)", tr.demo_lamp("elite_confirm", COIN, "LONG", T22, T22))
    check("APEX V2 reads the bell of its side; the star's GO reads the star", tr.demo_lamp("apex_v2", COIN, "SHORT", T22, T22).startswith("🟢 80%") and tr.demo_lamp("star_go", COIN, "SHORT", T22, T22).startswith("🟢"))
    check("an empty cell says so", tr.demo_lamp("elite_confirm", COIN, "SHORT", at(14), at(14)) == "⚪ no trade here yet", tr.demo_lamp("elite_confirm", COIN, "SHORT", at(14), at(14)))
    check("no bell, no side or a bad time: nothing is printed, nothing raises", tr.demo_lamp("early_lane", COIN, "SHORT", T22) == "" and tr.demo_lamp("elite_confirm", COIN, None, T22) == "" and tr.demo_lamp("elite_confirm", COIN, "SHORT", "x") == "")
    tr._own_rows = lambda key, stock, now: None
    check("a bell with no record of its own prints nothing", tr.demo_lamp("elite_confirm", COIN, "SHORT", T22, T22) == "")
    tr._own_rows = lambda key, stock, now: (_ for _ in ()).throw(RuntimeError("db"))
    check("a ledger that cannot be read prints nothing", tr.demo_lamp("elite_confirm", COIN, "SHORT", T22, T22) == "")
finally:
    tr._own_rows, tr._bell_rows = _keep

print("3. the engine stamps the seat as it opens and carries the stamp to the close")
px = {}
live = lambda s: px.get(s, 0.0)
CLOCK = [at(22)]
da._clock = lambda: CLOCK[0]


def fresh():
    return {"gen": da.GEN, "balance": 5000.0, "start": 5000.0, "started_at": CLOCK[0], "open": [], "closed": [], "equity_hist": []}


def sig(sym, side="LONG", t=None, entry=100.0):
    lng = side == "LONG"
    px[sym] = entry
    return {"symbol": sym, "base": sym.replace("USDT", ""), "side": side, "entry": entry, "stop": 96.0 if lng else 104.0,
            "tp1": 106.0 if lng else 94.0, "tp2": 110.0 if lng else 90.0, "score": 90.0, "conf": 80.0, "burst": 0.0,
            "fired_at": (CLOCK[0] if t is None else t) - 300}


def opened(pools, t, **kw):
    CLOCK[0] = t
    st = fresh()
    da.try_open(st, da.rank_candidates(pools, {}), live, now=t, list_fn=tr.demo_green, **kw)
    return st


seen = []
LAMP = lambda src, sym, side, ts: seen.append((src, sym, side, ts)) or "🟢 80% / +0.20R (10)"
st = opened({"elite_confirm": [sig(COIN, "SHORT", at(22))]}, at(22), lamp_fn=LAMP)
p = (st["open"] or [{}])[0]
check("a listed fire opens its seat with the light and the signal time", len(st["open"]) == 1 and p.get("lamp") == "🟢 80% / +0.20R (10)" and p.get("sig_at") == at(22) - 300, str({k: p.get(k) for k in ("lamp", "sig_at", "light")}))
check("the light is asked for the seat's stream, name, side and fire time", seen == [("elite_confirm", COIN, "SHORT", at(22) - 300)], str(seen))
check("the list line of GEN 25 is untouched", str(p.get("light")).startswith("📋 "))
rec = da._close_qty(st, p, p["qty"], 95.0, "🎯 closed at 85% of the way to TP1")
check("the close carries both, beside what it always carried", rec.get("lamp") == p["lamp"] and rec.get("sig_at") == p["sig_at"] and rec["opened_at"] == p["opened_at"] and rec["src"] == "elite_confirm" and rec["pnl"] > 0)
st0 = opened({"elite_confirm": [sig(COIN, "SHORT", at(22))]}, at(22))
p0 = st0["open"][0]
check("without a lamp_fn the seat opens the same and holds no light", len(st0["open"]) == 1 and p0.get("lamp") == "" and p0["qty"] == p["qty"] and p0["stop"] == p["stop"] and p0["margin"] == p["margin"])
check("… and its close holds no light key", "lamp" not in da._close_qty(st0, p0, p0["qty"], 104.0, "stop"))
stx = opened({"elite_confirm": [sig(COIN, "SHORT", at(22))]}, at(22), lamp_fn=lambda *a: (_ for _ in ()).throw(RuntimeError("db")))
check("a light that cannot be read never costs the seat", len(stx["open"]) == 1 and stx["open"][0].get("lamp") == "")
stn = opened({"elite_confirm": [sig(COIN, "LONG", at(22))]}, at(22), lamp_fn=LAMP)
check("the light opens nothing: a fire off the list is still refused", stn["open"] == [] and "not on the Telegram list" in str(stn.get("skip_log")), str(stn.get("skip_log")))
old = {"symbol": COIN, "base": "SOL", "side": "LONG", "entry": 100.0, "qty": 1.0, "src": "go_revived", "opened_at": at(10), "fees": 0.0}
check("a seat from before the stamp closes as it always did", set(da._close_qty(fresh(), old, 1.0, 101.0, "stop")) == {"symbol", "base", "side", "entry", "exit", "qty", "pnl", "reason", "src", "opened_at", "closed_at"})

print("4. the page's words about a closed trade")
R = lambda **kw: dict({"opened_at": at(10), "closed_at": at(13, 20), "pnl": 12.5, "reason": "🎯 closed at 85% of the way to TP1", "src": "elite_confirm"}, **kw)
check("took: hours and minutes from the seat's open", dv.took(R()) == "3h 20m", dv.took(R()))
check("took: from the signal when the seat kept it", dv.took(R(sig_at=at(9, 50))) == "3h 30m", dv.took(R(sig_at=at(9, 50))))
check("took: minutes, and days", dv.took(R(closed_at=at(10, 45))) == "45m" and dv.took(R(closed_at=at(14, 0, d=12))) == "1d 4h", dv.took(R(closed_at=at(14, 0, d=12))))
check("took: no times, or a close before the open, prints nothing", dv.took({}) == "" and dv.took(R(closed_at=at(9))) == "" and dv.took(R(opened_at=None)) == "" and dv.took(None) == "")
WHY = {"🎯 closed at 85% of the way to TP1": "TP", "TP1 — banked 100%": "TP", "TP2": "TP", "stop": "SL", "BE stop": "BE",
       "TP1 lock — trailed out above TP1 (ladder)": "trail", "TIME — 48h ladder cut at live (desk law)": "time",
       "GEN 25 cut-over — closed at live, fresh $5,000 book from here (user 2026-12-10)": "closed at live",
       "replaced by elite_star — the later entry on the same name takes the seat": "closed at live", "": "other"}
for why, word in WHY.items():
    check(f"what closed it: {why[:44] or '(empty)'} → {word}", dv.hit(why) == word, dv.hit(why))
E = io.open(os.path.join(ROOT, "demo_account.py"), encoding="utf-8").read()
check("those are the engine's own reason texts", all(w in E for w in ('"BE stop" if p["be_set"] else "stop"', "% of the way to TP1", '"TP1 — banked 100%"', "TP1 lock — trailed out above TP1 (ladder)", "h ladder cut at live (desk law)")))
check("result: the colour is the money after fees, the word is what closed it", dv.result(R()) == "🟢 TP" and dv.result(R(pnl=-40.0, reason="stop")) == "🔴 SL" and dv.result(R(pnl=0.0, reason="BE stop")) == "🔴 BE" and dv.result(R(pnl=-33.1, reason=list(WHY)[7])) == "🔴 closed at live" and dv.result(R(pnl=9.0, reason=list(WHY)[7])) == "🟢 closed at live")
check("the light of a closed trade is its stamp, — when it has none", dv.lamp(R(lamp="🟡 67% / +0.10R (45)")) == "🟡 67% / +0.10R (45)" and dv.lamp(R()) == "—" and dv.lamp(None) == "—")
_k2 = tr.demo_lamp
try:
    tr.demo_lamp = lambda src, sym, side, ts: f"now:{src}:{side}:{ts:.0f}"
    check("an open seat shows its stamp, and reads the cell only when it has none", dv.lamp_now({"lamp": "🟢 80% / +0.20R (10)", "src": "x"}) == "🟢 80% / +0.20R (10)" and dv.lamp_now({"src": "go_revived", "symbol": STK, "side": "LONG", "opened_at": at(14)}) == f"now:go_revived:LONG:{at(14):.0f}" and dv.lamp_now({"src": "go_revived"}) == "")
    tr.demo_lamp = lambda *a: (_ for _ in ()).throw(RuntimeError("db"))
    check("… and a read that fails prints nothing", dv.lamp_now({"src": "go_revived", "symbol": STK, "side": "LONG", "opened_at": at(14)}) == "")
finally:
    tr.demo_lamp = _k2

print("5. the worker hands the light to both demo paths, and the name is nobody's local")
W = io.open(os.path.join(ROOT, "agent_worker.py"), encoding="utf-8").read()
tree = ast.parse(W)
mod_fns = {n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "try_open"]
check("agent_worker._demo_lamp is a module function that reads tg_roster.demo_lamp", "_demo_lamp" in mod_fns and "return tg_roster.demo_lamp(src, symbol, side, ts)" in W)
check("every try_open call hands lamp_fn=_demo_lamp beside the list", len(calls) == 2 and all({k.arg: getattr(k.value, "id", None) for k in c.keywords}.get("lamp_fn") == "_demo_lamp" and {k.arg: getattr(k.value, "id", None) for k in c.keywords}.get("list_fn") == "_demo_list" for c in calls), str(len(calls)))
bad = []
for fn in ast.walk(tree):
    if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
        for n in ast.walk(fn):
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store) and n.id in ("_demo_lamp", "_demo_list", "_demo_light"):
                bad.append((fn.name, n.id, n.lineno))
            if isinstance(n, ast.arg) and n.arg in ("_demo_lamp", "_demo_list", "_demo_light"):
                bad.append((fn.name, n.arg, n.lineno))
check("no function of the worker assigns _demo_lamp / _demo_list / _demo_light (the 9 Dec bug's shape)", bad == [], str(bad))
D = io.open(os.path.join(ROOT, "demo_account.py"), encoding="utf-8").read()
check("the engine still does not import the Telegram roster or the page helper", "import tg_roster" not in D and "import demo_view" not in D)
check("LIST_RULE and LIGHT_RULE are as GEN 25 set them", da.LIST_RULE is True and da.LIGHT_RULE is False and da.GEN == 25)

print("6. the page")
A = io.open(os.path.join(ROOT, "app.py"), encoding="utf-8").read()
i0 = A.index('if active_section == "🎮 Demo Trading":'); i1 = A.index("# 💎 Best Trade Zone — ONE consolidated")
P = A[i0:i1]
check("the page loads the helper and still draws without it", "import demo_view as _dv" in P and "_dv = None" in P and P.count("if _dv is not None:") == 2)
check("an open seat prints its bell's name and its list light", "_nm9 = _dv.name(_p.get(\"src\")) if _dv else \"\"" in P and "{_nm9}</span>" in P and "_lm9 = _dv.lamp_now(_p) if _dv else \"\"" in P and "' · list light ' + _lm9 if _lm9 else ''" in P)
check("… and keeps what it printed before", all(w in P for w in ("· src ", "notional", "TP1 banked, stop @ BE", "str(_p.get('light'))", "⭐➕ added $")))
check("closed trades: result · stream · took · list light at open", '_ccols = ["when", "result", "base", "side", "stream", "took", "list light at open", "reason",' in P and '"entry", "exit", "pnl"]' in P)
check("earlier books: result · stream · took, beside the book", '_hcols = ["when", "book", "result", "base", "side", "stream", "took", "reason", "entry", "exit",' in P)
check("each table falls back to its old columns", P.count('["when", "base", "side", "src", "reason", "entry", "exit", "pnl"]') == 2 and P.count('["when", "book", "base", "side", "src", "reason", "entry", "exit", "pnl"]') == 2)
check("the words under the tables say what each mark is", "🟢 closed in profit · 🔴 closed at a loss" in P and "a seat opened before this was added shows —" in P and "these books did not keep the signal time" in P)
import pandas as pd            # noqa: E402
rows = [R(base="SOL", side="SHORT", entry=100.0, exit=95.0, lamp="🟢 80% / +0.20R (10)", sig_at=at(9, 50)), R(base="NEAR", side="LONG", entry=2.0, exit=1.9, pnl=-40.0, reason="stop", src="go_revived")]
df = pd.DataFrame(rows[::-1])
df["when"] = pd.to_datetime(df["closed_at"], unit="s").dt.strftime("%m-%d %H:%M")
df["result"] = [dv.result(t) for t in rows[::-1]]; df["stream"] = [dv.name(t.get("src")) for t in rows[::-1]]
df["took"] = [dv.took(t) for t in rows[::-1]]; df["list light at open"] = [dv.lamp(t) for t in rows[::-1]]
out = df[["when", "result", "base", "side", "stream", "took", "list light at open", "reason", "entry", "exit", "pnl"]].values.tolist()
check("the table of a book with a stamped and an unstamped close", out[0][1:7] == ["🔴 SL", "NEAR", "LONG", "💎⚡ Conviction revival", "3h 20m", "—"] and out[1][1:7] == ["🟢 TP", "SOL", "SHORT", "💎✅ Confirmed entry", "3h 30m", "🟢 80% / +0.20R (10)"], str(out))

print(f"\n{PASS} passed, {len(FAIL)} failed")
for f in FAIL:
    print("FAIL:", f)
sys.exit(1 if FAIL else 0)
