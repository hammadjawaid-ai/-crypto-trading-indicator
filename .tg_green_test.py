"""Guard — 🟢 THE GREEN LIST (user 2026-12-09: "We will only go with the ones now that are in green light … We have
to set the benchmark of being green 75% and above … remove what we have right now as signal stream buzz we only have
the green trading ones", then the list by class, side and PKT window; "Dip entry bells for both long and short as per
the green signals only"; "We should have second leg x prime stream overall"; "keep the information buzz a little
more precise there are too many green red yellow"). The list itself, the gate at every send site, the dip bell's
live rule, the one-block record on a bell and on the TP1 ping, the new stock strong trigger bell, the switches.
No network, no Telegram. Run: .venv\\Scripts\\python.exe .tg_green_test.py
"""
import calendar
import io
import os
import re
import sys
import tempfile
import types

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
TMP = tempfile.mkdtemp(prefix="tggreen_")
os.environ["WORKER_DB_PATH"] = os.path.join(TMP, "worker.db")
import config               # noqa: E402
import tg_cells as tc       # noqa: E402
import tg_roster as tr      # noqa: E402
import tg_switches as ts    # noqa: E402
import worker_store as ws   # noqa: E402
import agent_worker as aw   # noqa: E402

PASS, FAIL = 0, []


def check(name, cond, detail=""):
    global PASS
    if cond:
        PASS += 1
        print(f"  ✅ {name}")
    else:
        FAIL.append(name)
        print(f"  ❌ {name} {detail}")


def at(d, h, mi=0, mo=12):
    """epoch of a PKT wall time in 2026"""
    return calendar.timegm((2026, mo, d, h, mi, 0)) - 5 * 3600


HOUR = {"01–05": 2, "05–09": 6, "09–13": 10, "13–17": 14, "17–21": 18, "21–01": 22}
STK = sorted(config.BSTOCK_PERP)[0]
COIN = "SOLUSDT"
W = io.open(os.path.join(ROOT, "agent_worker.py"), encoding="utf-8").read()
ALL = set(HOUR)


def rings(key, sym, side):
    return {w for w in HOUR if tr.green_ok(key, sym, side, at(9, HOUR[w]))[0]}


print("1. the list, exactly as he gave it")
check("the bar is 75% and the simple record is on", tr.GREEN_BAR == 75.0 and tr.INFO_SIMPLE is True)
check("stocks, longs: conviction revival 01–05 / 05–09 / 13–17", rings("conv_revival", STK, "LONG") == {"01–05", "05–09", "13–17"})
check("stocks, longs: strong trigger 01–05 / 05–09 / 13–17", rings("trig_strong", STK, "LONG") == {"01–05", "05–09", "13–17"})
check("stocks, longs: star 21–01 and 09–13", rings("elite_star", STK, "LONG") == {"21–01", "09–13"})
check("stocks, longs: confirmed entry 09–13 / 13–17 / 21–01", rings("elite_confirm", STK, "LONG") == {"09–13", "13–17", "21–01"})
check("stocks, shorts: conviction revival 01–05 / 13–17 / 21–01", rings("conv_revival", STK, "SHORT") == {"01–05", "13–17", "21–01"})
check("stocks, shorts: strong trigger 09–13", rings("trig_strong", STK, "SHORT") == {"09–13"})
check("stocks, shorts: confirmed entry 09–13 / 21–01", rings("elite_confirm", STK, "SHORT") == {"09–13", "21–01"})
check("stocks, shorts: no star (he listed none)", rings("elite_star", STK, "SHORT") == set())
check("coins: second leg × PRIME every hour, both sides", rings("leg2_prime", COIN, "LONG") == ALL and rings("leg2_prime", COIN, "SHORT") == ALL)
check("coins, longs: conviction revival 13–17 / 21–01", rings("conv_revival", COIN, "LONG") == {"13–17", "21–01"})
check("coins, longs: star 21–01 only", rings("elite_star", COIN, "LONG") == {"21–01"})
check("coins, longs: PRIME × strong trigger 21–01 / 01–05", rings("prime_trig", COIN, "LONG") == {"21–01", "01–05"})
check("coins, longs: no confirmed entry (he listed it for shorts only)", rings("elite_confirm", COIN, "LONG") == set())
check("coins, shorts: PRIME × strong trigger 01–05 / 05–09 / 09–13 / 21–01", rings("prime_trig", COIN, "SHORT") == {"01–05", "05–09", "09–13", "21–01"})
check("coins, shorts: conviction revival 09–13 / 21–01", rings("conv_revival", COIN, "SHORT") == {"09–13", "21–01"})
check("coins, shorts: confirmed entry 21–01", rings("elite_confirm", COIN, "SHORT") == {"21–01"})
check("coins, shorts: gated star 09–13", rings("elite_star", COIN, "SHORT") == {"09–13"})
check("nothing else is on the list: APEX V2, star × take-now, A-grade, KR premium, the other pairs, on either class",
      all(rings(k, s, sd) == set() for k in ("apex_v2_short", "apex_v2_long", "apex_v2_gated", "star_takenow", "elite_agrade", "kr_premium",
                                             "confirm_star", "star_prime", "star_trig", "star_apexv2", "conv_prime", "trigkr_prime",
                                             "arrival_t1", "go_live", "anything", "")
          for s in (STK, COIN) for sd in ("LONG", "SHORT")))
