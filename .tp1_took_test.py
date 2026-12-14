"""Guard: the ⏱ line under the 🏦 TP1 HIT ping (user 2026-12-14: "for tp hit on telegram also mention what time it
took to reach the tp that will be great. deploy that only").
Run: .venv/Scripts/python.exe .tp1_took_test.py"""
import ast
import calendar
import io
import os
import re
import sys
import tempfile

ROOT = os.path.dirname(os.path.abspath(__file__))
TMP = tempfile.mkdtemp(prefix="tp1_took_")
sys.path.insert(0, ROOT)
sys.stdout.reconfigure(encoding="utf-8")
os.environ["WORKER_DB_PATH"] = os.path.join(TMP, "worker.db")
import pandas as pd            # noqa: E402
import demo_view as dv         # noqa: E402
import tg_roster as tr         # noqa: E402
import agent_worker as aw      # noqa: E402

PASS, FAIL = 0, []
W = io.open(os.path.join(ROOT, "agent_worker.py"), encoding="utf-8").read()


def check(name, cond, detail=""):
    global PASS
    if cond:
        PASS += 1
        print("  ✅", name)
    else:
        FAIL.append(name)
        print("  ❌", name, detail)


def at(h_pkt, m=0, d=14):
    return float(calendar.timegm((2026, 12, d, 0, 0, 0))) + (h_pkt - 5) * 3600 + m * 60


# ── 1. the words ──
print("1. the words")
check("the span reads as the Demo page's 'took' column, minute by minute for five days",
      all(tr.took_span(s) == dv._span(s) for s in range(0, 5 * 86400, 60)) and tr.took_span(59) == "0m"
      and tr.took_span(12000) == "3h 20m" and tr.took_span(187200) == "2d 4h")
check("a placed print: 'took 3h 20m to reach TP1 · signal 13:01 PKT'",
      tr.ping_took(at(13, 1), at(16, 21)) == "\n⏱ took 3h 20m to reach TP1 · signal 13:01 PKT", tr.ping_took(at(13, 1), at(16, 21)))
check("minutes only, and days", tr.ping_took(at(13, 1), at(13, 6)) == "\n⏱ took 5m to reach TP1 · signal 13:01 PKT"
      and tr.ping_took(at(23, 30, 12), at(3, 40, 14)) == "\n⏱ took 1d 4h to reach TP1 · signal 23:30 PKT")
check("a print that could not be placed says 'under'",
      tr.ping_took(at(13, 1), at(16, 21), False) == "\n⏱ took under 3h 20m to reach TP1 · signal 13:01 PKT")
check("less than a minute never prints '0m'", tr.ping_took(at(13, 1), at(13, 1) + 40) == "\n⏱ took under 1m to reach TP1 · signal 13:01 PKT"
      and tr.ping_took(at(13, 1), at(13, 1) + 40, False) == "\n⏱ took under 1m to reach TP1 · signal 13:01 PKT")
check("no span, no line: the same time, a hit before the bell, no bell time, text, None",
      tr.ping_took(at(13), at(13)) == "" and tr.ping_took(at(13), at(12)) == "" and tr.ping_took(0, at(12)) == ""
      and tr.ping_took("x", at(12)) == "" and tr.ping_took(None, None) == "" and tr.ping_took(at(13), float("nan")) == "")
check("the line carries nothing Telegram's markdown reads", not re.search(r"[*_`\[\]]", tr.ping_took(at(13, 1), at(16, 21))))

# ── 2. where TP1 first printed ──
print("2. where TP1 first printed (5m candles)")
CALLS = []


def frame(t_first, highs, lows):
    idx = pd.to_datetime([t_first + 300 * i for i in range(len(highs))], unit="s")
    return pd.DataFrame({"high": highs, "low": lows}, index=idx)


def feed(df=None, exc=None):
    def _get(symbol, interval, limit=0, **kw):
        CALLS.append((symbol, interval, int(limit)))
        if exc:
            raise exc
        return df.copy()
    aw.binance_client.get_klines = _get


