"""📊 Anonymous Hawker Rush play stats, so the game can be balanced from real play instead of guesses.

What a phone sends (and only this, checked field by field): a random id it made up for itself, which kind of event
("open": the game was opened; "shift": a shift ended or was quit; "buy": something bought in the shop with the game's
coins), and facts about it (the stall and day, stars, customers served and lost, seconds played, a party's size and
whether it was a local one, the shop item and its price, the theme, the build, and the platform: web, android, ios,
steam), and whether the owner marked that phone as theirs (so their own play is left out of the numbers). No names,
no accounts, no addresses: the id is stored only as a keyed hash, with the date (not the time).
Players can switch it off in the game.

Capped: a phone's events per day, everyone's events per minute (in the API), and the table's size (oldest pruned).
`python -m hh.rush_stats` prints a summary for the owner.
"""
from __future__ import annotations

import datetime as dt
import os
import re
import sqlite3
from pathlib import Path

from .arcade import Arcade

ID = re.compile(r"^[A-Za-z0-9_-]{16,40}$")
WORD = re.compile(r"^[a-z]{1,16}$")
EVENTS = {"open", "shift", "buy"}
PLATFORMS = {"web", "android", "ios", "steam", "desktop"}
ITEM = re.compile(r"^[a-z0-9-]{1,40}$")
# (columns added after the first version: added to an older table as it opens)
NEWER = {"platform": "TEXT", "stall": "TEXT", "local": "INTEGER", "item": "TEXT", "cat": "TEXT", "cost": "INTEGER", "owner": "INTEGER"}
MODES = {"day", "daily", "speed", "coop"}
PER_DEVICE_PER_DAY = 200
MAX_ROWS = 200_000


def _int(v, lo, hi):
    return type(v) is int and lo <= v <= hi


