"""👋 Hawker Rush friends: add each other by username, see who's on (and what they're cooking), invite a friend into
your party, and chat (friends only).

Kept in the arcade accounts database: friendships and requests, blocks, the last week of messages, and reports for
the owner. Who's online and party invites live in memory (gone after a restart, which is fine).

Safety, since players may be kids: only friends (both said yes) can message or invite each other, or see each
other's status; requests carry no text; messages are cleaned on the server (chat_filter); a block is silent and stops
everything from that player; a report keeps a copy of the conversation for the owner; messages go after 7 days.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import sqlite3
import time
from collections import defaultdict, deque
from pathlib import Path

from .chat_filter import ChatError, clean_chat

SCHEMA = """
CREATE TABLE IF NOT EXISTS rush_friends (a INTEGER NOT NULL, b INTEGER NOT NULL, state TEXT NOT NULL,
    asker INTEGER NOT NULL, at TEXT NOT NULL, PRIMARY KEY (a, b));
CREATE INDEX IF NOT EXISTS rush_friends_b ON rush_friends (b);
CREATE TABLE IF NOT EXISTS rush_blocks (blocker INTEGER NOT NULL, blocked INTEGER NOT NULL, at TEXT NOT NULL,
    PRIMARY KEY (blocker, blocked));
CREATE TABLE IF NOT EXISTS rush_messages (id INTEGER PRIMARY KEY AUTOINCREMENT, a INTEGER NOT NULL, b INTEGER NOT NULL,
    sender INTEGER NOT NULL, text TEXT NOT NULL, at REAL NOT NULL);
CREATE INDEX IF NOT EXISTS rush_messages_a ON rush_messages (a, id);
CREATE INDEX IF NOT EXISTS rush_messages_b ON rush_messages (b, id);
CREATE TABLE IF NOT EXISTS rush_reports (id INTEGER PRIMARY KEY AUTOINCREMENT, reporter TEXT NOT NULL,
    target TEXT NOT NULL, at TEXT NOT NULL, messages TEXT NOT NULL, open INTEGER NOT NULL DEFAULT 1);
CREATE TRIGGER IF NOT EXISTS rush_social_forget AFTER DELETE ON rush_accounts
BEGIN
    DELETE FROM rush_friends WHERE a = OLD.id OR b = OLD.id;
    DELETE FROM rush_blocks WHERE blocker = OLD.id OR blocked = OLD.id;
    DELETE FROM rush_messages WHERE a = OLD.id OR b = OLD.id;
