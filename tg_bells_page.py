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
                "<b>Stocks and coins, both sides:</b> strong trigger × Kronos every hour (a stock fire that rings there does not also ring the plain strong trigger bell). "
                "<b>Coins:</b> second leg × PRIME every hour. <b>Coins, longs:</b> conviction revival 13–17, 21–01 · gated star 21–01 · "
                "PRIME × strong trigger 21–01, 01–05 · APEX V2 21–01. <b>Coins, shorts:</b> PRIME × strong trigger 01–05, 05–09, 09–13, 21–01 · "
                "conviction revival 09–13, 21–01 · confirmed entry 21–01 · gated star 09–13 · APEX V2 01–05, 09–13, 17–21, 21–01. <b>Your bar is 70%:</b> every bell ends with its record before and after the stop change and in its own window, each with a light (🟢 70% or more with the average trade above zero · 🟡 60 to 70% · 🔴 under 60%), and every Monday 09:00 PKT the worker sends one check of the list (windows on it now under 70%, windows off it now at 70% or more). Nothing moves on or off the list by itself.</div>",
                unsafe_allow_html=True)
    st.caption("A win is a trade that closed above zero. The desk's R runs about 0.11 to 0.16R generous (10 Nov audit), so read "
               "+0.1R as roughly break-even. Small counts are noise: under about 30 trades a win rate says little.")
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