check("a coin strong trigger and a stock PRIME pair are not on it", rings("trig_strong", COIN, "LONG") == set() and rings("trig_strong", COIN, "SHORT") == set()
      and rings("leg2_prime", STK, "LONG") == set() and rings("prime_trig", STK, "SHORT") == set())
check("the list holds exactly four class × side blocks and 16 bell entries", set(tr.GREEN) == {("stock", "LONG"), ("stock", "SHORT"), ("coin", "LONG"), ("coin", "SHORT")}
      and sum(len(v) for v in tr.GREEN.values()) == 16)
check("the window is the PKT window of the bell: 12:59 is 09–13, 13:00 is 13–17, 00:59 is 21–01, 01:00 is 01–05",
      tr.green_ok("trig_strong", STK, "SHORT", at(9, 12, 59))[0] and not tr.green_ok("trig_strong", STK, "SHORT", at(9, 13, 0))[0]
      and tr.green_ok("elite_star", COIN, "LONG", at(9, 0, 59))[0] and not tr.green_ok("elite_star", COIN, "LONG", at(9, 1, 0))[0])
check("a refusal says why", "is not on the green list" in tr.green_ok("apex_v2_short", COIN, "SHORT", at(9, 10))[1]
      and "17–21 PKT is not on the green list" in tr.green_ok("conv_revival", STK, "LONG", at(9, 18))[1])

print("2. the record: one block, read live from the desk, since the stop rule")
con = ws._open()


def seat(tier, sym, side, o, r, status="CLOSED"):
    con.execute("INSERT INTO shadow_trades (tier, symbol, side, entry, stop, opened_at, status, closed_at, pnl_r) VALUES (?,?,?,?,?,?,?,?,?)",
                (tier, sym, side, 100.0, 96.0, o, status, o + 3600, r))


for i, r in enumerate((1.0, 0.5, 0.4, -1.0)):                    # stock strong trigger longs 05–09: 3 of 4, +0.225R
    seat("tok:trig_strong", STK, "LONG", at(1 + i, 6), r)
seat("tok:trig_strong", STK, "LONG", at(1, 18), -1.0)            # another window
seat("tok:trig_strong", STK, "SHORT", at(1, 6), -1.0)            # the other side
seat("trig_strong", COIN, "LONG", at(1, 6), -1.0)                # the coin tier
seat("tok:trig_strong", STK, "LONG", at(10, 6, mo=11), -1.0)     # before the stop rule (17 Nov)
seat("tok:trig_strong", STK, "LONG", at(2, 6, 30), -9.0, "VOID")
for i, r in enumerate((0.3, 0.2, 0.1)):                          # coin second leg × PRIME longs, three windows
    seat("leg2_prime", COIN, "LONG", at(1 + i, (2, 10, 22)[i]), r)
