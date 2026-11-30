"""💬 What Hawker Rush players think: now and then, after a shift, a rating (three faces) and an optional short note.

Anonymous like the play stats (the phone's random id, kept only as a keyed hash; the date, not the time), and the note
is cleaned like chat (rude words starred, links, emails and numbers blanked) before it's kept. Only the owner reads
them, on the owner page. Capped per phone per day, and the table's size.
"""
from __future__ import annotations

import datetime as dt
import re

from .arcade import Arcade
from .chat_filter import ChatError, clean_chat

ID = re.compile(r"^[A-Za-z0-9_-]{16,40}$")
FID = re.compile(r"^[a-z0-9]{4,16}$")
WORD = re.compile(r"^[a-z]{1,16}$")
PLATFORMS = {"web", "android", "ios", "steam", "desktop"}
MODES = {"day", "daily", "speed", "coop"}
PER_DEVICE_PER_DAY = 12
MAX_ROWS = 20_000


class RushFeedback:
    def __init__(self, arcade: Arcade):
        self.arcade = arcade
        with arcade._db() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS rush_feedback (
                    id INTEGER PRIMARY KEY, day TEXT NOT NULL, device TEXT NOT NULL, fid TEXT NOT NULL, rating INTEGER NOT NULL,
                    note TEXT, mode TEXT, stall TEXT, level INTEGER, build INTEGER, platform TEXT, owner INTEGER,
                    UNIQUE (device, fid));
                CREATE INDEX IF NOT EXISTS rush_feedback_day ON rush_feedback (day);
            """)

    @staticmethod
    def clean(body) -> dict:
        """The feedback in its checked shape, or ValueError."""
        if not isinstance(body, dict) or not isinstance(body.get("id"), str) or not ID.match(body["id"]):
            raise ValueError("Bad feedback.")
        fid, rating = body.get("fid"), body.get("rating")
        if not isinstance(fid, str) or not FID.match(fid) or type(rating) is not int or not 1 <= rating <= 3:
            raise ValueError("Bad feedback.")
        note = body.get("note", "")
        if not isinstance(note, str) or len(note) > 400:
            raise ValueError("Bad feedback.")
        try:
            note = clean_chat(note)[:200] if note.strip() else ""
        except ChatError:
            note = ""
        mode, stall, level, build, platform = body.get("mode", "day"), body.get("stall"), body.get("level", 1), body.get("build", 0), body.get("platform", "web")
        if (mode not in MODES or (stall is not None and not (isinstance(stall, str) and WORD.match(stall)))
                or type(level) is not int or not 1 <= level <= 99999 or type(build) is not int or not 0 <= build <= 10_000_000
                or platform not in PLATFORMS or type(body.get("owner", False)) is not bool):
            raise ValueError("Bad feedback.")
        return {"fid": fid, "rating": rating, "note": note, "mode": mode, "stall": stall, "level": level, "build": build,
                "platform": platform, "owner": int(body.get("owner", False))}

    def record(self, body, today: dt.date) -> dict:
        """A rating (and later, the same feedback with its note: the note is added to it)."""
        f = self.clean(body)
        device = self.arcade._sign("rush-feedback:" + body["id"])[:16]
        day = today.isoformat()
        with self.arcade._db() as db:
            if db.execute("SELECT COUNT(*) FROM rush_feedback WHERE device = ? AND day = ?", (device, day)).fetchone()[0] >= PER_DEVICE_PER_DAY:
                return {"ok": True}   # (quietly: enough from this phone today)
            db.execute(
                "INSERT INTO rush_feedback (day, device, fid, rating, note, mode, stall, level, build, platform, owner)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT (device, fid) DO UPDATE SET rating = excluded.rating,"
                " note = CASE WHEN excluded.note != '' THEN excluded.note ELSE rush_feedback.note END",
                (day, device, f["fid"], f["rating"], f["note"], f["mode"], f["stall"], f["level"], f["build"], f["platform"], f["owner"]))
            total = db.execute("SELECT COUNT(*) FROM rush_feedback").fetchone()[0]
            if total > MAX_ROWS:
                db.execute("DELETE FROM rush_feedback WHERE id IN (SELECT id FROM rush_feedback ORDER BY id LIMIT ?)", (total - MAX_ROWS,))
        return {"ok": True}

    def summary(self, days: int = 30, today: dt.date | None = None, platform: str | None = None, mine: bool = False) -> dict:
        """For the owner: how the shifts felt (counts of each face), and the latest notes."""
        today = today or dt.date.today()
        since = (today - dt.timedelta(days=days)).isoformat()
        where = "day >= ?" + (" AND platform = ?" if platform else "") + ("" if mine else " AND owner = 0")
        args = (since, platform) if platform else (since,)
        with self.arcade._db() as db:
            faces = dict(db.execute(f"SELECT rating, COUNT(*) FROM rush_feedback WHERE {where} GROUP BY rating", args).fetchall())
            notes = db.execute(f"SELECT day, rating, note, mode, stall, level, build, platform FROM rush_feedback WHERE {where} AND note != ''"
                               " ORDER BY id DESC LIMIT 60", args).fetchall()
        return {"faces": {"fun": faces.get(3, 0), "okay": faces.get(2, 0), "not_fun": faces.get(1, 0)},
                "notes": [{"day": r[0], "rating": r[1], "note": r[2], "mode": r[3], "stall": r[4], "day_played": r[5], "build": r[6], "platform": r[7]}
                          for r in notes]}