_real = aw.binance_client.get_klines
BELL = at(13, 1)                         # 13:01 PKT: inside the 13:00 candle
T0 = at(12, 50)                          # the frame starts two candles before the bell's
try:
    #          12:50 12:55 13:00 13:05 13:10 13:15 13:20
    hi = [100, 100, 106, 101, 102, 105.2, 107]
    lo = [99, 99, 99, 99, 99, 99, 99]
    feed(frame(T0, hi, lo))
    CALLS.clear()
    hit, ok = aw._tp1_touch("SOLUSDT", True, 105.0, BELL, now=at(13, 31))
    check("long: the first candle that opened after the bell and reached TP1, at its close (13:20)", ok and hit == at(13, 20), (hit, ok))
    check("the bell's own candle is not counted (it reached TP1, perhaps before the bell)", hit != at(13, 5))
    check("it asks for 5m candles back to the bell", CALLS == [("SOLUSDT", "5m", 12)], CALLS)
    check("the ping would read 'took 19m'", tr.ping_took(BELL, hit, ok) == "\n⏱ took 19m to reach TP1 · signal 13:01 PKT", tr.ping_took(BELL, hit, ok))
    feed(frame(T0, [100] * 7, [99, 99, 90, 98, 97, 94.9, 93]))
    hit, ok = aw._tp1_touch("SOLUSDT", False, 95.0, BELL, now=at(13, 31))
    check("short: the first low at or under TP1", ok and hit == at(13, 20), (hit, ok))
    feed(frame(T0, hi, lo))
    hit, ok = aw._tp1_touch("SOLUSDT", True, 105.0, BELL, now=at(13, 17))
    check("a print in the forming candle is never later than now", ok and hit == at(13, 17), (hit, ok))
    feed(frame(at(13, 10), [102, 105.2, 107], [99, 99, 99]))
    hit, ok = aw._tp1_touch("SOLUSDT", True, 105.0, BELL, now=at(13, 31))
    check("a frame that does not reach back to the bell gives a ceiling ('under')", (not ok) and hit == at(13, 20), (hit, ok))
    feed(frame(T0, [100] * 7, lo))
    hit, ok = aw._tp1_touch("SOLUSDT", True, 105.0, BELL, now=at(13, 31))
    check("no 5m candle printed TP1: the ping's own time, as a ceiling", (not ok) and hit == at(13, 31), (hit, ok))
    feed(exc=RuntimeError("451"))
    hit, ok = aw._tp1_touch("SOLUSDT", True, 105.0, BELL, now=at(13, 31))
    check("a failed fetch never raises: the ping's own time, as a ceiling", (not ok) and hit == at(13, 31), (hit, ok))
    feed(frame(T0, [100] * 2, [99] * 2).iloc[0:0])
    hit, ok = aw._tp1_touch("SOLUSDT", True, 105.0, BELL, now=at(13, 31))
    check("an empty frame", (not ok) and hit == at(13, 31), (hit, ok))
    CALLS.clear()
    feed(frame(T0, hi, lo))
    hit, ok = aw._tp1_touch("SOLUSDT", True, 105.0, at(13, 1, 9), now=at(13, 31, 14))
    check("a bell older than one fetch can cover is a ceiling, with no fetch", (not ok) and hit == at(13, 31, 14) and CALLS == [], (hit, ok, CALLS))
    hit, ok = aw._tp1_touch("SOLUSDT", True, 0.0, BELL, now=at(13, 31))
    hit2, ok2 = aw._tp1_touch("SOLUSDT", True, 105.0, 0.0, now=at(13, 31))
    hit3, ok3 = aw._tp1_touch("SOLUSDT", True, "x", None, now=at(13, 31))
    check("no TP1, no bell time, bad values: a ceiling, no fetch, no error",
          (hit, ok, hit2, ok2, hit3, ok3) == (at(13, 31), False, at(13, 31), False, at(13, 31), False) and CALLS == [])
    # a 47-hour-old bell: one fetch, under the exchange's 1000-candle cap
    CALLS.clear()
    feed(frame(T0, hi, lo))
    aw._tp1_touch("SOLUSDT", True, 105.0, at(13, 31) - 47 * 3600, now=at(13, 31))
    check("a 47-hour-old bell fits one fetch (under 1000 candles)", len(CALLS) == 1 and 560 < CALLS[0][2] <= 1000, CALLS)