for r in (0.5, -1.0):                                            # stock confirmed entry longs 21–01: 50%
    seat("tok:elite_confirm", STK, "LONG", at(2, 22), r)
for r in (0.1, 0.1, 0.1, -1.0):                                  # 75% won, the average trade lost
    seat("tok:elite_confirm", STK, "SHORT", at(2, 22), r)
con.commit()
tr._BELL_CACHE.clear(); tr._STOCK_CACHE.clear(); tr._CONV_CACHE.clear()
NOW = at(9, 6, 10)
ln = tr.green_line("trig_strong", STK, "LONG", NOW)
check("a listed cell: who, the window, on your list", ln.split("\n")[0] == "📊 stock longs · 05–09 PKT · on your list", ln)
check("its own closed seats only (this class, side, window, since 17 Nov; VOID, the coin tier and the other side left out)",
      ln.split("\n")[1] == "75% won · +0.23R · 4 trades since 17 Nov (few) · ✅ meets your 75% bar", ln)
check("one mark only, no light", not re.search("🟢|🟡|🔴|⚪", ln) and ln.count("\n") == 1)
ln = tr.green_line("elite_confirm", STK, "LONG", at(9, 22))
check("under the bar says so", ln.split("\n")[1] == "50% won · -0.25R · 2 trades since 17 Nov (few) · ⚠️ under your 75% bar", ln)
ln = tr.green_line("elite_confirm", STK, "SHORT", at(9, 22))
check("75% won on a losing average is not a pass", ln.split("\n")[1].endswith("⚠️ 75%+ won but the average trade lost"), ln)
ln = tr.green_line("leg2_prime", COIN, "LONG", NOW)
check("a whole-day bell prints the side's record for every hour", ln == "📊 coin longs · every hour · on your list\n100% won · +0.20R · 3 trades since 17 Nov (few) · ✅ meets your 75% bar", ln)
ln = tr.green_line("trig_strong", STK, "LONG", at(9, 10))
check("a window that is not on the list is not called listed, and an empty cell says so",
      ln == "📊 stock longs · 09–13 PKT\nno closed trade here since 17 Nov", ln)
check("a bell with no record of its own prints nothing", tr.green_line("kr_premium", COIN, "LONG", NOW) == "" and tr.green_line("trig_strong", STK, None, NOW) == "")
check("green_cell is the same cell", tr.green_cell("trig_strong", STK, "LONG", NOW, NOW) == (75.0, 0.225, 4))

print("3. the conviction revival's record leaves the star revivals out")
seat("tok:go_revived", STK, "LONG", at(3, 6), 1.0)
seat("tok:go_revived", STK, "LONG", at(4, 6), -1.0)                # a star's revival
con.commit()
ws.record_signal("go_revived", {"symbol": STK, "side": "LONG", "tier": "FAST", "star": False, "entry": 100, "stop": 96, "tp1": 104}, ts=at(3, 6) - 30)
ws.record_signal("go_revived", {"symbol": STK, "side": "LONG", "tier": "FAST", "star": True, "entry": 100, "stop": 96, "tp1": 104}, ts=at(4, 6) - 30)
con.commit()
tr._CONV_CACHE.clear(); tr._BELL_CACHE.clear()
check("the conviction cell holds the conviction revival only", tr.green_cell("conv_revival", STK, "LONG", NOW, NOW) == (100.0, 1.0, 1),
      tr.green_cell("conv_revival", STK, "LONG", NOW, NOW))
check("the demo's light still reads the whole tier (nothing of the demo moved)", tr.demo_light("go_revived", STK, "LONG", NOW, NOW)[1] == "05–09 PKT longs 50% (2, thin)",
      tr.demo_light("go_revived", STK, "LONG", NOW, NOW))

