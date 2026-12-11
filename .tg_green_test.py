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
RT = io.open(os.path.join(ROOT, "tg_roster.py"), encoding="utf-8").read()
ALL = set(HOUR)


def rings(key, sym, side):
    return {w for w in HOUR if tr.green_ok(key, sym, side, at(9, HOUR[w]))[0]}


print("1. the list, exactly as he gave it")
check("the bar is 70% (his word the same evening: 'switch to 70% instead of 75') and the simple record is on",
      tr.GREEN_BAR == 70.0 and tr.INFO_SIMPLE is True)
check("stocks, longs: conviction revival 01–05 / 05–09 / 13–17", rings("conv_revival", STK, "LONG") == {"01–05", "05–09", "13–17"})
check("stocks, longs: strong trigger 01–05 / 05–09 / 13–17", rings("trig_strong", STK, "LONG") == {"01–05", "05–09", "13–17"})
check("stocks, longs: star 21–01 and 09–13", rings("elite_star", STK, "LONG") == {"21–01", "09–13"})
check("stocks, longs: confirmed entry 09–13 / 13–17 / 21–01", rings("elite_confirm", STK, "LONG") == {"09–13", "13–17", "21–01"})
check("stocks, shorts: conviction revival 01–05 / 13–17 / 21–01", rings("conv_revival", STK, "SHORT") == {"01–05", "13–17", "21–01"})
check("stocks, shorts: strong trigger 09–13", rings("trig_strong", STK, "SHORT") == {"09–13"})
check("stocks, shorts: confirmed entry 09–13 / 21–01", rings("elite_confirm", STK, "SHORT") == {"09–13", "21–01"})
check("stocks, shorts: no star (he listed none)", rings("elite_star", STK, "SHORT") == set())
# 🔥🥇 2026-12-11 (user: "only the ones for second leg x prime for the time staps that are 70% and above after 17th"):
# its windows at 70%+ on the 9 Dec ledger; from 9 Dec until then it rang every hour on both sides
check("coins: second leg × PRIME longs 01–05 / 05–09 / 17–21 / 21–01, shorts 09–13 / 13–17 / 21–01 (11 Dec, his 70% windows)",
      rings("leg2_prime", COIN, "LONG") == {"01–05", "05–09", "17–21", "21–01"} and rings("leg2_prime", COIN, "SHORT") == {"09–13", "13–17", "21–01"})
# 💥🔮 2026-12-11 (user: "also for strong trigger x karnos as per the time stamps and win rates above 70% that goes to the
# telegram bells only … for stocks and coins both even if its thin"): its windows at 70%+ won on the 9 Dec ledger
# an hour later, asked whether the four windows under 70% stay silent, he answered: "Ring them yellow"; then, on the
# table of what rings (stock longs 21–01 50% 🔴, coin longs 09–13 63% 🟡, coin shorts 13–17 64% 🟡): "remove these three"
check("strong trigger × Kronos (11 Dec, after \"remove these three\"): stocks 01–05 to 17–21 on both sides, coins longs all but 09–13, coins shorts all but 13–17",
      rings("trig_kr", STK, "LONG") == {"01–05", "05–09", "09–13", "13–17", "17–21"} == rings("trig_kr", STK, "SHORT")
      and rings("trig_kr", COIN, "LONG") == {"01–05", "05–09", "13–17", "17–21", "21–01"} and rings("trig_kr", COIN, "SHORT") == {"01–05", "05–09", "09–13", "17–21", "21–01"})
check("62 listed windows; no bell is on all six now, and one that is would be a windowed bell (each window prints its own light)", sum(len(w) for d in tr.GREEN.values() for w in d.values()) == 62
      and not [k for d in tr.GREEN.values() for k, w in d.items() if w == tr.ALL_DAY] and tr.DAY_AS_WINDOWS is True and tr._whole_day(tr.ALL_DAY) is False,
      str(sum(len(w) for d in tr.GREEN.values() for w in d.values())))
check("coins, longs: conviction revival 13–17 / 21–01", rings("conv_revival", COIN, "LONG") == {"13–17", "21–01"})
check("coins, longs: star 21–01 only", rings("elite_star", COIN, "LONG") == {"21–01"})
check("coins, longs: PRIME × strong trigger 21–01 / 01–05", rings("prime_trig", COIN, "LONG") == {"21–01", "01–05"})
check("coins, longs: no confirmed entry (he listed it for shorts only)", rings("elite_confirm", COIN, "LONG") == set())
check("coins, shorts: PRIME × strong trigger 01–05 / 05–09 / 09–13 / 21–01", rings("prime_trig", COIN, "SHORT") == {"01–05", "05–09", "09–13", "21–01"})
check("coins, shorts: conviction revival 09–13 / 21–01", rings("conv_revival", COIN, "SHORT") == {"09–13", "21–01"})
check("coins, shorts: confirmed entry 21–01", rings("elite_confirm", COIN, "SHORT") == {"21–01"})
check("coins, shorts: gated star 09–13", rings("elite_star", COIN, "SHORT") == {"09–13"})
check("coins, shorts: APEX V2 01–05 / 09–13 / 17–21 / 21–01 (his word the same night)", rings("apex_v2_short", COIN, "SHORT") == {"01–05", "09–13", "17–21", "21–01"})
check("coins, longs: APEX V2 21–01 only", rings("apex_v2_long", COIN, "LONG") == {"21–01"})
check("APEX V2: never on a stock, and a side's bell never rings for the other side", rings("apex_v2_short", STK, "SHORT") == set() and rings("apex_v2_long", STK, "LONG") == set()
      and rings("apex_v2_short", COIN, "LONG") == set() and rings("apex_v2_long", COIN, "SHORT") == set())
check("nothing else is on the list: gated APEX V2, star × take-now, A-grade, KR premium, the other pairs, on either class",
      all(rings(k, s, sd) == set() for k in ("apex_v2_gated", "star_takenow", "elite_agrade", "kr_premium",
                                             "confirm_star", "star_prime", "star_trig", "star_apexv2", "conv_prime", "trigkr_prime",
                                             "arrival_t1", "go_live", "anything", "")
          for s in (STK, COIN) for sd in ("LONG", "SHORT")))
check("a coin strong trigger and a stock PRIME pair are not on it", rings("trig_strong", COIN, "LONG") == set() and rings("trig_strong", COIN, "SHORT") == set()
      and rings("leg2_prime", STK, "LONG") == set() and rings("prime_trig", STK, "SHORT") == set())
check("the list holds exactly four class × side blocks and 22 bell entries", set(tr.GREEN) == {("stock", "LONG"), ("stock", "SHORT"), ("coin", "LONG"), ("coin", "SHORT")}
      and sum(len(v) for v in tr.GREEN.values()) == 22)
check("the window is the PKT window of the bell: 12:59 is 09–13, 13:00 is 13–17, 00:59 is 21–01, 01:00 is 01–05",
      tr.green_ok("trig_strong", STK, "SHORT", at(9, 12, 59))[0] and not tr.green_ok("trig_strong", STK, "SHORT", at(9, 13, 0))[0]
      and tr.green_ok("elite_star", COIN, "LONG", at(9, 0, 59))[0] and not tr.green_ok("elite_star", COIN, "LONG", at(9, 1, 0))[0])
check("a refusal says why", "is not on the green list" in tr.green_ok("star_takenow", COIN, "SHORT", at(9, 10))[1]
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
      ln.split("\n")[1] == "75% won · +0.23R · 4 trades since 17 Nov (few) · ✅ meets your 70% bar", ln)
check("one mark only, no light", not re.search("🟢|🟡|🔴|⚪", ln) and ln.count("\n") == 1)
ln = tr.green_line("elite_confirm", STK, "LONG", at(9, 22))
check("under the bar says so", ln.split("\n")[1] == "50% won · -0.25R · 2 trades since 17 Nov (few) · ⚠️ under your 70% bar", ln)
ln = tr.green_line("elite_confirm", STK, "SHORT", at(9, 22))
check("75% won on a losing average is not a pass", ln.split("\n")[1].endswith("⚠️ 70%+ won but the average trade lost"), ln)
ln = tr.green_line("leg2_prime", COIN, "LONG", at(9, 22))
check("second leg × PRIME is a windowed bell since 11 Dec: its own window's record, on your list", ln.split("\n")[0] == "📊 coin longs · 21–01 PKT · on your list" and ln.split("\n")[1].startswith("100% won · +0.10R · 1 trade"), ln)
ln = tr.green_line("leg2_prime", COIN, "LONG", at(9, 10))
check("… and a window that is off its list is not called listed", ln.split("\n")[0] == "📊 coin longs · 09–13 PKT" and ln.split("\n")[1].startswith("100% won · +0.20R · 1 trade"), ln)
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

print("4. the dip bell: it follows its revival's bell, and carries one light")
# user 2026-12-09 evening: "ring under any revival that rang" · "with the indicator of light attached to it"
check("it rings under a revival that rang, in any window, whatever its own record",
      tr.green_ok("revival_dip", STK, "LONG", at(9, 10), rang=True)[0] is True and tr.green_ok("revival_dip", STK, "SHORT", at(9, 18), rang=True)[0] is True)
check("it is silent under a revival that did not ring, and says why",
      tr.green_ok("revival_dip", STK, "LONG", at(9, 10), rang=False) == (False, "stock longs: its 💎⚡ CONVICTION REVIVAL did not ring on the phone"),
      tr.green_ok("revival_dip", STK, "LONG", at(9, 10), rang=False))
check("not known whether the revival rang = silent", tr.green_ok("revival_dip", STK, "LONG", at(9, 10))[0] is False
      and "not known" in tr.green_ok("revival_dip", STK, "LONG", at(9, 10))[1])
check("never on a coin", tr.green_ok("revival_dip", COIN, "LONG", at(9, 10), rang=True) == (False, "revival_dip rings on stocks only"))
check("no bell waits for its own cell any more", tr.GREEN_LIVE == frozenset() and tr.GREEN_FOLLOW == {"revival_dip": "conv_revival"})
check("the light: 🟢 at the bar with the average above zero · 🟡 60 to the bar, or at the bar on a losing average · 🔴 under 60 · ⚪ nothing",
      [tr.bar_light(c) for c in ((70.0, 0.01, 3), (100.0, 0.5, 1), (69.4, 0.5, 20), (60.0, 0.2, 5), (80.0, 0.0, 5), (59.4, 0.9, 9), (0.0, -1.0, 2), None)]
      == ["🟢", "🟢", "🟡", "🟡", "🟡", "🔴", "🔴", "⚪"])
check("the light is read on the number as the bell prints it: 69.6% prints 70% and is 🟢, 59.6% prints 60% and is 🟡, +0.004R prints +0.00R and is not above zero",
      [tr.bar_light(c) for c in ((69.6, 0.3, 50), (59.6, 0.3, 50), (80.0, 0.004, 50))] == ["🟢", "🟡", "🟡"])