END;
"""

STALLS = {"kopitiam", "drinks", "prata", "chickenrice", "banmian", "ckt", "nasilemak", "laksa", "dimsum", "claypot",
          "western", "dessert", "caifan"}
STATES = {"home", "party", "shift"}
ONLINE = 45                  # seconds since a phone's last word: still online (phones check in every 15 s)
INVITE_FOR = 120             # seconds a party invite waits to be seen
KEEP_DAYS = 7                # messages
KEEP_PER_PAIR = 200
MAX_FRIENDS = 100
MAX_ASKING = 20              # requests waiting for an answer, per player
ASKS_PER_DAY = 30
SAYS_PER_MINUTE = 20         # messages per player (and at most one a second)
INVITES_PER_MINUTE = 10
REPORT_MESSAGES = 30


class SocialError(Exception):
    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def _pair(x: int, y: int) -> tuple[int, int]:
    return (x, y) if x < y else (y, x)


class RushSocial:
    def __init__(self, accounts, rooms=None, clock=time.time, mono=time.monotonic):
        self.accounts = accounts
        self.rooms = rooms
        self.clock = clock
        self.mono = mono
        self.seen: dict[int, tuple[float, dict]] = {}
        self.invites: dict[int, list[dict]] = defaultdict(list)
        self.hits: dict[str, deque] = defaultdict(deque)
        self.asks: dict[int, deque] = defaultdict(deque)
        self.purged = 0.0
        # (news for a player: bumped when something reaches them, so a phone waiting for news hears at once)
        self.versions: dict[int, int] = {}
        self.tick = int(self.clock() * 1000)
        with self._db() as db:
            db.executescript(SCHEMA)

    def _db(self) -> sqlite3.Connection:
        return self.accounts._db()

    # ------------------------------------------------------------------ news, at once
    def _news_for(self, *ids: int) -> None:
        self.tick += 1
        for i in ids:
            self.versions[i] = self.tick

    def version(self, account_id: int) -> int:
        return self.versions.get(account_id, 0)

    def account_id(self, token) -> int:
        with self._db() as db:
            return self._me(db, token)["id"]

    def _friend_ids(self, db, me: int) -> list[int]:
        return [r[0] for r in db.execute("SELECT CASE WHEN a = ? THEN b ELSE a END FROM rush_friends WHERE (a = ? OR b = ?) "
                                         "AND state = 'friends'", (me, me, me))]

    # ------------------------------------------------------------------ helpers
    def _me(self, db, token) -> sqlite3.Row:
        from .rush_accounts import RushAccountError
        try:
            return self.accounts._who(db, token)
        except RushAccountError as exc:
            raise SocialError(exc.code, exc.message) from exc

    @staticmethod
    def _named(db, name) -> sqlite3.Row:
        row = db.execute("SELECT id, username FROM rush_accounts WHERE username = ?",
                         (name.strip() if isinstance(name, str) and len(name) <= 40 else "",)).fetchone()
        if row is None:
            raise SocialError(404, "No player with that username.")
        return row

    @staticmethod
    def _link(db, x: int, y: int) -> sqlite3.Row | None:
        a, b = _pair(x, y)
        return db.execute("SELECT * FROM rush_friends WHERE a = ? AND b = ?", (a, b)).fetchone()

    @staticmethod
    def _blocked(db, x: int, y: int) -> bool:
        """Either one has blocked the other."""
        return db.execute("SELECT 1 FROM rush_blocks WHERE (blocker = ? AND blocked = ?) OR (blocker = ? AND blocked = ?)",
                          (x, y, y, x)).fetchone() is not None

    def _friends(self, db, x: int, y: int) -> bool:
        link = self._link(db, x, y)
        return bool(link) and link["state"] == "friends" and not self._blocked(db, x, y)

    def _limit(self, key: str, per_minute: int, gap: float = 0.0) -> None:
        q, t = self.hits[key], self.mono()
        while q and t - q[0] > 60:
            q.popleft()
        if len(q) >= per_minute or (gap and q and t - q[-1] < gap):
            raise SocialError(429, "Slow down a little!")
        q.append(t)

    def _purge(self, db) -> None:
        if self.mono() - self.purged < 600:
            return
        self.purged = self.mono()
        db.execute("DELETE FROM rush_messages WHERE at < ?", (self.clock() - KEEP_DAYS * 86400,))

    @staticmethod
    def _status(raw) -> dict:
        """What a phone says it's doing: only known words and a day number (nothing a player types)."""
        if not isinstance(raw, dict) or raw.get("state") not in STATES:
            return {"state": "home"}
        out = {"state": raw["state"]}
        if raw["state"] == "shift":
            if raw.get("stall") in STALLS:
                out["stall"] = raw["stall"]
            day = raw.get("day")
            if type(day) is int and 1 <= day <= 9999:
                out["day"] = day
            if raw.get("together") is True:
                out["together"] = True
        # (a title: an id only, never text; a friend's game shows only the ones it knows)
        if isinstance(raw.get("title"), str) and re.fullmatch(r"[a-z][A-Za-z0-9]{1,20}", raw["title"]):
            out["title"] = raw["title"]
        return out

    # ------------------------------------------------------------------ checking in
    def poll(self, token, status=None, after=0) -> dict:
        """This phone is here (and what it's doing); back: friends and how they are, requests, new messages, invites."""
        with self._db() as db:
            me = self._me(db, token)
            self._purge(db)
            before = self.seen.get(me["id"])
            now_status = self._status(status)
            if before is None or self.mono() - before[0] > ONLINE or before[1] != now_status:
                self._news_for(*self._friend_ids(db, me["id"]))   # (came on, or started cooking: friends see it at once)
            self.seen[me["id"]] = (self.mono(), now_status)
            links = db.execute("SELECT f.*, x.username AS name, x.id AS other FROM rush_friends f JOIN rush_accounts x "
                               "ON x.id = CASE WHEN f.a = ? THEN f.b ELSE f.a END WHERE f.a = ? OR f.b = ? ORDER BY x.username",
                               (me["id"], me["id"], me["id"])).fetchall()
            blocked = {r["blocked"]: r for r in db.execute(
                "SELECT b.blocked, x.username FROM rush_blocks b JOIN rush_accounts x ON x.id = b.blocked WHERE b.blocker = ?",
                (me["id"],))}
            blockers = {r["blocker"] for r in db.execute("SELECT blocker FROM rush_blocks WHERE blocked = ?", (me["id"],))}
            friends, asked, sent = [], [], []
            for link in links:
                other = link["other"]
                if other in blocked or other in blockers:
                    continue
                if link["state"] == "friends":
                    seen = self.seen.get(other)
                    on = seen is not None and self.mono() - seen[0] <= ONLINE
                    friends.append({"name": link["name"], "online": on, **(seen[1] if on else {})})
                elif link["asker"] == me["id"]:
                    sent.append(link["name"])
                else:
                    asked.append(link["name"])
            after = after if type(after) is int and after >= 0 else 0
            rows = db.execute(
                "SELECT m.id, m.sender, m.text, m.at, s.username AS from_name, t.username AS to_name FROM rush_messages m "
                "JOIN rush_accounts s ON s.id = m.sender JOIN rush_accounts t ON t.id = CASE WHEN m.a = m.sender THEN m.b ELSE m.a END "
                "WHERE (m.a = ? OR m.b = ?) AND m.id > ? ORDER BY m.id LIMIT 300", (me["id"], me["id"], after)).fetchall()
            messages = [{"id": r["id"], "from": r["from_name"], "to": r["to_name"], "text": r["text"], "at": int(r["at"])}
                        for r in rows if r["sender"] == me["id"] or r["sender"] not in blocked]
        now = self.mono()
        # (every invite still fresh, each time: the phone shows each one once, by its id. Not handed out just once: a
        # check-in the phone gave up on could take it and nobody would see it)
        self.invites[me["id"]] = [i for i in self.invites.get(me["id"], []) if now - i["at"] <= INVITE_FOR]
        invites = [{"id": i["id"], "from": i["from"], "code": i["code"]} for i in self.invites[me["id"]]
                   if i["from_id"] not in blocked and i["from_id"] not in blockers]
        return {"me": me["username"], "v": self.version(me["id"]), "friends": friends, "asked": asked, "sent": sent,
                "blocked": sorted(r["username"] for r in blocked.values()), "messages": messages,
                "cursor": rows[-1]["id"] if rows else after, "invites": invites}

    # ------------------------------------------------------------------ friends
    def add(self, token, name) -> dict:
        """Ask to be friends (or say yes, if they asked first). A request carries no words."""
        with self._db() as db:
            me = self._me(db, token)
            them = self._named(db, name)
            if them["id"] == me["id"]:
                raise SocialError(400, "That's you!")
            if db.execute("SELECT 1 FROM rush_blocks WHERE blocker = ? AND blocked = ?", (me["id"], them["id"])).fetchone():
                raise SocialError(400, f"You've blocked {them['username']}. Unblock them first.")
            link = self._link(db, me["id"], them["id"])
            if link and link["state"] == "friends":
                return {"state": "friends", "name": them["username"]}
            if link and link["asker"] == them["id"]:
                return self._accept(db, me, them)
            if link:
                return {"state": "sent", "name": them["username"]}
            if db.execute("SELECT COUNT(*) FROM rush_friends WHERE (a = ? OR b = ?) AND state = 'friends'",
                          (me["id"], me["id"])).fetchone()[0] >= MAX_FRIENDS:
                raise SocialError(400, f"You have {MAX_FRIENDS} friends already: remove one first.")
            if db.execute("SELECT COUNT(*) FROM rush_friends WHERE asker = ? AND state = 'asked'", (me["id"],)).fetchone()[0] >= MAX_ASKING:
                raise SocialError(429, "Lots of your requests are still waiting. Try again when some are answered.")
            q, t = self.asks[me["id"]], self.mono()
            while q and t - q[0] > 86400:
                q.popleft()
            if len(q) >= ASKS_PER_DAY:
                raise SocialError(429, "That's a lot of requests for one day. Try again tomorrow.")
            q.append(t)
            if self._blocked(db, me["id"], them["id"]):   # (they blocked you: it looks sent, and goes nowhere)
                return {"state": "sent", "name": them["username"]}
            a, b = _pair(me["id"], them["id"])
            db.execute("INSERT INTO rush_friends (a, b, state, asker, at) VALUES (?, ?, 'asked', ?, ?)", (a, b, me["id"], _now()))
            self._news_for(me["id"], them["id"])
            return {"state": "sent", "name": them["username"]}

    def _accept(self, db, me, them) -> dict:
        a, b = _pair(me["id"], them["id"])
        db.execute("UPDATE rush_friends SET state = 'friends', at = ? WHERE a = ? AND b = ?", (_now(), a, b))
        self._news_for(me["id"], them["id"])
        return {"state": "friends", "name": them["username"]}

    def accept(self, token, name) -> dict:
        with self._db() as db:
            me = self._me(db, token)
            them = self._named(db, name)
            link = self._link(db, me["id"], them["id"])
            if not link or link["state"] != "asked" or link["asker"] != them["id"] or self._blocked(db, me["id"], them["id"]):
                raise SocialError(404, "That request isn't there any more.")
            return self._accept(db, me, them)

    def remove(self, token, name) -> dict:
        """Unfriend, cancel a request you sent, or say no to one (they aren't told)."""
        with self._db() as db:
            me = self._me(db, token)
            them = self._named(db, name)
            a, b = _pair(me["id"], them["id"])
            db.execute("DELETE FROM rush_friends WHERE a = ? AND b = ?", (a, b))
        self._news_for(me["id"], them["id"])
        return {"ok": True}

    def block(self, token, name) -> dict:
        """Silently: no more requests, messages, invites or status either way; the friendship ends."""
        with self._db() as db:
            me = self._me(db, token)
            them = self._named(db, name)
            if them["id"] == me["id"]:
                raise SocialError(400, "That's you!")
            a, b = _pair(me["id"], them["id"])
            db.execute("DELETE FROM rush_friends WHERE a = ? AND b = ?", (a, b))
            db.execute("INSERT OR IGNORE INTO rush_blocks (blocker, blocked, at) VALUES (?, ?, ?)", (me["id"], them["id"], _now()))
        self.invites[me["id"]] = [i for i in self.invites.get(me["id"], []) if i["from_id"] != them["id"]]
        self._news_for(me["id"], them["id"])
        return {"ok": True}

    def unblock(self, token, name) -> dict:
        with self._db() as db:
            me = self._me(db, token)
            them = self._named(db, name)
            db.execute("DELETE FROM rush_blocks WHERE blocker = ? AND blocked = ?", (me["id"], them["id"]))
        return {"ok": True}

    # ------------------------------------------------------------------ chat and invites
    def say(self, token, to, text) -> dict:
        with self._db() as db:
            me = self._me(db, token)
            them = self._named(db, to)
            if not self._friends(db, me["id"], them["id"]):
                raise SocialError(403, "You can only message your friends.")
            try:
                clean = clean_chat(text)
            except ChatError as exc:
                raise SocialError(400, exc.message) from exc
            self._limit(f"say:{me['id']}", SAYS_PER_MINUTE, gap=0.8)
            a, b = _pair(me["id"], them["id"])
            at = self.clock()
            cur = db.execute("INSERT INTO rush_messages (a, b, sender, text, at) VALUES (?, ?, ?, ?, ?)",
                             (a, b, me["id"], clean, at))
            db.execute("DELETE FROM rush_messages WHERE a = ? AND b = ? AND id NOT IN (SELECT id FROM rush_messages "
                       "WHERE a = ? AND b = ? ORDER BY id DESC LIMIT ?)", (a, b, a, b, KEEP_PER_PAIR))
            self._news_for(me["id"], them["id"])
            return {"id": cur.lastrowid, "from": me["username"], "to": them["username"], "text": clean, "at": int(at)}

    def invite(self, token, to, code, room_token) -> dict:
        """Into your party: a friend, to a party you're in."""
        with self._db() as db:
            me = self._me(db, token)
            them = self._named(db, to)
            if not self._friends(db, me["id"], them["id"]):
                raise SocialError(403, "You can only invite your friends.")
        if self.rooms is None:
            raise SocialError(404, "Your party has closed.")
        from .rush_rooms import RoomError
        try:
            room, _ = self.rooms.member(code, room_token)
        except RoomError as exc:
            raise SocialError(404, "Your party has closed.") from exc
        if all(room["seats"]):
            raise SocialError(400, "Your party is full.")
        self._limit(f"invite:{me['id']}", INVITES_PER_MINUTE)
        mine = [i for i in self.invites[them["id"]] if i["from_id"] != me["id"]]
        self.tick += 1
        mine.append({"id": self.tick, "from": me["username"], "from_id": me["id"], "code": room["code"], "at": self.mono()})
        self.invites[them["id"]] = mine[-5:]
        self._news_for(them["id"])
        return {"ok": True}

    def report(self, token, name) -> dict:
        """For the owner to look at: a copy of the conversation as it is now (messages don't stay long)."""
        with self._db() as db:
            me = self._me(db, token)
            them = self._named(db, name)
            self._limit(f"report:{me['id']}", 5)
            a, b = _pair(me["id"], them["id"])
            rows = db.execute("SELECT m.text, m.at, s.username FROM rush_messages m JOIN rush_accounts s ON s.id = m.sender "
                              "WHERE m.a = ? AND m.b = ? ORDER BY m.id DESC LIMIT ?", (a, b, REPORT_MESSAGES)).fetchall()
            copy = [{"from": r["username"], "text": r["text"],
                     "at": dt.datetime.fromtimestamp(r["at"], dt.timezone.utc).isoformat(timespec="seconds")} for r in reversed(rows)]
            db.execute("INSERT INTO rush_reports (reporter, target, at, messages) VALUES (?, ?, ?, ?)",
                       (me["username"], them["username"], _now(), json.dumps(copy)))
        return {"ok": True}

    # ------------------------------------------------------------------ 👑 the owner
    def counts(self) -> dict:
        """👑 For the owner: friendships, requests waiting, messages this week, who's online, and each player's friends."""
        week = time.time() - 7 * 24 * 3600
        with self._db() as db:
            friends = db.execute("SELECT COUNT(*) FROM rush_friends WHERE state = 'friends'").fetchone()[0]
            asked = db.execute("SELECT COUNT(*) FROM rush_friends WHERE state = 'asked'").fetchone()[0]
            said = db.execute("SELECT COUNT(*) FROM rush_messages WHERE at >= ?", (week,)).fetchone()[0]
            per = db.execute("SELECT u.username, COUNT(*) FROM rush_friends f JOIN rush_accounts u ON u.id IN (f.a, f.b)"
                             " WHERE f.state = 'friends' GROUP BY u.id").fetchall()
        online = sum(1 for at, _ in self.seen.values() if self.mono() - at <= ONLINE)
        return {"friendships": friends, "requests": asked, "messages_week": said, "online": online,
                "friends_of": {r[0]: r[1] for r in per}}

    def reports(self) -> list[dict]:
        with self._db() as db:
            rows = db.execute("SELECT * FROM rush_reports WHERE open = 1 ORDER BY id DESC LIMIT 100").fetchall()
        return [{"id": r["id"], "reporter": r["reporter"], "target": r["target"], "at": r["at"],
                 "messages": json.loads(r["messages"])} for r in rows]

    def dismiss(self, report_id) -> dict:
        if type(report_id) is not int:
            raise SocialError(400, "Which report?")
        with self._db() as db:
            db.execute("UPDATE rush_reports SET open = 0 WHERE id = ?", (report_id,))
        return {"ok": True}