print("4. the dip bell: its own live cell, 75% and an average above zero")
check("no closed trade in the window: silent", tr.green_ok("revival_dip", STK, "LONG", at(9, 10)) == (False, "stock longs 09–13 PKT has no closed trade yet"))
for r in (1.0, 1.0, 1.0, -1.0):
    seat("tok:revival_dip", STK, "LONG", at(5, 10), r)
for r in (1.0, -1.0, -1.0):
    seat("tok:revival_dip", STK, "SHORT", at(5, 10), r)
con.commit()
tr._STOCK_CACHE.clear()
check("75% with an average above zero: rings", tr.green_ok("revival_dip", STK, "LONG", at(9, 10))[0] is True, tr.green_ok("revival_dip", STK, "LONG", at(9, 10)))
check("the other side has its own cell: 33% is silent", tr.green_ok("revival_dip", STK, "SHORT", at(9, 10))[0] is False)
check("another window has its own cell", tr.green_ok("revival_dip", STK, "LONG", at(9, 14))[0] is False)
check("never on a coin", tr.green_ok("revival_dip", COIN, "LONG", at(9, 10)) == (False, "revival_dip rings on stocks only"))
seat("tok:revival_dip", STK, "LONG", at(6, 10), -1.0)
con.commit()
tr._STOCK_CACHE.clear()
check("one more loss takes it to 60%: silent again, by itself", tr.green_ok("revival_dip", STK, "LONG", at(9, 10))[0] is False)
check("its line says the rule, not 'on your list'", tr.green_line("revival_dip", STK, "LONG", at(9, 10)).split("\n")[0] == "📊 stock longs · 09–13 PKT · rings only at 75%+")
con.close()

print("5. the card: record lines off, the one block on")
tc._MKT.update(t=NOW, below=True, gap=-6.0)
old = "\n".join(["💎✅ *ELITE CONFIRMED ENTRY — SOL SHORT · TAKE · 22:30 PKT · 🟢 WITH THE MARKET*", "enter `100` · SL `104` · TP1 `96` (+1.0R) · conf 66",
                 "pulled back to the plan and confirmed on the 15-minute close", "🕐 🟢 21–01 shorts 80% / +0.4R (12) · x", "🏦 tokenized stock · y",
                 "🚦 *GATE → FULL* · 🟢 short with the market", "pair 62% / +0.18R (32) · forward 60% (10)", "🧪 replay on this stop (to 16 Nov, candles): 71% / +0.17R (106)",
                 "📊 this bell, stock longs, live: ⚪ no closed trade yet", "🏛 US market OPEN (regular hours)", "🔮 kronos agrees",
                 "⏪ before the stop change: 🔴 shorts 54% / +0.12R (496)", "⏩ after the stop change (17 Nov): 🟢 shorts 80% / +0.57R (30)"])
simple = tr.simplify(old)
check("simplify: the header, the plan, what fired, the session and the Kronos line stay",
      simple.split("\n") == ["💎✅ *ELITE CONFIRMED ENTRY — SOL SHORT · TAKE · 22:30 PKT · with the market*", "enter `100` · SL `104` · TP1 `96` (+1.0R) · conf 66",
                             "pulled back to the plan and confirmed on the 15-minute close", "🏛 US market OPEN (regular hours)", "🔮 kronos agrees"], simple)
check("simplify never touches the first line", tr.simplify("🏦 a header that looks like a record\n🕐 gone") == "🏦 a header that looks like a record")
sig = {"symbol": STK, "side": "LONG", "entry": 100.0, "stop": 96.0, "tp1": 104.0}
card = tr.with_record(old.replace("SOL SHORT", "X LONG"), sig, "trig_strong", NOW)
check("with_record: the simplified card, then the bell's own block, and nothing else with a light",
      card.endswith("🔮 kronos agrees\n📊 stock longs · 05–09 PKT · on your list\n75% won · +0.23R · 4 trades since 17 Nov (few) · ✅ meets your 75% bar")
      and not re.search("🟢|🟡|🔴|⚪|⏪|⏩|🧪|🚦", card), card)