check("an empty dip record: ⚪ and two lines", tr.green_line("revival_dip", STK, "LONG", at(9, 10)) == "⚪ dip entries · stock longs · 09–13 PKT\nno closed trade here since 17 Nov",
      tr.green_line("revival_dip", STK, "LONG", at(9, 10)))
for r in (1.0, 1.0, 1.0, -1.0):
    seat("tok:revival_dip", STK, "LONG", at(5, 10), r)
for r in (1.0, -1.0, -1.0):
    seat("tok:revival_dip", STK, "SHORT", at(5, 10), r)
con.commit()
tr._STOCK_CACHE.clear()
check("75% in its window: 🟢, and no 'all windows' line while the window is the whole record",
      tr.green_line("revival_dip", STK, "LONG", at(9, 10)) == "🟢 dip entries · stock longs · 09–13 PKT\n75% won · +0.50R · 4 trades since 17 Nov (few)",
      tr.green_line("revival_dip", STK, "LONG", at(9, 10)))
check("the other side has its own cell: 33% is 🔴", tr.green_line("revival_dip", STK, "SHORT", at(9, 10))
      == "🔴 dip entries · stock shorts · 09–13 PKT\n33% won · -0.33R · 3 trades since 17 Nov (few)", tr.green_line("revival_dip", STK, "SHORT", at(9, 10)))
check("a window with no trade: ⚪ for the window, the side's whole record under it in plain text", tr.green_line("revival_dip", STK, "LONG", at(9, 14))
      == "⚪ dip entries · stock longs · 13–17 PKT\nno closed trade here since 17 Nov\nall windows: 75% won · +0.50R · 4 trades (few)", tr.green_line("revival_dip", STK, "LONG", at(9, 14)))
seat("tok:revival_dip", STK, "LONG", at(6, 10), -1.0)
seat("tok:revival_dip", STK, "LONG", at(6, 14), 1.0)
con.commit()
tr._STOCK_CACHE.clear()
check("one more loss takes the window to 60%: 🟡 by itself, with the side's whole record", tr.green_line("revival_dip", STK, "LONG", at(9, 10))
      == "🟡 dip entries · stock longs · 09–13 PKT\n60% won · +0.20R · 5 trades since 17 Nov (few)\nall windows: 67% won · +0.33R · 6 trades (few)",
      tr.green_line("revival_dip", STK, "LONG", at(9, 10)))
check("the light never decides the ring", tr.green_ok("revival_dip", STK, "SHORT", at(9, 10), rang=True)[0] is True
      and tr.green_ok("revival_dip", STK, "LONG", at(9, 14), rang=False)[0] is False)
check("the TP1 ping under a dip bell prints the same block, for the window the bell rang in",
      tr.ping_stamp("revival_dip", STK, "LONG", at(8, 10)) == "\n" + tr.record_block("revival_dip", STK, "LONG", at(9, 10)))
check("the dip bell's block on a card: the dip entries of that side since the stop change and its window, a light on each, no 'before' line (the bell began after the change)",
      tr.record_block("revival_dip", STK, "LONG", at(9, 10)) == "⏩ dip entries after the stop change (17 Nov): 🟡 longs 67% / +0.33R (6, thin)\n🕐 09–13 PKT: 🟡 60% / +0.20R (5, thin)"
      and tr.record_block("revival_dip", STK, "SHORT", at(9, 14)) == "⏩ dip entries after the stop change (17 Nov): 🔴 shorts 33% / -0.33R (3, thin)\n🕐 13–17 PKT: ⚪ no trade here yet",
      tr.record_block("revival_dip", STK, "LONG", at(9, 10)) + " | " + tr.record_block("revival_dip", STK, "SHORT", at(9, 14)))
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
BLOCK = ("⏪ before the stop change: 🔴 longs 0% / -1.00R (1, thin)\n⏩ after the stop change (17 Nov): 🟡 longs 60% / -0.02R (5, thin)\n"
         "🕐 05–09 PKT · on your list: 🟢 75% / +0.23R (4, thin)")
check("the record block (his word that night: 'where is the green light emoji gone … before the stop loss and after should be there as well'): before, after, the window, a light on each",
      tr.INFO_LIGHTS is True and tr.record_block("trig_strong", STK, "LONG", NOW) == BLOCK, tr.record_block("trig_strong", STK, "LONG", NOW))
check("with_record: the simplified card, then that block: three lights, all on record lines, and none of the lines that stay off",
      card.endswith("🔮 kronos agrees\n" + BLOCK) and len(re.findall("🟢|🟡|🔴|⚪", card)) == 3 and not re.search("🧪|🚦|📊|⚠️|🏦|meets your", card)
      and card.count("⏪") == 1 and card.count("⏩") == 1 and card.count("🕐") == 1, card)
check("a bell with nothing closed before the change has no 'before' line; a window that is not on the list is not called listed",
      tr.record_block("elite_confirm", STK, "LONG", at(9, 22)) == "⏩ after the stop change (17 Nov): 🔴 longs 50% / -0.25R (2, thin)\n🕐 21–01 PKT · on your list: 🔴 50% / -0.25R (2, thin)"
      and tr.record_block("elite_confirm", STK, "LONG", at(9, 6)) == "⏩ after the stop change (17 Nov): 🔴 longs 50% / -0.25R (2, thin)\n🕐 05–09 PKT: ⚪ no trade here yet",
      tr.record_block("elite_confirm", STK, "LONG", at(9, 22)) + " | " + tr.record_block("elite_confirm", STK, "LONG", at(9, 6)))
check("75% won on a losing average is 🟡, never 🟢", tr.record_block("elite_confirm", STK, "SHORT", at(9, 22)).split("\n")[-1].startswith("🕐 21–01 PKT · on your list: 🟡 75% / -0.1"))
check("second leg × PRIME: the side's record and its own window line (11 Dec)",
      tr.record_block("leg2_prime", COIN, "LONG", at(9, 22)) == "⏩ after the stop change (17 Nov): 🟢 longs 100% / +0.20R (3, thin)\n🕐 21–01 PKT · on your list: 🟢 100% / +0.10R (1, thin)"
      and tr.record_block("leg2_prime", COIN, "LONG", at(9, 10)) == "⏩ after the stop change (17 Nov): 🟢 longs 100% / +0.20R (3, thin)\n🕐 09–13 PKT: 🟢 100% / +0.20R (1, thin)",
      tr.record_block("leg2_prime", COIN, "LONG", at(9, 22)) + " | " + tr.record_block("leg2_prime", COIN, "LONG", at(9, 10)))
check("the conviction revival's block leaves the star revivals out; a bell with no record of its own prints nothing",
      tr.record_block("conv_revival", STK, "LONG", NOW).split("\n")[0] == "⏩ after the stop change (17 Nov): 🟢 longs 100% / +1.00R (1, thin)"
      and tr.record_block("kr_premium", COIN, "LONG", NOW) == "" and tr.record_block("trig_strong", STK, None, NOW) == "", tr.record_block("conv_revival", STK, "LONG", NOW))
tr.INFO_LIGHTS = False
check("INFO_LIGHTS off: the morning's two-line block with its mark", tr.with_record(old.replace("SOL SHORT", "X LONG"), sig, "trig_strong", NOW).endswith(
    "🔮 kronos agrees\n📊 stock longs · 05–09 PKT · on your list\n75% won · +0.23R · 4 trades since 17 Nov (few) · ✅ meets your 70% bar"))
tr.INFO_LIGHTS = True
check("with_record twice is the same card (the block is not stacked)", tr.with_record(card, sig, "trig_strong", NOW) == card)
wd = {"symbol": STK, "base": "X", "side": "LONG", "buzz": 100.0, "stop": 92.0, "tp1": 104.0, "tp2": None, "armed_at": at(9, 9)}
dcard = tr.with_record(tr.revival_dip_card(wd, 98.0, at(9, 10)), dict(wd, entry=98.0), "revival_dip", at(9, 10))
check("the dip card ends with its two record lines, a light on each, no other record line",
      dcard.split("\n")[-2:] == ["⏩ dip entries after the stop change (17 Nov): 🟡 longs 67% / +0.33R (6, thin)", "🕐 09–13 PKT: 🟡 60% / +0.20R (5, thin)"]
      and len(re.findall("🟢|🟡|🔴|⚪", dcard)) == 2 and not re.search("📊|🧪|⏪|✅|⚠️", dcard) and dcard.split("\n")[0].startswith("💎⚡🔻 *REVIVAL DIP · STOCK — X LONG"), dcard)
check("with_record twice on a dip card is the same card", tr.with_record(dcard, dict(wd, entry=98.0), "revival_dip", at(9, 10)) == dcard)
check("with_record with no key leaves the card alone", tr.with_record(old, sig, None, NOW) == old)
tr.INFO_SIMPLE = False
check("INFO_SIMPLE off: the before / after block as on 8 Dec", "⏩ after the stop change (17 Nov)" in tr.with_record("a card\nSL `96`", sig, "trig_strong", NOW)
      and tr.ping_stamp("trig_strong", STK, "LONG", NOW).startswith("\n🏦 "))
tr.INFO_SIMPLE = True
check("the TP1 ping: the same block, for the window the bell rang in", tr.ping_stamp("trig_strong", STK, "LONG", at(8, 6))
      == "\n" + BLOCK
      and tr.ping_stamp("kr_premium", COIN, "LONG", NOW) == "" and "trig_strong" in tr.TP1_PING and tr.LABEL["trig_strong"] == "💥 STRONG TRIGGER")
