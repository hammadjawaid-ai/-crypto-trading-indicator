"""🔔 Telegram Bells — the page (user 2026-11-17: "for every telegram streams we have show me the wn rates so I can
see or mute from my mobile phone"). Built for a phone: one card per bell with its record, and, when the page is
opened with the admin link, a switch on each bell that has one. Light by design: two ledger reads cached five
minutes and nothing from the scanner; app.py draws it before its shared header and then stops."""
from __future__ import annotations

import html
import time

import streamlit as st

import tg_switches as ts

SECTION = "🔔 Telegram Bells"


@st.cache_data(ttl=300, show_spinner=False)
def _records() -> dict:
    import worker_store
    con = worker_store._open()
    try:
        return ts.records(con)
    finally:
        con.close()


def _rec(c: dict | None) -> str:
    if not c or not c.get("n"):
        return "<span style='opacity:.5'>no closed trades</span>"
    col = "#34c26b" if c["r"] > 0 else "#ff6b6b" if c["r"] < 0 else "inherit"
    return f"<b>{c['win'] * 100:.0f}%</b> · <span style='color:{col}'>{c['r']:+.2f}R</span> · {c['n']}"


def _pkt(ts) -> str:
    return time.strftime("%d %b %H:%M", time.gmtime(float(ts or 0) + 5 * 3600))


def _ago(sec: float) -> str:
    sec = max(0.0, float(sec))
    return f"{sec / 60:.0f} min ago" if sec < 5400 else f"{sec / 3600:.1f} h ago" if sec < 172800 else f"{sec / 86400:.0f} days ago"


def send_summary(rows: list, keys: bool, now: float) -> tuple:
    """-> (mark, line, counts): the one line at the head of the 📮 block and the last 24 hours in numbers.
    rows = telegram_notify.read_log() (oldest first); keys = whether this server holds the Telegram keys."""
    sends = [r for r in rows if r.get("kind") in ("sent", "failed")]
    day = [r for r in rows if now - float(r.get("ts") or 0) <= 86400]
    counts = {k: sum(1 for r in day if r.get("kind") == k) for k in ("sent", "failed", "silent")}
    if not keys:
        return "❌", "The Telegram keys are missing on this server: nothing can be sent.", counts
    if not sends:
        return "⚪", "No message has been handed to Telegram since this log began: the next one shows here.", counts
    last = sends[-1]
    age = _ago(now - float(last.get("ts") or 0))
    if last.get("kind") == "sent":
        return "✅", f"Telegram accepted the last message {age}: {last.get('head') or ''}", counts
    run = 0
    for r in reversed(sends):
        if r.get("kind") != "failed":
            break
        run += 1
    return "❌", (f"Telegram refused the last {run} message{'s' if run != 1 else ''} (latest {age}): "
                 f"{last.get('msg') or 'no reason given'}"), counts


def _send_block() -> None:
    """📮 What Telegram answered (2026-12-10): the worker's own log of the messages it handed to Telegram and of the
    bells the green list kept off the phone. One small file read; nothing is sent from here."""
    try:
        import telegram_notify as tgn
        rows, keys = tgn.read_log(), tgn.enabled()
    except Exception as exc:
        st.caption(f"📮 The send log could not be read: {exc}")
        return
    now = time.time()
    mark, line, c = send_summary(rows, keys, now)
    col = "#1f9d55" if mark == "✅" else "#d64545" if mark == "❌" else "#888"
    st.markdown(f"<div style='font-size:.9rem;margin:0 0 6px;padding:8px 10px;border-left:3px solid {col};background:rgba(128,128,128,.08)'>"
                f"<b>📮 What Telegram answered</b><br>{mark} {html.escape(line)}<br>"
                f"<span style='opacity:.75'>last 24 hours: accepted {c['sent']} · refused {c['failed']} · "
                f"kept off the phone by your list {c['silent']}</span></div>", unsafe_allow_html=True)
    if rows:
        with st.expander(f"the last {min(len(rows), 60)} rows, newest first", expanded=False):
            word = {"sent": "✅ sent", "failed": "❌ refused", "silent": "🔕 off the list"}
            st.text("\n".join(
                f"{_pkt(r.get('ts'))} PKT · {word.get(r.get('kind'), r.get('kind'))} · {r.get('head') or ''}"
                + (f" · {r.get('msg')}" if r.get("kind") != "sent" and r.get("msg") else "")
                for r in reversed(rows[-60:])))


