"""Telegram push for the 24/7 worker — send the best setups to your phone.

Uses the Telegram Bot API (no extra dependency, just `requests`). Set
TELEGRAM_BOT_TOKEN + TELEGRAM_CHAT_ID (see README_WORKER.md). Fails soft:
if unconfigured or the network hiccups, it never raises — the worker keeps
scanning and storing regardless.

🧵 THREADS (user 2026-10-05): send_thread() returns the message id per chat
so a later message can be posted as a REPLY to it — the ⏱ verdict, ⭐⚡ GO
and ❄️ freeze land inside the fire's own thread. send() is unchanged for
every existing caller.
"""
from __future__ import annotations

import json
import os
import threading
import time

import requests

import config

_TOKEN = (getattr(config, "TELEGRAM_BOT_TOKEN", "") or "").strip()
_CHAT = (getattr(config, "TELEGRAM_CHAT_ID", "") or "").strip()

# 📱 SECOND PHONE (user 2026-08-31): TELEGRAM_CHAT_ID accepts a
# COMMA-SEPARATED list — every buzz goes to every id. One id behaves
# exactly as before (nothing changes for existing setups); add a
# second id and both phones/accounts get the same alerts. A send is
# "ok" if at least one destination accepted it, so one dead id can
# never silence the others.
_CHATS = [c.strip() for c in _CHAT.split(",") if c.strip()]


def enabled() -> bool:
    return bool(_TOKEN and _CHATS)


# 📮 THE SEND LOG (2026-12-10, user: "I havent recieved a single buzz after the change please check and confirm on
# telegram its not buzzing any signal that we confirmed to deploy"). Until now the only trace of what Telegram
# answered was a line in the server's console, which nobody but Render keeps. Every message the worker hands to
# Telegram now leaves one row here (accepted, or refused with Telegram's own words), and every entry bell the green
# list keeps off the phone leaves one with the reason (agent_worker._green). The 🔔 Telegram Bells page reads the
# file, so "did it buzz, and if not why" is answered from the page. Rows are written only where the keys exist (the
# server); the token and the chat ids never reach the file. It changes no send.
LOG_FILE = ".tg_send_log.json"
LOG_KEEP_SENDS = 80            # the last messages handed to Telegram (accepted or refused)
LOG_KEEP_SILENT = 60           # the last bells the list kept off the phone
_LOG_LOCK = threading.Lock()
_LOG: list = []
_LOG_STATE = {"loaded": False}


def _scrub(s) -> str:
    """A result text with the bot token and the chat ids taken out (a network error can carry the request URL)."""
    out = str(s or "")
    for _secret_part in [_TOKEN] + list(_CHATS):
        if _secret_part:
            out = out.replace(_secret_part, "…")
    return out


def _head(text) -> str:
    """The first line of a message, without Markdown marks, cut to 90 characters."""
    line = str(text or "").strip().split("\n", 1)[0]
    for _ch in "*`_":
        line = line.replace(_ch, "")
    return line.strip()[:90]


def log_event(kind: str, head, msg="") -> None:
    """One row in the send log. kind: "sent" (Telegram accepted it) · "failed" (Telegram or the network refused it)
    · "silent" (the worker kept an entry bell off the phone; msg = why). Nothing is written where Telegram is not
    configured (a laptop, a test). Never raises."""
    if not enabled():
        return
    try:
        row = {"ts": round(time.time(), 1), "kind": str(kind), "head": _head(head), "msg": _scrub(msg)[:170]}
        with _LOG_LOCK:
            if not _LOG_STATE["loaded"]:
                _LOG_STATE["loaded"] = True
                _old = read_log()
                if _old:
                    _LOG[:0] = _old
            _LOG.append(row)
            _sends = [r for r in _LOG if r.get("kind") != "silent"][-LOG_KEEP_SENDS:]
            _quiet = [r for r in _LOG if r.get("kind") == "silent"][-LOG_KEEP_SILENT:]
            _LOG[:] = sorted(_sends + _quiet, key=lambda r: float(r.get("ts") or 0))
            _path = str(config.state_path(LOG_FILE))
            with open(_path + ".tmp", "w", encoding="utf-8") as _fh:
                json.dump(_LOG, _fh, ensure_ascii=False)
            os.replace(_path + ".tmp", _path)
    except Exception:
        pass


def read_log() -> list:
    """The send log as the worker last wrote it, oldest first (any process may read it). [] when there is none."""
    try:
        with open(config.state_path(LOG_FILE), encoding="utf-8") as _fh:
            rows = json.load(_fh)
        return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []
    except Exception:
        return []


def _send_one(chat_id: str, text: str, silent: bool,
              reply_to: int | None = None) -> tuple[bool, str, int | None]:
    try:
        payload = {
            "chat_id": chat_id,
            "text": text,
            "parse_mode": "Markdown",
            "disable_web_page_preview": True,
            "disable_notification": bool(silent),
        }
        if reply_to:
            # the reply still goes out if the parent was deleted
            payload["reply_to_message_id"] = int(reply_to)
            payload["allow_sending_without_reply"] = True
        r = requests.post(
            f"https://api.telegram.org/bot{_TOKEN}/sendMessage",
            json=payload, timeout=10)
        j = {}
        try:
            j = r.json() or {}
        except Exception:
            j = {}
        if r.ok and j.get("ok"):
            mid = (j.get("result") or {}).get("message_id")
            return (True, "sent", int(mid) if mid is not None else None)
        return (False, f"HTTP {r.status_code}: {r.text[:100]}", None)
    except Exception as exc:
        return (False, f"send failed: {exc}", None)


def send_thread(text: str, reply_to: dict | None = None,
                silent: bool = False) -> tuple[bool, str, dict]:
    """Send one Markdown message to every configured chat and return the
    message ids per chat: (ok, msg, {chat_id: message_id}). Pass a previous
    call's ids dict as reply_to and the new message lands as a reply in each
    chat where that parent exists. ok when at least one destination
    accepted."""
    if not enabled():
        return (False, "Telegram not configured "
                       "(set TELEGRAM_BOT_TOKEN + TELEGRAM_CHAT_ID).", {})
    oks, errs, ids = 0, [], {}
    for _cid in _CHATS:
        _parent = None
        try:
            _parent = (reply_to or {}).get(_cid)
        except Exception:
            _parent = None
        ok, msg, mid = _send_one(_cid, text, silent, _parent)
        if ok:
            oks += 1
            if mid is not None:
                ids[_cid] = mid
        else:
            errs.append(f"{_cid}: {msg}")
    if oks:
        _res = (True, f"sent to {oks}/{len(_CHATS)}"
                      + (f" · failed {'; '.join(errs)}" if errs else ""), ids)
    else:
        _res = (False, "; ".join(errs) or "no destinations", {})
    log_event("sent" if oks else "failed", text, _res[1])      # 📮 what Telegram answered (never raises)
    return _res


def send(text: str, silent: bool = False) -> tuple[bool, str]:
    """Send one Markdown message to every configured chat.

    Returns (ok, msg) — ok when at least one destination accepted."""
    ok, msg, _ids = send_thread(text, None, silent)
    return (ok, msg)


def self_test() -> tuple[bool, str]:
    """Send a one-off ping so you can confirm the pipe works."""
    return send("✅ *Worker connected* — you'll get 🔥 TAKE NOW and "
                "SST1 conv≥70 alerts here 24/7.")


if __name__ == "__main__":
    ok, msg = self_test()
    print(("OK: " if ok else "FAIL: ") + msg)
