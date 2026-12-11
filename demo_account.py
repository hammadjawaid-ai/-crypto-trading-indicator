"""🎮 DEMO ZONE — GEN 6: the $1,500 WILD run (user 2026-08-23).

A simulated REAL account run by the 24/7 worker. GEN 6 rules, all on
the user's explicit order: $1,500 start, 10 slots, one per coin,
Bybit taker fees both sides, 48h time-stop. The pool is EXACTLY
four streams — 💥⚡ STRONG TRIGGER breaks and 🔄 RE-RUNs (second-leg
breaks + re-qualified elite) own at least 6-7 of the 10 seats; the
💎 elite family holds AT MOST 4 together — 💎✅ confirmed entries 2
seats (the higher-weighted construct) + raw elite cream 2 seats.
Sizing is wild by design: each slot margins balance/10 and levers
5x-10x by signal grade. TP1 half-bank + BE, trail to TP2, and
the strength-aware smart exit only steps in when a move is fading.

The 10-day question voiced: does $1,500 honestly reach $2,500? Every
open/close buzzes Telegram; the page shows the equity curve and every
position. Simulated only — no real orders.
"""
from __future__ import annotations

import json
import os
import threading
import time

import config

# 2026-08-10 THE RESET BUG, fixed: this file used to sit on the
# container's EPHEMERAL disk, so every deploy wiped the ledger (user:
# "it should NEVER reset from any source until I hard-reset myself").
# Now on the persistent disk via config.state_path (STATE_DIR=/var/data
# on Render) — the same location that keeps the desk's records alive
# across deploys. The ONLY reset path left is bumping GEN below, which
# happens exclusively on the user's explicit order.
STATE_FILE = os.environ.get("DEMO_STATE") or \
    str(config.state_path(".demo_account.json"))
# generation marker — bump ONLY on the user's explicit hard-reset
# order. GEN 3 = 2026-08-10 ("reset again, Monday to Monday").
# GEN 4 = 2026-08-15 ("reset demo trading lets start fresh again now
# based on the changes") — fresh week on the new ladder: 💎 elite
# conviction (approved-only) wins all, 🔮✅ kronos approved right
# behind, B-stocks out of the universe, and the strength-aware
# smart exit with the TP2 trail below.
# GEN 5 = 2026-08-15 later the same day (user order 6: "restart demo
# and remove trend rider from it it sucks") — 🌊 TREND RIDER out of
# the money, and the pool trimmed to exactly the named five: 💎 elite
# conviction (approved) · 🏆 top conviction · 🌟 early elite · 🔮✅
# kronos approved · ✅🔥 take now hot. Surge and fresh lose their
# money seats too (not on the user's list).
# GEN 6 = 2026-08-23 ("even in bull it lost me money... this time we
# go wild"): $1,500 start, 5 slots, ONLY the desk's proven-hot
# streams spend — 💥⚡ STRONG TRIGGER breaks + 🔄 RE-RUN (second-leg
# breaks / re-qualified elite) on TOP priority, 💎 elite conviction
# MAX/HIGH (approved) secondary. NOTHING else gets a seat. Sizing is
# the wild part: each slot margins balance/5 and levers 5x-10x by
# signal grade, so a normal 1R swing is ~$50-200 instead of $10-20.
# TP/SL and the smart exit are UNCHANGED — ideally SL/TP resolves;
# the smart exit only steps in when the move is fading.
# GEN 7 = 2026-08-26 ("lets rerun this demo trading from today its
# not making money"): fresh $1,500 ledger, new seat map — 5 top-
# stream seats (💥⚡ strong triggers + 🔄 re-runs) · 3 🎯 BEST-OF-
# BEST seats (💎 BEST ZONE cards carrying the telegram confidence
# score >= 80; 98+ outranks everything in that lane) · 2 💎 elite-
# family seats (elite cream + 💎✅ confirmed/re-entry, max scores).
# Slots stay a CEILING, not a quota. NEW ROTATION RULE (user: "if
# the signals get healthier from other coins we should close the
# weak ones"): when a stronger signal is waiting and its seats are
# full, a position whose SIGNAL HAS DIED is rotated out — banked if
# positive, cut if negative; a losing position stands ONLY while
# its signal stays healthy.
# GEN 8 = 2026-09-05 ("demo trading reset to 1500... 8 slots with
# maximum leverage of upto 10x per trade... strong triggers priority,
# then the confidence duo bands we measure success, and the waking on
# our coins. no closing until risk is involved, ride to tp1, close,
# and if the momentum is still there open the trade again").
# GEN 9 = 2026-09-06 ("rotate signal remove it. start again with 1500
# ... maximum 8 slots and anyone can take any place" + the named seven
# streams). Open seating: no family caps, rotation OFF, rank floor
# lowered so any listed stream can seat on its own merits.
# 🎮 GEN 18 (user 2026-10-22: "close all the trades and restart with the fresh
# account 2000 dollars"): load() starts a fresh $2,000 book the first time it
# sees a file on an older GEN; cutover_gen18() (called by the worker first)
# closes the old seats at live into THEIR ledger and archives it beside this file.
# 🎮 GEN 19 — THE FIVE, GATED (user 2026-11-07: "we are going with anything that have the
# win rate over 69% or above for the timings … first stream gated elite star, second star x
# prime, third star x strong trigger, fourth conviction revival, last apex v2 x elite star …
# leverage math you are the best so treat it accordingly"). Fresh $2,000 book (cutover_fresh_book
# closes the GEN 18 seats at live into their archived ledger). Measured on the clean desk
# 9 Sep → 4 Nov (.gen19_cells, research_meta/dataset2.csv, risk >= 0.3%, held from the fire,
# the desk ladder): gated ⭐ stars 67% / +0.37R (227); the ≥69% cells together 74% / +0.48R
# (120), halves +0.54 / +0.43, Sep +0.54 · Oct +0.47 · Nov −0.18 (4), 2.2 fires a day.
# SIZING = SEATS, not leverage: every lane at 10x (the gated book's widest stop is 6.96% —
# 10x liquidates at ~9.5%, never before a stop; 15x would liquidate 12% of them at 6.3%).
# A FULL seat is $100 margin ($1,000 notional, ~$47 risk at the 4.7% median stop = 2.3% of the
# bank), HALF $50, DOUBLE $200 — STAR_BOOK / star_seat below. No ⭐➕ add-on (the hour-entry
# add measured ≈ −0.06R in the meta-label lab; the whole seat is taken at the fire).
# EXIT = the desk ladder (LADDER_SRC): BE at +1R → TP1 lock → 1.2R trail → 48h cut — the
# cells above were measured with exactly this, so the book can be held to them.
# 🎮 GEN 20 (user 2026-11-17: "demo trade make it back · 1. Elite Stars no timings restriction just
# gated ones and elite x prime being the primary trades you can add tokenized as well · 2. TP 1 bank
# full or 85% bank full, no trails · 3. APEX V2 Gated add to the list · 4. STRONG TRIGGER X PRIME ADD
# TO THE LIST · reset the money again"; and "Lets try elite star and apex v2 together").
# ROSTER (CLASS_W): ⭐ gated star, every hour and both sides, one full seat (the GEN 19 window book
# and its half / double sizes are gone) · ⭐🥇 star × prime · 🏆💎 APEX V2 gated · 💥🥇 prime ×
# strong trigger · ⭐🏆² star × APEX V2. Tokenized names seat like any other (BSTOCK_VALIDATED).
# EXIT: the stop, or TP1 with 100% banked, or the near-TP bank (printed 85% of the way to TP1, then
# faded back to 60% while still in profit: everything banked there). No ladder, no trail, no half at
# +0.3R, no stop to entry, no time cut, no momentum re-entry after a TP1 (REENTRY_ON).
# MEASURED WARNING GIVEN TO HIM AT WIRE TIME (ledger to 16 Nov): star × prime was the worst seat of
# GEN 19 (desk 13% / −0.66R on 15 since 7 Nov, demo 0 won of 10, −$372); gated stars 52% / +0.04R (23)
# since 7 Nov, longs 33%, shorts 73%; APEX V2 gated 43% / −0.15R (14); prime × strong trigger 70% /
# +0.36R (10). His call, his system. Revert: git has GEN 19 at dcb1015.
# 🎮 GEN 21 (user 2026-11-17, a few hours after GEN 20: "demo trading we will reset and we will only take
# stock future trades ONLY no other than that. the streams will be as follows. 1. ELITE CONFIRMED ENTRY
# 2. GO REVIVED 3. ELITE STARS 4. STRONG TRIGGERS with full leverage of 10x and bank at tp1").
# STOCKS ONLY (STOCKS_ONLY): a candidate seats only when its symbol is a tokenized stock with a Binance
# stock perpetual (config.BSTOCK_PERP); no coin takes a seat. THE FEED is the desk itself: every seat the
# desk opens under tok:elite_confirm / tok:go_revived / tok:elite_star / tok:trig_strong is offered to the
# demo with the same plan (shadow_trader.DEMO_FEED), so the demo and the page's tokenized records count
# the same trades. Every elite star, gated or not (on stock names the gate had muted the winners: 11
# muted 82% / +0.59R against 4 passed, thin). One full seat each, 10x. Exit as GEN 20: the stop, TP1 with
# 100% banked, or the near-TP bank; no ladder, no trail, no re-entry.
# MEASURED WARNING GIVEN TO HIM AT WIRE TIME (stock names, 15-minute candles, the stop or TP1 in full):
# elite confirmed 74% / +0.23R (35) since 10 Nov but 40% / −0.25R (15) before; GO revived 89% / +0.30R
# (27) but 50% / −0.26R (16) before; elite star 80% / +0.39R (15) but 45% / −0.22R (11) before; strong
# trigger 73% / +0.01R (33) and 74% / +0.13R (35) before. One good week; the desk sees price only once
# a worker cycle (17–20 minutes), so stops traded through between cycles are not booked.
# Revert: GEN 20 is at 945907c.
# 🎮 GEN 22 (user 2026-11-17, minutes after GEN 21: "lets add elite conviction to the demo trading as well
# and have an account of 5000 dollars instead of 2000"): GEN 21 unchanged plus 💎 ELITE CONVICTION as the
# fifth stream, on a fresh $5,000 book. A full seat is now $250 of margin ($2,500 at 10x). Measured on
# stock names, candles, stop or TP1 in full: elite conviction 54% / +0.11R (63) since 10 Nov, 30% / −0.07R
# (43) before; its target sits about 1.4R away, so it wins less often than the other four by design.
# It is the PARENT fire of the confirmed entry, the GO and the star: it fires first, and the demo holds
# one seat per name, so it will often be the seat taken on a move. Revert: GEN 21 is at cdd45c3.
# 🎮 GEN 23 (user 2026-11-23: "One change for demo trading I want to do. Reset the demo trading again. We will
# have for crypto and for Stocks." Coins, in his order: "1. Elite Stars Gated, Add on if go fast and go late bell
# rings · 2. Elite Confirmed Entry, Add on if we have elite star or go to it · 3. Conviction revival (GO), Add on
# money to elite confirmed entry if it does not opened on elite confirmed, or have the trade opened seperately ·
# 4. Apex v2 Shorts", then "Second priorties: 1. Star × take-now hot · 2. Second leg × PRIME". "These all shoud
# open trades as per the timeframes which are marked 🟢 and 🟡 even the size is thin, nothing marked 🔴 should open
# on their times. This is after the stop loss rule." Stocks: "1. Elite Stars add on and go · 2. Conviction revival
# (GO) · 3. Strong Triggers. All should have 85-100% tp1 hit rule all bank").
# A fresh $5,000 book, coins and stocks, each class on its own roster (ROSTER), CLASS_W the one priority ladder.
#   THE LIGHT RULE (LIGHT_RULE): a seat opens, and margin is added, only when the stream's own window light is not
#   🔴. The light is the cell the bell prints after "⏩ after the stop change": this stream's closed desk seats of
#   this class and this side, opened since the stop rule (17 Nov) in the PKT window of the fire, read live
#   (tg_roster.demo_light, handed to try_open as light_fn). 🟢 and 🟡 open however thin; a window with no closed
#   trade yet (⚪) opens too, or star × take-now and second leg × PRIME (no closes since the rule) could never
#   trade. The GEN 22 clock book (shut windows, 13–17 at 7x with two seats, the 13–17 pick, add windows) is off for
#   both classes: the lights replace it.
#   ADDS (ADD_MAP: the held seat's stream → the streams that add): a star seat takes one seat of margin more when
#   that star's GO FAST or GO LATE rings ("star_go", an add-only fire the worker offers at the GO); a confirmed
#   entry seat takes one when an elite star fires on the name, when the star's GO rings, or when a conviction
#   revival fires. One add a stream, ADD_MAX adds a position. A conviction revival on a name the demo does not
#   hold opens its own seat. A star's revival (a GO after a DEAD verdict) opens no seat of its own.
#   THE STOP: every seat carries the stop rule's stop (coins the 4h swing, stocks the 15m swing), as the lights
#   were measured. A 10x seat cannot carry a stop 8% away, and the 4h rule's stop on a coin is often at its 8%
#   cap, so a seat whose stop is WIDE_STOP_PCT or further from the live price opens at WIDE_STOP_LEV (8x) on the
#   same margin. (GEN 22 fell back to the plan's tighter stop there; on coins that would have been most seats.)
#   EXIT: as GEN 22.8 for every stream: the stop, or everything closed at 85% of the way to TP1, booked there.
# TOLD TO HIM AT WIRE TIME: the lights are six days of one falling market, most cells under ten trades, so one
# close can turn a window; coin shorts carried that week and coin longs lost. GEN 22 ended near $4,569 of $5,000.
# Revert: GEN 22 is at 00fa0af.
# 🎮 GEN 24 (user 2026-12-01, after reading the GEN 23 book stream by stream: "keep the history as it is · reset the
# balance to 5000 again and we are going to have following streams only now · 1. Stocks, conviction revival ·
# 2. Stocks strong triggers · 3. Stock elite star · 4. Coins second leg x prime · 5. Coins Strong trigger x prime ·
# Rest the timing methids remain what we have today and from fresh 5000 we will have the upper streams attached to
# it now" · "close the ones that are open right now").
#   THE FIVE (ROSTER, CLASS_W in his order): stocks 💎⚡ conviction revival, 💥 strong trigger, ⭐ elite star (every
#   fire, as GEN 23); coins 🔥🥇 second leg × PRIME and 💥🥇 PRIME × strong trigger (new to this book: its desk tier
#   prime_trig is fed from shadow_trader.DEMO_FEED_COIN, its light is the bell's own cell, tg_roster.DEMO_BELL).
#   Off the demo: the coin ⭐ star, coin 💎✅ confirmed entry, coin 💎⚡ conviction revival, 🏆🔻 APEX V2 shorts and
#   ⭐✅🔥 star × take-now. Their bells, desk tiers and records go on untouched; only the demo stops seating them.
#   UNCHANGED ("the timing methods remain"): the light rule (🔴 opens nothing, ⚪ opens), the stop rule's stops with
#   the 8x seat on a wide one, one full seat at 10x, the 85% close, the star's GO add on a star seat, the heat cap
#   and the daily rail.
#   THE CUT-OVER (cutover_fresh_book, once, on the first cycle): the GEN 23 seats still open close at the live
#   price into the GEN 23 ledger, that ledger is archived beside the state file as before, and the fresh $5,000
#   book starts. NEW: the earlier closed trades are carried in the new book under "history" (each row stamped with
#   its generation) and the page lists them under the new book's own closes, so the history stays on the page. The
#   engine never reads "history": the new book's balance, win rate, daily rail and window counts are its own.
# TOLD TO HIM AT WIRE TIME (GEN 23 book at the 30 Nov backup, six days: 104 closes, 73 won, about −$121 after fees,
# equity $4,459 with five seats open): the three stock streams made +$1,205 on 55 (revival 10 of 12, strong trigger
# 25 of 33, star 7 of 10), second leg × PRIME 6 of 6 for +$284; the coin star, coin revival and coin confirmed entry
# lost $1,400. PRIME × strong trigger was not on that book: its desk record since 17 Nov is longs 82% / +0.30R (11),
# shorts 54% / −0.17R (13). The two coin streams fire about once a day each, so this book is mostly stocks; the
# stock record is three weeks of a mostly falling market and shorts carried it.
# Revert: GEN 23 is at b126463.
# 🎮 GEN 25 (user 2026-12-10, the day after the green list went live on Telegram and once its bells were seen to
# arrive: "can we change the demo seats to the same as we have for telegram and rest the bank to 5000 again").
#   THE SEATS ARE THE LIST (LIST_RULE): a seat opens, and margin is added, only for a fire whose entry bell is on the
#   green list (tg_roster.GREEN): the same class, side and PKT window that ring on his phone, the window read at the
#   fire. The worker hands tg_roster.demo_green to try_open as list_fn. The list is read live, so a window he moves
#   on or off the list moves on the demo with it, with no change here.
#   THE STREAMS (ROSTER = every desk tier with a bell on the list, tg_roster.demo_roster): stocks 💎⚡ conviction
#   revival, 💥 strong trigger, ⭐ elite star (every fire), 💎✅ confirmed entry, 💥🔮 strong trigger × Kronos; coins
#   🔥🥇 second leg × PRIME, 💥🥇 PRIME × strong trigger, 💎✅ confirmed entry, 💎⚡ conviction revival, ⭐ the gated
#   star, 🏆 APEX V2 (both sides: SIDE_ONLY is empty, the list names the side and window), 💥🔮 strong trigger ×
#   Kronos. The ladder keeps the GEN 24 five in his order; the joiners follow (he gave no order for them).
#   THE LIGHT RULE IS OFF (LIGHT_RULE = False): the list is his own choice of windows and replaces it; with both on
#   the demo would seat fewer fires than ring. LIGHT_RULE = True puts it back on top of the list.
#   NOT SEATED: the stock dip bell (it rings under a revival the demo already holds a seat on: one seat a name).
#   The demo follows the LIST, not each send: a bell's own switch, or a send Telegram refuses, does not move it.
#   UNCHANGED: the stop rule's stops with the 8x seat on a wide one, one full seat at 10x, the 85% close, the adds
#   as written (ADD_MAP; with the confirmed entry back on both classes its adds are live again), the heat cap, the
#   daily rail, one seat a name.
#   THE CUT-OVER: as GEN 24. The GEN 24 seats still open close at the live price into the GEN 24 ledger, that
#   ledger is archived, the fresh $5,000 book starts and carries the earlier closed trades under "history".
# TOLD TO HIM AT WIRE TIME: the list was picked from three weeks of closed trades after the fact, so the demo is now
# its first forward test; many listed windows hold under ten trades. Revert: GEN 24 is at da14a41.
GEN = 25
START_BAL = 5000.0
# 🔁 GEN 22.1 (user 2026-11-17: "yes let confirmed entry, go and star replace the conviction seat remove
# elite convcition from it"): elite conviction is the first fire on a move and the demo holds one seat
# per name, so its seat was blocking the later entries. Now a seat held by a REPLACE_SRC stream is
# closed at the live price when a REPLACE_BY stream offers a seat on the same name, and the newcomer
# takes it, but only once the newcomer has passed every opening check (zone, stop, heat, collateral).
# A strong trigger does not replace. No reset: the $5,000 book carries on. Revert: REPLACE_SRC = set().
REPLACE_SRC: set = set()      # GEN 23: no elite conviction seat exists on the fresh book (GEN 22: {"elite_conv"})
REPLACE_BY: set = set()       # GEN 22: {"elite_confirm", "go_revived", "elite_star"}
# ➕ GEN 22.2 (user 2026-11-17: "remove conviction" · "have the elite confirmed run, if go revived is added to
# the same elite confirmed we add more margin to it, like more money, even if its elite star … 10x leverage
# but we add more margins if elite star fires or go revived fires"). Elite conviction is off the roster
# (a conviction seat still open simply runs out, or gives way as above). STREAM ADD: when a stream in
# ADD_BY offers a seat on a name the demo already holds through a DIFFERENT stream in ADD_BASE, on the
# same side, ADD_SEATS more seats of margin go onto that position at the live price, same 10x, entry
# averaged, the stop and TP1 of the first seat kept. Once per stream, so at most two adds a position.
# Refused when price is through the stop or at TP1, when free collateral is short, when the heat cap
# would be crossed or the averaged stop would pass the 8% guard (_add_on). A strong trigger neither adds
# nor receives. Measured caveat told to him: a later entry on the same move is a worse price (the
# meta-label lab read an add at the hour at about −0.06R on crypto); one stop then costs up to three seats.
# Revert: ADD_BY = set().
# ➕ GEN 23: who adds to whom (the held seat's stream → the streams whose fire adds one seat of margin to it).
# GEN 22 let the three elite streams add to each other: {s: {the other two} for s in the three}.
ADD_MAP: dict = {"elite_star": {"star_go"},
                 "elite_confirm": {"elite_star", "star_go", "go_revived"}}
