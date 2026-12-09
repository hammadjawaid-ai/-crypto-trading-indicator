"""Guard — 📮 THE SEND LOG (user 2026-12-10: "I havent recieved a single buzz after the change please check and
confirm on telegram its not buzzing any signal that we confirmed to deploy"). Every message handed to Telegram leaves
a row with Telegram's answer, every bell the green list keeps off the phone leaves one with the reason, the Bells page
reads the file. No network, no Telegram. Run: .venv\\Scripts\\python.exe .tg_sendlog_test.py
"""
import io
import json
import os
import sys
import tempfile

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
TMP = tempfile.mkdtemp(prefix="tgsendlog_")
os.environ["STATE_DIR"] = TMP
os.environ["WORKER_DB_PATH"] = os.path.join(TMP, "worker.db")
import config               # noqa: E402
import telegram_notify as tg  # noqa: E402

PASS, FAIL = 0, []


def check(name, cond, detail=""):
    global PASS
    if cond:
        PASS += 1
        print(f"  ✅ {name}")
    else:
        FAIL.append(name)
        print(f"  ❌ {name} {detail}")


PATH = str(config.state_path(tg.LOG_FILE))
check("the log lives in the state folder", PATH.startswith(TMP) and PATH.endswith(".tg_send_log.json"), PATH)

print("1. nothing is written where Telegram is not configured")
tg._TOKEN, tg._CHATS = "", []
tg.log_event("sent", "x")
ok, msg, ids = tg.send_thread("*hello*")
check("no keys: the send says so and leaves no file", ok is False and "not configured" in msg and not os.path.exists(PATH), msg)

print("2. a send leaves a row with Telegram's answer, without the keys in it")
tg._TOKEN, tg._CHATS = "123456:SECRETTOKEN", ["555000111"]
answers = []
tg._send_one = lambda cid, text, silent, reply_to=None: answers.pop(0)
answers.append((True, "sent", 42))
ok, msg, ids = tg.send_thread("💥🥇 *PRIME × STRONG TRIGGER — UNI LONG · TAKE · 21:20 PKT*\nentry `3.969`")
rows = tg.read_log()
check("accepted: one 'sent' row with the first line, Markdown marks off", ok and len(rows) == 1 and rows[0]["kind"] == "sent"
      and rows[0]["head"] == "💥🥇 PRIME × STRONG TRIGGER — UNI LONG · TAKE · 21:20 PKT" and rows[0]["msg"] == "sent to 1/1", rows)
answers.append((False, 'HTTP 403: {"ok":false,"error_code":403,"description":"Forbidden: bot was blocked by the user"}', None))
ok, msg = tg.send("🗓 *WEEKLY GREEN LIST CHECK*")
rows = tg.read_log()
check("refused: a 'failed' row with Telegram's own words", ok is False and len(rows) == 2 and rows[1]["kind"] == "failed"
      and "bot was blocked by the user" in rows[1]["msg"] and rows[1]["head"] == "🗓 WEEKLY GREEN LIST CHECK", rows[-1])
answers.append((False, "send failed: HTTPSConnectionPool(host='api.telegram.org'): Max retries exceeded with url: "
                       "/bot123456:SECRETTOKEN/sendMessage", None))
tg.send("x")
raw = io.open(PATH, encoding="utf-8").read()
check("the token and the chat id never reach the file", "SECRETTOKEN" not in raw and "555000111" not in raw and "Max retries" in raw, raw[-200:])
check("the send's own result is unchanged for its caller", msg.startswith("555000111: HTTP 403"), msg)
check("the file is plain JSON, oldest first", [r["kind"] for r in json.loads(raw)] == ["sent", "failed", "failed"])

print("3. the caps: sends and silent bells are trimmed apart")
for i in range(tg.LOG_KEEP_SILENT + 25):
    tg.log_event("silent", f"💎⚡ CONVICTION REVIVAL — S{i} LONG", "conv_revival stock longs: 21–01 PKT is not on the green list")
rows = tg.read_log()
check("a flood of silent bells never pushes a send out", sum(1 for r in rows if r["kind"] == "silent") == tg.LOG_KEEP_SILENT
      and sum(1 for r in rows if r["kind"] != "silent") == 3 and rows[-1]["head"].endswith(f"S{tg.LOG_KEEP_SILENT + 24} LONG"), len(rows))
for i in range(tg.LOG_KEEP_SENDS + 10):
    tg.log_event("sent", f"m{i}", "sent to 1/1")
rows = tg.read_log()
check("the sends keep their own cap", sum(1 for r in rows if r["kind"] != "silent") == tg.LOG_KEEP_SENDS
      and sum(1 for r in rows if r["kind"] == "silent") == tg.LOG_KEEP_SILENT, len(rows))