def _joined_block() -> None:
    """➕ The 70% rule (2026-12-11): the windows that joined the list by themselves (tg_roster.green_added, read from
    the worker's ledger), newest first. Display only; nothing is changed from here."""
    try:
        import tg_roster as _tr
        if not _tr.AUTO_ADD:
            return
        add = sorted(_tr.green_added().items(), key=lambda kv: -kv[1][0])
    except Exception as exc:
        st.caption(f"➕ The joined windows could not be read: {exc}")
        return
    if not add:
        st.caption("➕ The 70% rule: no silent window has joined the list yet. One joins when its own record since 17 Nov reads 70% or more won.")
        return
    with st.expander(f"➕ joined by the 70% rule: {len(add)} window{'' if len(add) == 1 else 's'}, newest first", expanded=False):
        st.text("\n".join(f"{_pkt(ts)} PKT · {_tr.green_auto_label(cls, sd, key, w)} · joined at {rec or '70%+'}"
                          for (cls, sd, key, w), (ts, rec) in add))


def render(admin: bool = False) -> None:
    st.markdown("<div style='font-size:1.7rem;font-weight:800;letter-spacing:-.02em'>🔔 Telegram Bells</div>"
                "<div style='opacity:.7;font-size:.88rem;margin:2px 0 10px'>The phone roster since 17 Nov: bells marked 🏦 ring on tokenized stocks "
                "only, bells marked 🪙 on coins only, then what is off the roster. 🎮 = a stream the demo trades. Each with its record on coins and on "
                "stocks. Win rate · average result per trade in R · closed trades.</div>"
                "<div style='font-size:.86rem;margin:0 0 10px;padding:8px 10px;border-left:3px solid #1f9d55;background:rgba(31,157,85,.08)'>"
                "<b>🟢 Since 9 Dec only the green list rings.</b> A bell rings only in the PKT windows listed for its class and side "
                "(first switch below); everything else keeps recording in silence. "
                "<b>Stocks, longs:</b> conviction revival 01–05, 05–09, 13–17 · strong trigger 01–05, 05–09, 13–17 · star 09–13, 21–01 · "
                "confirmed entry 09–13, 13–17, 21–01. <b>Stocks, shorts:</b> conviction revival 01–05, 13–17, 21–01 · strong trigger 09–13 · "
                "confirmed entry 09–13, 21–01. <b>Stock dip bell:</b> either side, under any conviction revival that rang, with the dip entries' own record and its lights. "
                "<b>Strong trigger × Kronos</b> (a stock fire that rings there does not also ring the plain strong trigger bell): stocks, longs every hour · "
                "stocks, shorts 01–05, 05–09, 09–13, 13–17, 17–21 · coins, longs and shorts every hour. Each window prints its own light: the four that read under 70% on 9 Dec ring with theirs. "
                "<b>Coins, longs:</b> second leg × PRIME 01–05, 05–09, 17–21, 21–01 · conviction revival 13–17, 21–01 · gated star 21–01 · "
                "PRIME × strong trigger 21–01, 01–05 · APEX V2 21–01. <b>Coins, shorts:</b> second leg × PRIME 09–13, 13–17, 21–01 · PRIME × strong trigger 01–05, 05–09, 09–13, 21–01 · "
                "conviction revival 09–13, 21–01 · confirmed entry 21–01 · gated star 09–13 · APEX V2 01–05, 09–13, 17–21, 21–01. <b>Your bar is 70%:</b> every bell ends with its record before and after the stop change and in its own window, each with a light (🟢 70% or more with the average trade above zero · 🟡 60 to 70% · 🔴 under 60%), and every Monday 09:00 PKT the worker sends one check of the list (windows on it now under 70%, windows off it now at 70% or more). <b>➕ Since 11 Dec a silent window joins by itself</b> once its own record since 17 Nov reads 70% or more won, even on one trade (every stream; your phone gets a ➕ line, and the block below lists them). Nothing leaves the list by itself: under 70% a window keeps ringing and its light shows it. <b>🎮 Since 10 Dec the Demo book seats this list:</b> the same class, side and window that ring here, one seat a name, a window that joined by the 70% rule included (star × take-now seats only in such a window); the dip bell takes no seat of its own.</div>",
                unsafe_allow_html=True)
    st.caption("A win is a trade that closed above zero. The desk's R runs about 0.11 to 0.16R generous (10 Nov audit), so read "
               "+0.1R as roughly break-even. Small counts are noise: under about 30 trades a win rate says little.")
    _send_block()
    _joined_block()
    try:
        recs = _records()
    except Exception as exc:
        recs = {}
        st.warning(f"The desk ledger could not be read: {exc}")
    rows = ts.status()
    if admin:
        st.caption("Switches take effect at the worker's next cycle, a few minutes at most. A muted bell keeps recording; only the phone goes quiet.")
    else:
        st.caption("Open this page with the admin link to switch bells on and off.")
    for r in rows:
        c = recs.get(r["tier"]) if r["tier"] else None
        chip = (("<span style='background:#1f9d55;color:#fff;border-radius:999px;padding:2px 9px;font-size:.72rem;font-weight:700'>RINGING · no switch</span>" if r.get("fixed")
                 else "<span style='background:#5b6472;color:#fff;border-radius:999px;padding:2px 9px;font-size:.72rem;font-weight:700'>SILENT · no switch</span>") if r["on"] is None
                else "<span style='background:#1f9d55;color:#fff;border-radius:999px;padding:2px 9px;font-size:.72rem;font-weight:700'>RINGING</span>" if r["on"]
                else "<span style='background:#b02a2a;color:#fff;border-radius:999px;padding:2px 9px;font-size:.72rem;font-weight:700'>MUTED</span>")
        if r["flag"] in ("TG_GREEN_ONLY", "TG_GREEN_WEEKLY"):     # 🟢 🗓 a rule and a weekly message, not bells: ON / OFF, never RINGING / MUTED
            chip = (f"<span style='background:{'#1f9d55' if r['on'] else '#b02a2a'};color:#fff;border-radius:999px;padding:2px 9px;"
                    f"font-size:.72rem;font-weight:700'>{'ON' if r['on'] else 'OFF'}</span>")
        body = ("<table style='font-size:.84rem;line-height:1.6;border-collapse:collapse;width:100%;margin-top:4px'>"
                "<tr style='opacity:.6;font-size:.74rem'><td></td><td>All history</td><td>Last 14 days</td></tr>"
                f"<tr><td style='padding-right:10px'>Crypto</td><td>{_rec(c['all'])}</td><td>{_rec(c['recent'])}</td></tr>"
                f"<tr><td style='padding-right:10px'>Stocks</td><td>{_rec(c['tok'])}</td><td>{_rec(c.get('tok_recent'))}</td></tr></table>" if c
                else "<div style='font-size:.86rem;opacity:.6'>no desk record of its own</div>")
        note = f"<div style='font-size:.76rem;opacity:.6'>{html.escape(r['note'])}</div>" if r["note"] else ""
        box = st.container(border=True)
        box.markdown(f"<div style='font-weight:700;font-size:1rem'>{html.escape(r['label'])} &nbsp;{chip}</div>{note}{body}", unsafe_allow_html=True)
        if admin and r["flag"]:
            new = box.toggle("Only the green list rings" if r["flag"] == "TG_GREEN_ONLY"
                             else "Send the weekly check" if r["flag"] == "TG_GREEN_WEEKLY" else "Ring on the phone",
                             value=bool(r["on"]), key=f"tgsw_{r['flag']}")
            if new != bool(r["on"]):
                if ts.set_switch(r["flag"], new):
                    st.rerun()
                else:
                    box.error("Could not save the switch.")
    st.caption(f"Updated {time.strftime('%H:%M:%S', time.gmtime())} UTC · records refresh every five minutes.")