ADD_ONLY: set = {"star_go"}   # a fire that only ever adds margin: the ⭐ star's GO FAST / GO LATE. It opens no seat.
ADD_MAX = 2                   # adds a position may take (GEN 22.2 had the same ceiling: two other streams)
ADD_BASE: set = set(ADD_MAP)
ADD_BY: set = {_s for _v in ADD_MAP.values() for _s in _v}
ADD_SEATS = 1.0
STREAM_ADDS: list = []        # the adds made by the last try_open call (for the worker's log)
SKIP_KEEP = 60                # 📝 lines kept in the book's "seat not taken, and why" log
STOCKS_ONLY = False           # GEN 23: coins and stocks (GEN 21–22: True, stock names only)
# 🎮 GEN 23 THE TWO ROSTERS, each in his order. A stream opens a seat only on the class that lists it.
# GEN 24 (user 2026-12-01): stocks 1. conviction revival · 2. strong trigger · 3. elite star; coins 4. second leg ×
# PRIME · 5. PRIME × strong trigger. GEN 23, for a revert: {"coin": ("elite_star", "elite_confirm", "go_revived",
# "apex_v2", "star_takenow", "leg2_prime"), "stock": ("elite_star", "go_revived", "trig_strong")}.
# GEN 25 (user 2026-12-10: "the same as we have for telegram"): every desk tier with a bell on the green list, by
# class (tg_roster.demo_roster; the guard holds the two equal). GEN 24, for a revert: {"coin": ("leg2_prime",
# "prime_trig"), "stock": ("go_revived", "trig_strong", "elite_star")}.
# 2026-12-11 (user, after the 70% rule went to Telegram: "also these changes to demo seats and demo trading as well"):
# star_takenow is back on the coin roster. Its bell is not on his list, so it seats only in a window the 70% rule
# added (tg_roster.green_added), the same window that rings; until one joins it opens nothing.
ROSTER: dict = {"coin": ("leg2_prime", "prime_trig", "elite_confirm", "go_revived", "elite_star", "apex_v2",
                         "trig_strong_kr", "star_takenow"),
                "stock": ("go_revived", "trig_strong", "elite_star", "elite_confirm", "trig_strong_kr")}
STAR_GATED_COIN = True        # a coin star seats only when the gate passed it (the star bell's own rule on coins)
STAR_GATE_PASS: set = {"pass", "1317-pass"}
SIDE_ONLY: dict = {}          # GEN 25: the list names each stream's sides (GEN 23–24: {"apex_v2": "SHORT"})
REVIVAL_CONV_ONLY = True      # go_revived seats are conviction revivals; a star's revival is the star seat's add
LIST_RULE = True              # 📋 GEN 25: a fire that is not on the Telegram green list opens no seat, adds no margin
LIGHT_RULE = False            # 🚦 GEN 25: off, the list replaces it (GEN 23–24: True, a 🔴 window opened nothing)
WIDE_STOP_PCT = 0.078         # 🛡 a stop this far from the live price, or further, …
WIDE_STOP_LEV = 8.0           # … opens at 8x on the same margin (a 10x seat cannot carry it). 0 = off
REENTRY_ON = False            # GEN 20: a TP1 bank is final; no momentum re-entry is queued
# 🕐 GEN 22.3 (user 2026-11-17: "For Demo Trading We wont take trades on the timings of 17-21 and 21-01 for all
# streams because they doesnt have good win rates"): no new seat and no stream add while the PKT clock is in
# NO_ENTRY_WINDOWS, nor on a desk seat that was FIRED in one (the feed offers a seat for 45 minutes, so a 00:40
# fire would otherwise be taken after 01:00). A seat already open keeps its stop, TP1 and near-TP bank all night.
# MEASURED, told to him at wire time (16 Nov ledger, stock seats of the four streams, desk booking, in-sample:
# the rule was read off these rows): 17–21 57% / −0.01R (49), 21–01 50% / +0.10R (24), the other four windows
# 74% / +0.24R (114). The three elite-family streams agree (confirmed entry 46% / −0.13R (28) inside the two
# windows against 91% / +0.70R (22) outside; GO revived 25% / −0.35R (8) against 77% / +0.23R (35); star 42% /
# −0.02R (12) against 79% / +0.41R (14)). The strong trigger reads the OTHER way: 80% / +0.36R (25) inside
# against 60% / −0.04R (43) outside (17–21 87% / +0.37R on 15, 21–01 70% / +0.33R on 10).
# His answer, minutes later: "just strong triggers of 21-01 can take a seat rest as planned" (live for half an
# hour as 617fd80), then, after seeing the cells: "only strong trigger at the window of 17-21 shows really good
# signs lets have that only instead of 21-01" → NO_ENTRY_EXEMPT holds the (stream, window) pairs that stay open:
# the strong trigger seats 17–21, and is shut 21–01 like the rest.
# When the stream whose plan a card carries is shut but another stream on the same card is open (a strong
# trigger beside a star, 17–21), that stream seats with its OWN plan (the card's "plans").
# Revert: NO_ENTRY_WINDOWS = set().
# 🕐 GEN 22.5 (user 2026-11-17, after the window chart and table: "1. We have 10x, ad ons all four streams where
# timings of 05-09 and 09-13 take the higest seats · 2. timings 13-17 7x seats for all four streams and strong
# trigger and just 2 new seats · 3. timings of 01-05 Star Go revived will be only steam taking the seat ·
# 4. Strong triggers will take only 10x on 17-21 and 21-01"; asked which stream he meant for 01–05 he answered
# "01-05 I think we should only have elite confirmed entries as they have the high score here"). THE CLOCK BOOK:
#   05–09 · 09–13   every stream, 10x, stream adds on
#   13–17           every stream, 7x, at most 2 new seats in the window, no stream add
#   17–21 · 21–01   the strong trigger only, 10x
#   01–05           the confirmed entry only, 10x, no stream add
# So 01–05 joins the shut windows with the confirmed entry as its one exception, the strong trigger's exception
# covers 21–01 again, and stream adds are made 05–13 only. MEASURED, told to him (16 Nov ledger, stock seats, desk
# booking, in-sample, thin): 01–05 confirmed entry 86% / +0.81R (7), GO revived 64% / +0.06R (11), star 50% /
# −0.04R (6), strong trigger 43% / −0.37R (14); 21–01 strong trigger 70% / +0.33R (10); 17–21 87% / +0.37R (15);
# 13–17 all four 67% / +0.21R (9); 05–09 strong trigger 54% / −0.11R (13), still at 10x.
# 🕐 GEN 22.6 (user 2026-11-17, with the stop rule's deploy: "also on demo trading apply 15m rule to it as well and
# also have conviction revival stream for demo tradings on for the timings of 01-05, 05-09 and 9-13 with full
# leverage and add ons"). The conviction revival IS the demo's GO REVIVED stream (desk tier tok:go_revived). It
# already seated 05–09 and 09–13 at 10x with stream adds; it now opens seats 01–05 too, at 10x, and in 01–05 a
# confirmed entry on a held revival seat adds a seat of margin (the reverse pair was already there). 13–17 is left
# as he set it in 22.5 (all four at 7x). The demo's stops are the 15m rule's: the desk feed carries the rule's
# stop (shadow_trader.DEMO_RULE_MAX keeps the plan's when the rule's is too wide for the 10x guard).
# MEASURED, told to him (16 Nov ledger, stock seats, candles, 15m rule): revival 01–05 82% / +0.19R (11),
# 05–09 100% / +0.34R (7), 09–13 87% / +0.23R (15); thin, in-sample.
# 🕐 GEN 22.7 (user 2026-11-17, after the candle table: "shut strong trigger 17-21 on demo and add 21-01 and deploy
# and for 13-17 all four streams we choose the one with highest win rates in it those get the seat").
# 17–21 now opens NOTHING: the strong trigger's exception there rested on the desk's own booking (87% / +0.37R on
# 15); the same 15 trades on candles are 67% / −0.13R. 21–01 stays the strong trigger's (candles 90% / +0.31R on
# 10). 13–17: the window's two seats go first to the stream with the best win rate IN THAT WINDOW (WINDOW_PICK):
# the worker hands try_open the live win rate of each stream's closed stock seats opened 13–17 PKT (a stream
# needs WINDOW_PICK_MIN closes to be ranked; unranked streams follow in the roster's order). On the 16 Nov ledger
# that is the strong trigger (71% on 7); the revival has 2 closes there, the confirmed entry and the star none.
# 🚦 GEN 23: the clock book below is OFF for both classes; the live window lights replace it (LIGHT_RULE).
# GEN 22.8 values, for a revert: NO_ENTRY_WINDOWS = {"17-21", "21-01", "01-05"} · NO_ENTRY_EXEMPT =
# {("trig_strong", "21-01"), ("elite_confirm", "01-05"), ("go_revived", "01-05")} · STREAM_OFF = {"trig_strong"} ·
# WINDOW_PICK = {"13-17"} · WINDOW_LEV = {"13-17": 7.0} · WINDOW_MAX_NEW = {"13-17": 2} · ADD_WINDOWS =
# {"05-09", "09-13"} · ADD_PAIRS = {("01-05", "go_revived", "elite_confirm"), ("01-05", "elite_confirm", "go_revived")}
NO_ENTRY_WINDOWS: set = set()
NO_ENTRY_EXEMPT: set = set()
# 🚫 GEN 22.8 (user 2026-11-20: "i beleive we should close straong trigger as it isnt having much of a sucess in
# it"): a stream in STREAM_OFF opens no seat and adds no margin (rank_candidates drops it before a card is made), so
# 21–01 PKT, which was the strong trigger's alone, now opens nothing. A strong-trigger seat already open runs out on
# its own stop / 92% close. The roster, the clock book and the 13–17 pick are left as they were, so
# STREAM_OFF = set() brings the strong trigger back exactly as it was.
STREAM_OFF: set = set()       # GEN 23: the strong trigger is back, on stock names ("3. Strong Triggers")
WINDOW_PICK: set = set()
WINDOW_PICK_MIN = 3
# 🕐 GEN 22.4 (user 2026-11-17: "priority on demos should be 05-09 , 9-13 signals and 01-05 with full leverage and
# add ons · 13-17 we can trade but few good ones only with 5x leverage only · strong trigger full leverage even
# for 17-21 · rest stays as it is"). The clock book of the demo, by the PKT window of the open:
#   05–09 · 09–13 · 01–05   every stream, 10x, stream adds on (ADD_WINDOWS)
#   13–17                   every stream at 5x (WINDOW_LEV: the same $250 of margin carries half the position),
#                           at most WINDOW_MAX_NEW new seats in the window, best-ranked first, no stream add
#   17–21                   the strong trigger only, 10x (NO_ENTRY_EXEMPT above); it neither adds nor receives
#   21–01                   nothing opens
# "few good ones" is built as the cap: nine closed stock seats in 13–17 on the 16 Nov ledger (seven of them strong
# triggers) cannot support a quality bar, so the seats go to the first WINDOW_MAX_NEW the rank order offers.
# MEASURED, told to him (16 Nov ledger, stock seats, desk booking, in-sample): 05–09 78% / +0.39R (36), 09–13
# 90% / +0.34R (31), 13–17 67% / +0.21R (9), 01–05 58% / +0.03R (38). The 01–05 window is carried by the
# confirmed entry (86% / +0.81R, 7); the strong trigger there read 43% / −0.37R (14) and the star 50% / −0.04R (6).
# The leverage cut lives here in try_open, never in lev_for (the real-money executor reads lev_for).
# Revert: WINDOW_LEV = {}, WINDOW_MAX_NEW = {}, ADD_WINDOWS = set().
# GEN 22.5: 13–17 is 7x (it was 5x for an hour under 22.4), and stream adds are made 05–09 and 09–13 only,
# plus the pairs in ADD_PAIRS (user 2026-11-17: "add on 01-05 if go revived agree with it"): (window, adding
# stream, the held seat's stream). In 01–05 GO revived opens no seat of its own, but when it fires on a name the
# demo holds through a confirmed entry, same side, it adds one seat of margin.
# ADD FIX the same day: the desk feed offers a seat for 45 minutes and rank_candidates folds every stream of a
# name into ONE card that carries the highest stream's name, so a GO that fired within 45 minutes of the confirmed
# entry was hidden behind it and its add was often never made. try_open now reads every stream on the card
# ("plans") for an add on a held name.
WINDOW_LEV: dict = {}         # GEN 23: off (see the 🚦 note above for the GEN 22.8 values)
WINDOW_MAX_NEW: dict = {}
ADD_WINDOWS: set = set()
ADD_PAIRS: set = set()
# 🎮 GEN 16 (user 2026-09-14: "Demo Trading Start Again now. We will
# have only this and no limit on slots can be 20 at a time depending
# on the signals with leverage of 10x of our total account 2000
# dollars. We are taking trades only on the following: 1. Early Lanes
# and Early Movers · 2. Best Zone · 3. TRIG×KR"). Fresh $2,000 ledger,
# 20 seats, flat 10x, OPEN SEATING (no per-stream caps — his words).
# MEASURED on .state_backup_0913, last 45d closed desk ledgers — the
# three new streams are the desk's highest-volume POSITIVE tiers:
#   early_movers  n=639  43.0%  +0.154R  14.2/day  stop 3.25%
#   early_lane    n=604  42.5%  +0.151R  13.4/day  stop 3.25%
#   best_board    n=657  40.8%  +0.122R  14.6/day  stop 3.34%
#   trig_strong_kr n=94  68.1%  +0.047R   2.1/day  stop 2.21%
# Note the shape: these are LOW win-rate / POSITIVE expectancy lanes
# (the opposite of GEN 15's roster) — ~42% win is normal and healthy
# here, the money comes from the winners running past 1R. Judge this
# generation on R, never on win%.
# SIZING: margin = 2000/20 = $100 a seat, x10 = $1,000 notional; at
# each lane's median stop that is ~$32 risk (1.6% of equity) per
# trade, so a full 20-seat board carries ~32% heat — just inside the
# 35% cap, and 20 x $100 = the whole bank as collateral by design.
# 🎮 GEN 14 (user 2026-09-13: "restart demo trading to 1500 — now it
# will only take trades on the following: 1. STRONG TRIGGER plain, all
# confidence scorings but prioritising conf>=65 · 2. ELITE STAR ·
# 3. KR-STRONG PREMIUM · 4. TRIG×KR any conf"). FOUR streams, fresh
# ledger. Two of them (plain trigger, TRIG×KR) are MUTED on Telegram
# by the same order — buzz and money are separate here by design.
# MEASURED on the 2026-09-13 backup, last 45d closed (.state_backup_
# 0913), which is what the risk sizes below are built from:
#   KR-STRONG PREMIUM   n= 91  78.0%  +0.887R  2.02/day  kelly 61.4%
#   STRONG TRIG >=65    n=110  69.1%  +0.117R  2.44/day  kelly 21.0%
#   STRONG TRIG  <65    n=199  64.8%  -0.101R  4.42/day  kelly  0.0%
#   TRIG×KR             n= 94  68.1%  +0.047R  2.09/day  kelly  9.6%
#   ELITE STAR (fwd)    n= 17  52.9%  +0.062R  0.38/day  kelly  5.9%
# The user first ordered the trigger at ALL bands, then revised to
# ≥65 ONLY in the same message once the sub-65 number (-0.101R over
# 199 trades) was on the table — CONF_GATE enforces that.
# 🎮 GEN 15 = the same four streams, SIZING ENGINE SWAPPED (user
# 2026-09-13: "leverage to drive size — bigger positions at 10x, the
# way GEN 10-12 worked... yes thats what i want"). Fresh ledger so one
# ledger measures one engine. Size now = (balance / MAX_SLOTS) x the
# stream's leverage; dollar risk is the by-product of that notional
# and the stop width. On a $1,500 bank with 10 seats that is $150
# margin a seat: 10x -> $1,500 notional, 8x -> $1,200, 6x -> $900.
# Using each stream's MEDIAN stop from the table above, the resulting
# risk per trade lands at: trigger 2.5% · premium 2.6% · trig×kr 1.8%
# · star 2.7% at 6x / 3.6% at 8x — the star is the biggest risk on
# the board despite the lowest leverage, because its stops are twice
# as wide (4.55% median) as everything else's.
# 🎮 GEN 13 (user 2026-09-13: "add KR-STRONG PREMIUM and STRONG
# TRIGGER to the family... make me 1500 to 3000 dollars in 5 days...
# pick the trades whichever you want no matter how many slots... goal
# is 3000 in 5 to 10 days"): the TARGET generation. Ten streams, and
# the sizing is ENGINEERED to the goal instead of a flat margin —
# risk-per-trade by stream = 0.20 x each stream's own Kelly fraction
# on its last-45d closed ledger (.gen13_size.py), floor 2% / cap 10%
# of equity, notional = risk / stop distance, 10x collateral so the
# seats fit. Portfolio HEAT cap 35% (sum of open risk) so one BTC
# flush can't take the account; daily loss rail 15% of equity stops
# NEW entries; no gain cap. Haircut Monte Carlo (.gen13_haircut.py:
# edges halved, 6 fills/day, 15% flush days): P(3k<=10d) ~43%,
# median day-10 ~$2.1k, P(50% drawdown) ~19% — the honest odds.
# Rosy model (full edges, every fire filled): ~97% — not believed.
TRIG_CONF_PRIORITY = 65.0     # the CONF_GATE floor, kept named
# ⚠️ GEN 15: RISK_PCT / risk_for are GONE — leverage drives size again
# (user 2026-09-13). Dollar risk is now an OUTPUT of leverage x stop
# width, recorded on every position as risk_usd / risk_pct so the
# HEAT_CAP guard and the boards can still read it. To go back to
# risk-first sizing, restore RISK_PCT and the GEN 13 block in
# try_open — both are in git history at commit 3023f10.
HEAT_CAP = 0.35              # open risk (sum of risk_usd) / equity
# 🎯 GEN 15 NEAR-TP BANK — the ONLY exit that is neither SL nor TP
# (user 2026-09-13: "just a smart exit when its close to tp and you
# sense momentum is dropping"). Applies to EVERY stream now; it was
# elite_star-only from GEN 11. Pure price geometry, no outside feed:
# the trade printed NEAR_TP_PEAK of the way to TP1, then rolled back
# to NEAR_TP_FADE or less while still in profit. Loosen the bank by
# raising FADE; make it rarer by raising PEAK.
NEAR_TP_PEAK = 0.85          # how far it must have travelled
NEAR_TP_FADE = 0.60          # how far it has given back
# 🎮 GEN 17 (user 2026-10-14): the near-TP bank is for GO REVIVED and
# ARRIVAL T1 only ("when the signal has run 85-90% to TP1 we close them …
# nothing before if it goes positive, TP1 and SL remain intact");
# STRONG TRIGGER exits at SL or TP1 only.
# 🎯 GEN 18.1 (user 2026-10-24, measured on 15m candles with wicks: the fade
# bank beat the full TP1 on every stream, both halves, both sides — star
# +0.184R vs +0.166R, conviction +0.125R vs +0.101R, trigger +0.099R vs
# +0.050R, PRIME +0.127R vs +0.100R): back on for all four.
# 🪜 GEN 19: the fade bank is OFF — the ≥69% cells were measured on the desk ladder, so the
# book exits the same way (LADDER_SRC below). Revert: put the streams back in this set.
NEAR_TP_SRC: set = {"elite_confirm", "go_revived", "elite_star", "trig_strong", "elite_conv",
                    "apex_v2", "star_takenow", "leg2_prime",
                    "prime_trig",   # GEN 20–24: the 85% fade bank for every lane (prime_trig joined with GEN 24)
                    "trig_strong_kr"}   # GEN 25