class RushStats:
    def __init__(self, arcade: Arcade, max_rows: int = MAX_ROWS, per_device: int = PER_DEVICE_PER_DAY):
        self.arcade = arcade
        self.max_rows = max_rows
        self.per_device = per_device
        with arcade._db() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS rush_stats (
                    id INTEGER PRIMARY KEY, day TEXT NOT NULL, device TEXT NOT NULL, event TEXT NOT NULL,
                    mode TEXT, level INTEGER, stars INTEGER, served INTEGER, lost INTEGER, seconds INTEGER,
                    quit INTEGER, players INTEGER, theme TEXT, build INTEGER);
                CREATE INDEX IF NOT EXISTS rush_stats_device ON rush_stats (device, day);
                CREATE INDEX IF NOT EXISTS rush_stats_day ON rush_stats (day);
            """)
            have = {r[1] for r in db.execute("PRAGMA table_info(rush_stats)")}
            for column, kind in NEWER.items():
                if column not in have:
                    db.execute(f"ALTER TABLE rush_stats ADD COLUMN {column} {kind}")

    @staticmethod
    def clean(body) -> dict:
        """The event in its checked shape, or ValueError."""
        if not isinstance(body, dict) or not isinstance(body.get("id"), str) or not ID.match(body["id"]):
            raise ValueError("Bad stats.")
        event = body.get("event")
        if event not in EVENTS:
            raise ValueError("Bad stats.")
        out = {"event": event, "level": body.get("level"), "theme": body.get("theme"), "build": body.get("build"),
               "platform": body.get("platform", "web")}
        if out["platform"] not in PLATFORMS or type(body.get("owner", False)) is not bool:
            raise ValueError("Bad stats.")
        out["owner"] = int(body.get("owner", False))
        if not _int(out["level"], 1, 99999) or not (out["theme"] is None or (isinstance(out["theme"], str) and WORD.match(out["theme"]))) \
                or not (out["build"] is None or _int(out["build"], 0, 10_000_000)):
            raise ValueError("Bad stats.")
        if event == "shift":
            shift = {k: body.get(k) for k in ("mode", "stars", "served", "lost", "seconds", "quit", "players")}
            if (shift["mode"] not in MODES or not _int(shift["stars"], 0, 3) or not _int(shift["served"], 0, 500)
                    or not _int(shift["lost"], 0, 500) or not _int(shift["seconds"], 0, 3600)
                    or type(shift["quit"]) is not bool or not _int(shift["players"], 1, 4)):
                raise ValueError("Bad stats.")
            shift["quit"] = int(shift["quit"])
            # (which stall, and whether a local party: newer games say; older ones don't)
            stall, local = body.get("stall"), body.get("local", False)
            if (stall is not None and not (isinstance(stall, str) and WORD.match(stall))) or type(local) is not bool:
                raise ValueError("Bad stats.")
            shift.update(stall=stall, local=int(local))
            out.update(shift)
        if event == "buy":
            item, cat, cost = body.get("item"), body.get("cat"), body.get("cost")
            if not (isinstance(item, str) and ITEM.match(item)) or not (isinstance(cat, str) and WORD.match(cat)) or not _int(cost, 0, 100_000):
                raise ValueError("Bad stats.")
            out.update(item=item, cat=cat, cost=cost)
        return out

    def record(self, body, today: dt.date) -> dict:
        event = self.clean(body)
        device = self.arcade._sign("rush-stats:" + body["id"])[:16]
        day = today.isoformat()
        with self.arcade._db() as db:
            seen = db.execute("SELECT COUNT(*) FROM rush_stats WHERE device = ? AND day = ?", (device, day)).fetchone()[0]
            if seen >= self.per_device:
                return {"ok": True}   # (quietly: enough from this phone today)
            db.execute(
                "INSERT INTO rush_stats (day, device, event, mode, level, stars, served, lost, seconds, quit, players, theme, build,"
                " platform, stall, local, item, cat, cost, owner) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (day, device, event["event"], event.get("mode"), event["level"], event.get("stars"), event.get("served"),
                 event.get("lost"), event.get("seconds"), event.get("quit"), event.get("players"), event["theme"], event["build"],
                 event["platform"], event.get("stall"), event.get("local"), event.get("item"), event.get("cat"), event.get("cost"),
                 event["owner"]))
            total = db.execute("SELECT COUNT(*) FROM rush_stats").fetchone()[0]
            if total > self.max_rows:
                db.execute("DELETE FROM rush_stats WHERE id IN (SELECT id FROM rush_stats ORDER BY id LIMIT ?)",
                           (total - self.max_rows + self.max_rows // 10,))
        return {"ok": True}

    def summary(self, days: int = 30, today: dt.date | None = None, platform: str | None = None, until: dt.date | None = None,
                mine: bool = False) -> dict:
        """The owner's view of the last `days` days (one platform, or all): how many play, how far new players get,
        each stall, each mode, the shop."""
        today = today or dt.date.today()
        since = (today - dt.timedelta(days=days)).isoformat()
        week_ago = (today - dt.timedelta(days=7)).isoformat()
        # (rows from before platforms were recorded are the web game's)
        # (the owner's own phones are left out, unless asked for)
        others = "" if mine else " AND COALESCE(owner, 0) = 0"
        where = "day >= ?" + (" AND day < ?" if until else "") + (" AND COALESCE(platform, 'web') = ?" if platform else "") + others
        args = (since, *([until.isoformat()] if until else []), *([platform] if platform else []))
        with self.arcade._db() as db:
            q = lambda sql, *a: db.execute(sql.replace("{W}", where), (*args, *a)).fetchall()
            players = q("SELECT COUNT(DISTINCT device) FROM rush_stats WHERE {W}")[0][0]
            back = q("SELECT COUNT(*) FROM (SELECT device FROM rush_stats WHERE {W} GROUP BY device HAVING COUNT(DISTINCT day) >= 2)")[0][0]
            # how far new players get: opened, played a shift, finished one, came back on a later day, a week or more later
            per = q("SELECT device, MIN(day), MAX(day), SUM(event = 'shift'), SUM(event = 'shift' AND quit = 0) FROM rush_stats"
                    " WHERE {W} GROUP BY device")
            later = lambda a, b, n: (dt.date.fromisoformat(b) - dt.date.fromisoformat(a)).days >= n
            funnel = {"opened": len(per), "played": sum(1 for r in per if r[3]), "finished": sum(1 for r in per if r[4]),
                      "came_back": sum(1 for r in per if later(r[1], r[2], 1)), "week_later": sum(1 for r in per if later(r[1], r[2], 7))}
            firsts = {}
            for r in per:
                firsts[r[1]] = firsts.get(r[1], 0) + 1
            daily = q("SELECT day, COUNT(DISTINCT device), SUM(event = 'shift'), SUM(event = 'buy') FROM rush_stats WHERE {W} GROUP BY day ORDER BY day")
            stalls = q("SELECT COALESCE(stall, '?'), COUNT(DISTINCT device), COUNT(*), AVG(CASE WHEN quit = 0 THEN stars END),"
                       " AVG(lost), SUM(quit), MAX(level), AVG(seconds) FROM rush_stats WHERE {W} AND event = 'shift' AND mode IN ('day', 'coop')"
                       " GROUP BY COALESCE(stall, '?') ORDER BY COUNT(*) DESC")
            modes = q("SELECT CASE WHEN mode = 'coop' AND local = 1 THEN 'local' ELSE mode END, COUNT(*), COUNT(DISTINCT device),"
                      " SUM(quit), AVG(players), AVG(CASE WHEN quit = 0 THEN stars END) FROM rush_stats WHERE {W} AND event = 'shift' GROUP BY 1")
            sizes = q("SELECT players, COUNT(*) FROM rush_stats WHERE {W} AND event = 'shift' AND mode = 'coop' GROUP BY players")
            items = q("SELECT item, cat, COUNT(*), SUM(cost) FROM rush_stats WHERE {W} AND event = 'buy' GROUP BY item, cat ORDER BY COUNT(*) DESC LIMIT 40")
            cats = q("SELECT cat, COUNT(*), SUM(cost), COUNT(DISTINCT device) FROM rush_stats WHERE {W} AND event = 'buy' GROUP BY cat ORDER BY SUM(cost) DESC")
            themes = q("SELECT theme, COUNT(DISTINCT device) FROM rush_stats WHERE {W} GROUP BY theme")
            platforms = db.execute("SELECT COALESCE(platform, 'web'), COUNT(DISTINCT device) FROM rush_stats WHERE day >= ?" + others + " GROUP BY 1",
                                   (since,)).fetchall()
            builds = db.execute("SELECT build, COUNT(DISTINCT device) FROM (SELECT device, MAX(build) AS build FROM rush_stats"
                                " WHERE day >= ? AND build IS NOT NULL" + others + " GROUP BY device) GROUP BY build ORDER BY build DESC LIMIT 8",
                                (week_ago,)).fetchall()
        return {
            "days": days, "platform": platform or "all", "players": players, "came_back": back, "funnel": funnel,
            "by_date": [{"date": r[0], "players": r[1], "new": firsts.get(r[0], 0), "shifts": r[2] or 0, "buys": r[3] or 0} for r in daily],
            "stalls": [{"stall": r[0], "players": r[1], "shifts": r[2], "stars": round(r[3] or 0, 2), "lost": round(r[4] or 0, 1),
                        "quit": r[5] or 0, "furthest": r[6] or 0, "seconds": round(r[7] or 0)} for r in stalls],
            "modes": {r[0]: {"shifts": r[1], "players": r[2], "quit": r[3] or 0, "size": round(r[4] or 1, 1), "stars": round(r[5] or 0, 2)} for r in modes},
            "party_sizes": {r[0]: r[1] for r in sizes},
            "shop": {"items": [{"item": r[0], "cat": r[1], "bought": r[2], "coins": r[3] or 0} for r in items],
                     "cats": [{"cat": r[0], "bought": r[1], "coins": r[2] or 0, "players": r[3]} for r in cats]},
            "themes": {r[0] or "?": r[1] for r in themes},
            "platforms": {r[0]: r[1] for r in platforms},
            "builds": [{"build": r[0], "players": r[1]} for r in builds],
        }


if __name__ == "__main__":  # the owner's report: python -m hh.rush_stats [days]
    import json
    import sys
    root = Path(__file__).resolve().parents[2]
    arcade = Arcade(os.environ.get("HH_ARCADE_DB", str(root / "server" / "var" / "arcade.db")))
    try:
        print(json.dumps(RushStats(arcade).summary(int(sys.argv[1]) if len(sys.argv) > 1 else 30), indent=2))
    except sqlite3.Error as exc:
        print("No stats yet:", exc)
