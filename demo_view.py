"""🎮 What the Demo page prints about a seat (user 2026-12-11: "on demo trading it should show the emoji with every
opened trade and closed histroy should also mentione dwhat time it got closed after the signal like how much time it
took to hit tp or sl and also add the moji of green red signal into it as welll").

Pure text helpers, no state and no network: the page calls them on the demo's own records.
  · name(src)      the stream as its bell is named on the phone ("💎✅ Confirmed entry")
  · took(rec)      how long a closed trade ran: from its signal (sig_at, seats opened since this change) or, on an
                   older record, from the seat's open, to the close ("3h 20m")
  · result(rec)    🟢 closed in profit / 🔴 closed at a loss, with what closed it (TP · SL · BE · time · closed at live)
  · lamp(rec)      the light and record of the seat's own cell on the list as the seat opened ("🟢 88% / +0.45R (16)").
                   It is stamped by the engine at the open and carried to the close, so a closed trade shows the light
                   it opened on and never one its own result has since moved; "—" on a record from before the stamp.
  · lamp_now(pos)  for an OPEN seat without a stamp: the same cell read now (the trade has not closed, so its own
                   result is not in it).
Guard: .demo_view_test.py
"""
from __future__ import annotations

NO_LAMP = "—"


def name(src) -> str:
    try:
        import tg_roster
        return tg_roster.demo_name(src)
    except Exception:
        return str(src or "")


def _span(sec: float) -> str:
    m = int(max(0.0, float(sec)) // 60)
    if m < 60:
        return f"{m}m"
    h, m = divmod(m, 60)
    if h < 24:
        return f"{h}h {m:02d}m"
    d, h = divmod(h, 24)
    return f"{d}d {h}h"


def took(rec: dict) -> str:
    """'' when the record holds no usable times (it never guesses)."""
    try:
        end = float(rec.get("closed_at") or 0)
        start = float(rec.get("sig_at") or 0) or float(rec.get("opened_at") or 0)
        if end <= 0 or start <= 0 or end < start:
            return ""
        return _span(end - start)
    except (TypeError, ValueError, AttributeError):
        return ""


def hit(reason) -> str:
    """What closed the seat, from the engine's own reason text."""
    r = str(reason or "").lower()
    if "cut-over" in r or "replaced by" in r or "closed at live" in r:
        return "closed at live"
    if r.startswith("time") or "ladder cut" in r:
        return "time"
    if "tp1 lock" in r:
        return "trail"
    if r.startswith("be stop"):
        return "BE"
    if "tp1" in r or "tp2" in r or "bank" in r:
        return "TP"
    if "stop" in r or r == "sl":
        return "SL"
    return "other"


def result(rec: dict) -> str:
    """'🟢 TP' / '🔴 SL': the colour is the booked money after fees (above zero = 🟢), the word is what closed it."""
    try:
        pnl = float(rec.get("pnl") or 0)
    except (TypeError, ValueError, AttributeError):
        return ""
    return f"{'🟢' if pnl > 0 else '🔴'} {hit(rec.get('reason'))}"


def lamp(rec: dict) -> str:
    try:
        return str(rec.get("lamp") or "") or NO_LAMP
    except AttributeError:
        return NO_LAMP


def lamp_now(pos: dict) -> str:
    """The stamp when the seat has one; else the cell read now. '' when it cannot be read."""
    try:
        if pos.get("lamp"):
            return str(pos["lamp"])
        import tg_roster
        ts = float(pos.get("sig_at") or 0) or float(pos.get("opened_at") or 0)
        return tg_roster.demo_lamp(pos.get("src"), pos.get("symbol"), pos.get("side"), ts) if ts > 0 else ""
    except Exception:
        return ""