# 🎯 GEN 22.8 THE 92% CLOSE (user 2026-11-20, after the TQQQB confirmed-entry seat of 19 Nov, which climbed towards
# its TP1 and ended at the stop, −$334 with its added margin: "if the price is almost 92-95% to tp1 we should close
# it"). CAVEAT TOLD TO HIM: that seat's fade bank never fired although the watcher was reading every 3-minute
# candle, so by the demo's own numbers it had printed LESS than 85% of the way (peak 56.23 from an averaged entry
# of 53.91); this rule would not have closed it. A seat closes IN FULL the moment price has travelled
# NEAR_TP_TOUCH of the way from its entry to TP1, and it is booked AT THAT LEVEL, never higher: an order that
# closes at 92% has to rest at 92%, so a move that goes on to TP1 is booked at 92% too. In effect TP1 sits 8% of
# its distance nearer; every win pays 8% less and a seat that turns between 92% and 100% is a win instead of a
# fade bank or a stop.
# 92% → 85% THE SAME NIGHT (user, told that the TQQQB seat had topped out under 85%: "if it was 85% so switch it
# to 85% on demo trading and deploy if it was 90-92% we keep it that way"). At 0.85 the close fires at the very
# level that used to arm the fade bank, so the fade bank cannot fire any more: the demo exits at the stop or at
# 85% of the way, and every win pays 15% less than TP1. TOLD TO HIM: TQQQB stopped short of 85% too, so this
# level would not have closed it either; the level that would is not known (the closed list keeps no TP1).
# MEASURED, told to him (16 Nov ledger, stock seats of the demo's four streams, 15-minute candles, the 15m rule's
# stop, in-sample, n=187): no close and the fade bank 72% / +0.05R; close at 92% 73% / +0.05R; at 85% 73% /
# +0.06R; at 80% 73% / +0.04R; at 75% 74% / +0.04R. No level moves the record. Off: NEAR_TP_TOUCH = 0.
# GEN 23 (user 2026-11-23: "All should have 85-100% tp1 hit rule all bank"): the same close for every stream of
# both rosters, coins included.
NEAR_TP_TOUCH = 0.85
NEAR_TP_TOUCH_SRC: set = {"elite_confirm", "go_revived", "elite_star", "trig_strong", "elite_conv",
                          "apex_v2", "star_takenow", "leg2_prime",
                          "prime_trig",   # GEN 24: PRIME × strong trigger closes at 85% like every stream of the book
                          "trig_strong_kr"}   # GEN 25: strong trigger × Kronos too
# 🪜 THE DESK LADDER (shadow_trader's exit law, now the demo's for every GEN 19 lane): stop
# → entry at +1R · stop → TP1 when TP1 prints · after TP1 the stop trails the peak by 1.2R ·
# TP2 closes · 48h cuts at the live price. Nothing banks at TP1 — a winner runs to TP2 or
# trails out above TP1 (reason "TP1 lock").
LADDER_SRC: set = set()       # GEN 20: no ladder, no trail (GEN 19 had every lane here)
TRAIL_R = 1.2                 # post-TP1 trail distance in initial-risk units (desk law)
# 🎯 GEN 19.2 ACCURACY EXIT (user 2026-11-13: "yes switch gated star to the 88% exit and
# deploy"): a ⭐ star seat banks HALF at +0.3R (a resting limit at entry + 0.3 x the initial
# risk), the stop on the rest moves to entry at that moment, and the rest runs the desk ladder.
# Measured on the audit's real-order ruler (resting stop + resting limit, stop first inside a
# bar), 225 gated stars 9 Sep -> 4 Nov: 88% of trades end positive / +0.16R a trade (halves
# +0.20 / +0.12R) against the plain ladder's 66% / +0.32R: accuracy bought with profit, and a
# loss is still a full 1R. Stars only; the pairs and the revival keep the plain ladder.
# Revert: SCALE_OUT_SRC = set().
SCALE_OUT_SRC: set = set()    # GEN 20: nothing is banked before TP1 (GEN 19.2 had elite_star here)
SCALE_OUT_R = 0.3
LADDER_HOLD_H = 48.0          # the desk's time-stop
# 📐 rr re-checked at the LIVE entry for streams whose edge IS an rr
# law — (lo, hi) half-open, None = unbounded on that side. The star
# profile was measured at TP1 within 1.2R; the premium cell at
# 1.0-1.5R (under 1R = 30%/-0.09R, over 1.5R = 11%/-0.58R).
# ⭐ back on the roster 2026-09-21 -> its rr law guards the seat
# again: the profile was measured at TP1 within 1.2R, and the trades
# that killed it in September (PUMP rr 1.81, CHIP 1.22) were drifted
# entries outside it. Re-checked at the LIVE fill in try_open.
# GEN 17.3 (user 2026-10-14: "same rules" as the phone): the ⭐ seat follows
# the four-rule read alone — no rr law on top; the seat is the bell.
RR_OPEN_BOUNDS: dict = {}
LEV_GEN13 = 10.0             # fallback only; the GEN 14 per-stream
                             # ladder lives in lev_for() below
DAY_MAX_LOSS_PCT = 0.15      # of day-start equity; stops NEW seats
# 🎮 GEN 12 (user 2026-09-12 "gen 12 do the changes but edit the
# slots accordingly by yourself; elite star every band; add kr agree
# and elite star or elite conviction"): ONE SEAT PER MEASURED FAMILY,
# each in its proven band — built from the full-history scorecard +
# the Kronos×conf map. Sources: elite_star (every band) · elite_kr
# (💎🔮 elite fire + KR-STRONG/TRIG×KR backing, conf 40-54 — the
# +1.141R n=21 cell — RIDE exits, see RIDE_SRC) · my-watch confirm
# (>=45) + waking (40-54) · moonshot (55-64) · kr_strong (55-64,
# its native band) · strig_kr (TRIG×KR, the trigger family's
# form-green half; plain trigger benched from money until its 14d
# expectancy re-greens) · sniper2 (golden cells, both ways).
# Rails: +$500 / -$150 per 24h stop NEW entries. Slots 7 max, trim
# to 5 on red/thin days. Frozen for 30 closed before any verdict.
# GEN 12.2 (user 2026-09-13: "increase the demo slots to 10 and
# losing per day to 250 dollar and earning to 500+")
# GEN 13: gain cap OFF (a winning day keeps trading toward the
# target); loss rail is DAY_MAX_LOSS_PCT of equity, computed in
# try_open — DAY_MAX_LOSS below is only the legacy floor.
DAY_MAX_GAIN = float("inf")
DAY_MAX_LOSS = 250.0
MIN_SLOTS = 20
# 💎🔮 RIDE EXITS (elite_kr only): the +1.14R record was earned by
# RIDING — half-bank at TP1, stop to BE, trail toward TP2. Banking
# 100% at TP1 would cut the exact riders that make the cell.
# GEN 14: no RIDE seats — the rider cell (elite_kr) is out of the
# roster. Exits are SL-or-bank-100%-at-TP1 everywhere except ⭐
# elite_star's near-TP bank, which keeps its own block in manage().
RIDE_SRC: set = set()
# 6 -> 10 (user 2026-08-23 second follow-up: "instead of 6 we have
# 10 slots now and 7 for strong triggers and 3 for elite
# conviction"). A CEILING, not a quota — the MIN_RANK floor still
# gates every slot. Elite's 3-seat cap below guarantees the top
# streams (strong triggers + re-runs) always keep >= 7 seats.
# GEN 16: 20 seats ("no limit on slots, can be 20 at a time depending
# on the signals"). MAX_SLOTS is also the SIZE DIVISOR — margin =
# balance / 20 = $100 on a $2,000 bank, x10 leverage = $1,000
# notional a seat. Lowering this number makes every position bigger.
MAX_SLOTS = 20
# The earlier 6->8 good-day overflow is absorbed by the 10-slot
# base; no seats beyond 10.
MAX_SLOTS_HOT = 8
# GEN 6 WILD SIZING (user 2026-08-23: "more leverage 5x to 10x...
# 50-200 dollars per trade... notions as per 1500 in the bank
# accordingly"): per-slot margin = balance / MAX_SLOTS, leverage
# graded by the validated quality tells — never a flat max.
LEV_BASE = 5.0                 # fallback for anything unmapped
LEV_WATCH = 6.0                # GEN 10.1: ⚡🟢 my-watch lanes (user)
LEV_MID = 8.0                  # GEN 10: duo + trig×kr
LEV_MAX = 10.0                 # GEN 10.1: triggers + sniper + moonshot
                               # (validated 64.7% · +0.288R)
FEE = 0.00055                  # Bybit taker, per side
TIME_STOP_H = 72     # GEN 8: seat hygiene only — the
                     # user's exit is SL or TP1
# GEN 5 (user order 6): 🌊 TREND RIDER is OUT of the demo — its
# per-source hold/slot/smart-exit carve-outs go with it.
TIME_STOP_BY_SRC: dict = {}
# GEN 7 seat map (user 2026-08-26): 5 top-stream · 3 best-of-best ·
# 2 elite family. Per-src and family caps below enforce it; counted
# by plan-winning source.
# GEN 14 per-stream seat caps: the plain trigger fires 18.8x/day
# against the premium cell's 2.0x, and it sits ABOVE it in the user's
# ladder — without a cap it would hold every seat and spend the whole
# 35% heat budget before a premium fire ever arrived. Caps keep each
# stream's lane open. Revert to open seating: {}.
# GEN 16: OPEN SEATING — the user asked for "no limit on slots", so
# no per-stream caps; best rank wins a free seat. CONSEQUENCE HE WAS
# TOLD: early lanes/movers/best fire ~14/day each against TRIG×KR's
# ~2/day, so on a busy board TRIG×KR may rarely seat. Restore caps
# here if that lane goes dark.
MAX_PER_SRC: dict = {}
# 💥 TOP FAMILY: strong triggers + re-runs share 5 seats.
# GEN 13: family cap OFF — open seating, best rank wins.
TOP_FAMILY: set = set()
TOP_FAMILY_CAP = 8
# 💎 ELITE FAMILY: raw elite cream + confirmed/re-entry share 2.
ELITE_FAMILY: set = set()
ELITE_FAMILY_CAP = 0
# 🔄 ROTATION (GEN 7): when a qualified candidate is blocked by a
# full board/family, a position whose signal has DIED this cycle
# (its coin+side no longer active in ANY pool) may be rotated out —
# positives banked first, then negatives cut. Healthy signals are
# NEVER rotated, and at most this many rotations happen per cycle.
ROTATE_MAX = 0   # GEN 9 user order: rotation REMOVED
SMART_EXIT_SKIP: set = {"elite_star", "star_prime", "star_trig", "conv_revival", "star_apexv2",
                        "apex_v2_gated", "prime_trig", "elite_confirm", "go_revived",
                        "trig_strong", "elite_conv",
                        "apex_v2", "star_takenow", "leg2_prime",   # GEN 19–23: no kronos exit anywhere
                        "trig_strong_kr"}                          # GEN 25