tg._LOG.clear()
tg._LOG_STATE["loaded"] = False
tg.log_event("sent", "after a restart", "sent to 1/1")
rows = tg.read_log()
check("a restart keeps the rows on disk and adds to them", rows[-1]["head"] == "after a restart" and len(rows) == tg.LOG_KEEP_SENDS + tg.LOG_KEEP_SILENT, len(rows))
io.open(PATH, "w", encoding="utf-8").write("not json")
check("a broken file reads as empty and never raises", tg.read_log() == [])
tg._LOG.clear()
tg._LOG_STATE["loaded"] = False
os.remove(PATH)

print("4. the worker: a bell the list keeps off the phone says why")
import agent_worker as aw   # noqa: E402
import tg_roster as tr      # noqa: E402
aw.tg._TOKEN, aw.tg._CHATS = "123456:SECRETTOKEN", ["555000111"]
STK = sorted(config.BSTOCK_PERP)[0]
import calendar             # noqa: E402
at = lambda d, h: calendar.timegm((2026, 12, d, h, 0, 0)) - 5 * 3600      # noqa: E731   a PKT wall time
check("on the list: rings, no row", aw._green("prime_trig", "UNIUSDT", "LONG", at(9, 22)) is True and tg.read_log() == [])
check("off the list: silent", aw._green("conv_revival", STK, "LONG", at(9, 22)) is False)
rows = tg.read_log()
check("…and the log names the bell, the name, the side and the reason", len(rows) == 1 and rows[0]["kind"] == "silent"
      and rows[0]["head"] == f"💎⚡ CONVICTION REVIVAL — {STK.replace('USDT', '')} LONG"
      and rows[0]["msg"] == "conv_revival stock longs: 21–01 PKT is not on the green list", rows)
W = io.open(os.path.join(ROOT, "agent_worker.py"), encoding="utf-8").read()
check("the worker writes it from _green only, inside a try", W.count('tg.log_event("silent"') == 1
      and W.index("def _green(key, symbol, side") < W.index('tg.log_event("silent"') < W.index("def _green_weekly(now)"))
N = io.open(os.path.join(ROOT, "telegram_notify.py"), encoding="utf-8").read()
check("every send goes through the one funnel that logs", N.count("log_event(\"sent\" if oks else \"failed\", text, _res[1])") == 1
      and N.count("def send(") == 1 and "ok, msg, _ids = send_thread(text, None, silent)" in N)

print("5. the Bells page: one line that answers 'did it buzz'")
sys.modules.setdefault("streamlit", type(sys)("streamlit"))
st = sys.modules["streamlit"]
if not hasattr(st, "cache_data"):
    st.cache_data = lambda **k: (lambda f: f)
import tg_bells_page as bp  # noqa: E402
NOW = 2_000_000_000.0
row = lambda kind, ago, head="h", msg="": {"ts": NOW - ago, "kind": kind, "head": head, "msg": msg}     # noqa: E731
check("no keys: says the keys are missing", bp.send_summary([], False, NOW)[:2] == ("❌", "The Telegram keys are missing on this server: nothing can be sent."))
check("keys, no send yet: says so", bp.send_summary([row("silent", 60)], True, NOW)[0] == "⚪")
m, line, c = bp.send_summary([row("failed", 9000, msg="old"), row("sent", 720, "💥🥇 PRIME × STRONG TRIGGER — QNT SHORT"), row("silent", 60)], True, NOW)
check("last send accepted: ✅ with its age and its first line", m == "✅" and line == "Telegram accepted the last message 12 min ago: 💥🥇 PRIME × STRONG TRIGGER — QNT SHORT"
      and c == {"sent": 1, "failed": 1, "silent": 1}, (m, line, c))
m, line, c = bp.send_summary([row("sent", 99999), row("failed", 600, msg="HTTP 403: blocked"), row("failed", 300, msg="HTTP 403: Forbidden")], True, NOW)
check("last sends refused: ❌ with the count and Telegram's words", m == "❌" and line == "Telegram refused the last 2 messages (latest 5 min ago): HTTP 403: Forbidden"
      and c == {"sent": 0, "failed": 2, "silent": 0}, (m, line, c))
P = io.open(os.path.join(ROOT, "tg_bells_page.py"), encoding="utf-8").read()
check("the page draws the block once, above the bells", P.count("    _send_block()\n") == 1 and P.index("    _send_block()\n") < P.index("        recs = _records()"))

print(f"\n{PASS} passed, {len(FAIL)} failed")
for f in FAIL:
    print("FAIL:", f)
sys.exit(1 if FAIL else 0)