check("a stock star's replies carry one plain line", tr.reply_line("trig_strong", "LONG", at(8, 6), NOW) == "🕐 05–09 PKT, stock longs since 17 Nov: 🟢 75% / +0.23R (4, thin)"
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
blk = W[i0:i0 + 4500]      # the 💥🔮 Kronos bell sits between the seat and this bell since the night of 9 Dec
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
check("_green: listed rings, unlisted does not", aw._green("leg2_prime", COIN, "LONG", at(9, 18)) is True and aw._green("apex_v2_short", COIN, "SHORT", at(9, 18)) is True
      and aw._green("apex_v2_short", COIN, "SHORT", at(9, 14)) is False and aw._green("apex_v2_long", COIN, "LONG", at(9, 18)) is False)
check("_green: second leg × PRIME by its 11 Dec windows, each side on its own (longs 01–05 / 05–09 / 17–21 / 21–01, shorts 09–13 / 13–17 / 21–01)",
      [aw._green("leg2_prime", COIN, "LONG", at(9, h)) for h in (2, 6, 10, 14, 18, 22)] == [True, True, False, False, True, True]
      and [aw._green("leg2_prime", COIN, "SHORT", at(9, h)) for h in (2, 6, 10, 14, 18, 22)] == [False, False, True, True, False, True])
aw.TG_GREEN_ONLY = False
check("TG_GREEN_ONLY off: every bell passes again", aw._green("apex_v2_short", COIN, "SHORT", at(9, 14)) is True and aw._green("elite_confirm", COIN, "LONG", at(9, 18)) is True)
aw.TG_GREEN_ONLY = True
SITES = ['elif not _green("revival_dip", w["symbol"], w["side"], float(now),',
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
         'and _green("trig_strong", a["symbol"], a["side"])):',
         'and _green("trig_kr", a["symbol"], a["side"])):']
check("every entry bell's send site asks the list (13 sites)", all(W.count(s) == 1 for s in SITES) and W.count("_green(") - W.count("demo_green(") == 14, [s for s in SITES if W.count(s) != 1] or W.count("_green("))
check("a star the list keeps off rings no thread: the same silent path as a gated star", 'ok, _m9, _ids9 = False, "green list", None' in W
      and W.index('ok, _m9, _ids9 = False, "gated", None') < W.index('ok, _m9, _ids9 = False, "green list", None') < W.index('_msg9 = _rule_card(_msg9, _pmx, "elite_star" if _star9 else "elite_agrade")'))
check("the star's gate and its stamp are untouched (the gated record keeps its meaning)", re.search(r"^STAR_UNGATED_1317 = True\b", W, re.M) and re.search(r"^TG_GATES = True$", W, re.M)
      and '_lab9 = ((("1317-" if _w1317 else "")' in W)
check("the revival's desk seat and the stock dip watch do not wait for the bell", W.index('elif _ew.get("oneh") == "DEAD" and not _green(') < W.index('store.record_signal("go_revived", _rv_sig)')
      < W.index('_rev_dip_arm(dict(_rv_sig, base=_ew["base"]), _ew_now,'))
check("the dip watch is stamped with whether the revival's own stock bell went out, and the dip bell asks that stamp",
      'rang=str(_bell9) == "sent-standalone-stock")' in W and '_bell9 = ("sent-standalone-stock" if _ok9' in W
      and "rang=_rev_dip_rang(w) if TG_GREEN_ONLY else True):" in W and 'ok, why = tg_roster.green_ok(key, symbol, side, now, rang=rang)' in W)

print("8. the dip bell in the worker: under a revival that rang")
sent, recs, seats, rang, belllog = [], [], [], [], []
aw.tg = types.SimpleNamespace(send=lambda text: (sent.append(text) or (True, "ok")))
aw.store = types.SimpleNamespace(record_signal=lambda stream, p, ts=None: recs.append((stream, dict(p))),
                                 recent_by_stream=lambda stream, limit=12: list(belllog) if stream == tr.BELL else [])
aw.shadow_trader = types.SimpleNamespace(open_from_signal=lambda tier, p, live_px: seats.append((tier, dict(p), live_px)) or True)
aw._rule_card = lambda text, sig, key=None: text
aw._tg_rang = lambda key, sig: rang.append((key, sig.get("symbol"), sig.get("side")))
aw._bstock_quiet = lambda s: False


def dip(side, now, stamp="none"):
    """Arm a watch ten minutes before `now` (stamp: True / False = the revival rang / did not; "none" = a watch
    armed before the stamp existed), then one tick with the price at the dip level."""
    del sent[:], recs[:], seats[:], rang[:], aw._REV_DIP_WATCH[:]
    lng = side == "LONG"
    sig = {"symbol": STK, "base": "X", "side": side, "entry": 100.0, "stop": 92.0 if lng else 108.0, "tp1": 104.0 if lng else 96.0, "tier": "FAST"}
    if stamp == "none":
        aw._rev_dip_arm(sig, now - 600)
    else:
        aw._rev_dip_arm(sig, now - 600, rang=stamp)
    return aw._rev_dip_tick(lambda s: 97.6 if lng else 102.4, now)


del aw._REV_DIP_WATCH[:]
aw._rev_dip_arm({"symbol": STK, "base": "X", "side": "LONG", "entry": 100.0, "stop": 92.0, "tp1": 104.0, "tier": "FAST"}, at(9, 9), rang=True)
aw._rev_dip_arm({"symbol": STK, "base": "X", "side": "SHORT", "entry": 100.0, "stop": 108.0, "tp1": 96.0, "tier": "FAST"}, at(9, 9), rang=False)
check("the watch carries the worker's stamp: the revival rang / did not ring", [w.get("rang") for w in aw._REV_DIP_WATCH] == [True, False])
del aw._REV_DIP_WATCH[:]
aw._rev_dip_arm({"symbol": STK, "base": "X", "side": "LONG", "entry": 100.0, "stop": 92.0, "tp1": 104.0, "tier": "FAST"}, at(9, 9))
check("a watch armed without the stamp has none", "rang" not in aw._REV_DIP_WATCH[0])
check("under a revival that rang: the dip bell rings and is logged, in a window that is on no list", dip("LONG", at(9, 18), True) == 1 and len(sent) == 1
      and rang == [("revival_dip", STK, "LONG")])
check("the card says 'fired at'", "the conviction revival fired at `100`" in sent[0], sent[0] if sent else "")
check("the short side rings the same way under a short revival that rang", dip("SHORT", at(9, 10), True) == 1 and rang == [("revival_dip", STK, "SHORT")])
check("under a revival that did not ring: silent, and the entry is still recorded and seated", dip("LONG", at(9, 10), False) == 0 and not sent and not rang
      and [r[0] for r in recs] == ["revival_dip"] and [s[0] for s in seats] == ["revival_dip"])
check("a watch with no stamp and no row in the rang-bell log: silent", dip("LONG", at(9, 10)) == 0 and not sent and len(recs) == 1)
T = at(9, 10)
belllog[:] = [{"tier": "conv_revival", "symbol": STK, "side": "LONG", "ts": T - 600 + 45}]
check("a watch with no stamp whose revival is in the rang-bell log: rings", dip("LONG", T) == 1 and len(sent) == 1)
belllog[:] = [{"tier": "conv_revival", "symbol": STK, "side": "SHORT", "ts": T - 600 + 45}, {"tier": "conv_revival", "symbol": "OTHERUSDT", "side": "LONG", "ts": T - 600},
              {"tier": "elite_star", "symbol": STK, "side": "LONG", "ts": T - 600}, {"tier": "conv_revival", "symbol": STK, "side": "LONG", "ts": T - 600 - 1200}]
check("another side, another name, another bell or a revival 20 minutes away is not this revival: silent", dip("LONG", T) == 0 and not sent)
belllog[:] = []
aw.store.recent_by_stream = lambda stream, limit=12: (_ for _ in ()).throw(RuntimeError("db"))
check("the rang-bell log cannot be read: silent, never an error", dip("LONG", T) == 0 and not sent and len(recs) == 1)
aw.store.recent_by_stream = lambda stream, limit=12: list(belllog) if stream == tr.BELL else []
aw.TG_REVIVAL_DIP_LONG = False
check("its own switch still mutes it under a revival that rang", dip("LONG", T, True) == 0 and not sent and len(recs) == 1)
aw.TG_REVIVAL_DIP_LONG = True
aw.TG_GREEN_ONLY = False
check("TG_GREEN_ONLY off: every dip rings on its switch, as before 9 Dec", dip("LONG", T, False) == 1 and dip("SHORT", T) == 1)
aw.TG_GREEN_ONLY = True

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
      and "Only the green list rings" in P and "strong trigger 09–13" in P and "second leg × PRIME 01–05, 05–09, 17–21, 21–01" in P and "second leg × PRIME 09–13, 13–17, 21–01" in P and "second leg × PRIME every hour" not in P)
check("the demo reads this list since GEN 25 (10 Dec), through the worker; the bells themselves are untouched by that",
      "\nLIST_RULE = True" in io.open(os.path.join(ROOT, "demo_account.py"), encoding="utf-8").read().replace("\r\n", "\n")
      and "list_fn=_demo_list" in W and tr.DEMO_BELL["go_revived"] == "conv_revival" and tr.BELL_TIER["conv_revival"] == "go_revived")

check("the weekly check is a switch of its own, on, right under the master switch", d.get("TG_GREEN_WEEKLY") is True and ts.REGISTRY[1][0] == "TG_GREEN_WEEKLY"
      and ts.REGISTRY[1][2] is None and re.search(r"^TG_GREEN_WEEKLY = True$", W, re.M))
check("the page says the dip bell's new rule, the 70% bar and the weekly check, and shows the weekly switch as ON / OFF",
      "only while its own window is at 75% or more" not in P and "under any conviction revival that rang" in P and "Your bar is 70%:" in P
      and "every Monday 09:00 PKT the worker sends one check of the list" in P and 'r["flag"] in ("TG_GREEN_ONLY", "TG_GREEN_WEEKLY")' in P
      and "Send the weekly check" in P)

print("10. the weekly check (user 2026-12-09: 'The worker sends it weekly')")
check("the slot is Monday 09:00 PKT, the latest one at or before now",
      tr.check_slot(at(9, 14, 40)) == at(7, 9) and tr.check_slot(at(7, 9)) == at(7, 9) and tr.check_slot(at(7, 8, 59)) == at(30, 9, mo=11)
      and tr.check_slot(at(13, 23, 59)) == at(7, 9) and tr.check_slot(at(14, 9)) == at(14, 9) and tr.check_slot(at(14, 0, 30)) == at(7, 9),
      [tr.check_slot(x) - at(7, 9) for x in (at(9, 14, 40), at(7, 9), at(7, 8, 59), at(13, 23, 59), at(14, 9), at(14, 0, 30))])
con = ws._open()


def seat2(tier, sym, side, o, r):
    con.execute("INSERT INTO shadow_trades (tier, symbol, side, entry, stop, opened_at, status, closed_at, pnl_r) VALUES (?,?,?,100,96,?,'CLOSED',?,?)",
                (tier, sym, side, o, o + 3600, r))


for i in range(12):                                             # coin APEX V2 shorts 13–17: 10 of 12, not on the list
    seat2("apex_v2", COIN, "SHORT", at(1, 14) + 60 * i, 1.0 if i < 10 else -1.0)
for i in range(3):                                              # coin APEX V2 longs 09–13: 3 of 3, not on the list, too few
    seat2("apex_v2", COIN, "LONG", at(1, 10) + 60 * i, 1.0)
con.commit()
con.close()
tr._BELL_CACHE.clear(); tr._STOCK_CACHE.clear(); tr._CONV_CACHE.clear()
CN = at(14, 9, 5)
under, extra, thin, empty = tr.green_check_cells(CN)
check("on his list and not over the bar: the two confirmed entry cells of section 2 (50%, and 75% on a losing average), nothing else",
      [u[0] for u in under] == ["stock longs · confirmed entry · 21–01", "stock shorts · confirmed entry · 21–01"]
      and [u[1][2] for u in under] == [2, 4] and under[0][1][0] == 50.0 and under[1][1][0] == 75.0 and under[1][1][1] < 0, under)