# GEN 12: kronos smart-exit off for all. Exits: SL-or-TP1-bank-100%
# everywhere EXCEPT ⭐ elite_star's near-TP bank (own block) and
# 💎🔮 elite_kr's RIDE (half-bank TP1 + BE + trail, in the TP1
# branch) — each matching how its record was earned.
# 🧠 STRENGTH-AWARE SMART EXIT + TRAIL (user 2026-08-15: "smart exit
# should have a trailing method... loosen a bit if the signal
# strength is good... let them ride to tp and trail to tp2 if they
# are good enough — use the brain"). The brain's strength read = the
# signal's own quality at entry: top-class source (💎 elite_conv /
# 🔮✅ kr_approved), multi-system agreement, or a big score.
# GEN 6: every money stream is a proven-hot construct, so all three
# class as STRONG — the smart exit gives them room (scratch-stop /
# tightened trail) instead of banking early. User 2026-08-23:
# "ideally it should stop at sl and tp set... smart exit only if you
# see the movement is fading and it wont push any further."
STRONG_SRC = {"elite_conv", "kr_approved", "strong_trigger", "rerun",
              "elite_confirm"}
STRONG_SCORE = 85.0            # score >= this counts as strong
STRONG_AGREE = 2               # >= this many agreeing systems counts
TRAIL_LOCK = 0.5               # after TP1: stop locks this share of
                               # the PEAK open gain (ratchet, rides
                               # toward TP2 instead of flat BE)
TRAIL_LOCK_FLIP = 0.75         # kronos flips against a STRONG runner
                               # after TP1: tighten the lock, keep
                               # riding (weak signals still bank)


def _is_strong(p) -> bool:
    """The brain's verdict on this position's signal strength."""
    return (p.get("src") in STRONG_SRC
            or int(p.get("agree") or 1) >= STRONG_AGREE
            or float(p.get("score") or 0) >= STRONG_SCORE)
ZONE_MAX = 0.25                # skip if >25% of entry->TP1 gone
STOP_MAX_PCT = 0.25            # skip stops wider than 25%
# quality floor (my call, user granted latitude 2026-08-09): an empty
# slot is better than a mediocre trade. Rank ~100 needs either a
# top-record system, a strong score, or multi-system agreement.
MIN_RANK = 85.0  # GEN 9: anyone can take any place
# construct-class weights — the user's chosen seven (2026-08-09:
# "early elite, kronos approved, surge, ignition, fresh movers, top
# conviction and moonshot — worth trying"; PRIME/others dropped from
# the demo on his call). Weighted by each tier's live desk record.
# IGNITION dropped 2026-08-10 on user call ("we should skip
# ignition" — at-fire entries, the weakest construct class).
# GEN 5 pool (user order 6, 2026-08-15: "we already told you what we
# want to have — top conviction, early elite, kronos approved and
# take now hot" + elite conviction on top by standing order). 🌊
# TREND RIDER removed ("it sucks" — 3-of-4 losers didn't fit);
# surge and fresh lose their seats too (not on the named list).
# GEN 6 pool (user 2026-08-23: "we only go with Strong triggers and
# Re Run, and Elite conviction max... elite conviction max or high
# can be secondary, top priority is strong triggers and reruns...
# nothing else should be a part of demo trading"): exactly three
# streams, weighted by their LIVE desk records —
# GEN 10 RULES (user 2026-09-07: "remove king pair and early best...
# dont change the current standing just update for what we are doing
# ahead"): GEN stays 9 ON PURPOSE — bumping it would reset the
# balance and history, and the order was rules-forward-only. The
# roster is the user's five picks off the live conf chart, each
# stream seated ONLY in its measured-green confidence band(s) — see
# CONF_GATE below. pair_king and early_best lose their seats (king
# pair 33%/-0.355R live; early elite 85+ 19%/-0.514R).
# GEN 12 priority: star, the KR-elite rider cell, my watch, then
# the volume machines.
# GEN 14 ladder = the user's own numbering (2026-09-13). The measured
# ranking would be premium first by a wide margin, so MAX_PER_SRC caps
# below stop the 18.8-fires/day trigger firehose from eating the heat
# budget before the premium cell can seat.
# GEN 16.2 (user 2026-09-14 later: "gen 9 works the best so I will
# change it to gen 9 — strong trigger as a priority... just have
# these and nothing else"): the GEN-9-shaped roster. BEST ZONE is
# OUT of the money (buzz/board/desk continue); 💥 STRONG TRIGGER
# leads the ladder.
# GEN 16.3 (user 2026-09-21): ⭐ ELITE STAR joins the money — conf
# 40-54 and 65+ only (his bands; the 55-64 cursed band stays out,
# same as the buzz), full-priority member like the rest. Slotted #2
# behind the trigger, mirroring his GEN 14 ordering when both were
# on the roster together.
# GEN 16.4 (user 2026-09-28: "add to the current system — moonshot
# conf 55-64 first priority, elite star with the feed fixed, early
# lane conf 85+ only fills spare seats; strong trigger conf 65+"):
# 🚀 MOONSHOT joins on its live desk record — the one cell green
# before AND during the September rally (conf 55-64: 62%/+0.66R
# pre-rally n=37, 69%/+0.54R rally n=59; every other band loses).
# LADDER (user 2026-09-29, superseding the 09-28 order: "elite star,
# strong trigger and moonshot get the priority entries only, then
# prime entry, after that trig x kronos and lastly early movers"):
# the PRIORITY THREE in his written order, then the three spare-seat
# streams. GEN stays 16 on purpose so the balance and history carry
# on.
# 🔶💥 GEN 16.5 (user 2026-10-04: "add PRESSED & BROKE to priority 1 but
# only longs no shorts ... timings should matter"): the pressed-first
# break takes the TOP rung, longs only, any conf, no time gate; the
# rest of the ladder is unchanged below it. GEN stays 16 (balance and
# history carry on).
# 🎮 GEN 17 — THE THREE (user 2026-10-14, from the closed-trade ranking:
# early_lane +1011$ and strong_trigger +598$ made the money, press_break
# -485$, strig_kr -228$, elite_star -120$, moonshot -5$): "we will only go
# with only these streams on demo trading nothing else … remove everything
# else". CLASS_W IS the roster and the ladder — a stream not listed here
# takes no seat (rank_candidates roster guard).
# 🎮 GEN 18 — THE FOUR (user 2026-10-22): "only trade on the ELITE STAR gated and
# strong triggers at priority", then Star × Prime and the conviction revival; GO
# REVIVED, ARRIVAL T1 and EARLY LANE leave the money (bells, tiers, boards go on).
# 🎮 GEN 19 — THE FIVE, GATED (user 2026-11-07), in his order. CLASS_W is the roster.
# 🎮 GEN 21 — HIS FOUR ON STOCK NAMES (user 2026-11-17), in his order; the keys are the desk tiers.
# (GEN 20, for a few hours: elite_star gated, star_prime, apex_v2_gated, prime_trig, star_apexv2.)
# 🎮 GEN 23 — COINS AND STOCKS (user 2026-11-23), one ladder that keeps his order inside each class (ROSTER says
# which class a stream seats on). GEN 22 was elite_confirm 105 · go_revived 104 · elite_star 103 · trig_strong 102.
# 🎮 GEN 24 — THE FIVE (user 2026-12-01), his order top to bottom. GEN 23 was elite_star 110 · elite_confirm 109 ·
# go_revived 108 · apex_v2 107 · star_takenow 106 · leg2_prime 105 · trig_strong 104 · star_go 100.
# 🎮 GEN 25 — THE TELEGRAM LIST (user 2026-12-10): the GEN 24 five keep his order; the streams that join with the
# list follow them (he gave no order). The order only decides who is served first when two fire in the same pass.
CLASS_W = {"go_revived": 110,     # 💎⚡ CONVICTION REVIVAL (GO)               stocks, and coins since GEN 25
           "trig_strong": 109,    # 💥 STRONG TRIGGER                         stocks
           "elite_star": 108,     # ⭐ ELITE STAR                             stocks every fire; coins the gated star
           "leg2_prime": 107,     # 🔥🥇 SECOND LEG × PRIME                    coins
           "prime_trig": 106,     # 💥🥇 PRIME × STRONG TRIGGER                coins
           "elite_confirm": 105,  # 💎✅ CONFIRMED ENTRY                      both classes (GEN 25)
           "trig_strong_kr": 104,  # 💥🔮 STRONG TRIGGER × KRONOS             both classes (GEN 25)
           "apex_v2": 103,        # 🏆 APEX V2, every fire                    coins, both sides (GEN 25)
           "star_takenow": 102,   # ⭐✅🔥 STAR × TAKE NOW                     coins, only in a window the 70% rule added (11 Dec)
           "star_go": 100}        # add-only (ADD_ONLY): the ⭐ star's GO FAST / GO LATE, never a seat
# 🪑 SPARE-SEAT RULE: a listed stream may open only while at least
# this many seats stay free after it, so the priority three always
# find room — rotation is off (ROTATE_MAX = 0) and a seat once taken
# is held to SL/TP. Every non-priority stream carries it (a lower
# rung must never have more seat access than a higher one). Measured
# on GEN 16's own 242 trades: the board peaked at 18/20 and sat ~8-9
# typically; a 5-seat reserve would have blocked 3 of early lane's 92
# opens.
SPARE_RESERVE: dict = {}          # GEN 17: no spare lanes
# 🔶💥 GEN 16.5 (user 2026-10-04: "add PRESSED & BROKE to priority 1 but
# only longs no shorts"): an armed ⚡/🔥/💎 number that was PRESSED
# (price within 0.4% of it for a while) before it broke, from the
# worker's _trigger_watch; desk tier press_break (17 closed, 71%,
# +3.6R at wiring — young, proving). LONG only, any conf, no spare
# reserve, no time gate (his call), flat 10x like every lane.
LONG_ONLY: set = set()             # GEN 18: no long-only lane on the roster
# ⏰ GEN 16.5 TIME GATE (user 2026-10-04: "timings should matter — we
# will take long trades as per our finding for elite star with yellow
# and green timings not red timings; same goes for early lane and
# early movers and strong trigger but not pressed and broke ... and
# for shorts whichever timings do that accordingly").
# LONGS — his order: the PKT clock law on the BTC pulse, 🟢 13-21 ·
# 🟡 05-13 open, 🔴 21-05 closed (star longs 22:00 PKT 17% / -0.61R,
# 01-05 ~0R, 21-01 unstable desk vs replay), applied to all five.
# HONEST NOTE for the record (desk 09-01..09-28): strong trigger
# longs were green in every window incl. 21-01 +0.17R n=156 and
# 01-05 +0.21R n=123, and early lane / movers longs were +0.23 /
# +0.28R at 01-05 — the 🔴 law is the star's, applied by his call.
# SHORTS — per stream from the same desk ledger, closing only the
# proven-red 4h windows (avg <= -0.10R with n >= 15, the buzz-clock
# 🔴 rule; star also uses the desk+replay clock study):
#   elite_star    shorts best 17-21 (62% / +0.26R n=24); red 09-13,
#                 21-01, 01-05 (both sources)      -> those 3 closed
#   strong_trig   shorts -0.10R overall; 17-21 -0.29R n=78 and
#                 09-13 -0.18R n=48 red            -> those 2 closed
#   strig_kr      inherits its parent (own cells n=12-18, thin)
#   early lane /  no proven-red window (17-21 -0.05R n=116 is flat;
#   early movers  21-01 +0.33R n=50 is their best) -> nothing closed
# Shorts and longs of PRESSED & BROKE and moonshot are untouched
# (moonshot is green all day by its own finding). Momentum
# re-entries are gated too: a seat taken at 23:00 is taken at 23:00.
TIME_WINDOWS = ("05-09", "09-13", "13-17", "17-21", "21-01", "01-05")
_RED_LONG = {"21-01", "01-05"}
# GEN 17: the time gate stays for strong_trigger only (its measured red
# windows); GO REVIVED and ARRIVAL T1 seat all day as the user named them.
# GEN 19: no stream on the roster carries the old window gate — the ⭐ seat reads STAR_BOOK,
# the pairs and the revival seat all day as they were measured.
TIME_CLOSED: dict = {}
TIME_GATED: set = {s for s, _ in TIME_CLOSED}
PKT_OFFSET_S = 5 * 3600
_clock = time.time                # tests pin the clock here