finally:
    aw.binance_client.get_klines = _real

# ── 3. the ping in the worker ──
print("3. the ping in the worker")
m = re.search(r"ok, _ = tg\.send\(\s*\n(\s*f\"🏦 \*\{_rg_b2\}.*?)\n\s*\+ tg_roster\.ping_stamp\(_rg_src, _rg_sym, _rg_side, _rg_ts\)\)", W, re.S)
check("the send site is found, and still ends with the bell's own record block", bool(m))
SAMPLE = ""
if m:
    env = {"_rg_b2": "SNXXB", "_rg_side": "SHORT", "_rg_tp1": 14.2459, "_rg_ent": 14.61, "_rg_stp": 14.93,
           "_rg_from": "💥🔮 STRONG TRIGGER × KRONOS fired 13:01 PKT", "_rg_src": "trig_kr", "tg_roster": tr,
           "TP1_STREAMS": {}, "_rg_took": tr.ping_took(at(13, 1), at(16, 21))}
    SAMPLE = eval("(" + m.group(1) + ")", env)
    L = SAMPLE.split("\n")
    check("the message: header, ⏱ line, from: line, plan line, in that order",
          len(L) == 4 and L[0] == "🏦 *SNXXB SHORT · TP1 HIT `14.2459` · BANK 100%*"
          and L[1] == "⏱ took 3h 20m to reach TP1 · signal 13:01 PKT"
          and L[2] == "from: 💥🔮 STRONG TRIGGER × KRONOS fired 13:01 PKT"
          and L[3] == "fire entry `14.61` · SL `14.93` · TP1 `14.2459`", L)
    env["_rg_took"] = ""
    check("with no span the message is the ping as it was before, to the character",
          eval("(" + m.group(1) + ")", env) == "🏦 *SNXXB SHORT · TP1 HIT `14.2459` · BANK 100%*\n"
          "from: 💥🔮 STRONG TRIGGER × KRONOS fired 13:01 PKT\nfire entry `14.61` · SL `14.93` · TP1 `14.2459`")
check("the worker reads the print for THIS bell and side, and hands the line to the header",
      "_rg_hit_at, _rg_hit_ok = _tp1_touch(_rg_sym, _rg_long, _rg_tp1, _rg_ts)" in W
      and "_rg_took = tg_roster.ping_took(_rg_ts, _rg_hit_at, _rg_hit_ok)" in W
      and W.count("{_rg_took}") == 1 and W.index('_rg_took = ""') < W.index("_rg_hit_at, _rg_hit_ok =") < W.index("{_rg_took}"))
check("a failure of the read is caught at the send site (the ping still goes)",
      re.search(r"_rg_took = \"\"\s*\n\s*try:\s*\n.*?_tp1_touch\(.*?\n.*?ping_took\(.*?\n\s*except Exception as _rg_took_exc:", W, re.S) is not None)
tree = ast.parse(W)
top = {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}
bad = []
for fn in ast.walk(tree):
    if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
        for n in ast.walk(fn):
            names = []
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
                names = [n.id]
            elif isinstance(n, ast.ExceptHandler) and n.name:
                names = [n.name]
            elif isinstance(n, ast.arg):
                names = [n.arg]
            bad += [(fn.name, x) for x in names if x in ("_tp1_touch", "tg_roster", "binance_client")]
check("_tp1_touch is a module function and no function assigns its name (the 9 Dec bug's shape)", "_tp1_touch" in top and not bad, bad)
check("the 1h watch that decides the ping is as it was (the ⏱ line decides nothing)",
      'binance_client.get_klines(_rg_sym, "1h",' in W and "if _rg_banked:" in W and "TG_NEAR90 = False" in W
      and 'f"tp1hit:{_rg_sym}:{_rg_side}:{_rg_tp1:g}"' in W)

print("\nthe ping as the phone gets it:\n" + SAMPLE + "\n🕐 (the bell's own record lines follow, as before)")
print(f"\n{PASS} passed, {len(FAIL)} failed")
for f in FAIL:
    print("FAIL:", f)
sys.exit(1 if FAIL else 0)