check("not on his list, over the bar with 10+ trades: the APEX V2 short window", [(e[0], round(e[1][0]), e[1][2]) for e in extra] == [("coin shorts · APEX V2 · 13–17", 83, 12)], extra)
check("over the bar on under 10 trades is counted, not named (since 11 Dec also the second leg × PRIME long of 09–13, off its list)", thin == 2, thin)
check("listed windows with no closed trade are counted (62 listed cells, 6 with trades)", empty == 56, empty)
msg = tr.green_check(CN)
ML = msg.split("\n")
check("the message: header with the day, the bar, the two parts, the dip line, the last line",
      ML[0] == "🗓 *WEEKLY GREEN LIST CHECK* · Mon 14 Dec · 09:05 PKT" and ML[1].startswith("your bar: 70% won with the average trade above zero · trades since 17 Nov")
      and "⚠️ *On your list, now under the bar* (2)" in ML
      and f"• stock longs · confirmed entry · 21–01: 50% · {under[0][1][1]:+.2f}R · 2 (few)" in ML
      and f"• stock shorts · confirmed entry · 21–01: 75% · {under[1][1][1]:+.2f}R · 4 (few)" in ML
      and "listed with no closed trade yet: 56" in ML
      and "🟢 *Not on your list, now at 70%+* with 10 or more trades (1)" in ML and "• coin shorts · APEX V2 · 13–17: 83% · +0.67R · 12" in ML
      and "at 70%+ on under 10 trades: 2 more windows, left out as too few to read" in ML
      and "dip entries (they ring under a revival that rang): stock longs 🟡 67% · +0.33R · 6 (few) · stock shorts 🔴 33% · -0.33R · 3 (few)" in ML
      and ML[-1] == "A silent window joins your list by itself once it reads 70%+ won (➕). Nothing leaves it without your word.", msg)
check("it is one Telegram message with balanced Markdown", len(msg) < 4096 and msg.count("*") % 2 == 0 and "_" not in msg and "`" not in msg, len(msg))
_G = tr.GREEN
tr.GREEN = {}
m0 = tr.green_check(CN)
tr.GREEN = _G
check("nothing under the bar says so in one line", "✅ *Every window on your list with a closed trade is at 70% or more*" in m0.split("\n") and "⚠️" not in m0)
tr.CHECK_MAX_LINES, _mx = 1, tr.CHECK_MAX_LINES
m1 = tr.green_check(CN)
tr.CHECK_MAX_LINES = _mx
check("a long part is cut, with the count of what is left out", "… and 1 more" in m1.split("\n") and "• stock shorts · confirmed entry" not in m1)

gsent, glog, gfail = [], [], [False]
aw.tg = types.SimpleNamespace(send=lambda text: (gsent.append(text) or ((False, "boom") if gfail[0] else (True, "ok"))))
aw.store = types.SimpleNamespace(record_signal=lambda stream, p, ts=None: glog.insert(0, dict(p, stream=stream, ts=ts)),
                                 recent_by_stream=lambda stream, limit=12: [r for r in glog if r["stream"] == stream][:limit])


def restart():
    aw._GREEN_WEEKLY.update(due=0.0, fails=0)


aw.GREEN_LIST_WEEKLY = False                                    # section 11 has the list under the check
restart()
T0 = at(9, 16, 30)                                              # a Wednesday: the first cycle after the deploy
check("the first cycle after the deploy: this week's check has not gone out, so it goes now, and the ledger is marked",
      aw._green_weekly(T0) is True and len(gsent) == 1 and gsent[0].startswith("🗓 *WEEKLY GREEN LIST CHECK*")
      and len(glog) == 1 and glog[0]["stream"] == tr.CHECK_STREAM == "green_check" and glog[0]["ts"] == T0 and glog[0]["slot"] == at(7, 9) and glog[0]["bar"] == 70.0)
check("the next cycles send nothing", aw._green_weekly(T0 + 600) is False and aw._green_weekly(T0 + 86400) is False and len(gsent) == 1)
restart()
check("a restart in the same week sends nothing (the mark is in the ledger, not in memory)", aw._green_weekly(T0 + 3600) is False and len(gsent) == 1)
restart()
check("Monday 08:59 PKT: not yet · 09:00: the next one goes", aw._green_weekly(at(14, 8, 59)) is False and aw._green_weekly(at(14, 9)) is True and len(gsent) == 2 and len(glog) == 2)
restart()
gfail[0] = True
res = [aw._green_weekly(at(21, 9) + 600 * i) for i in range(5)]
check("a failed send is tried again at the next cycle, three times for one slot, and is never marked as sent", res == [False] * 5 and len(gsent) == 5 and len(glog) == 2)
gfail[0] = False
restart()
check("after a restart the unsent week still goes", aw._green_weekly(at(21, 12)) is True and len(gsent) == 6 and glog[0]["slot"] == at(21, 9))
aw.TG_GREEN_WEEKLY = False
restart()
check("its switch off: nothing is sent", aw._green_weekly(at(28, 9, 5)) is False and len(gsent) == 6)
aw.TG_GREEN_WEEKLY = True
aw.store = types.SimpleNamespace()
restart()
check("an error never leaves the function", aw._green_weekly(at(28, 9, 5)) is False and len(gsent) == 6)
check("cycle() calls it once a cycle, after the dip watch", W.count("_green_weekly(time.time())") == 1
      and W.index("n_alerts += _rev_dip_tick(_live, time.time())") < W.index("_green_weekly(time.time())") < W.index("# 🎮 GEN 16 POOLS (user 2026-09-14"))