check("with_record twice is the same card (the block is not stacked)", tr.with_record(card, sig, "trig_strong", NOW) == card)
check("with_record with no key leaves the card alone", tr.with_record(old, sig, None, NOW) == old)
tr.INFO_SIMPLE = False
check("INFO_SIMPLE off: the before / after block as on 8 Dec", "⏩ after the stop change (17 Nov)" in tr.with_record("a card\nSL `96`", sig, "trig_strong", NOW)
      and tr.ping_stamp("trig_strong", STK, "LONG", NOW).startswith("\n🏦 "))
tr.INFO_SIMPLE = True
check("the TP1 ping: the same block, for the window the bell rang in", tr.ping_stamp("trig_strong", STK, "LONG", at(8, 6))
      == "\n📊 stock longs · 05–09 PKT · on your list\n75% won · +0.23R · 4 trades since 17 Nov (few) · ✅ meets your 75% bar"
      and tr.ping_stamp("kr_premium", COIN, "LONG", NOW) == "" and "trig_strong" in tr.TP1_PING and tr.LABEL["trig_strong"] == "💥 STRONG TRIGGER")
check("a stock star's replies carry one plain line", tr.reply_line("trig_strong", "LONG", at(8, 6), NOW) == "📊 stock longs · 05–09 PKT: 75% won · +0.23R · 4 trades since 17 Nov (few)"
      and "reply_line(" in io.open(os.path.join(ROOT, "tg_roster.py"), encoding="utf-8").read().split("def stock_go_card")[1].split("def stock_revival_card")[0])

print("6. the stock strong trigger bell")
a = {"symbol": STK, "base": STK.replace("USDT", ""), "side": "SHORT", "stop": 104.0, "tp1": 96.0, "tp2": 93.0, "trigger": 99.8, "conf": 71}
tcard = tr.stock_trigger_card(a, 99.7, at(9, 10, 5))
check("the card: header, the plan from the break price, what happened, the session", tcard.split("\n")[0] == f"💥 *STRONG TRIGGER · STOCK — {a['base']} SHORT · TAKE · 10:05 PKT*"
      and tcard.split("\n")[1] == "entry `99.7` · SL `104` · TP1 `96` (+0.9R) · TP2 `93` (+1.6R) · conf 71"
      and tcard.split("\n")[2] == "broke its armed level `99.8`: entered at the break" and tcard.split("\n")[3].startswith("🏛 US market"), tcard)
rs = {"stop": 106.0, "rule": "15m swing"}
check("the stop rule swaps its SL and re-cuts the R figures", "SL `106`" in tr.rule_card(tcard, dict(a, entry=99.7), rs, "trig_strong", NOW)
      and "TP1 `96` (+0.6R)" in tr.rule_card(tcard, dict(a, entry=99.7), rs, "trig_strong", NOW))
i0 = W.index('_seat_t = shadow_trader.open_from_signal(')
blk = W[i0:i0 + 1500]
check("worker: it rings only when the desk opened the seat, on a stock, on its switch, on the green list, and logs the bell",
      "if (_seat_t and TG_TRIG_STRONG_STOCK and tg_roster.is_stock(a[\"symbol\"])" in blk and 'and _green("trig_strong", a["symbol"], a["side"])):' in blk
      and 'tg_roster.stock_trigger_card(a, px, time.time()), _sig_t, "trig_strong"))' in blk and '_tg_rang("trig_strong", _sig_t)' in blk
      and "not _bstock_quiet(a[\"symbol\"])" in blk)
check("the coin strong trigger bell stays muted as since 17 Sep", "_MUTE_R9(_fmt_trigger(a, px, vk))" in W)

print("7. the gate at every send site")
check("the master switch is on and _green obeys it", aw.TG_GREEN_ONLY is True and aw.TG_TRIG_STRONG_STOCK is True
      and re.search(r"^TG_GREEN_ONLY = True$", W, re.M) and re.search(r"^TG_TRIG_STRONG_STOCK = True$", W, re.M))
