"""📨 Hawker Rush's daily summary for the owner, sent by Telegram: yesterday's players, how many started a shift, who
came back, parties, the shop, new accounts and reports waiting. `python -m hh.rush_digest` (a timer runs it each
morning; `--dry` prints it instead).

It sends only when the owner has set up their own Telegram bot: HH_DIGEST_TELEGRAM_TOKEN (from @BotFather) and
HH_DIGEST_TELEGRAM_CHAT (their chat with it), in ~/.config/hawker-rush-digest.env (readable only by them). Without
them it prints the summary and stops. Only counts go out: no names, nothing a player typed.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys
import urllib.parse
import urllib.request
from pathlib import Path

from .arcade import Arcade
from .rush_feedback import RushFeedback
from .rush_stats import RushStats

SGT = dt.timezone(dt.timedelta(hours=8))
STALL_NAMES = {"kopitiam": "Kopitiam", "dessert": "Desserts", "caifan": "Cai fan", "chickenrice": "Chicken rice", "dimsum": "Dim sum",
               "claypot": "Claypot", "nasilemak": "Nasi lemak", "drinks": "Drinks", "western": "Western", "banmian": "Ban mian",
               "prata": "Prata", "laksa": "Laksa", "ckt": "Char kway teow"}


def digest(arcade: Arcade, day: dt.date) -> str:
    """The summary of one day (Singapore time), as a short message."""
    s = RushStats(arcade).summary(1, day + dt.timedelta(days=1), until=day + dt.timedelta(days=1))
    f = s["funnel"]
    with arcade._db() as db:
        returning = db.execute("SELECT COUNT(DISTINCT device) FROM rush_stats WHERE day = ? AND COALESCE(owner, 0) = 0 AND device IN"
                               " (SELECT device FROM rush_stats WHERE day < ?)", (day.isoformat(), day.isoformat())).fetchone()[0]
        start = dt.datetime.combine(day, dt.time(), SGT)
        accounts = db.execute("SELECT created_at FROM rush_accounts").fetchall() if _has(db, "rush_accounts") else []
        reports = db.execute("SELECT COUNT(*) FROM rush_reports WHERE open = 1").fetchone()[0] if _has(db, "rush_reports") else 0
    new_accounts = sum(1 for (at,) in accounts if start <= dt.datetime.fromisoformat(at) < start + dt.timedelta(days=1))
    modes = s["modes"]
    shifts = sum(m["shifts"] for m in modes.values())
    new = s["players"] - returning   # (first seen that day)
    pct = lambda a, b: f"{round(100 * a / b)}%" if b else "—"
    top = max(s["stalls"], key=lambda r: r["shifts"], default=None)
    lines = [f"🍜 Hawker Rush · {day:%a %d %b}",
             f"📱 {s['players']} devices ({new} new, {returning} came back) · {shifts} shifts",
             f"🚪 {f['played']} of {f['opened']} played a shift ({pct(f['played'], f['opened'])})"]
    party = modes.get("coop", {}).get("shifts", 0)
    local = modes.get("local", {}).get("shifts", 0)
    if party or local:
        lines.append(f"👫 {party} party shifts" + (f" · 📶 {local} local" if local else ""))
    if top and top["stall"] in STALL_NAMES:
        lines.append(f"🏪 Most played: {STALL_NAMES[top['stall']]} ({top['shifts']} shifts)")
    bought = sum(c["bought"] for c in s["shop"]["cats"])
    if bought:
        lines.append(f"🛍️ {bought} things bought (${sum(c['coins'] for c in s['shop']['cats'])} in game coins)")
    fb = RushFeedback(arcade).summary(1, day + dt.timedelta(days=1))
    faces = fb["faces"]
    if sum(faces.values()):
        lines.append(f"💬 😀 {faces['fun']} · 😐 {faces['okay']} · 🙁 {faces['not_fun']}" +
                     (f" · {len([n for n in fb['notes'] if n['day'] == day.isoformat()])} notes" if fb["notes"] else ""))
    lines.append(f"🆕 {new_accounts} new accounts · 🚩 {reports} reports waiting")
    return "\n".join(lines)


def _has(db, table: str) -> bool:
    return bool(db.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (table,)).fetchone())


def send(text: str, token: str, chat: str) -> None:
    body = urllib.parse.urlencode({"chat_id": chat, "text": text, "disable_web_page_preview": "true"}).encode()
    with urllib.request.urlopen(f"https://api.telegram.org/bot{token}/sendMessage", body, timeout=20) as r:
        if not json.loads(r.read()).get("ok"):
            raise RuntimeError("Telegram said no.")


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[2]
    arcade = Arcade(os.environ.get("HH_ARCADE_DB", str(root / "server" / "var" / "arcade.db")))
    yesterday = dt.datetime.now(SGT).date() - dt.timedelta(days=1)
    text = digest(arcade, yesterday)
    token, chat = os.environ.get("HH_DIGEST_TELEGRAM_TOKEN", "").strip(), os.environ.get("HH_DIGEST_TELEGRAM_CHAT", "").strip()
    if "--dry" in sys.argv or not (token and chat):
        print(text)
        if not (token and chat) and "--dry" not in sys.argv:
            print("(not sent: no Telegram bot set up; see the top of hh/rush_digest.py)")
        sys.exit(0)
    send(text, token, chat)
    print("Sent.")