print("11. the list itself as a message (user 2026-12-09: 'answer this on telegram buzz with data like winrates and emjis so i know')")
tr._BELL_CACHE.clear(); tr._STOCK_CACHE.clear(); tr._CONV_CACHE.clear()
LP = tr.green_list_card(CN)
check("two messages, stocks then coins, each one Telegram message with balanced Markdown",
      len(LP) == 2 and LP[0].startswith("📋 *YOUR GREEN LIST · 🏦 STOCKS* · Mon 14 Dec · 09:05 PKT\n") and LP[1].startswith("📋 *YOUR GREEN LIST · 🪙 COINS* · Mon 14 Dec · 09:05 PKT\n")
      and all(len(x.encode("utf-16-le")) // 2 < 4096 and x.count("*") % 2 == 0 and "_" not in x and "`" not in x for x in LP), [len(x) for x in LP])
check("the head: what the numbers are, the lights on his bar, and how many ringing windows are thin, before any row",
      all(x.split("\n")[1] == "what rings now, with its record since 17 Nov (the stop change): win % / average R (closed trades)"
          and x.split("\n")[2] == "🟢 70%+ with the average above zero · 🟡 60–70% or a losing average · 🔴 under 60% · ⚪ no trade yet" for x in LP)
      and re.fullmatch(r"⚠️ \d+ of 27 ringing windows hold under 10 trades \(thin\): too few to trust yet", LP[0].split("\n")[3])
      and re.fullmatch(r"⚠️ \d+ of 35 ringing windows hold under 10 trades \(thin\): too few to trust yet", LP[1].split("\n")[3]),
      LP[0].split("\n")[:4] + LP[1].split("\n")[3:4])


def stream_rows(part, cls, sd, key):
    L = part.split("\n")
    i = L.index(f"{'🔺' if sd == 'LONG' else '🔻'} *{cls.upper()} {sd}S*")
    j = next(k for k in range(i + 1, len(L)) if L[k].startswith(tr.LIST_NAME[key]))
    rows = []
    for k in range(j + 1, len(L)):
        if not L[k].startswith("• "):
            break
        rows.append(L[k])
    return L[j], rows


n_win, bad = 0, []
for (cls, sd), d in tr.GREEN.items():
    for key, wins in d.items():
        head, rows = stream_rows(LP[0 if cls == "stock" else 1], cls, sd, key)
        mine = [(o, r) for s_, o, r in (tr._green_rows(key, cls == "stock", CN) or []) if s_ == sd]
        day = tr._cell(r for _, r in mine)
        txt = lambda c: f"{tr.bar_light(c)} " + (tr._rec(c) if c else "no trade yet")
        if tr._whole_day(wins):
            want = [f"• all 24h: {txt(day)}"]
            okh = head.endswith(" · rings every hour")
        else:
            order = [w for w in tr.WINDOWS if w in wins]
            n_win += len(order)
            want = [f"• {w}: {txt(tr._cell(r for o, r in mine if tr.tg_cells.window_of(o) == w))}" for w in order] + [f"• all 24h, for reference: {txt(day)}"]
            okh = head.endswith(" · rings " + ("every hour" if wins == tr.ALL_DAY else ", ".join(order)))
        if rows != want or not okh:
            bad.append((cls, sd, key, head, rows, want))
check("every bell on the list sits under its class and side with exactly its ringing windows, each the bell's own cell with its light, then its whole day for reference",
      not bad and n_win == 62 and sum(len(re.findall(r"(?m)^• \d\d–\d\d: ", x)) for x in LP) == 62, bad[:2])
check("a listed window with no closed trade says so with ⚪; the whole day row is the side's record (section 10's APEX V2 seats)",
      stream_rows(LP[1], "coin", "SHORT", "apex_v2_short") == ("🏆 *APEX V2* · rings 01–05, 09–13, 17–21, 21–01",
                                                                 ["• 01–05: ⚪ no trade yet", "• 09–13: ⚪ no trade yet", "• 17–21: ⚪ no trade yet", "• 21–01: ⚪ no trade yet",
                                                                  "• all 24h, for reference: 🟢 83% / +0.67R (12)"])
      and stream_rows(LP[1], "coin", "LONG", "apex_v2_long") == ("🏆 *APEX V2* · rings 21–01", ["• 21–01: ⚪ no trade yet", "• all 24h, for reference: 🟢 100% / +1.00R (3, thin)"]),
      stream_rows(LP[1], "coin", "SHORT", "apex_v2_short"))
check("the coin star is named gated; the stock message ends with the dip entries by side; the coin message ends with the rule",
      stream_rows(LP[1], "coin", "LONG", "elite_star")[0] == "⭐ *Elite star* (gated) · rings 21–01" and stream_rows(LP[0], "stock", "LONG", "elite_star")[0] == "⭐ *Elite star* · rings 09–13, 21–01"
      and LP[0].split("\n")[-3:] == ["💎⚡🔻 *Revival dip* · rings under any stock revival that rang", "• longs: 🟡 67% / +0.33R (6, thin)", "• shorts: 🔴 33% / -0.33R (3, thin)"]
      and LP[1].split("\n")[-1] == ("A silent window joins by itself once it reads 70%+ won (➕). Nothing leaves the list without your word: under 70% a window "
                                       "keeps ringing and its light shows it. 🗓 The Monday check names any window that falls under the bar.") and "Revival dip" not in LP[1]
      and not any("➕" in x.split("\n\n")[0] or " ➕" in x.split("\n\nA silent window")[0] for x in LP),
      LP[0].split("\n")[-3:])
TAG = tr.green_list_tag()
_G3 = tr.GREEN
tr.GREEN = dict(_G3)
tr.GREEN[("coin", "LONG")] = dict(_G3[("coin", "LONG")], apex_v2_long=frozenset({"17–21", "21–01"}))
TAG2 = tr.green_list_tag()
LP2 = tr.green_list_card(CN)
tr.GREEN = _G3
tr.GREEN_BAR, _bar = 75.0, tr.GREEN_BAR
TAG3 = tr.green_list_tag()
tr.GREEN_BAR = _bar
check("the list's tag: the same list gives the same tag, a window more or another bar gives another",
      re.fullmatch("[0-9a-f]{10}", TAG) and tr.green_list_tag() == TAG and len({TAG, TAG2, TAG3}) == 3
      and stream_rows(LP2[1], "coin", "LONG", "apex_v2_long")[0] == "🏆 *APEX V2* · rings 17–21, 21–01", (TAG, TAG2, TAG3))

gsent.clear(); glog.clear(); gfail[0] = False
aw.store = types.SimpleNamespace(record_signal=lambda stream, p, ts=None: glog.insert(0, dict(p, stream=stream, ts=ts)),
                                 recent_by_stream=lambda stream, limit=12: [r for r in glog if r["stream"] == stream][:limit])


def restart2():
    aw._GREEN_LIST.update(done=False, fails=0)


restart2()
check("the first cycle after the deploy: the two messages go, stocks then coins, and the ledger is marked with the list's tag",
      aw._green_list_once(T0) is True and len(gsent) == 2 and gsent[0].startswith("📋 *YOUR GREEN LIST · 🏦 STOCKS*") and gsent[1].startswith("📋 *YOUR GREEN LIST · 🪙 COINS*")
      and len(glog) == 1 and glog[0]["stream"] == tr.LIST_STREAM == "green_list" and glog[0]["tier"] == TAG and glog[0]["ts"] == T0, glog)
check("the next cycles send nothing", aw._green_list_once(T0 + 600) is False and aw._green_list_once(T0 + 86400) is False and len(gsent) == 2)
restart2()
check("a restart sends nothing (the mark is in the ledger, not in memory)", aw._green_list_once(T0 + 3600) is False and len(gsent) == 2 and len(glog) == 1)
tr.GREEN = dict(_G3)
tr.GREEN[("coin", "LONG")] = dict(_G3[("coin", "LONG")], apex_v2_long=frozenset({"17–21", "21–01"}))
restart2()
check("a deploy that changes the list sends the new list once",
      aw._green_list_once(T0 + 7200) is True and len(gsent) == 4 and "🏆 *APEX V2* · rings 17–21, 21–01" in gsent[3].split("\n") and glog[0]["tier"] == TAG2
      and aw._green_list_once(T0 + 7800) is False and len(gsent) == 4)
tr.GREEN = _G3
restart2()
check("and the deploy that takes the window off again sends the list as it stands", aw._green_list_once(T0 + 9000) is True and len(gsent) == 6 and glog[0]["tier"] == TAG and len(glog) == 3)
gsent.clear(); glog.clear(); gfail[0] = True
restart2()
res = [aw._green_list_once(T0 + 600 * i) for i in range(5)]
check("a failed send stops at the stocks message, is tried again at the next cycle, three times, and is never marked as sent",
      res == [False] * 5 and len(gsent) == 3 and all(x.startswith("📋 *YOUR GREEN LIST · 🏦 STOCKS*") for x in gsent) and glog == [])
gfail[0] = False
restart2()
check("after a restart the unsent list still goes", aw._green_list_once(T0 + 7200) is True and len(gsent) == 5 and len(glog) == 1)
aw.TG_GREEN_ONLY = False
gsent.clear(); glog.clear()
restart2()
check("with the green list switched off there is no list to send", aw._green_list_once(T0) is False and gsent == [] and glog == [])
aw.TG_GREEN_ONLY = True
aw.GREEN_LIST_WEEKLY = True
restart(); restart2()
check("under the weekly check: the check, then the two list messages, both marked; the same cycle's own look sends nothing more",
      aw._green_weekly(at(14, 9)) is True and len(gsent) == 3 and gsent[0].startswith("🗓 *WEEKLY GREEN LIST CHECK*") and gsent[1].startswith("📋 *YOUR GREEN LIST · 🏦 STOCKS*")
      and gsent[2].startswith("📋 *YOUR GREEN LIST · 🪙 COINS*") and [r["stream"] for r in glog] == ["green_list", "green_check"] and glog[0]["tier"] == TAG
      and aw._green_list_once(at(14, 9)) is False and len(gsent) == 3, [r["stream"] for r in glog])
aw.GREEN_LIST_WEEKLY = False
gsent.clear(); glog.clear()
restart()
check("GREEN_LIST_WEEKLY off: the weekly check goes alone", aw._green_weekly(at(21, 9)) is True and len(gsent) == 1 and [r["stream"] for r in glog] == ["green_check"])
aw.GREEN_LIST_WEEKLY = True
aw.store = types.SimpleNamespace()
restart2()
check("an error never leaves the function", aw._green_list_once(T0) is False and aw._green_list_send("x") is False)
_card = tr.green_list_card
tr.green_list_card = lambda now=None: []
aw.store = types.SimpleNamespace(record_signal=lambda stream, p, ts=None: glog.insert(0, dict(p, stream=stream, ts=ts)), recent_by_stream=lambda stream, limit=12: [])
gsent.clear(); glog.clear()
restart2()
check("an empty card (an error while building it) is not a send and is not marked", aw._green_list_once(T0) is False and gsent == [] and glog == [])
tr.green_list_card = _card
check("the default: the list does not follow the weekly check (asked, he chose 'Yes: now only')", re.search(r"(?m)^GREEN_LIST_WEEKLY = False[ ]*$", W) is not None)
check("cycle() looks once a cycle, right after the weekly check", W.count("_green_list_once(time.time())") == 1
      and W.index("_green_weekly(time.time())") < W.index("_green_list_once(time.time())") < W.index("# 🎮 GEN 16 POOLS (user 2026-09-14"))

print("12. 💥🔮 the strong trigger × Kronos bell (user 2026-12-09: 'add strong trigger x kronos bell for stocks and deploy and also for coins')")
check("on the list on both classes and both sides, five windows each (11 Dec: its 70% windows, then \"Ring them yellow\", then \"remove these three\")",
      tr.GREEN[("stock", "LONG")]["trig_kr"] == tr.GREEN[("stock", "SHORT")]["trig_kr"] == {"01–05", "05–09", "09–13", "13–17", "17–21"}
      and tr.GREEN[("coin", "LONG")]["trig_kr"] == {"01–05", "05–09", "13–17", "17–21", "21–01"} and tr.GREEN[("coin", "SHORT")]["trig_kr"] == {"01–05", "05–09", "09–13", "17–21", "21–01"})
check("a bell of its own: label, TP1 ping, its own desk tier on both classes",
      tr.LABEL["trig_kr"] == "💥🔮 STRONG TRIGGER × KRONOS" and "trig_kr" in tr.TP1_PING and tr.BELL_TIER["trig_kr"] == "trig_strong_kr"
      and tr.STOCK_TIER["trig_kr"] == "trig_strong_kr" and tr.class_ok("trig_kr", STK) and tr.class_ok("trig_kr", COIN))
ak = {"symbol": STK, "base": STK.replace("USDT", ""), "side": "LONG", "stop": 96.0, "tp1": 104.0, "tp2": 108.0, "trigger": 99.8, "conf": 61}
tk = tr.trigger_kr_card(ak, 100.0, NOW).split("\n")
check("the stock card: header, plan, the break, the Kronos line, the session",
      len(tk) == 5 and tk[0].startswith(f"💥🔮 *STRONG TRIGGER × KRONOS · STOCK — {STK.replace('USDT', '')} LONG · TAKE · ") and tk[0].endswith(" PKT*")
      and tk[1].startswith("entry `100` · SL `96` · TP1 `104` (+1.0R)") and tk[1].endswith(" · conf 61")
      and tk[2] == "broke its armed level `99.8`: entered at the break" and tk[3] == "🔮 Kronos agrees: its forecast points up"
      and tk[4].startswith("🏛 US market"), tk)
ck = tr.trigger_kr_card({"symbol": COIN, "base": "SOL", "side": "SHORT", "stop": 104.0, "tp1": 96.0, "tp2": 92.0}, 100.0, NOW).split("\n")
check("the coin card: no stock mark, no session line, the forecast points down",
      len(ck) == 4 and ck[0].startswith("💥🔮 *STRONG TRIGGER × KRONOS — SOL SHORT · TAKE · ") and ck[2] == "broke its armed level: entered at the break"
      and ck[3] == "🔮 Kronos agrees: its forecast points down", ck)
rk = tr.rule_card("\n".join(tk), dict(ak, entry=100.0), {"stop": 94.0, "rule": "15m swing"}, "trig_kr", NOW)
check("the stop rule swaps its SL and re-cuts the R figures, like any entry bell", "SL `94`" in rk and "TP1 `104` (+0.7R)" in rk and "SL `96`" not in rk, rk)
con = ws._open()
for i, r in enumerate((1.0, 0.5, 0.4, -1.0)):                    # stock longs: 3 of 4, +0.225R, all since the stop change
    con.execute("INSERT INTO shadow_trades (tier, symbol, side, entry, stop, opened_at, status, closed_at, pnl_r) VALUES (?,?,?,100,96,?,'CLOSED',?,?)",
                ("tok:trig_strong_kr", STK, "LONG", at(1 + i, 6), at(1 + i, 7), r))
for o, r in ((at(10, 10, mo=11), -1.0), (at(2, 10), 1.0), (at(3, 22), 1.0)):   # coin shorts: one loss before the change, two wins after
    con.execute("INSERT INTO shadow_trades (tier, symbol, side, entry, stop, opened_at, status, closed_at, pnl_r) VALUES (?,?,?,100,104,?,'CLOSED',?,?)",
                ("trig_strong_kr", COIN, "SHORT", o, o + 3600, r))
con.execute("INSERT INTO shadow_trades (tier, symbol, side, entry, stop, opened_at, status, closed_at, pnl_r) VALUES (?,?,?,100,96,?,'CLOSED',?,?)",
            ("trig_strong", COIN, "SHORT", at(2, 11), at(2, 12), -1.0))                # the plain tier is another record
con.commit()
con.close()
tr._BELL_CACHE.clear(); tr._STOCK_CACHE.clear(); tr._CONV_CACHE.clear()
check("its record is its own desk tier by class and side, since the stop change, with its own window line and light; a window off the list says so by the missing words",
      tr.record_block("trig_kr", STK, "LONG", NOW) == "⏩ after the stop change (17 Nov): 🟢 longs 75% / +0.23R (4, thin)\n🕐 05–09 PKT · on your list: 🟢 75% / +0.23R (4, thin)"
      and tr.record_block("trig_kr", STK, "LONG", at(9, 22)) == "⏩ after the stop change (17 Nov): 🟢 longs 75% / +0.23R (4, thin)\n🕐 21–01 PKT: ⚪ no trade here yet"
      and tr.record_block("trig_kr", STK, "SHORT", at(9, 22)).split("\n")[-1] == "🕐 21–01 PKT: ⚪ no trade here yet" and "rings every hour" not in tr.record_block("trig_kr", COIN, "LONG", NOW),
      tr.record_block("trig_kr", STK, "LONG", at(9, 22)))
check("a coin: the before line when something closed before the change, each line with its light",
      tr.record_block("trig_kr", COIN, "SHORT", at(9, 22)) == "⏪ before the stop change: 🔴 shorts 0% / -1.00R (1, thin)\n"
      "⏩ after the stop change (17 Nov): 🟢 shorts 100% / +1.00R (2, thin)\n🕐 21–01 PKT · on your list: 🟢 100% / +1.00R (1, thin)", tr.record_block("trig_kr", COIN, "SHORT", at(9, 22)))
check("a side with no closed trade says so, and the TP1 HIT ping carries the same block",
      tr.record_block("trig_kr", COIN, "LONG", NOW) == "⏩ after the stop change (17 Nov): ⚪ longs no closes yet\n🕐 05–09 PKT · on your list: ⚪ no trade here yet"
      and tr.ping_stamp("trig_kr", COIN, "SHORT", NOW) == "\n" + tr.record_block("trig_kr", COIN, "SHORT", NOW), tr.record_block("trig_kr", COIN, "LONG", NOW))
check("worker: one switch a class, both on", aw.TG_TRIG_KR_STOCK is True and aw.TG_TRIG_KR_COIN is True
      and re.search(r"^TG_TRIG_KR_STOCK = True$", W, re.M) and re.search(r"^TG_TRIG_KR_COIN = True$", W, re.M))
ik = W.index('_seat_k = shadow_trader.open_from_signal(')
bk = W[ik:ik + 1900]
check("worker: it rings only when the desk opened the trig_strong_kr seat, on its class's switch, on the green list, and logs the bell",
      '"trig_strong_kr", _sig_t, px)' in bk
      and 'if (_seat_k and (TG_TRIG_KR_STOCK if tg_roster.is_stock(a["symbol"]) else TG_TRIG_KR_COIN)' in bk
      and 'and not _bstock_quiet(a["symbol"])' in bk and 'and _green("trig_kr", a["symbol"], a["side"])):' in bk
      and 'tg_roster.trigger_kr_card(a, px, time.time()), _sig_t, "trig_kr"))' in bk and '_tg_rang("trig_kr", _sig_t)' in bk, bk[:300])
ip = W.index('if (_seat_t and TG_TRIG_STRONG_STOCK and tg_roster.is_stock(a["symbol"])')
check("one bell a fire: a stock fire that rang as the Kronos bell does not also ring the plain strong trigger bell",
      W.index("_kr_rang = False") < W.index('_tg_rang("trig_kr", _sig_t)') < W.index("_kr_rang = True") < ip
      and "and not _kr_rang" in W[ip:ip + 200] and W.count("_kr_rang = False") == 1 and W.count("_kr_rang = True") == 1)
check("the record and the demo feed are as before: the seat opens whenever Kronos agrees, bell or no bell",
      W.count('store.record_signal("trig_strong_kr",') == 1 and W.count('"src": "strig_kr"') == 1 and W.count("if _kr_agree:") == 2
      and W.index("if _kr_agree:") < W.index('store.record_signal("trig_strong_kr",') < ik < ip < W.index('"src": "strig_kr"'))
d12 = ts.code_defaults()
check("the two switches are on the Bells page with the bell's own desk tier", d12.get("TG_TRIG_KR_STOCK") is True and d12.get("TG_TRIG_KR_COIN") is True
      and {("TG_TRIG_KR_STOCK", "trig_strong_kr"), ("TG_TRIG_KR_COIN", "trig_strong_kr")} <= {(r[0], r[2]) for r in ts.REGISTRY})
check("the page's banner names it with its windows", "<b>Strong trigger × Kronos</b>" in P and "stocks, longs and shorts 01–05, 05–09, 09–13, 13–17, 17–21" in P
      and "coins, longs 01–05, 05–09, 13–17, 17–21, 21–01 · coins, shorts 01–05, 05–09, 09–13, 17–21, 21–01. Each window prints its own light." in P and "every hour. Each" not in P)
check("the 📋 list and the Monday check carry it", all("trig_kr" in tr.LIST_ORDER[c] and "trig_kr" in tr.CHECK_BELLS[c] for c in ("stock", "coin"))
      and tr.LIST_NAME["trig_kr"] == "💥🔮 *Strong trigger × Kronos*" and tr.CHECK_NAME["trig_kr"] == "strong trigger × Kronos")
LP12 = tr.green_list_card(NOW)
check("the list message shows it under each class and side, every listed window with its own record and light",
      len(LP12) == 2 and LP12[0].count("💥🔮 *Strong trigger × Kronos* · rings 01–05, 05–09, 09–13, 13–17, 17–21\n") == 2
      and stream_rows(LP12[0], "stock", "LONG", "trig_kr")[1] == ["• 01–05: ⚪ no trade yet", "• 05–09: 🟢 75% / +0.23R (4, thin)", "• 09–13: ⚪ no trade yet",
                                                                  "• 13–17: ⚪ no trade yet", "• 17–21: ⚪ no trade yet", "• all 24h, for reference: 🟢 75% / +0.23R (4, thin)"]
      and stream_rows(LP12[1], "coin", "LONG", "trig_kr")[0] == "💥🔮 *Strong trigger × Kronos* · rings 01–05, 05–09, 13–17, 17–21, 21–01" and len(stream_rows(LP12[1], "coin", "LONG", "trig_kr")[1]) == 6
      and stream_rows(LP12[1], "coin", "SHORT", "trig_kr") == ("💥🔮 *Strong trigger × Kronos* · rings 01–05, 05–09, 09–13, 17–21, 21–01",
                                                               ["• 01–05: ⚪ no trade yet", "• 05–09: ⚪ no trade yet", "• 09–13: 🟢 100% / +1.00R (1, thin)", "• 17–21: ⚪ no trade yet",
                                                                "• 21–01: 🟢 100% / +1.00R (1, thin)", "• all 24h, for reference: 🟢 100% / +1.00R (2, thin)"])
      and not any("rings every hour" in x or "• all 24h: " in x for x in LP12), stream_rows(LP12[1], "coin", "SHORT", "trig_kr"))
_keep_kr = tr.GREEN[("coin", "SHORT")]["trig_kr"]
tr.GREEN[("coin", "SHORT")]["trig_kr"] = tr.ALL_DAY
check("a bell listed in all six windows is a windowed bell: 'rings every hour' on the 📋 list with its six windows each with its own light, the 🕐 line on its card",
      stream_rows(tr.green_list_card(NOW)[1], "coin", "SHORT", "trig_kr") == ("💥🔮 *Strong trigger × Kronos* · rings every hour",
          ["• 01–05: ⚪ no trade yet", "• 05–09: ⚪ no trade yet", "• 09–13: 🟢 100% / +1.00R (1, thin)", "• 13–17: ⚪ no trade yet", "• 17–21: ⚪ no trade yet",
           "• 21–01: 🟢 100% / +1.00R (1, thin)", "• all 24h, for reference: 🟢 100% / +1.00R (2, thin)"])
      and tr.record_block("trig_kr", COIN, "SHORT", at(9, 14)).split("\n")[-1] == "🕐 13–17 PKT · on your list: ⚪ no trade here yet", tr.record_block("trig_kr", COIN, "SHORT", at(9, 14)))
tr.DAY_AS_WINDOWS = False
check("DAY_AS_WINDOWS off: a bell on all six windows prints the 9–10 Dec whole-day line again (card and list)",
      tr.record_block("trig_kr", COIN, "SHORT", NOW) == "⏪ before the stop change: 🔴 shorts 0% / -1.00R (1, thin)\n⏩ after the stop change (17 Nov): 🟢 shorts 100% / +1.00R (2, thin) · rings every hour, on your list"
      and stream_rows(tr.green_list_card(NOW)[1], "coin", "SHORT", "trig_kr") == ("💥🔮 *Strong trigger × Kronos* · rings every hour", ["• all 24h: 🟢 100% / +1.00R (2, thin)"]),
      tr.record_block("trig_kr", COIN, "SHORT", NOW))
tr.DAY_AS_WINDOWS = True
tr.GREEN[("coin", "SHORT")]["trig_kr"] = _keep_kr
rows12 = lambda parts: sorted(x for p_ in parts for x in p_.split("\n") if x.startswith("• "))
_keep_max = tr.LIST_MAX
tr.LIST_MAX = 600
LPS = tr.green_list_card(NOW)
tr.LIST_MAX = _keep_max
check("a class whose 📋 message would pass Telegram's limit goes out as two, its longs then its shorts, and no row is lost (the list only grows under the 70% rule)",
      len(LPS) == 4 and LPS[1].startswith("📋 *YOUR GREEN LIST · 🏦 STOCKS* · continued\n\n🔻 *STOCK SHORTS*") and "🔻 *" not in LPS[0] and "🔺 *" not in LPS[1]
      and LPS[3].startswith("📋 *YOUR GREEN LIST · 🪙 COINS* · continued\n\n🔻 *COIN SHORTS*") and "🔻 *" not in LPS[2] and "🔺 *" not in LPS[3]
      and rows12(LPS) == rows12(LP12) and "Revival dip" in LPS[1] and LPS[3].split("\n")[-1].startswith("A silent window joins by itself")
      and all(x.count("*") % 2 == 0 for x in LPS) and tr.LIST_MAX == 3600 and all(tr._tg_len(x) < 4096 - 300 for x in LP12), [len(x) for x in LPS])
tag12 = tr.green_list_tag()
keep12 = {k: dict(v) for k, v in tr.GREEN.items()}
for v in tr.GREEN.values():
    v.pop("trig_kr")
old12 = tr.green_list_tag()
for k, v in keep12.items():
    tr.GREEN[k].clear()
    tr.GREEN[k].update(v)
check("the list changed, so the worker sends the 📋 list once after this deploy", tag12 != old12 and tr.green_list_tag() == tag12, (tag12, old12))

# ---------------------------------------------------------------------------------------------------------------
print("\n13. 🩹 2026-12-10: the list's gate is reachable from every send site (no local hides a module function)")
# From the 9 Dec build to 10 Dec the worker's cycle() held an old local named _green (a set of green desk tiers). A
# name assigned anywhere in a function is local to the whole function, so every _green(...) call inside cycle() raised
# instead of asking the list; each send site caught the error and went on without its bell. No star, confirmed entry,
# conviction revival, PRIME pair or APEX V2 bell rang or left a row in the send log for a day, and a star that reached
# the check also lost its record, its desk seat and its watch. The checks above read the text of each send site and
# call the module's _green directly, so they all passed. These read the compiled function and the scopes.
import ast    # noqa: E402


def _shadowed(src13):
    """[(function, name, line)]: a local or an argument of a function named like a function of its own module."""
    tree13 = ast.parse(src13)
    mod13 = {n.name for n in tree13.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    hits13 = []
    for f13 in [n for n in ast.walk(tree13) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]:
        bound13, glob13 = {}, set()

        def _walk13(node):
            for ch in ast.iter_child_nodes(node):
                if isinstance(ch, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    bound13.setdefault(ch.name, ch.lineno)
                    continue
                if isinstance(ch, (ast.Lambda, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
                    continue
                if isinstance(ch, (ast.Global, ast.Nonlocal)):
                    glob13.update(ch.names)
                if isinstance(ch, ast.Name) and isinstance(ch.ctx, (ast.Store, ast.Del)):
                    bound13.setdefault(ch.id, ch.lineno)
                if isinstance(ch, ast.ExceptHandler) and ch.name:
                    bound13.setdefault(ch.name, ch.lineno)
                if isinstance(ch, (ast.Import, ast.ImportFrom)):
                    for a13 in ch.names:
                        bound13.setdefault((a13.asname or a13.name).split(".")[0], ch.lineno)
                _walk13(ch)
        _walk13(f13)
        for a13 in f13.args.posonlyargs + f13.args.args + f13.args.kwonlyargs:
            bound13.setdefault(a13.arg, f13.lineno)
        hits13 += [(f13.name, nm, ln) for nm, ln in bound13.items() if nm in mod13 and nm not in glob13 and nm != f13.name]
    return hits13


check("the scan finds the 9 Dec shape: a function that calls a module function and also assigns that name",
      _shadowed("def _green(k):\n    return True\n\ndef cycle():\n    if _green('a'):\n        pass\n    _green = set()\n") == [("cycle", "_green", 7)]
      and _shadowed("def _green(k):\n    return True\n\ndef cycle():\n    _green_tiers = set()\n    return _green('a')\n") == [])
for _mod13 in ("agent_worker.py", "shadow_trader.py", "demo_account.py", "tg_roster.py", "tg_cells.py", "telegram_notify.py", "stop_rule.py", "launch.py"):
    _h13 = _shadowed(io.open(os.path.join(ROOT, _mod13), encoding="utf-8").read())
    check(f"{_mod13}: no function has a local named like a function of the module", _h13 == [], _h13)
_cy13 = aw.cycle.__code__
check("cycle(): _green is the module's function there (a global load, never a local)",
      "_green" not in _cy13.co_varnames and "_green" not in _cy13.co_cellvars and "_green" in _cy13.co_names
      and callable(aw._green) and aw._green.__code__.co_varnames[:3] == ("key", "symbol", "side"))
check("cycle(): the helpers a send site calls are all global loads",
      all(n13 not in _cy13.co_varnames and n13 in _cy13.co_names
          for n13 in ("_green", "_rule_card", "_tg_rang", "_kr_note", "_bstock_quiet", "_rev_dip_arm", "_rev_dip_tick")))
check("the desk's green-light announcements keep their own name", W.count("_green_tiers") == 3 and "for _gt in _green_tiers:" in W
      and not re.search(r"^\s*_green\s*=", W, re.M))
_log13 = []
_keep13 = (getattr(aw.tg, "log_event", None), aw.TG_GREEN_ONLY)
aw.tg.log_event = lambda kind, head, msg="": _log13.append((kind, head, msg))
aw.TG_GREEN_ONLY = True
_w13 = calendar.timegm((2026, 12, 10, 14, 34, 0))        # 19:34 PKT, the 17–21 window
_r13 = (aw._green("apex_v2_long", "ANTBUSDT", "LONG", _w13), aw._green("elite_confirm", "PEPEUSDT", "LONG", _w13),
        aw._green("apex_v2_short", "NEARUSDT", "SHORT", _w13))
aw.tg.log_event, aw.TG_GREEN_ONLY = _keep13
check("the two fires of 10 Dec 19:34 PKT that left no row: the list keeps both off the phone and each leaves its row",
      _r13 == (False, False, True) and [x[0] for x in _log13] == ["silent", "silent"]
      and "ANTB LONG" in _log13[0][1] and "17–21 PKT is not on the green list" in _log13[0][2]
      and "PEPE LONG" in _log13[1][1] and "not on the green list for coin longs" in _log13[1][2], (_r13, _log13))

# ---------------------------------------------------------------------------------------------------------------
print("\n14. ➕ 2026-12-11: the 70% rule (a silent window joins the list by itself at 70%+ won, and nothing leaves it)")
# User 2026-12-11: "if the silent time stamps and no trade increases 70% and above it should be added to the telegram
# … it should have yellow if it falls under 70% this for every stream".
check("the rule is on, in the list module and in the worker", tr.AUTO_ADD is True and aw.TG_GREEN_AUTO is True and tr.AUTO_STREAM == "green_auto"
      and tr.AUTO_TOLD == "green_auto_told" and re.search(r"(?m)^TG_GREEN_AUTO = True$", W) is not None and re.search(r"(?m)^AUTO_ADD = True$", RT) is not None)
check("cycle() looks once a cycle, before the weekly check and the 📋 list (so a list sent in that cycle shows what joined)",
      W.count("_green_auto_tick(time.time())") == 1 and W.index("_green_auto_tick(time.time())") < W.index("_green_weekly(time.time())") < W.index("_green_list_once(time.time())"))
aw.TG_GREEN_ONLY = True
con = ws._open()


def seat14(tier, sym, side, o, r):
    con.execute("INSERT INTO shadow_trades (tier, symbol, side, entry, stop, opened_at, status, closed_at, pnl_r) VALUES (?,?,?,100,96,?,'CLOSED',?,?)",
                (tier, sym, side, o, o + 3600, r))


def fresh14():
    tr._BELL_CACHE.clear(); tr._STOCK_CACHE.clear(); tr._CONV_CACHE.clear(); tr._AUTO_CACHE.clear()


seat14("leg2_prime", COIN, "SHORT", at(5, 2), 0.4)                      # coin second leg × PRIME shorts 01–05: its first trade, a win
for i14, r14 in enumerate((0.5, -1.0)):                                  # … longs 13–17: 1 of 2, under the bar
    seat14("leg2_prime", COIN, "LONG", at(5, 14) + 60 * i14, r14)
for i14 in range(10):                                                    # coin PRIME × strong trigger longs 09–13: 7 of 10 on a losing average
    seat14("prime_trig", COIN, "LONG", at(5, 10) + 60 * i14, 0.1 if i14 < 7 else -1.0)
con.commit()
con.close()
fresh14()
T14 = at(15, 10, 30)
TAG14 = tr.green_list_tag()
found14 = tr.green_auto_scan(T14)
keys14 = {(c, sd, k, w) for c, sd, k, w, _ in found14}
check("the scan finds the silent windows at 70%+ won: thin or not, a no-trade window after its first win, and by the win rate alone",
      {("coin", "SHORT", "leg2_prime", "01–05"),          # one trade, one win
       ("coin", "LONG", "leg2_prime", "09–13"),           # section 2's single win, off his list since 11 Dec
       ("coin", "LONG", "prime_trig", "09–13"),           # 70% won, the average trade lost
       ("coin", "SHORT", "apex_v2_short", "13–17"),       # 10 of 12
       ("coin", "LONG", "apex_v2_long", "09–13")} <= keys14 and ("coin", "LONG", "leg2_prime", "13–17") not in keys14 and len(found14) == len(keys14), sorted(keys14))
check("nothing he listed is in the scan, every cell found reads 70% or more, and no window without a trade is found",
      all(w not in tr.GREEN.get((c, sd), {}).get(k, frozenset()) and tr._shown(cell)[0] >= 70.0 and cell[2] >= 1 for c, sd, k, w, cell in found14))
check("until the worker has looked, a silent window stays silent even at 70%+ (the phone is told as it joins, never after)",
      tr.green_added() == {} and tr.green_ok("leg2_prime", COIN, "SHORT", at(15, 2))[0] is False and tr.green_windows("leg2_prime", COIN, "SHORT") == {"09–13", "13–17", "21–01"})
gsent.clear(); gfail[0] = False
aw.store = ws
aw.tg = types.SimpleNamespace(send=lambda text: (gsent.append(text) or ((False, "boom") if gfail[0] else (True, "ok"))), log_event=lambda *a_, **k_: None)
aw._GREEN_AUTO["fails"] = 0
n14 = aw._green_auto_tick(T14)
rows14 = ws.recent_by_stream(tr.AUTO_STREAM, 300)
m14 = gsent[0].split("\n") if gsent else []
check("the worker's look: one ledger row a window, and one ➕ message that names every one with the record it joined on",
      n14 == len(found14) > 4 and len(rows14) == n14 and {r["tier"] for r in rows14} == {"|".join(k) for k in keys14} and all(float(r["ts"]) == T14 for r in rows14)
      and len(gsent) == 1 and m14[0] == "➕ *ADDED TO YOUR GREEN LIST* · Tue 15 Dec · 10:30 PKT"
      and m14[1] == "silent windows that now read 70%+ won since 17 Nov: their bells ring from here"
      and "• coin shorts · second leg × PRIME · 01–05: 🟢 100% / +0.40R (1, thin)" in m14 and "• coin longs · PRIME × strong trigger · 09–13: 🟡 70% / -0.23R (10)" in m14
      and "• coin shorts · APEX V2 · 13–17: 🟢 83% / +0.67R (12)" in m14 and sum(1 for x in m14 if x.startswith("• ")) == min(n14, tr.CHECK_MAX_LINES)
      and m14[-1] == "A window stays on once it joins. Under 70% it keeps ringing and its light shows it."
      and len(gsent[0]) < 4096 and gsent[0].count("*") % 2 == 0 and "_" not in gsent[0] and "`" not in gsent[0], (n14, len(rows14), m14[:3]))
ok14, why14 = tr.green_ok("leg2_prime", COIN, "SHORT", at(15, 2))
check("from its row on the window rings: the list's gate, the worker's gate and the demo all read it as listed; a 50% window stays silent",
      ok14 is True and why14 == "leg2_prime coin shorts 01–05 PKT is on the green list (➕ joined at 70%+)"
      and aw._green("leg2_prime", COIN, "SHORT", at(15, 2)) is True and tr.demo_green("leg2_prime", COIN, "SHORT", at(15, 2))[0] is True
      and tr.green_ok("leg2_prime", COIN, "LONG", at(15, 14))[0] is False and aw._green("leg2_prime", COIN, "LONG", at(15, 14)) is False
      and tr.green_own("leg2_prime", COIN, "SHORT") == {"09–13", "13–17", "21–01"} and tr.green_windows("leg2_prime", COIN, "SHORT") == {"01–05", "09–13", "13–17", "21–01"}, why14)
check("the bell's window line marks a window that joined with ➕, and one he listed without it",
      tr.record_block("leg2_prime", COIN, "SHORT", at(15, 2)).split("\n")[-1] == "🕐 01–05 PKT · on your list ➕: 🟢 100% / +0.40R (1, thin)"
      and tr.record_block("leg2_prime", COIN, "LONG", at(15, 22)).split("\n")[-1] == "🕐 21–01 PKT · on your list: 🟢 100% / +0.10R (1, thin)", tr.record_block("leg2_prime", COIN, "SHORT", at(15, 2)))
gsent.clear()
aw._GREEN_AUTO["fails"] = 0
check("the next looks add nothing and send nothing, and so does a restart (both marks are in the ledger); the list's tag does not move when a window joins",
      aw._green_auto_tick(T14 + 600) == 0 and aw._green_auto_tick(T14 + 1200) == 0 and gsent == [] and len(ws.recent_by_stream(tr.AUTO_STREAM, 300)) == n14
      and [r["tier"] for r in ws.recent_by_stream(tr.AUTO_TOLD, 9)] == ["told"] and tr.green_list_tag() == TAG14)
con = ws._open()
for i14 in range(3):                                                     # the window that joined then loses three: 1 of 4
    seat14("leg2_prime", COIN, "SHORT", at(6, 2) + 60 * i14, -1.0)
for r14 in (0.5, -1.0):                                                  # a window he listed (longs 21–01) falls to 2 of 3
    seat14("leg2_prime", COIN, "LONG", at(6, 22) + (60 if r14 < 0 else 0), r14)
con.commit()
con.close()
fresh14()
check("nothing leaves by itself: the window that joined falls to 25% and still rings, with 🔴 on its line",
      tr.green_ok("leg2_prime", COIN, "SHORT", at(15, 2))[0] is True and aw._green("leg2_prime", COIN, "SHORT", at(15, 2)) is True
      and tr.record_block("leg2_prime", COIN, "SHORT", at(15, 2)).split("\n")[-1] == "🕐 01–05 PKT · on your list ➕: 🔴 25% / -0.65R (4, thin)",
      tr.record_block("leg2_prime", COIN, "SHORT", at(15, 2)))
check("… and a window he listed that falls under 70% keeps ringing, its light yellow",
      tr.green_ok("leg2_prime", COIN, "LONG", at(15, 22))[0] is True
      and tr.record_block("leg2_prime", COIN, "LONG", at(15, 22)).split("\n")[-1] == "🕐 21–01 PKT · on your list: 🟡 67% / -0.13R (3, thin)", tr.record_block("leg2_prime", COIN, "LONG", at(15, 22)))
LP14 = tr.green_list_card(T14)
h14 = LP14[1].split("\n")
check("the 📋 list: a window that joined sits under its bell marked ➕, the head counts them, a bell he never listed appears once it has one",
      stream_rows(LP14[1], "coin", "SHORT", "leg2_prime")[0] == "🔥🥇 *Second leg × PRIME* · rings 01–05, 09–13, 13–17, 21–01"
      and stream_rows(LP14[1], "coin", "SHORT", "leg2_prime")[1][0] == "• 01–05: 🔴 25% / -0.65R (4, thin) ➕"
      and stream_rows(LP14[1], "coin", "SHORT", "leg2_prime")[1][1].startswith("• 09–13: ") and not stream_rows(LP14[1], "coin", "SHORT", "leg2_prime")[1][1].endswith("➕")
      and stream_rows(LP14[1], "coin", "LONG", "apex_v2_long")[0] == "🏆 *APEX V2* · rings 09–13, 21–01"
      and stream_rows(LP14[1], "coin", "SHORT", "apex_v2_short")[0] == "🏆 *APEX V2* · rings 01–05, 09–13, 13–17, 17–21, 21–01"
      and re.fullmatch(r"➕ (\d+) joined by (itself|themselves) on reaching 70%\+", h14[4])
      and int(h14[4].split()[1]) == sum(1 for x in h14 if x.startswith("• ") and x.endswith(" ➕")) == sum(1 for k in tr.green_added() if k[0] == "coin")
      and all(len(x.encode("utf-16-le")) // 2 < 4096 and x.count("*") % 2 == 0 and "_" not in x and "`" not in x for x in LP14), h14[:6])
u14, e14, t14, _ = tr.green_check_cells(T14)
check("the Monday check: no window over the bar is left off the list, a joined window under the bar is named, and its last line states the rule",
      e14 == [] and t14 == 0 and "coin shorts · second leg × PRIME · 01–05" in [x[0] for x in u14] and "coin longs · PRIME × strong trigger · 09–13" in [x[0] for x in u14]
      and tr.green_check(T14).split("\n")[-1] == "A silent window joins your list by itself once it reads 70%+ won (➕). Nothing leaves it without your word.", (e14, t14))
con = ws._open()
seat14("leg2_prime", COIN, "SHORT", at(5, 6), 0.3)                      # shorts 05–09: its first trade, a win
con.commit()
con.close()
fresh14()
gsent.clear(); gfail[0] = True
n14b = aw._green_auto_tick(T14 + 1800)
check("a ➕ message Telegram refuses: the window has joined and rings all the same, and the message is not marked as told",
      n14b == 1 and len(gsent) == 1 and tr.green_ok("leg2_prime", COIN, "SHORT", at(15, 6))[0] is True and len(ws.recent_by_stream(tr.AUTO_TOLD, 9)) == 1)
gfail[0] = False
n14c = aw._green_auto_tick(T14 + 2400)
check("… it goes at the next look, naming only the window that was not told yet",
      n14c == 0 and len(gsent) == 2 and sum(1 for x in gsent[1].split("\n") if x.startswith("• ")) == 1
      and "• coin shorts · second leg × PRIME · 05–09: 🟢 100% / +0.30R (1, thin)" in gsent[1].split("\n") and len(ws.recent_by_stream(tr.AUTO_TOLD, 9)) == 2, gsent[1:])
con = ws._open()
seat14("leg2_prime", COIN, "SHORT", at(5, 18), 0.2)                     # shorts 17–21: a win
con.commit()
con.close()
fresh14()
gsent.clear(); gfail[0] = True
res14 = [aw._green_auto_tick(T14 + 3000 + 600 * i14) for i14 in range(5)]
gfail[0] = False
check("refused three times: the message is given up (the window rings and the 📋 list shows it), and nothing more is sent for it",
      res14 == [1, 0, 0, 0, 0] and len(gsent) == 3 and [r["tier"] for r in ws.recent_by_stream(tr.AUTO_TOLD, 9)][0] == "gave-up"
      and aw._green_auto_tick(T14 + 7200) == 0 and len(gsent) == 3 and tr.green_ok("leg2_prime", COIN, "SHORT", at(15, 18))[0] is True, (res14, len(gsent)))
con = ws._open()
for i14 in range(2):                                                     # longs 13–17 rise from 1 of 2 to 3 of 4
    seat14("leg2_prime", COIN, "LONG", at(6, 14) + 60 * i14, 0.5)
con.commit()
con.close()
fresh14()
gsent.clear()
aw.TG_GREEN_AUTO = False
check("the worker's switch off: no new window joins (it stays silent), the ones that joined keep ringing",
      aw._green_auto_tick(T14 + 9000) == 0 and gsent == [] and tr.green_ok("leg2_prime", COIN, "LONG", at(15, 14))[0] is False and tr.green_ok("leg2_prime", COIN, "SHORT", at(15, 2))[0] is True)
aw.TG_GREEN_AUTO = True
check("back on: a silent window that climbed to 75% joins, and its message names it",
      aw._green_auto_tick(T14 + 9600) == 1 and len(gsent) == 1 and "• coin longs · second leg × PRIME · 13–17: 🟢 75% / +0.12R (4, thin)" in gsent[0].split("\n")
      and tr.green_ok("leg2_prime", COIN, "LONG", at(15, 14))[0] is True, gsent[:1])
ws.record_signal(tr.AUTO_STREAM, {"tier": "nonsense"}, ts=1.0)
ws.record_signal(tr.AUTO_STREAM, {"tier": "coin|UP|leg2_prime|01–05"}, ts=1.0)
ws.record_signal(tr.AUTO_STREAM, {"tier": "coin|SHORT|leg2_prime|01–05", "rec": "later"}, ts=T14 + 99999)
fresh14()
check("a row that is not a window is ignored, and a window's first row is the one that counts",
      all(len(k) == 4 and k[1] in ("LONG", "SHORT") for k in tr.green_added()) and tr.green_added()[("coin", "SHORT", "leg2_prime", "01–05")] == (T14, "🟢 100% / +0.40R (1, thin)"))
tr.AUTO_ADD = False
fresh14()
gsent.clear()
check("AUTO_ADD off: the list is GREEN alone again (a joined window is silent), nothing is scanned or sent, and the tag and the last lines say so",
      tr.green_windows("leg2_prime", COIN, "SHORT") == {"09–13", "13–17", "21–01"} and tr.green_ok("leg2_prime", COIN, "SHORT", at(15, 2))[0] is False
      and tr.green_auto_scan(T14) == [] and aw._green_auto_tick(T14 + 12000) == 0 and gsent == [] and tr.green_added() == {} and tr.green_list_tag() != TAG14
      and tr.green_check(T14).split("\n")[-1] == "Nothing moves on or off the list by itself: it changes only on your word."
      and tr.green_list_card(T14)[1].split("\n")[-1] == "The list changes only on your word. 🗓 The Monday check names any window that falls under the bar."
      and "➕" not in tr.green_list_card(T14)[1])
tr.AUTO_ADD = True
fresh14()
aw.store = types.SimpleNamespace()
check("an error never leaves the worker's look", aw._green_auto_tick(T14 + 13000) == 0 and tr.green_ok("leg2_prime", COIN, "SHORT", at(15, 2))[0] is True)
aw.store = ws
PG = io.open(os.path.join(ROOT, "tg_bells_page.py"), encoding="utf-8").read()
check("the Bells page states the rule and lists the windows that joined",
      "➕ Since 11 Dec a silent window joins by itself" in PG and "Nothing leaves the list by itself" in PG and "Nothing moves on or off the list by itself" not in PG
      and "def _joined_block() -> None:" in PG and PG.index("    _send_block()") < PG.index("    _joined_block()") and "_tr.green_added()" in PG)

print(f"\n{PASS} passed, {len(FAIL)} failed")
for f in FAIL:
    print("FAIL:", f)
sys.exit(1 if FAIL else 0)