real_ok = tr.green_ok
tr.green_ok = lambda *a_, **k_: (_ for _ in ()).throw(RuntimeError("boom"))
check("an error reading the list keeps the bell silent", aw._green("leg2_prime", COIN, "LONG") is False)
tr.green_ok = real_ok
check("_green: listed rings, unlisted does not", aw._green("leg2_prime", COIN, "LONG", at(9, 18)) is True and aw._green("apex_v2_short", COIN, "SHORT", at(9, 18)) is False)
aw.TG_GREEN_ONLY = False
check("TG_GREEN_ONLY off: every bell passes again", aw._green("apex_v2_short", COIN, "SHORT", at(9, 18)) is True and aw._green("elite_confirm", COIN, "LONG", at(9, 18)) is True)
aw.TG_GREEN_ONLY = True
SITES = ['elif not _green("revival_dip", w["symbol"], w["side"], float(now)):',
         "and _green(_v2key, _sym2, _sd2)):",
         'and _green("apex_v2_gated", _sym2, _sd2)):',
         'elif not _green("elite_star" if _star9 else "elite_agrade",',
         'if _rc_ec and _rc_ec[1] and _green(_rc_ec[0], _w9["symbol"], _w9["side"], _now):',
         '"green-out" if not _green(_tier_pp, _sym_pp, _sd_pp, _now_pp) else "due")',
         'and _green("prime_trig", _sym_pt, _sd_pt, _now_pt)):',
         'elif _ew.get("oneh") == "DEAD" and not _green(',
         'tg.send if (TG_KR_PREMIUM and _green("kr_premium", _sp2.get("symbol"), "LONG"))',
         'and _green("arrival_t1", a["symbol"], "LONG")):',
         'if not TG_GO_LIVE or not _green(',
         'and _green("trig_strong", a["symbol"], a["side"])):']
check("every entry bell's send site asks the list (12 sites)", all(W.count(s) == 1 for s in SITES) and W.count("_green(") == 13, [s for s in SITES if W.count(s) != 1] or W.count("_green("))
check("a star the list keeps off rings no thread: the same silent path as a gated star", 'ok, _m9, _ids9 = False, "green list", None' in W
      and W.index('ok, _m9, _ids9 = False, "gated", None') < W.index('ok, _m9, _ids9 = False, "green list", None') < W.index('_msg9 = _rule_card(_msg9, _pmx, "elite_star" if _star9 else "elite_agrade")'))
check("the star's gate and its stamp are untouched (the gated record keeps its meaning)", re.search(r"^STAR_UNGATED_1317 = True\b", W, re.M) and re.search(r"^TG_GATES = True$", W, re.M)
      and '_lab9 = ((("1317-" if _w1317 else "")' in W)
check("the revival's desk seat and the stock dip watch do not wait for the bell", W.index('elif _ew.get("oneh") == "DEAD" and not _green(') < W.index('store.record_signal("go_revived", _rv_sig)')
      < W.index('_rev_dip_arm(dict(_rv_sig, base=_ew["base"]), _ew_now)'))

print("8. the dip bell in the worker")
sent, recs, seats, rang = [], [], [], []
aw.tg = types.SimpleNamespace(send=lambda text: (sent.append(text) or (True, "ok")))
aw.store = types.SimpleNamespace(record_signal=lambda stream, p, ts=None: recs.append((stream, dict(p))))
aw.shadow_trader = types.SimpleNamespace(open_from_signal=lambda tier, p, live_px: seats.append((tier, dict(p), live_px)) or True)
aw._rule_card = lambda text, sig, key=None: text
aw._tg_rang = lambda key, sig: rang.append((key, sig.get("symbol"), sig.get("side")))
aw._bstock_quiet = lambda s: False