def pkt_hour(now=None) -> int:
    t = float(_clock() if now is None else now)
    return int((t + PKT_OFFSET_S) // 3600 % 24)


def pkt_window4(now=None) -> str:
    """The 4h PKT window label the clock study uses."""
    h = pkt_hour(now)
    if 5 <= h < 9:
        return "05-09"
    if 9 <= h < 13:
        return "09-13"
    if 13 <= h < 17:
        return "13-17"
    if 17 <= h < 21:
        return "17-21"
    return "21-01" if h >= 21 or h < 1 else "01-05"


def pkt_window(now=None) -> str:
    """The pulse colour for LONGS: green 13-21 · yellow 05-13 · red
    21-05 (PKT)."""
    h = pkt_hour(now)
    if 13 <= h < 21:
        return "green"
    if 5 <= h < 13:
        return "yellow"
    return "red"


def time_gate_ok(src, side, now=None) -> bool:
    """False only when (stream, side) has the current 4h PKT window
    in its TIME_CLOSED set."""
    closed = TIME_CLOSED.get((src, (side or "").upper()))
    if not closed:
        return True
    return pkt_window4(now) not in closed


def add_ok(win, by, base, now=None, fired_at=None) -> bool:
    """➕ GEN 22.5: may stream `by` add margin to a seat held through `base` while the PKT clock is in `win`?
    Yes inside a paired window; else only in ADD_WINDOWS, on a fire from a window that is open for `by` (or
    from a window paired for it)."""
    if (win, by, base) in ADD_PAIRS:
        return True
    if ADD_WINDOWS and win not in ADD_WINDOWS:
        return False
    try:
        _f = float(fired_at or 0)
    except (TypeError, ValueError):
        _f = 0.0
    return entry_window_ok(by, now, fired_at) or (_f > 0 and (pkt_window4(_f), by, base) in ADD_PAIRS)


def window_start(now=None) -> float:
    """Epoch start of the 4h PKT window the clock is in (the windows begin at 01, 05, 09, 13, 17 and 21 PKT)."""
    t = float(_clock() if now is None else now)
    loc = t + PKT_OFFSET_S
    day0 = loc - loc % 86400
    h = (loc - day0) / 3600.0
    s = day0 + (21 if (h >= 21 or h < 1) else int((h - 1) // 4) * 4 + 1) * 3600
    return (s - 86400 if h < 1 else s) - PKT_OFFSET_S


def window_new_seats(state: dict, now=None) -> int:
    """🕐 GEN 22.4: the seats the demo has opened since the current PKT window began (open or already closed)."""
    ws = window_start(now)
    return len({(q.get("symbol"), q.get("opened_at")) for q in (state.get("open") or []) + (state.get("closed") or [])
                if float(q.get("opened_at") or 0) >= ws})


def entry_window_ok(src, now=None, fired_at=None) -> bool:
    """🕐 GEN 22.3: False when the PKT clock, or the fire the seat comes from, is in a window that is shut for
    this stream (NO_ENTRY_WINDOWS less the (stream, window) pairs in NO_ENTRY_EXEMPT)."""
    if not NO_ENTRY_WINDOWS:
        return True

    def _shut(ts) -> bool:
        _w = pkt_window4(ts)
        return _w in NO_ENTRY_WINDOWS and (src, _w) not in NO_ENTRY_EXEMPT

    if _shut(now):
        return False
    try:
        _f = float(fired_at or 0)
    except (TypeError, ValueError):
        _f = 0.0
    return not (_f > 0 and _shut(_f))


# 🕐 GEN 18 STAR CLOCK (user 2026-10-22: "timings are important here, green and
# yellow are the ones when you take the trade; if it's red for the signal on
# timing you won't"): the star seat reads the SAME clock cells the phone
# prints under the star card (clock_cells.STAR_CELLS, the gated-star desk by
# PKT window and side). 🔴 DON'T = no seat; 🟢 TAKE, 🟡 HALF and 🟡 THIN seat.
# GEN 19: the ⭐ seat reads STAR_BOOK (star_seat) instead; the clock call is stamped for
# information only. Revert: {"elite_star"}.
CLOCK_GATED: set = set()
# ⭐➕ GEN 18 ADD-ON (user: "open with 1000 on 10x with our money of 100; if it
# is GO FAST or the 1H verdict is LIVE we add 200 dollars more and it will be
# 3000 on leverage"): once per star seat, 2 seats' margin at the seat's
# leverage, at the live price, averaged into the position.
# GEN 19: OFF (user 2026-11-07: "previously we had add on to fast and late but now we take
# full with leverage"; the hour-entry add measured ≈ −0.06R). Revert: {"elite_star"}.
ADDON_SRC: set = set()
ADDON_MARGIN_X = 2.0


def clock_ok(src, side, now=None):
    """-> (ok, call). Only CLOCK_GATED streams are read; DON'T blocks the seat."""
    if src not in CLOCK_GATED:
        return True, None
    try:
        import clock_cells
        _e, call, _d = clock_cells.verdict(
            clock_cells.STAR_CELLS, side, float(_clock() if now is None else now))
    except Exception:
        return True, None
    return call != "DON'T", call


# ⭐ GEN 19 STAR BOOK (user 2026-11-07: "anything that have the win rate over 69% or above
# for the timings … separate it times for longs and shorts"): gated ⭐ stars by side × the
# FIRE's 4h PKT window, clean desk 9 Sep → 4 Nov, held from the fire on the desk ladder.
# (seat multiplier, word) — None = the cell is under 69% (or closed by the gate): no seat.
#   LONG  05–09 69% / +0.44R (26) · 09–13 75% / +0.58R (20)          → full
#   LONG  17–21 62% / +0.38R (48, halves +0.51/+0.31)                  → full (GEN 19.1, his add)
#   LONG  21–01 64% / +0.38R (39, halves +0.79/−0.20)                  → half (GEN 19.1, his add)
#   LONG  13–17 27% / −0.51R (11)                                     → out
#   SHORT 05–09 71% / +0.33R (17) · 17–21 79% / +0.60R (33)          → full
#   SHORT 13–17 73% / +0.21R (11) · 21–01 77% / +0.51R (13)          → half (thin)
#   SHORT 09–13 44% / −0.08R (9) · 01–05 closed by the gate           → out
# Re-measure with .gen19_cells (scratch) on a new backup; a cell moves at 60 fires.
STAR_BOOK: dict = {
    ("LONG", "05-09"): (1.0, "full"), ("LONG", "09-13"): (1.0, "full"),
    ("LONG", "13-17"): None, ("LONG", "17-21"): (1.0, "full"), ("LONG", "21-01"): (0.5, "half"),
    ("LONG", "01-05"): None,   # 🎮 GEN 19.1 (user 2026-11-08: "add 17-21 take full longs and 21-01 halves longs")
    ("SHORT", "05-09"): (1.0, "full"), ("SHORT", "09-13"): None, ("SHORT", "13-17"): (0.5, "half"),
    ("SHORT", "17-21"): (1.0, "full"), ("SHORT", "21-01"): (0.5, "half"), ("SHORT", "01-05"): None,
}
# shorts: heat 40–79 at the fire 78% / +0.50R (45) vs 66% / +0.30R (38) outside → outside = half.
# Longs carry no heat rule (every band 63–66% / +0.33…+0.47R except 25–39 at 53%, thin).
STAR_SHORT_HEAT = (40.0, 80.0)
# 17–21 shorts: BTC's day <= 0 at the fire 88% / +0.81R (26, halves +0.67 / +0.96) → DOUBLE;
# BTC up on the day 43% / −0.17R (7) → half. BTC unreadable → the plain cell.
STAR_SHORT_1721_BTC = True
# 💎 conviction revival: LATE (GO after 4h) 58% / +0.06R entered at the GO → half; FAST lost.
CONV_REV_SIZE: dict = {"LATE": 0.5}
PAIR_SEAT: set = {"star_prime", "star_trig", "star_apexv2"}   # full, at the second fire
SIZE_WORD = {2.0: "double", 1.0: "full", 0.5: "half"}


def star_seat(side, now=None, heat=None, btc_day=None):
    """⭐ GEN 19 -> (mult, word, detail); mult None = no seat. The cell, then the
    shorts' heat rule, then the 17–21 shorts' BTC-day rule; floor half, cap double."""
    side = (side or "").upper()
    win = pkt_window4(now)
    cell = STAR_BOOK.get((side, win))
    if cell is None:
        return None, None, f"{win} PKT {side.lower()}s — not in the book (under 69% or gated)"
    mult, word = cell
    why = [f"{win} {side.lower()}s {word}"]
    if side == "SHORT":
        try:
            h = float(heat)
        except (TypeError, ValueError):
            h = None
        if h is not None and not (STAR_SHORT_HEAT[0] <= h < STAR_SHORT_HEAT[1]):
            mult *= 0.5
            why.append(f"heat {h:.0f} outside 40–79 → half")
        if win == "17-21" and STAR_SHORT_1721_BTC:
            try:
                b = float(btc_day)
            except (TypeError, ValueError):
                b = None
            if b is not None:
                mult *= 2.0 if b <= 0 else 0.5
                why.append(f"BTC day {b:+.1f}% → {'double' if b <= 0 else 'half'}")
    mult = max(0.5, min(2.0, mult))
    return mult, SIZE_WORD.get(mult, f"x{mult:g}"), " · ".join(why)


def seat_size(c: dict, now=None):
    """GEN 20 -> (mult, word, detail) for a ranked candidate; mult None = no seat."""
    src = c.get("src")
    if src in CLASS_W and src not in ADD_ONLY:   # GEN 20: every roster lane takes one full seat, at any hour
        return 1.0, "full", "pair, at the second fire" if src in PAIR_SEAT else "full seat"
    return None, None, "not on the roster"


# 🎯 CONF-BAND SEAT GATES (user 2026-09-07, read off the live desk
# ledger): a stream's candidate takes a seat ONLY when its conf falls
# in a band that measured green on its own closed trades. Bands are
# half-open [lo, hi). Momentum re-entries (chain > 0) are exempt —
# they qualified at original entry and re-arm on the burst gate.
#   strong_trigger  40-54 (69% n=70) + 65-84 (83% n=48)
#   strig_kr        40-54 + 65-84 (mirrors its parent; thin, proving)
#   moonshot        55-64 (75% / +0.933R n=28)
#   sniper          55-64 (sniper2 golden-cell band, 5/6 live)
#   pw_waking       40-54 (62% / +0.584R n=26)
#   pw_confirm      40-54 (75% / +0.823R n=12, thin — user add
#                   2026-09-07) + 65-84 (62% / +0.446R n=29)
#   duo_band        85+   (the DUO cell by construction)
# GEN 12 gates — each stream in its MEASURED band. elite_star
# ungated ("every band", user 2026-09-12); strig_kr ungated (green
# in every band, thin per-band); sniper2 self-gated by golden cells.
# GEN 14 gates. Star "every band" and TRIG×KR "any conf" stay open;
# the premium cell is gated by its own profile (LONG + TP1 1.0-1.5R
# + calm kronos) upstream in the worker.
# user 2026-09-13 (revised same message): the plain trigger takes
# conf >= 65 ONLY — the all-bands version was measured at +0.006R
# because its sub-65 half runs -0.101R (n=199). Revert to all bands:
# delete the strong_trigger line.
# 🎯 GEN 16.1 CONF BANDS (user 2026-09-14: "for demo trading with
# this confidence score only"). Half-open [lo, hi); chain>0 re-entries
# exempt; a gated stream with conf None takes no seat.
# ⚠️ MEASURED WARNING GIVEN TO HIM AT WIRE TIME — two of these four
# gates cost money on the last 45d of closed desk trades:
#   early_lane   conf>=85  +0.096R  3.0/day  vs ALL +0.151R 13.4/day
#   early_movers conf 85+  +0.088R  3.0/day  vs ALL +0.154R 14.2/day
#   early_movers conf 55-64 is n=3 in 45 days — effectively empty
#   strong_trigger conf>=65 +0.117R vs ALL +0.006R   <- gate EARNS
#   strig_kr       conf>=40 +0.077R vs ALL +0.047R   <- gate EARNS
# The early lanes' edge is spread across every band, so gating at 85
# cuts volume ~4x AND expectancy ~40%. His call, his system; revert
# by deleting the two early_* lines.
CONF_GATE: dict = {}   # GEN 19: every lane carries its gate upstream (star read, pair, bell rule)
# GEN 6: no conditional seats — the pool is exactly the named three.
CONDITIONAL_SRC: set = set()
# 🚀 MOONSHOT was benched 2026-08-11 (9 closed / -0.65R at the time)
# and returns at GEN 16.4 on the record it built since: 203 desk
# closes, the 55-64 band green in both market regimes. 🥇 PRIME stays
# out (not named).


def lev_for(src: str, conf=None, burst=None) -> float:
    """GEN 16 leverage (user 2026-09-14: "leverage of 10x"): a flat
    10x on all four lanes. Leverage DRIVES SIZE in this engine —
    margin = balance / MAX_SLOTS, notional = margin x this number —
    so 10x on a $100 seat is a $1,000 position, and the dollar risk
    that follows is notional x the stop distance.
    It also caps stop width: try_open refuses stop_pct >= 0.8 / lev,
    i.e. stops wider than 8% at 10x. The early lanes' median stop is
    3.25%, so that guard bites only on the genuinely wild plans.
    ONE source of truth — the 💸 live executor calls this too.
    (The GEN 15 star 6x/8x-by-burst ladder is in git at 2a56c58.)"""
    return {"elite_star": 10.0, "star_prime": 10.0, "star_trig": 10.0, "conv_revival": 10.0,
            "star_apexv2": 10.0, "apex_v2_gated": 10.0, "prime_trig": 10.0, "elite_confirm": 10.0,
            "go_revived": 10.0, "trig_strong": 10.0, "elite_conv": 10.0,
            "apex_v2": 10.0, "star_takenow": 10.0, "leg2_prime": 10.0, "trig_strong_kr": 10.0,
            "star_go": 10.0}.get(src, LEV_GEN13)   # GEN 19–23: flat 10x (try_open opens a wide stop at WIDE_STOP_LEV)


def load() -> dict:
    try:
        with open(STATE_FILE, encoding="utf-8") as f:
            s = json.load(f)
        if isinstance(s, dict) and "balance" in s \
                and s.get("gen") == GEN:
            return s
    except Exception:
        pass
    return {"gen": GEN, "balance": START_BAL, "start": START_BAL,
            "started_at": time.time(), "open": [], "closed": [],
            "equity_hist": []}


def save(state: dict, cutover: bool = False) -> None:
    """Atomic since 2026-11-18 (write beside, then replace): the one-minute watcher saves often, and the
    page, a separate process, must never read half a file (it would show an empty book).
    🎮 GEN 23: a book of this generation is never written over a file of an earlier one, except by the cut-over
    itself (cutover=True). load() hands a blank new book for an old file, so when the cut-over has to wait (a
    seat's price could not be read) the cycle's own save at the end of its demo block would otherwise replace
    the old ledger, unarchived, with its open seats never closed."""
    try:
        if not cutover and isinstance(state, dict) and state.get("gen") == GEN and cutover_pending():
            return
        _tmp = str(STATE_FILE) + ".tmp"
        with open(_tmp, "w", encoding="utf-8") as f:
            json.dump(state, f)
        os.replace(_tmp, STATE_FILE)
    except Exception:
        pass


# 🔒 2026-11-18 THE STATE LOCK. Two writers now touch the demo book inside the worker process: the cycle's demo
# block (load … manage … try_open … save) and the fast paths (the one-minute watcher, the seat taken the moment
# a desk seat opens). Whoever writes holds this lock from its load to its save. It is NOT re-entrant on
# purpose: a fast path that finds the lock already held by its own thread is running inside the cycle's
# block and must do nothing (lock_mine). A block that raised before its save keeps the lock until the next
# cycle's block saves: the fast paths idle for that one cycle.
_LOCK = threading.Lock()
_LOCK_OWNER: list = [None]


def lock(timeout=None) -> bool:
    me = threading.get_ident()
    if _LOCK_OWNER[0] == me:
        return True
    ok = _LOCK.acquire() if timeout is None else _LOCK.acquire(timeout=float(timeout))
    if ok:
        _LOCK_OWNER[0] = me
    return bool(ok)


def unlock() -> None:
    if _LOCK_OWNER[0] == threading.get_ident():
        _LOCK_OWNER[0] = None
        try:
            _LOCK.release()
        except RuntimeError:
            pass


def lock_mine() -> bool:
    return _LOCK_OWNER[0] == threading.get_ident()


# 🕐 2026-11-18 THE ONE-MINUTE WALK (user: "closing when tp is hit is slow on the demo trading can we fasten
# that for accuracy"; and the MVLL star of 17 Nov, which the demo banked at TP1 although a one-minute wick had
# taken the stop: the demo saw price once a worker cycle, every 17–20 minutes). walk() replays every CLOSED
# one-minute candle since a seat was last looked at through the same manage() that the cycle uses: for each
# minute the bad extreme first (the low for a long), then the good one, then the close. So a stop or a TP1 is
# booked at its level, in the minute it happened, and a wick counts. The first, partial minute of a seat is
# not read. Expect the demo's win rate to come DOWN to what an exchange stop would have given.
WALK_MAX_S = 6 * 3600.0       # never further back than this (after an outage the cycle's own check stands)
_CLOSE_TS: list = [None]      # the candle time a walked close is stamped with


def walk(state: dict, klines_fn, now=None, bar_s: float = 60.0) -> list:
    """klines_fn(symbol, start_ts) -> [(open_ts, high, low, close)] candles of bar_s seconds, oldest first.
    Returns manage()'s events. Moves each seat's walk_ts past the candles it has read."""
    bar_s = float(bar_s)
    global _clock
    events: list = []
    now = time.time() if now is None else float(now)
    opens = list(state.get("open") or [])
    if not opens:
        return events
    idx: dict = {}
    for p in opens:
        start = max(float(p.get("walk_ts") or 0), float(p.get("opened_at") or 0), now - WALK_MAX_S)
        try:
            rows = [r for r in (klines_fn(p["symbol"], start) or []) if r[0] >= start and r[0] + bar_s <= now]
        except Exception:
            rows = []
        idx[p["symbol"]] = {float(r[0]): r for r in rows}
    times = sorted({t for d in idx.values() for t in d})
    if not times:
        return events
    _hist = state.get("equity_hist")
    _n_hist = len(_hist) if isinstance(_hist, list) else None
    _keep = _clock
    try:
        for t in times:
            sides = {q["symbol"]: q.get("side") for q in state.get("open") or []}
            for phase in ("bad", "good", "close"):
                def _px(sym, _t=t, _ph=phase, _sd=sides):
                    r = idx.get(sym, {}).get(_t)
                    if not r:
                        return None
                    if _ph == "close":
                        return r[3]
                    return r[2] if (_sd.get(sym) == "LONG") == (_ph == "bad") else r[1]
                _clock = (lambda _t=t: _t + bar_s - 1.0)
                _CLOSE_TS[0] = t + bar_s - 1.0
                events += manage(state, _px, None)
            for p in state.get("open") or []:
                if t in idx.get(p["symbol"], {}):
                    p["walk_ts"] = t + bar_s
    finally:
        _clock = _keep
        _CLOSE_TS[0] = None
        if _n_hist is not None:
            del state["equity_hist"][_n_hist:]      # the cycle writes the equity curve, not the walk
    return events


def rank_candidates(pools: dict, tier_form: dict) -> list:
    """pools: {stream: [signal dicts]} -> ranked candidates.

    CONFLUENCE RULE (user 2026-08-09: "if most of the system agree and
    the confidence score is highest we take that trade"): the same
    coin+side appearing in MULTIPLE systems gets +25 rank per extra
    agreeing system — agreement dominates the slot race. The plan
    (entry/stop/TPs) comes from the highest-class system that fired it.
    """
    agg: dict = {}
    for name, sigs in pools.items():
        # 🎮 GEN 14 ROSTER GUARD: CLASS_W *is* the roster. A stream
        # that is not on it takes no seat, no matter what a caller
        # puts in the pools — previously an unlisted name inherited a
        # default weight and could seat on rank alone.
        if name not in CLASS_W or name in STREAM_OFF:
            continue
        w = CLASS_W[name]
        form = max(-10.0, min(float(tier_form.get(name, 0.0) or 0.0),
                              10.0))
        for p in sigs or []:
            sym = p.get("symbol")
            side = (p.get("side") or "").upper()
            if not sym or side not in ("LONG", "SHORT"):
                continue
            if name in LONG_ONLY and side != "LONG":
                continue        # 🔶 GEN 16.5: PRESSED & BROKE longs only
            # 🏦 B-stock money gate (user 2026-08-17: "give them real
            # size when validated") — tokenized symbols get NO demo
            # money until their cohort validation flips the flag.
            if sym in getattr(config, "TOKENIZED_STOCKS", ()) \
                    and not getattr(config, "BSTOCK_VALIDATED", False):
                continue
            # 🎮 GEN 21: a stock name needs a Binance stock perpetual (GEN 21–22: stock names only)
            _stk = sym in (getattr(config, "TOKENIZED_STOCKS", None) or ())
            if (STOCKS_ONLY or _stk) and sym not in (getattr(config, "BSTOCK_PERP", None) or {}):
                continue
            # 🎮 GEN 23: each class has its own roster; an add-only fire (the star's GO) is on neither and rides along
            if ROSTER and name not in ADD_ONLY and name not in ROSTER.get("stock" if _stk else "coin", ()):
                continue
            if SIDE_ONLY.get(name) and side != SIDE_ONLY[name]:
                continue        # APEX V2: shorts only
            if (name == "elite_star" and not _stk and STAR_GATED_COIN
                    and str(p.get("gate") or "") not in STAR_GATE_PASS):
                continue        # a coin star seats only when the gate passed it
            if name == "go_revived" and REVIVAL_CONV_ONLY and p.get("star"):
                continue        # a star's revival opens no seat: its GO is the star seat's add (star_go)
            # 🎯 GEN 10 conf-band seat gate (user 2026-09-07): each
            # stream trades ONLY in its measured-green band(s). A
            # candidate with no conf can't prove its band — no seat.
            # chain > 0 = momentum re-entry, exempt by design.
            _bands = CONF_GATE.get(name)
            if _bands is not None and not p.get("chain"):
                try:
                    _gcf = float(p.get("conf"))
                except (TypeError, ValueError):
                    _gcf = None
                if _gcf is None or not any(
                        lo <= _gcf < hi for lo, hi in _bands):
                    continue
            try:
                e = float(p.get("entry") or 0)
                st = float(p.get("stop") or 0)
                t1 = float(p.get("tp1") or 0)
            except (TypeError, ValueError):
                continue
            if min(e, st, t1) <= 0 or e == st or t1 == e:
                continue
            sc = float(p.get("score") or 60)
            t2 = p.get("tp2")
            base_rank = w + sc / 2 + form
            k = (sym, side)
            cur = agg.get(k)
            if cur is None:
                agg[k] = {"symbol": sym,
                          "base": p.get("base")
                          or sym.replace("USDT", ""),
                          "side": side, "entry": e, "stop": st,
                          "tp1": t1,
                          "tp2": float(t2) if t2 else None,
                          "src": name, "score": sc, "w": w,
                          "srcs": {name}, "rank": base_rank,
                          "burst": float(p.get("burst") or 0),
                          "conf": float(p.get("conf") or 0),
                          "kr_ok": bool(p.get("kr_agree")),
                          # GEN 19 sizing inputs (star heat / BTC day, the revival's GO tier)
                          "heat": p.get("heat"), "btc_day": p.get("btc_day"),
                          "go_tier": p.get("go_tier"),
                          # 🕐 GEN 22.3: the fire time of the plan's stream, and every stream's own plan
                          "fired_at": p.get("fired_at"),
                          "plans": {name: (w, e, st, t1, float(t2) if t2 else None, p.get("fired_at"))}}
            else:
                cur["srcs"].add(name)
                cur["plans"][name] = (w, e, st, t1, float(t2) if t2 else None, p.get("fired_at"))
                cur["rank"] = max(cur["rank"], base_rank)
                cur["score"] = max(cur["score"], sc)
                cur["burst"] = max(float(cur.get("burst") or 0),
                                   float(p.get("burst") or 0))
                cur["conf"] = max(float(cur.get("conf") or 0),
                                  float(p.get("conf") or 0))
                cur["kr_ok"] = cur.get("kr_ok") \
                    or bool(p.get("kr_agree"))
                if w > cur["w"]:        # higher-class plan wins
                    cur.update({"entry": e, "stop": st, "tp1": t1,
                                "tp2": float(t2) if t2 else None,
                                "src": name, "w": w, "fired_at": p.get("fired_at")})
    out = list(agg.values())
    # 🔀 the either/or gate: conditional-only candidates trade ONLY
    # with a kronos agreement or a second agreeing model.
    out = [c for c in out
           if not (c["srcs"] <= CONDITIONAL_SRC
                   and len(c["srcs"]) < 2
                   and not c.get("kr_ok"))]
    for c in out:
        c["agree"] = len(c["srcs"])
        bonus = 25 * (c["agree"] - 1)
        # GEN 6 priority ladder (user 2026-08-23: "top priority is
        # strong triggers and reruns... elite conviction max or high
        # can be secondary"): a hard class sort, not just points —
        # any candidate carrying a top stream sorts ABOVE every
        # elite-only candidate, no matter the rank it stacked. The
        # A-grade burst (>=85, validated) orders top-stream cards
        # among themselves.
        # GEN 13: the hard top-sort is OFF — CLASS_W is the whole
        # priority ladder now (premium > star > rider > my-watch >
        # moonshot > kr_strong > trig×kr > plain trigger > sniper).
        _top6 = set()
        if _top6:
            bonus += 80
        if float(c.get("burst") or 0) >= 85:
            bonus += 40
        # GEN 7: 🎯 98+ confidence = the true best-of-best — outranks
        # everything inside its 3-seat lane
        if "best_conf" in c["srcs"] and float(c.get("conf") or 0) >= 98:
            bonus += 30
        c["rank"] += bonus
        c["top"] = 1 if _top6 else 0
        c["srcs"] = ",".join(sorted(c["srcs"]))
    # GEN 13: HARD class ladder — the plan-winning stream's CLASS_W
    # sorts first (premium > star > rider > ...), score/agreement
    # order candidates only within a class. Heat and collateral go
    # to the best-measured stream first.
    out.sort(key=lambda x: (-x.get("top", 0),
                            -CLASS_W.get(x.get("src"), 30),
                            -x["rank"]))
    return out


def try_open(state: dict, cands: list, live_fn, active=None,
             now=None, window_rank=None, light_fn=None, list_fn=None, lamp_fn=None):
    """Fill free slots with the best in-zone candidates. Real-account
    rules: seat caps, one per coin, margin sized off the CURRENT
    balance, entry fee paid immediately.

    🚦 GEN 23: light_fn(stream, symbol, side, fire_ts) -> (light, text) is the stream's own window light since
    the stop rule (the worker hands tg_roster.demo_light). 🔴 opens no seat and adds no margin; a light that
    cannot be read is treated as 🔴. With no light_fn (or LIGHT_RULE off) no light is read.

    📋 GEN 25: list_fn(stream, symbol, side, fire_ts) -> (on the list, why) is the Telegram green list's word on
    the fire (the worker hands tg_roster.demo_green). A fire that is not on the list opens no seat and adds no
    margin; a list that cannot be read refuses. It is asked before the light. With no list_fn (or LIST_RULE off)
    the list is not read.

    GEN 7 ROTATION (user 2026-08-26: "if the signals get healthier
    from other coins we should close the weak ones"): `active` = the
    (symbol, side) pairs with a live signal this cycle. When a
    qualified candidate is blocked by a full board/family/source, ONE
    position whose signal has DIED may be rotated out — banked if
    positive, cut if negative. Healthy signals are never rotated;
    at most ROTATE_MAX rotations per cycle.
    Returns (opened, rotated)."""
    del STREAM_ADDS[:]
    opened, rotated = [], []

    def _skip(c9, why):
        # 📝 2026-11-18 (user: "it didnt picked signals from 01-05 elitte confirmed entry can you tell me why"):
        # every offered seat the demo refuses leaves one line in the book (the last SKIP_KEEP), shown on the
        # demo page; the same name, stream and reason is not repeated within the hour
        try:
            _lg9 = state.setdefault("skip_log", [])
            _k9 = (c9.get("symbol"), c9.get("src"), str(why)[:18])
            for _e9 in reversed(_lg9[-30:]):
                if (_e9.get("symbol"), _e9.get("src"), str(_e9.get("why"))[:18]) == _k9 and _t - float(_e9.get("ts") or 0) < 3600:
                    return
            _lg9.append({"ts": _t, "symbol": c9.get("symbol"), "base": c9.get("base"), "side": c9.get("side"),
                         "src": c9.get("src"), "why": str(why)})
            del _lg9[:-SKIP_KEEP]
        except Exception:
            pass
    # 🚧 GEN 11 DAILY RAILS (user 2026-09-10: "cap of 500 dollars
    # daily maximum earn and 150 dollars maximum per day lost — no
    # trades to be taken if that hits"): realized P&L over the last
    # 24h decides whether NEW seats open. Open positions always keep
    # their SL/TP — the rails stop entries, never management.
    _t = float(_clock() if now is None else now)   # GEN 16.5 clock
    _day0 = _t - 24 * 3600
    _day_pnl = sum(float(c9.get("pnl") or 0)
                   for c9 in state.get("closed") or []
                   if float(c9.get("closed_at") or 0) >= _day0)
    # GEN 13: the loss rail scales with the account (15% of the
    # day-start equity) so it means the same thing at $1.5k and $3k.
    _eq_day0 = max(1.0, float(state["balance"]) - _day_pnl)
    _loss_rail = DAY_MAX_LOSS_PCT * _eq_day0
    if _day_pnl >= DAY_MAX_GAIN or _day_pnl <= -_loss_rail:
        for _c9 in cands[:3]:
            _skip(_c9, f"daily rail: the last 24h booked {_day_pnl:+.0f}$, no new seat")
        return [], []
    # 🪑 dynamic seats (user: "10 slots at the best days of winning
    # ... when the signals are low we can trim down to 5 or 6"):
    # full 10 only on a non-losing day WITH rich signal flow; else 6.
    _slot_cap = (MAX_SLOTS if (_day_pnl >= 0 and len(cands) >= 6)
                 else MIN_SLOTS)
    held = {p["symbol"] for p in state["open"]}
    src_n: dict = {}
    for p in state["open"]:
        src_n[p.get("src")] = src_n.get(p.get("src"), 0) + 1
    def _light(src9, c9, fired9):
        """📋 GEN 25, then 🚦 GEN 23 -> (ok, text). ok is False when the fire is not on the Telegram list (or the
        list cannot be read), or when this stream's window light is 🔴 or cannot be read. Each rule only when on."""
        try:
            _f9 = float(fired9 or 0) or _t
        except (TypeError, ValueError):
            _f9 = _t
        _lt9 = ""
        if LIST_RULE and list_fn is not None:
            try:
                _ok9, _why9 = list_fn(src9, c9.get("symbol"), c9.get("side"), _f9)
            except Exception as _ge9:
                return False, f"the Telegram list could not be read ({str(_ge9)[:40]})"
            if not _ok9:
                return False, f"not on the Telegram list: {_why9}"
            _lt9 = f"📋 {_why9}"
        if not LIGHT_RULE or light_fn is None:
            return True, _lt9
        try:
            _l9, _x9 = light_fn(src9, c9.get("symbol"), c9.get("side"), _f9)
        except Exception as _le9:
            return False, f"the window light could not be read ({str(_le9)[:40]})"
        if str(_l9) == "🔴":
            return False, f"🔴 window for this stream since the stop change: {_x9}"
        return True, (f"{_lt9} · " if _lt9 else "") + f"{_l9} {_x9}"

    def _lamp_of(c9):
        """🚥 2026-12-11: lamp_fn(stream, symbol, side, fire_ts) -> text is the light and record of the seat's own
        cell on the list, read as the seat opens (the worker hands tg_roster.demo_lamp). It is stamped on the seat
        and carried to its close for the page. Display only: it opens and refuses nothing, and a read that fails
        leaves the seat without one."""
        if lamp_fn is None:
            return ""
        try:
            return str(lamp_fn(c9.get("src"), c9.get("symbol"), c9.get("side"),
                               float(c9.get("fired_at") or 0) or _t) or "")[:80]
        except Exception:
            return ""

    def _sig_of(c9):
        """The fire time of the stream the seat opens on (None when the candidate carries none)."""
        try:
            return float(c9.get("fired_at") or 0) or None
        except (TypeError, ValueError):
            return None

    _win = pkt_window4(_t)                      # 🕐 GEN 22.4: the window's leverage, its seat cap, its adds
    _wmax = WINDOW_MAX_NEW.get(_win)
    _wnew = window_new_seats(state, _t) if _wmax is not None else 0
    if _win in WINDOW_PICK and window_rank:
        # 🕐 GEN 22.7: in this window the seats go first to the stream with the best win rate here
        # (window_rank = {stream: win rate}); a card counts by the best-ranked stream on it; the sort is
        # stable, so unranked streams keep the roster's order behind the ranked ones
        def _wr(c9):
            _ks = list((c9.get("plans") or {}).keys()) or [c9.get("src")]
            return max(float(window_rank.get(_k, -1.0)) for _k in _ks)
        cands = sorted(cands, key=lambda c9: -_wr(c9))

    def _rotate(scope=None):
        if active is None or len(rotated) >= ROTATE_MAX:
            return False
        best = None
        for p in state["open"]:
            if scope is not None and p.get("src") not in scope:
                continue
            if (p["symbol"],
                    (p.get("side") or "").upper()) in active:
                continue        # signal healthy — never rotated
            try:
                lv = float(live_fn(p["symbol"]) or 0)
            except Exception:
                lv = 0.0
            if lv <= 0:
                continue
            r0 = float(p.get("risk0") or 0) or \
                abs(p["entry"] - p["stop"]) or p["entry"] * 0.02
            pr = (lv - p["entry"]) * \
                (1 if p["side"] == "LONG" else -1) / r0
            key = (0 if pr >= 0 else 1, -pr)
            if best is None or key < best[0]:
                best = (key, p, lv, pr)
        if best is None:
            return False        # every position's signal is healthy
        _, p, lv, pr = best
        rec = _close_qty(
            state, p, p["qty"], lv,
            f"rotated — signal gone, stronger setup waiting "
            f"({'banked' if pr >= 0 else 'cut'} at {pr:+.2f}R)")
        state["open"].remove(p)
        state["closed"].append(rec)
        held.discard(p["symbol"])
        src_n[p.get("src")] = max(0, src_n.get(p.get("src"), 0) - 1)
        rotated.append(rec)
        return True

    for c in cands:
        if c.get("rank", 0) < MIN_RANK:
            continue            # two-key sort (top, rank) — a low
                                # top-stream rank must not gate the
                                # cards sorted after it
        # ➕ GEN 22.2 / 22.5 STREAM ADD: a name the demo already holds takes no second seat; every stream on
        # the card (not only the one whose plan it carries) may add one seat of margin, once, when add_ok
        # allows it by the clock. (A seat held by a REPLACE_SRC stream keeps the older path below.)
        _hp = (next((_p for _p in state["open"] if _p["symbol"] == c["symbol"]), None)
               if c["symbol"] in held else None)
        if _hp is not None and _hp.get("src") not in REPLACE_SRC:
            _cs = sorted(((_v[0], _k, _v[5]) for _k, _v in (c.get("plans") or {}).items()), reverse=True) \
                or [(0, c["src"], c.get("fired_at"))]
            _added9 = False     # GEN 23: a card that added margin is not also logged as "already holding"
            for _w9, _as, _af in _cs:
                # ➕ GEN 23: ADD_MAP says which stream adds to which held seat; ADD_MAX adds a position at most
                if (_as not in ADD_MAP.get(_hp.get("src"), ()) or _hp.get("side") != c["side"]
                        or _as == _hp.get("src") or _as in (_hp.get("add_srcs") or [])
                        or len(_hp.get("adds") or []) >= ADD_MAX
                        or not add_ok(_win, _as, _hp.get("src"), _t, _af)):
                    continue
                if not _light(_as, c, _af)[0]:
                    continue                                        # 🚦 a stream in a 🔴 window adds no margin
                _hp.setdefault("add_srcs", []).append(_as)          # one try per stream
                try:
                    _lv = float(live_fn(c["symbol"]) or 0)
                except Exception:
                    _lv = 0.0
                if _lv > 0 and ((_lv < _hp["tp1"]) if _hp["side"] == "LONG" else (_lv > _hp["tp1"])):
                    _ar = _stream_add(state, _hp, _lv, f"{_as} fired on the same name", _t)
                    if _ar:
                        STREAM_ADDS.append(_ar)
                        _added9 = True
            if (c["src"] not in ADD_ONLY and not _added9
                    and float(_hp.get("opened_at") or 0) < float(c.get("fired_at") or 0) - 120):
                _skip(c, "already holding this name")      # only when the seat predates the signal
            continue
        if c["src"] in ADD_ONLY:
            continue            # ➕ GEN 23: the star's GO only ever adds to a held seat; alone it opens nothing
        _lo = _light(c["src"], c, c.get("fired_at"))
        if not _lo[0]:
            # 🚦 GEN 23: this stream's window is 🔴. Another stream on the same card whose own window is not red
            # seats with its OWN plan (the same rule GEN 22.3 used for a shut window).
            _alt = sorted(((_v[0], _k) for _k, _v in (c.get("plans") or {}).items()
                           if _k != c["src"] and _k not in ADD_ONLY and _light(_k, c, _v[5])[0]), reverse=True)
            if not _alt:
                _skip(c, _lo[1])
                continue
            _av = c["plans"][_alt[0][1]]
            c = dict(c, src=_alt[0][1], w=_av[0], entry=_av[1], stop=_av[2], tp1=_av[3], tp2=_av[4],
                     fired_at=_av[5])
            _lo = _light(c["src"], c, c.get("fired_at"))
        if not entry_window_ok(c["src"], _t, c.get("fired_at")):
            # 🕐 GEN 22.3: 17–21 and 21–01 PKT take no seat and add no margin. A stream on the same card
            # that is open in this window (the strong trigger, 21–01) seats with its own plan.
            _alt = sorted(((_v[0], _k) for _k, _v in (c.get("plans") or {}).items()
                           if _k != c["src"] and entry_window_ok(_k, _t, _v[5])), reverse=True)
            if not _alt:
                _skip(c, f"{_win} PKT (or the fire's window) is shut for this stream")
                continue
            _av = c["plans"][_alt[0][1]]
            c = dict(c, src=_alt[0][1], w=_av[0], entry=_av[1], stop=_av[2], tp1=_av[3], tp2=_av[4],
                     fired_at=_av[5])
        _swap = None
        if c["symbol"] in held:
            if c["src"] in REPLACE_BY:      # 🔁 GEN 22.1: a conviction seat on this name gives way
                _swap = next((_p for _p in state["open"] if _p["symbol"] == c["symbol"]
                              and _p.get("src") in REPLACE_SRC), None)
            if _swap is None:
                # ➕ GEN 22.2: a second / third elite-family stream on a held name adds margin
                # 🕐 GEN 22.4 / 22.5: only while the clock is in a priority window (05–09, 09–13)
                if c["src"] in ADD_BY and (not ADD_WINDOWS or _win in ADD_WINDOWS):
                    _bp = next((_p for _p in state["open"] if _p["symbol"] == c["symbol"]), None)
                    if (_bp is not None and _bp.get("src") in ADD_BASE and _bp.get("side") == c["side"]
                            and c["src"] != _bp.get("src")
                            and c["src"] not in (_bp.get("add_srcs") or [])):
                        _bp.setdefault("add_srcs", []).append(c["src"])      # one try per stream
                        try:
                            _lv = float(live_fn(c["symbol"]) or 0)
                        except Exception:
                            _lv = 0.0
                        _lg = _bp["side"] == "LONG"
                        if _lv > 0 and ((_lv < _bp["tp1"]) if _lg else (_lv > _bp["tp1"])):
                            _ar = _stream_add(state, _bp, _lv, f"{c['src']} fired on the same name", _t)
                            if _ar:
                                STREAM_ADDS.append(_ar)
                continue
        if _wmax is not None and _wnew >= _wmax:
            _skip(c, f"{_win} PKT has already taken its {_wmax} seats")
            continue            # 🕐 GEN 22.4: 13–17 PKT takes a few seats only
        if not time_gate_ok(c["src"], c["side"], _t):
            continue            # ⏰ GEN 16.5: 🔴 21-05 PKT, long seat closed
        _ck = clock_ok(c["src"], c["side"], _t)   # 🕐 GEN 18: the star's clock
        if not _ck[0]:
            continue            # 🔴 DON'T window for this side — no seat
        _sz = seat_size(c, _t)    # ⭐ GEN 19: the book's cell → full / half / double, or no seat
        if _sz[0] is None:
            _skip(c, "this stream has no seat on the roster")
            continue
        _res = SPARE_RESERVE.get(c["src"])
        if _res is not None and len(state["open"]) >= _slot_cap - _res:
            continue            # 🪑 spare-only stream: seats kept free
        if _swap is None and len(state["open"]) >= _slot_cap and not _rotate():
            _skip(c, "the board is full")
            continue            # board full, nothing rotatable (a swap adds no seat)
        _cap = MAX_PER_SRC.get(c["src"])
        if _cap is not None and src_n.get(c["src"], 0) >= _cap:
            if not _rotate({c["src"]}) or \
                    src_n.get(c["src"], 0) >= _cap:
                continue        # per-source seats full
        if c["src"] in TOP_FAMILY:
            if sum(src_n.get(s, 0) for s in TOP_FAMILY) \
                    >= TOP_FAMILY_CAP and (
                    not _rotate(TOP_FAMILY)
                    or sum(src_n.get(s, 0) for s in TOP_FAMILY)
                    >= TOP_FAMILY_CAP):
                continue        # 💥 top-family 5 seats full
        if c["src"] in ELITE_FAMILY:
            if sum(src_n.get(s, 0) for s in ELITE_FAMILY) \
                    >= ELITE_FAMILY_CAP and (
                    not _rotate(ELITE_FAMILY)
                    or sum(src_n.get(s, 0) for s in ELITE_FAMILY)
                    >= ELITE_FAMILY_CAP):
                continue        # 💎 elite-family 2 seats full
        try:
            live = float(live_fn(c["symbol"]) or 0)
        except Exception:
            live = 0.0
        if live <= 0:
            _skip(c, "no live price")
            continue
        lng = c["side"] == "LONG"
        prog = ((live - c["entry"]) / (c["tp1"] - c["entry"]) if lng
                else (c["entry"] - live) / (c["entry"] - c["tp1"]))
        dead = live <= c["stop"] if lng else live >= c["stop"]
        if dead or prog > ZONE_MAX:
            _skip(c, "price is already through the stop" if dead else
                  f"price already ran {prog * 100:.0f}% of the way to TP1 (limit {ZONE_MAX * 100:.0f}%)")
            continue
        stop_pct = abs(live - c["stop"]) / live
        if stop_pct <= 0.001 or stop_pct > STOP_MAX_PCT:
            _skip(c, f"stop {stop_pct * 100:.2f}% from the live price is out of range")
            continue
        # 📐 RR-AT-OPEN GUARD (GEN 15, from the 09-13 star autopsy):
        # seats open at the LIVE price with the plan's stop/TP1, so
        # the traded reward:risk drifts off the profile that earned
        # the stream its seat — star losers PUMP (rr 1.81) and CHIP
        # (1.22) were both outside the <1.2R profile by the time
        # they opened, and both stopped out. Streams whose EDGE IS
        # an rr law re-check it here against the live entry; a plan
        # that drifted outside its measured band is not the trade
        # that was validated, so it takes no seat.
        _rrb = RR_OPEN_BOUNDS.get(c["src"])
        if _rrb is not None:
            _rr_live = (abs(c["tp1"] - live)
                        / max(1e-12, abs(live - c["stop"])))
            _rlo, _rhi = _rrb
            if ((_rlo is not None and _rr_live < _rlo)
                    or (_rhi is not None and _rr_live >= _rhi)):
                continue
        # 💪 GEN 15 LEVERAGE-DRIVEN SIZING (user 2026-09-13: "leverage
        # to drive size — bigger positions at 10x, the way GEN 10-12
        # worked... yes thats what i want"). The SEAT is a fixed slice
        # of the bank and LEVERAGE decides how big the position on it
        # is; the dollar risk is then whatever the stop happens to
        # cost, recorded rather than chosen. This is the GEN 10-12
        # engine restored verbatim.
        #   margin   = balance / MAX_SLOTS
        #   notional = margin x lev_for(src, conf)
        #   risk     = notional x stop distance   (an OUTPUT now)
        # The two GEN 13 portfolio guards are KEPT, because they are
        # what stops a wide-stopped seat from quietly betting the
        # account: HEAT_CAP on total open risk, and free collateral.
        lev = lev_for(c["src"], c.get("conf"), c.get("burst"))
        lev = min(lev, float(WINDOW_LEV.get(_win, lev)))      # 🕐 GEN 22.4 / 22.5: 13–17 PKT opens at 7x
        if WIDE_STOP_LEV and stop_pct >= WIDE_STOP_PCT:
            lev = min(lev, float(WIDE_STOP_LEV))               # 🛡 GEN 23: the rule's wide stop opens at 8x
        # real-account physics: the stop must sit well inside the
        # slot's margin — a stop past ~liquidation is not a trade.
        if stop_pct >= 0.8 / lev:
            _skip(c, f"stop {stop_pct * 100:.1f}% away is too wide for {lev:g}x")
            continue
        _bal = max(1.0, float(state["balance"]))
        _heat = 0.0
        _m_used = 0.0
        for _op in state["open"]:
            if _op is _swap:
                continue        # 🔁 the seat being replaced frees its risk and its margin
            try:
                _d = ((float(_op["entry"]) - float(_op["stop"]))
                      if _op.get("side") == "LONG"
                      else (float(_op["stop"]) - float(_op["entry"])))
                _heat += float(_op.get("qty") or 0) * max(0.0, _d)
                _m_used += float(_op.get("margin") or 0)
            except Exception:
                continue
        margin = _bal / MAX_SLOTS * float(_sz[0])   # GEN 19: × the cell's multiplier
        if margin > _bal - _m_used:
            _skip(c, "no free collateral")
            continue            # collateral spent — no seat
        notional = margin * lev
        risk_usd = notional * stop_pct
        if (_heat + risk_usd) / _bal > HEAT_CAP:
            _skip(c, "the heat cap (open risk) is reached")
            continue            # portfolio already carrying its heat
        fee_in = notional * FEE
        if _swap is not None:   # 🔁 every check passed: the conviction seat closes at the live price
            _rs = _close_qty(state, _swap, _swap["qty"], live,
                             f"replaced by {c['src']} — the later entry on the same name takes "
                             f"the seat")
            state["open"].remove(_swap)
            state["closed"].append(_rs)
            held.discard(_swap["symbol"])
            src_n[_swap.get("src")] = max(0, src_n.get(_swap.get("src"), 0) - 1)
            rotated.append(_rs)
        pos = {"symbol": c["symbol"], "base": c["base"],
               "side": c["side"], "entry": live, "stop": c["stop"],
               "tp1": c["tp1"], "tp2": c["tp2"],
               "qty": notional / live, "notional": notional,
               "lev": round(lev, 1), "margin": round(margin, 2),
               "risk_usd": round(risk_usd, 2),
               "risk_pct": round(risk_usd / _bal, 4),
               "burst": float(c.get("burst") or 0),
               "risk0": abs(live - c["stop"]),
               "src": c["src"], "score": c["score"],
               "agree": c.get("agree", 1),
               "srcs": c.get("srcs", c["src"]),
               "opened_at": _t, "fees": fee_in,
               "tp1_banked": 0.0, "be_set": False, "peak": live,
               "clock": _ck[1], "adds": [],          # GEN 18 stamps
               "size": _sz[1], "mult": float(_sz[0]), "size_why": _sz[2],   # GEN 19 stamps
               "light": _lo[1],                      # 🚦 GEN 23: the window light the seat opened on
               "lamp": _lamp_of(c), "sig_at": _sig_of(c)}   # 🚥 2026-12-11: its list light and its signal time, for the page
        state["balance"] -= fee_in
        state["open"].append(pos)
        held.add(c["symbol"])
        src_n[c["src"]] = src_n.get(c["src"], 0) + 1
        opened.append(pos)
        _wnew += 1
    return opened, rotated


def _close_qty(state, p, qty, px, reason) -> dict:
    lng = p["side"] == "LONG"
    pnl = qty * (px - p["entry"]) * (1 if lng else -1)
    fee = qty * px * FEE
    state["balance"] += pnl - fee
    p["fees"] = p.get("fees", 0.0) + fee
    rec = {"symbol": p["symbol"], "base": p["base"], "side": p["side"],
           "entry": p["entry"], "exit": px, "qty": qty,
           "pnl": round(pnl - fee, 2), "reason": reason,
           "src": p["src"], "opened_at": p["opened_at"],
           "closed_at": (_CLOSE_TS[0] or time.time())}
    for _k9 in ("lamp", "sig_at"):        # 🚥 2026-12-11: the light the seat opened on and its signal time (the page)
        if p.get(_k9):
            rec[_k9] = p[_k9]
    return rec


# 🎮 GEN 17 CUT-OVER (user 2026-10-14: "close the ones that are open and with
# new stream start with them"): seats opened before this moment are closed
# at the live price on the next cycle, once. 0 = off.
DEMO_RESET_BEFORE = 0.0      # GEN 17 cut-over done; GEN 18 uses cutover_gen18()


def close_before(state: dict, ts: float, live_fn) -> list:
    """Close every open seat opened before `ts` at the live price (fees paid,
    balance updated, closed-trade record with the cut-over reason). Returns
    [("close", rec)]; a seat whose price is unreadable waits for the next tick."""
    out = []
    if not ts:
        return out
    for p in list(state.get("open") or []):
        try:
            if float(p.get("opened_at") or 0) >= float(ts):
                continue
            live = float(live_fn(p["symbol"]) or 0)
            if live <= 0:
                continue
            rec = _close_qty(state, p, p["qty"], live,
                             "GEN 17 cut-over — closed at live, new roster "
                             "from here (user 2026-10-14)")
            state["closed"].append(rec)
            state["open"].remove(p)
            out.append(("close", rec))
        except Exception:
            continue
    return out


def cutover_fresh_book(live_fn) -> list:
    """🎮 GEN 18 (user 2026-10-22: "close all the trades and restart with the
    fresh account 2000 dollars") and GEN 19 (user 2026-11-07: "fresh account again
    from 2000 dollars"): the previous generation's open seats close at the live
    price INTO THEIR OWN ledger, that ledger is archived beside the state file,
    and the fresh $2,000 book is written. Runs once; a file already on this GEN
    is left alone; a seat whose price is unreadable makes the whole cut-over wait
    for the next tick (the old file stays in place). GEN 24: the fresh book is
    $5,000 (START_BAL) and carries the earlier closed trades under "history"."""
    out = []
    try:
        with open(STATE_FILE, encoding="utf-8") as f:
            old = json.load(f)
    except Exception:
        return out
    if not isinstance(old, dict) or old.get("gen") == GEN:
        return out
    for p in list(old.get("open") or []):
        try:
            live = float(live_fn(p["symbol"]) or 0)
            if live <= 0:
                continue
            rec = _close_qty(old, p, p["qty"], live,
                             f"GEN {GEN} cut-over — closed at live, fresh ${START_BAL:,.0f} "
                             f"book from here (user {CUTOVER_DATE})")
            old.setdefault("closed", []).append(rec)
            old["open"].remove(p)
            out.append(("close", rec))
        except Exception:
            continue
    if old.get("open"):
        try:
            with open(STATE_FILE, "w", encoding="utf-8") as f:
                json.dump(old, f)       # keep the closes already made
        except Exception:
            pass
        return out
    arch = f"{STATE_FILE}.gen{old.get('gen', 'x')}_{time.strftime('%Y%m%d')}.json"
    try:
        with open(arch, "w", encoding="utf-8") as f:
            json.dump(old, f)
    except Exception:
        pass
    # 📜 GEN 24 (user 2026-12-01: "keep the history as it is · reset the balance to 5000 again"): the closed trades of
    # the book that just ended, the seats closed above among them, ride into the new book under "history", each row
    # stamped with its generation, after any history that book was itself carrying. The page lists them under the new
    # book's own closes. Nothing in the engine reads "history" (the balance, the win rate, the daily rail and the
    # window counts read "closed", which starts empty), so the old trades can neither fund nor block a new seat.
    hist = []
    try:
        hist = [dict(c) for c in (old.get("history") or []) if isinstance(c, dict)]
        hist += [dict(c, gen=old.get("gen")) for c in (old.get("closed") or []) if isinstance(c, dict)]
    except Exception:
        hist = []
    save({"gen": GEN, "balance": START_BAL, "start": START_BAL,
          "started_at": time.time(), "open": [], "closed": [],
          "equity_hist": [], "from": arch, "cutover_closed": len(out),
          "history": hist[-HISTORY_KEEP:]}, cutover=True)
    return out


def cutover_pending() -> bool:
    """True while the state file still belongs to an earlier generation, i.e. cutover_fresh_book has not yet
    closed and archived it. 🎮 GEN 23: load() hands a blank book of the new generation for such a file, so a
    writer that loads and saves before the cut-over (the seat taken at the signal, agent_worker._demo_instant,
    which did not exist at any earlier cut-over) would overwrite the old ledger unarchived, its open seats never
    closed. Such a writer must wait while this is True. False when there is no file, or it cannot be read."""
    try:
        with open(STATE_FILE, encoding="utf-8") as f:
            old = json.load(f)
    except Exception:
        return False
    return isinstance(old, dict) and "balance" in old and old.get("gen") != GEN


cutover_gen18 = cutover_fresh_book        # the GEN 18 name, kept for callers
CUTOVER_DATE = "2026-12-10"               # GEN 25 (GEN 24: "2026-12-01", GEN 23: "2026-11-23")
HISTORY_KEEP = 2000                       # 📜 closed trades of earlier books carried under "history" (newest kept)


def _add_on(state: dict, p: dict, live: float, why: str, now: float):
    """⭐➕ GEN 18: add ADDON_MARGIN_X seats' margin to an open star seat at the
    live price (same leverage), averaging the entry. Refused — and the reason
    stamped in p['added'] so it is never retried — when free collateral is
    short, the heat cap would be crossed, the price already sits through the
    stop, or the averaged position's stop would land past the 8%-at-10x
    liquidation guard that every seat passes at open."""
    lng = p["side"] == "LONG"
    bal = max(1.0, float(state["balance"]))
    lev = float(p.get("lev") or 10.0)
    margin_add = round(bal / MAX_SLOTS * ADDON_MARGIN_X, 2)
    m_used = sum(float(q.get("margin") or 0) for q in state["open"])
    if margin_add > bal - m_used:
        p["added"] = "skipped — no free collateral"
        return None
    stop_d = (live - float(p["stop"])) if lng else (float(p["stop"]) - live)
    if stop_d <= 0:
        p["added"] = "skipped — price through the stop"
        return None
    notional_add = margin_add * lev
    qty_add = notional_add / live
    new_qty = float(p["qty"]) + qty_add
    new_entry = (float(p["entry"]) * float(p["qty"]) + live * qty_add) / new_qty
    if abs(new_entry - float(p["stop"])) / new_entry >= 0.8 / lev:
        p["added"] = "skipped — averaged stop past the 8% guard"
        return None
    heat = 0.0
    for q in state["open"]:
        try:
            d = ((float(q["entry"]) - float(q["stop"])) if q.get("side") == "LONG"
                 else (float(q["stop"]) - float(q["entry"])))
            heat += float(q.get("qty") or 0) * max(0.0, d)
        except Exception:
            continue
    if (heat + qty_add * stop_d) / bal > HEAT_CAP:
        p["added"] = "skipped — heat cap"
        return None
    fee = notional_add * FEE
    state["balance"] -= fee
    p["fees"] = float(p.get("fees") or 0) + fee
    p["entry"] = new_entry
    p["qty"] = new_qty
    p["notional"] = round(float(p.get("notional") or 0) + notional_add, 2)
    p["margin"] = round(float(p.get("margin") or 0) + margin_add, 2)
    p["risk_usd"] = round(float(p.get("risk_usd") or 0) + qty_add * stop_d, 2)
    p["added"] = why
    p.setdefault("adds", []).append({"ts": now, "px": live, "margin": margin_add,
                                     "notional": notional_add, "why": why})
    return {"symbol": p["symbol"], "base": p["base"], "side": p["side"], "px": live,
            "margin": margin_add, "notional": notional_add, "why": why,
            "entry_avg": new_entry, "notional_total": p["notional"],
            "margin_total": p["margin"]}


def _stream_add(state: dict, p: dict, live: float, why: str, now: float):
    """➕ GEN 22.2: ADD_SEATS seats of margin onto an open position (the GEN 18 add-on engine with its own size)."""
    global ADDON_MARGIN_X
    _keep = ADDON_MARGIN_X
    ADDON_MARGIN_X = ADD_SEATS
    try:
        return _add_on(state, p, live, why, now)
    finally:
        ADDON_MARGIN_X = _keep


def manage(state: dict, live_fn, kr_get=None, addon_fn=None) -> list:
    """GEN 15 EXIT LAW (user 2026-09-13: "its sl and tp that should be
    set with it nothing less, just a smart exit when its close to tp
    and you sense momentum is dropping"). A position can close for
    exactly THREE reasons:
        1. its STOP is hit          (the original SL — stops never
                                     move in GEN 15: nothing sets
                                     be_set, so the BE/trail ratchet
                                     below is dormant)
        2. its TP1 is hit           (banked 100%, seat freed, the
                                     worker may re-enter on momentum)
        3. the NEAR-TP BANK         (printed >=85% of the way to TP1
                                     then rolled back to <=60% while
                                     still in profit)
    No time stop, no breakeven stop-out, no trail, and the kronos
    smart exit is off for every GEN 15 stream (SMART_EXIT_SKIP).
    The dormant TRAIL / RIDE / kronos machinery is kept below as the
    revert path for earlier generations.
    Returns events: (close|tp1|guard, rec)."""
    events = []
    keep = []
    for p in state["open"]:
        try:
            live = float(live_fn(p["symbol"]) or 0)
        except Exception:
            live = 0.0
        if live <= 0:
            keep.append(p)
            continue
        lng = p["side"] == "LONG"
        # 📈 peak tracking — the best favorable price this position has
        # printed; the trail ratchets off THIS, never off a dip.
        _pk = float(p.get("peak") or p["entry"])
        _pk = max(_pk, live) if lng else min(_pk, live)
        p["peak"] = _pk
        # 🧵 TRAIL TO TP2 (user 2026-08-15): once TP1 banked, the rest
        # doesn't sit at flat breakeven — the stop locks TRAIL_LOCK of
        # the PEAK open gain and only ever moves the safe way, riding
        # toward TP2. Strong signals that get flipped against tighten
        # to TRAIL_LOCK_FLIP instead of closing (below).
        _lad = p.get("src") in LADDER_SRC and p["qty"] > 0
        if _lad:
            # 🪜 GEN 19: THE DESK LADDER (shadow_trader.manage, verbatim in spirit) —
            # +1R → stop to entry · TP1 printed → stop to TP1 · after TP1 the stop
            # trails the peak by TRAIL_R × the initial risk · TP2 / 48h below.
            _r0l = (float(p.get("risk0") or 0) or abs(p["entry"] - p["stop"])
                    or p["entry"] * 0.02)
            _gl = (live - p["entry"]) if lng else (p["entry"] - live)
            if (p.get("src") in SCALE_OUT_SRC and not p.get("scaled")
                    and _gl >= SCALE_OUT_R * _r0l):
                # 🎯 GEN 19.2: half off at the +0.3R level, stop to entry on the rest
                _half = p["qty"] / 2.0
                _lvl = p["entry"] + (1 if lng else -1) * SCALE_OUT_R * _r0l
                rec = _close_qty(state, p, _half, _lvl,
                                 f"🎯 half banked at +{SCALE_OUT_R:g}R, stop to entry on "
                                 f"the rest (accuracy exit)")
                p["qty"] -= _half
                p["tp1_banked"] = _half
                p["scaled"] = True
                p["notional"] = round(float(p.get("notional") or 0) / 2.0, 2)
                p["margin"] = round(float(p.get("margin") or 0) / 2.0, 2)
                p["stop"] = (max(p["stop"], p["entry"]) if lng
                             else min(p["stop"], p["entry"]))
                p["be_set"] = True
                state["closed"].append(rec)
                events.append(("tp1", rec))
            if not p.get("be_set") and _gl >= _r0l:
                p["stop"] = (max(p["stop"], p["entry"]) if lng
                             else min(p["stop"], p["entry"]))
                p["be_set"] = True
            _t1l = live >= p["tp1"] if lng else live <= p["tp1"]
            if _t1l and not p.get("tp1_lock"):
                p["stop"] = (max(p["stop"], p["tp1"]) if lng
                             else min(p["stop"], p["tp1"]))
                p["tp1_lock"] = True
            if p.get("tp1_lock"):
                _trl = (_pk - TRAIL_R * _r0l) if lng else (_pk + TRAIL_R * _r0l)
                p["stop"] = (max(p["stop"], _trl) if lng
                             else min(p["stop"], _trl))
        elif p.get("be_set") and p["qty"] > 0:
            _lk = float(p.get("trail_lock") or TRAIL_LOCK)
            _cand = p["entry"] + (_pk - p["entry"]) * _lk
            p["stop"] = (max(p["stop"], _cand) if lng
                         else min(p["stop"], _cand))
        hit_stop = live <= p["stop"] if lng else live >= p["stop"]
        # a ladder seat never banks at TP1 — it locks and trails (hit_tp1 False for it)
        hit_tp1 = (live >= p["tp1"] if lng else live <= p["tp1"]) and not _lad
        # ⭐➕ GEN 18 ADD-ON (user 2026-10-22): an open star seat whose own
        # ignition watch reads 1H LIVE or GO FAST gets 2 seats' margin more,
        # once, at the live price — never on a seat already at its stop or TP1.
        if (addon_fn is not None and p.get("src") in ADDON_SRC
                and not p.get("added") and not hit_stop and not hit_tp1
                and p["qty"] > 0):
            try:
                _ws = addon_fn(p["symbol"], p["side"]) or {}
            except Exception:
                _ws = {}
            _why = ("1H LIVE" if str(_ws.get("oneh") or "").upper() == "LIVE"
                    else "GO FAST" if str(_ws.get("go") or "").upper() == "FAST"
                    else None)
            if _why:
                _ar = _add_on(state, p, live, _why, float(_clock()))
                if _ar:
                    events.append(("add", _ar))
        # 🎯 GEN 22.8 THE 92% CLOSE: price has travelled NEAR_TP_TOUCH of the way to TP1 → everything closes at
        # that level (see NEAR_TP_TOUCH). The stop is booked first when both are true in one look.
        if (NEAR_TP_TOUCH and not hit_stop and p["qty"] > 0 and not _lad and not p.get("be_set")
                and p.get("src") in NEAR_TP_TOUCH_SRC):
            _tpd9 = abs(p["tp1"] - p["entry"])
            _lvl9 = p["entry"] + (1 if lng else -1) * float(NEAR_TP_TOUCH) * _tpd9
            if _tpd9 > 0 and (live >= _lvl9 if lng else live <= _lvl9):
                rec = _close_qty(state, p, p["qty"], _lvl9,
                                 f"🎯 closed at {float(NEAR_TP_TOUCH) * 100:.0f}% of the way to TP1")
                state["closed"].append(rec)
                events.append(("close", rec))
                continue
        # 🎯 NEAR-TP BANK — GEN 15: EVERY STREAM (user 2026-09-13:
        # "its sl and tp that should be set with it nothing less,
        # just a smart exit when its close to tp and you sense
        # momentum is dropping"). Was elite_star-only from GEN 11.
        # The momentum read is pure price geometry, no external
        # feed: the trade PRINTED >=85% of the way to TP1 and has
        # since given back to <=60% of it while still in profit —
        # i.e. it went for the target, stalled, and is rolling over.
        # This is the ONLY exit in GEN 15 that is neither SL nor TP.
        if (not hit_stop and not hit_tp1 and p["qty"] > 0
                and p.get("src") in NEAR_TP_SRC):    # GEN 17
            _tpd = abs(p["tp1"] - p["entry"]) or 1e-12
            _pk_pr = abs(_pk - p["entry"]) / _tpd
            _now_pr = ((live - p["entry"])
                       * (1 if lng else -1)) / _tpd
            if _pk_pr >= NEAR_TP_PEAK and 0 < _now_pr <= NEAR_TP_FADE:
                rec = _close_qty(
                    state, p, p["qty"], live,
                    f"🎯 near-TP bank — printed {_pk_pr * 100:.0f}% "
                    f"of the way to TP1, momentum rolling over at "
                    f"{_now_pr * 100:.0f}%; profit taken")
                state["closed"].append(rec)
                events.append(("close", rec))
                continue
        t2 = p.get("tp2")
        hit_tp2 = (t2 is not None
                   and (live >= t2 if lng else live <= t2))
        _tsh = TIME_STOP_BY_SRC.get(p.get("src"), TIME_STOP_H)
        expired = time.time() - p["opened_at"] > _tsh * 3600
        # 🛡 SMART EXIT — in profit + read flipped against us.
        # 2026-08-15 STRENGTH-AWARE (user: "loosen a bit if the signal
        # strength is good to gain more"): the brain checks the
        # signal's own quality —
        #   WEAK signal  → hard close, bank the money (validated)
        #   STRONG, before TP1 → stop to SCRATCH, ride to TP1
        #   STRONG, after TP1  → trail tightens to 75% of the peak
        #     gain, rest keeps riding toward TP2
        if not hit_stop and not hit_tp2 and kr_get is not None \
                and p.get("src") not in SMART_EXIT_SKIP:
            _r0 = float(p.get("risk0") or 0) or \
                abs(p["entry"] - p["stop"]) or p["entry"] * 0.02
            _pr = (live - p["entry"]) * (1 if lng else -1) / _r0
            if _pr >= 0.3:
                try:
                    _kv = kr_get(p["symbol"], p["side"])
                except Exception:
                    _kv = None
                if _kv:
                    _against = ((_kv.get("direction") == "DOWN" and lng)
                                or (_kv.get("direction") == "UP"
                                    and not lng))
                    _ex = abs(float(_kv.get("exp_move_pct") or 0))
                    if _against and _ex >= 2.0 and not _is_strong(p):
                        rec = _close_qty(
                            state, p, p["qty"], live,
                            f"smart exit — read flipped "
                            f"{_kv.get('direction')} "
                            f"{float(_kv.get('exp_move_pct') or 0):+.1f}%"
                            f" at +{_pr:.1f}R")
                        state["closed"].append(rec)
                        events.append(("close", rec))
                        continue
                    if _against and _ex >= 2.0 and _is_strong(p):
                        if p.get("be_set"):
                            _new_lk = TRAIL_LOCK_FLIP
                            _tag = (f"trail tightened to "
                                    f"{int(_new_lk*100)}% of the "
                                    f"peak gain, riding to TP2")
                            p["trail_lock"] = max(
                                float(p.get("trail_lock")
                                      or TRAIL_LOCK), _new_lk)
                            _cand = p["entry"] + \
                                (_pk - p["entry"]) * p["trail_lock"]
                            p["stop"] = (max(p["stop"], _cand) if lng
                                         else min(p["stop"], _cand))
                        else:
                            _cush = p["entry"] * 2 * FEE
                            _cand = p["entry"] + (_cush if lng
                                                  else -_cush)
                            p["stop"] = (max(p["stop"], _cand) if lng
                                         else min(p["stop"], _cand))
                            _tag = ("stop to scratch, riding to TP1 "
                                    "— strong signal earns the room")
                        if not p.get("flip_guard"):
                            p["flip_guard"] = True
                            events.append(("guard", {
                                "base": p["base"], "side": p["side"],
                                "symbol": p["symbol"],
                                "stop": p["stop"],
                                "reason": (
                                    f"read flipped "
                                    f"{_kv.get('direction')} "
                                    f"{float(_kv.get('exp_move_pct') or 0):+.1f}%"
                                    f" at +{_pr:.1f}R — STRONG signal "
                                    f"({p.get('src')}), {_tag}")}))
        if hit_stop:
            px = p["stop"]
            rec = _close_qty(state, p, p["qty"], px,
                             "TP1 lock — trailed out above TP1 (ladder)" if p.get("tp1_lock")
                             else "BE stop" if p["be_set"] else "stop")
            state["closed"].append(rec)
            events.append(("close", rec))
            continue
        if hit_tp1 and not p["be_set"]:
            # 💎🔮 GEN 12 RIDE (elite_kr only): the +1.141R cell was
            # earned by RIDING — bank HALF at TP1, stop to entry
            # (BE), trail machinery takes the rest toward TP2.
            if p.get("src") in RIDE_SRC and p.get("tp2"):
                _half = p["qty"] / 2.0
                rec = _close_qty(state, p, _half, p["tp1"],
                                 "TP1 — banked 50%, riding the "
                                 "rest to TP2 (💎🔮 ride law)")
                p["qty"] -= _half
                p["tp1_banked"] = _half
                p["be_set"] = True
                p["stop"] = max(p["stop"], p["entry"]) \
                    if p["side"] == "LONG" \
                    else min(p["stop"], p["entry"])
                state["closed"].append(rec)
                events.append(("tp1", rec))
                keep.append(p)
                continue
            # GEN 7 (user 2026-08-28: "bank full at tp1 and start
            # trade again if the signals hold with confidence"):
            # 100% banked AT TP1 — the GEN 6 half-bank geometry lost
            # money at a 67% win rate (winners paid ~0.5R, stops hit
            # full -1R). The seat frees immediately; if the signal
            # is still live next cycle with a fresh in-zone plan,
            # try_open re-enters it as a NEW trade.
            rec = _close_qty(state, p, p["qty"], p["tp1"],
                             ("TP1 — banked 100% (GEN 9); reopens if "
                              "the momentum still holds") if REENTRY_ON
                             else "TP1 — banked 100%")
            # GEN 8 re-entry payload (user: "if the momentum is still
            # there open the trade again") — the worker checks the 1h
            # burst and re-opens with the same plan geometry anchored
            # at the live price. Chain-capped at 2 re-entries.
            if REENTRY_ON:
                rec["replan"] = {
                    "stop_d": float(p.get("risk0")
                                    or abs(p["entry"] - p["stop"])),
                    "tp1_d": abs(p["tp1"] - p["entry"]),
                    "tp2_d": (abs(p["tp2"] - p["entry"])
                              if p.get("tp2") else None),
                    "score": p.get("score"),
                    "chain": int(p.get("chain") or 0)}
            state["closed"].append(rec)
            events.append(("close", rec))
            continue
        # 🚫 GEN 15: THE TIME STOP IS GONE (user 2026-09-13: "its sl
        # and tp that should be set with it nothing less"). A trade
        # now resolves at its stop, at its target, or on the near-TP
        # momentum bank above — never on a clock. `expired` is still
        # computed and surfaced as a stale-seat note so a position
        # that stalls forever is visible rather than silently closed.
        # Revert the clock: restore `or expired` here.
        if p["qty"] > 0 and hit_tp2:
            px = t2 if t2 else live
            rec = _close_qty(state, p, p["qty"], px, "TP2")
            state["closed"].append(rec)
            events.append(("close", rec))
            continue
        if _lad and float(_clock()) - float(p["opened_at"]) >= LADDER_HOLD_H * 3600:
            rec = _close_qty(state, p, p["qty"], live,
                             f"TIME — {LADDER_HOLD_H:.0f}h ladder cut at live (desk law)")
            state["closed"].append(rec)
            events.append(("close", rec))
            continue
        if expired and not p.get("stale_flag"):
            p["stale_flag"] = True
            events.append(("guard", {
                "base": p["base"], "side": p["side"],
                "symbol": p["symbol"], "stop": p["stop"],
                "reason": (f"held {_tsh:.0f}h without reaching SL or "
                           f"TP1 — the clock no longer closes trades "
                           f"(GEN 15), so this seat stays taken until "
                           f"the plan resolves")}))
        keep.append(p)
    state["open"] = keep
    # equity snapshot (balance + unrealized)
    unreal = 0.0
    for p in state["open"]:
        try:
            live = float(live_fn(p["symbol"]) or 0)
            if live > 0:
                unreal += p["qty"] * (live - p["entry"]) * \
                    (1 if p["side"] == "LONG" else -1)
        except Exception:
            pass
    state["equity_hist"].append(
        [time.time(), round(state["balance"] + unreal, 2)])
    if len(state["equity_hist"]) > 4200:      # ~2 weeks of 5-min points
        state["equity_hist"] = state["equity_hist"][-4200:]
    return events