def dip(side, now):
    del sent[:], recs[:], seats[:], rang[:], aw._REV_DIP_WATCH[:]
    lng = side == "LONG"
    aw._rev_dip_arm({"symbol": STK, "base": "X", "side": side, "entry": 100.0, "stop": 92.0 if lng else 108.0, "tp1": 104.0 if lng else 96.0, "tier": "FAST"}, now - 600)
    return aw._rev_dip_tick(lambda s: 97.6 if lng else 102.4, now)


tr._STOCK_CACHE.clear()
con = ws._open()
con.execute("DELETE FROM shadow_trades WHERE tier='tok:revival_dip'")
for r in (1.0, 1.0, 1.0, -1.0):
    con.execute("INSERT INTO shadow_trades (tier, symbol, side, entry, stop, opened_at, status, closed_at, pnl_r) VALUES ('tok:revival_dip',?,?,100,96,?,'CLOSED',?,?)",
                (STK, "LONG", at(5, 10), at(5, 11), r))
con.commit()
con.close()
check("a green window: the dip bell rings and is logged", dip("LONG", at(9, 10)) == 1 and len(sent) == 1 and rang == [("revival_dip", STK, "LONG")])
check("the card says 'fired at' (the revival itself may have been silent)", "the conviction revival fired at `100`" in sent[0], sent[0] if sent else "")
check("a window that is not green: silent, and the entry is still recorded and seated", dip("LONG", at(9, 14)) == 0 and not sent and not rang
      and [r[0] for r in recs] == ["revival_dip"] and [s[0] for s in seats] == ["revival_dip"])
check("the short side with no green cell: silent, still recorded", dip("SHORT", at(9, 10)) == 0 and not sent and [r[0] for r in recs] == ["revival_dip"])
aw.TG_REVIVAL_DIP_LONG = False
check("its own switch still mutes it in a green window", dip("LONG", at(9, 10)) == 0 and not sent and len(recs) == 1)
aw.TG_REVIVAL_DIP_LONG = True

print("9. the switches and the page")
d = ts.code_defaults()
check("both new flags are switches with the worker's own setting", d.get("TG_GREEN_ONLY") is True and d.get("TG_TRIG_STRONG_STOCK") is True
      and ts.REGISTRY[0][0] == "TG_GREEN_ONLY" and ("TG_TRIG_STRONG_STOCK", "trig_strong") in {(r[0], r[2]) for r in ts.REGISTRY})
check("the strong trigger is no longer listed as a bell without a switch", ts.FIXED == {"elite_star:gated": True} and not [r for r in ts.REGISTRY if r[0] is None and r[2] == "trig_strong"])
check("no other bell's switch was flipped by this change", all(d[k] is v for k, v in {
    "TG_CONFIRM_STOCK": True, "TG_STAR_STOCK": True, "TG_CONV_REVIVAL": True, "TG_LEG2_PRIME": True, "TG_PRIME_TRIG": True, "TG_STAR_TAKENOW": True,
    "TG_APEX_V2_SHORT": True, "TG_APEX_V2_LONG": True, "TG_CONFIRM_COIN": True, "TG_CONV_REVIVAL_COIN": True, "TG_REVIVAL_DIP_LONG": True,
    "TG_REVIVAL_DIP_SHORT": True, "TG_AGRADE": False, "TG_KR_PREMIUM": False}.items()))
P = io.open(os.path.join(ROOT, "tg_bells_page.py"), encoding="utf-8").read()
check("the Bells page states the list and shows the master switch as ON / OFF", "Since 9 Dec only the green list rings." in P and 'r["flag"] == "TG_GREEN_ONLY"' in P
      and "Only the green list rings" in P and "strong trigger 09–13" in P and "second leg × PRIME every hour" in P)
check("the demo's light rule and feed are untouched", "LIGHT_RULE = True" in io.open(os.path.join(ROOT, "demo_account.py"), encoding="utf-8").read()
      and tr.DEMO_BELL["go_revived"] == "conv_revival" and tr.BELL_TIER["conv_revival"] == "go_revived")

print(f"\n{PASS} passed, {len(FAIL)} failed")
for f in FAIL:
    print("FAIL:", f)
sys.exit(1 if FAIL else 0)
