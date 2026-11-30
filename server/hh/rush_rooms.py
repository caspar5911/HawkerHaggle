"""Hawker Rush co-op rooms: up to four friends share one hawker stall, each on their own phone.

The host's phone runs the shift (the game's rules live in the game); this is only a fast mailbox between the phones,
kept in memory. The host posts the shift's setup, then several times a second the actions it has applied so far
("frames": every tap, its own and its friends', with the tick it happened on), so every phone replays the same shift.
Friends post their taps, which the host plays. Each phone hears the news over a WebSocket (pushed at once), or else
waits for it with a short long-poll. A message may carry an `id` (rising, per phone): one that arrives twice (resent
after a connection dropped, not knowing whether it got here) is passed on once.

No accounts: joining gives a random token for a seat in the room. Names are cleaned like leaderboard names, and the only
messages are game actions and a fixed set of cheers, so there is no free text to police. Rooms close after a few idle
minutes (or when the host leaves); sizes are capped. A server restart closes every room.
"""
from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
import re
import secrets
import time

from .arcade import clean_arcade_name

ROOM_IDLE = 10 * 60          # seconds without any message or pull before a room closes
MAX_ROOMS = 100
MAX_PLAYERS = 4
MAX_LOG = 4000               # messages kept per room (a 2-minute shift is ~1,000)
MAX_MESSAGE_BYTES = 4 * 1024
MAX_PULL = 600               # messages returned by one pull
MAX_REPLAY = 2000            # messages returned by one replay (a shift is ~1,700)
AWAY = 20                    # seconds without a word from a phone before it shows as away
LEADER_GONE = 60             # seconds the leader can be away (between shifts) before the lead passes
LEADER_GONE_SHIFT = 12       # ... in a shift (everyone's waiting for the leader's phone: the next cook takes it over)
WAIT = 10                    # seconds a pull waits for news (short: proxies on the way may cut long requests)
MAX_TICKS = 30 * 60 * 30
RESTART_SEQ_JUMP = 100_000   # after an unclean restart (far more than a party sends between two copies on disk)
CODE_LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"   # no 0/O or 1/I
KINDS = {"base", "add", "cook", "serve", "bin-dish", "bin-burnt", "cook-dish", "flip", "take"}
EMOTES = {"nice", "help", "drinks", "cooking", "hurry", "thanks",   # (party quick-chat: only these, no typing)
          "hi", "ready", "wait", "burning", "serve", "oops", "haha", "gg", "again", "bye"}
HOST_ONLY = {"start", "frames", "pause", "resume", "over", "lobby", "day", "handover"}
TOKEN = re.compile(r"^[A-Za-z0-9_-]{16,40}$")
LOOK_ID = re.compile(r"^[a-z][A-Za-z0-9]{1,20}$")
WORD = re.compile(r"^[a-zA-Z][a-zA-Z0-9-]{0,19}$")


class RoomError(Exception):
    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def _int(v, lo, hi) -> bool:
    return type(v) is int and lo <= v <= hi


def _operand(v) -> bool:
    return (isinstance(v, str) and bool(WORD.match(v))) or _int(v, 0, 20)


def _clean(msg, seat: int, host: int = 0):
    """A message in its checked shape (only known fields), or a RoomError. `host`: the seat that leads the party."""
    if not isinstance(msg, dict) or not isinstance(msg.get("t"), str):
        raise RoomError(400, "Bad message.")
    t = msg["t"]
    if t in HOST_ONLY and seat != host:
        raise RoomError(403, "Only the host can do that.")
    if t == "act":
        kind, a, b = msg.get("kind"), msg.get("a"), msg.get("b", -1)
        if seat == host or kind not in KINDS or not _operand(a) or not _int(b, -1, 20):
            raise RoomError(400, "Bad move.")
        return {"t": t, "kind": kind, "a": a, "b": b}
    if t == "emote":
        if msg.get("e") not in EMOTES:
            raise RoomError(400, "Bad cheer.")
        return {"t": t, "e": msg["e"]}
    if t == "start":
        spec = msg.get("spec")
        if not isinstance(spec, dict):
            raise RoomError(400, "Bad shift.")
        day, seed, upgrades, players = spec.get("day"), spec.get("seed"), spec.get("upgrades", {}), spec.get("players")
        rules = spec.get("rules")  # (the host's rules version: friends on another version are told to update)
        stall = spec.get("stall")  # (which stall: kopitiam, drinks... ; none on older versions)
        if (not _int(day, 1, 9999) or not isinstance(seed, str) or not re.match(r"^[A-Za-z0-9-]{1,40}$", seed)
                or spec.get("mode") != "day" or not _int(players, 1, MAX_PLAYERS) or not isinstance(upgrades, dict)
                or len(upgrades) > 20 or not all(WORD.match(k) and _int(v, 0, 99 if k == "sig" else 9) for k, v in upgrades.items())
                or (rules is not None and not _int(rules, 1, 999))
                or (stall is not None and not (isinstance(stall, str) and WORD.match(stall)))):
            raise RoomError(400, "Bad shift.")
        out = {"day": day, "seed": seed, "mode": "day", "upgrades": dict(upgrades), "players": players}
        if rules is not None:
            out["rules"] = rules
        if stall is not None:
            out["stall"] = stall
        return {"t": t, "spec": out}
    if t == "frames":
        up_to, actions = msg.get("upTo"), msg.get("actions", [])
        if not _int(up_to, 0, MAX_TICKS) or not isinstance(actions, list) or len(actions) > 120:
            raise RoomError(400, "Bad frames.")
        last = 0
        for a in actions:
            if (not isinstance(a, list) or len(a) != 5 or not _int(a[0], last, up_to) or a[1] not in KINDS
                    or not _operand(a[2]) or not _int(a[3], -1, 20) or not _int(a[4], 0, MAX_PLAYERS - 1)):
                raise RoomError(400, "Bad frames.")
            last = a[0]
        return {"t": t, "upTo": up_to, "actions": [list(a) for a in actions]}
    if t == "day":
        stall = msg.get("stall")
        if not _int(msg.get("day"), 1, 9999) or (stall is not None and not (isinstance(stall, str) and WORD.match(stall))):
            raise RoomError(400, "Bad day.")
        return {"t": t, "day": msg["day"], **({"stall": stall} if stall is not None else {})}
    if t in ("pause", "resume", "over", "lobby", "handover"):
        return {"t": t}
    raise RoomError(400, "Bad message.")


class RushRooms:
    def __init__(self, clock=time.monotonic, save_to: str | Path | None = None, wall=time.time):
        self.clock = clock
        self.wall = wall
        self.rooms: dict[str, dict] = {}
        # 💾 parties kept through a server restart (only when given a file: the live server, never tests)
        self.save_to = Path(save_to) if save_to else None
        if self.save_to:
            self._restore()

    # ------------------------------------------------------------------------------------------------ kept on disk
    def save(self, clean: bool = False) -> None:
        """Every party to disk. `clean`: the server is stopping and nothing more can arrive, so a shift on can go on
        after the restart exactly; a copy taken along the way (in case the server dies) may have missed the last few
        moves, so a shift on then ends (the party stays)."""
        if not self.save_to:
            return
        now = self.clock()
        rooms = [{**{k: v for k, v in room.items() if k not in ("event", "closed", "last")},
                  "idle": now - room["last"],
                  "seats": [{k: v for k, v in p.items() if k != "seen"} if p else None for p in room["seats"]]}
                 for room in self.rooms.values()]
        data = json.dumps({"saved_at": self.wall(), "clean": clean, "rooms": rooms}, separators=(",", ":"))
        self.save_to.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.save_to.with_name(self.save_to.name + ".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)   # (it holds the phones' room tokens)
        with os.fdopen(fd, "w") as f:
            f.write(data)
        os.replace(tmp, self.save_to)

    def _restore(self) -> None:
        try:
            data = json.loads(self.save_to.read_text())
            saved_at, clean, rooms = float(data["saved_at"]), data["clean"] is True, list(data["rooms"])
        except (OSError, ValueError, KeyError, TypeError):
            return
        if self.wall() - saved_at > ROOM_IDLE:
            return
        now = self.clock()
        for r in rooms:
            try:
                room = {"code": str(r["code"]), "seats": [dict(p, seen=now) if p else None for p in r["seats"]],
                        "log": list(r["log"]), "seq": int(r["seq"]), "since": int(r["since"]), "state": r["state"],
                        "ids": dict(r["ids"]), "host": int(r["host"]),
                        # (the time the server was down doesn't count: nobody's away and no lead passes because of it)
                        "last": now - min(float(r.get("idle", 0)), ROOM_IDLE / 2), "event": asyncio.Event(), "closed": False}
            except (KeyError, TypeError, ValueError):
                continue
            if len(room["seats"]) != MAX_PLAYERS or not any(room["seats"]):
                continue
            self.rooms[room["code"]] = room
            if not clean:
                # (the copy can be up to ROOMS_SAVE_EVERY seconds old: phones may have heard later messages, with
                # higher numbers. Numbering on well past them, so nothing new looks like something already heard)
                room["seq"] += RESTART_SEQ_JUMP
            if room["state"] == "playing" and not clean:
                room["state"] = "lobby"
                self._add(room, -1, {"t": "lobby", "why": "restart"})
        # (from here on the copy on disk is a "along the way" one: if this run dies, a shift on can't go on exactly)
        self.save(clean=False)

    # ------------------------------------------------------------------------------------------------ rooms and seats
    def _sweep(self) -> None:
        now = self.clock()
        for code in [c for c, r in self.rooms.items() if now - r["last"] > ROOM_IDLE]:
            self._close(code)

    def _close(self, code: str) -> None:
        room = self.rooms.pop(code, None)
        if room:
            room["closed"] = True
            room["event"].set()

    def _name(self, raw) -> str:
        name = clean_arcade_name(raw)
        if not name:
            raise RoomError(400, "Choose a name: 2 to 16 letters or numbers.")
        return name

    @staticmethod
    def _look(raw) -> dict:
        """A cook's outfit from their phone: at most a hat, an apron and an extra, each an id (no text: a friend's game
        draws only ids it knows)."""
        if not isinstance(raw, dict):
            return {}
        return {k: v for k, v in raw.items() if k in ("hat", "apron", "extra", "title") and isinstance(v, str) and LOOK_ID.match(v)}

    def _seat(self, room: dict, name: str, party: bool = False, user: str | None = None, look=None) -> dict:
        token = secrets.token_urlsafe(18)
        seat = room["seats"].index(None)
        # (`party`: the phone's game knows about parties, so it can lead one when the leader leaves)
        room["seats"][seat] = {"token": token, "name": name, "party": party is True, "seen": self.clock(), "joined": room["seq"],
                               **({"user": user} if user else {}), **({"look": self._look(look)} if self._look(look) else {})}
        return {"code": room["code"], "token": token, "seat": seat, **self._info(room)}

    def create(self, raw_name, party: bool = False, user: str | None = None, look=None) -> dict:
        self._sweep()
        name = self._name(raw_name)
        if len(self.rooms) >= MAX_ROOMS:
            raise RoomError(429, "The hawker centre is full right now. Try again soon.")
        code = "".join(secrets.choice(CODE_LETTERS) for _ in range(5))
        while code in self.rooms:
            code = "".join(secrets.choice(CODE_LETTERS) for _ in range(5))
        room = {"code": code, "seats": [None] * MAX_PLAYERS, "log": [], "seq": 0, "since": 0, "state": "lobby",
                "last": self.clock(), "event": asyncio.Event(), "closed": False, "ids": {}, "host": 0}
        self.rooms[code] = room
        return self._seat(room, name, party, user, look)

    def join(self, code, raw_name, party: bool = False, user: str | None = None, look=None) -> dict:
        self._sweep()
        name = self._name(raw_name)
        room = self.rooms.get(str(code or "").strip().upper()[:10])
        if room is None:
            raise RoomError(404, "No stall with that code. Check it with your friend.")
        if None not in room["seats"]:
            raise RoomError(409, "That stall already has four cooks.")
        out = self._seat(room, name, party, user, look)
        self._add(room, -1, {"t": "roster"})
        return out

    def _member(self, code, token) -> tuple[dict, int]:
        self._sweep()
        room = self.rooms.get(str(code or "").strip().upper()[:10])
        if room is None:
            raise RoomError(404, "The stall has closed.")
        if isinstance(token, str) and TOKEN.match(token):
            for seat, p in enumerate(room["seats"]):
                if p and secrets.compare_digest(p["token"], token):
                    return room, seat
        raise RoomError(403, "You're not in this stall.")

    def heard(self, code, token) -> tuple[dict, int]:
        """A word from this phone (any request, or a WebSocket heartbeat): it's here. Then the party is tended."""
        room, seat = self._member(code, token)
        back = self._away(room, seat)
        room["seats"][seat]["seen"] = self.clock()
        if back:   # (was away, here again: the others see it at once)
            room["event"].set()
            room["event"] = asyncio.Event()
        self._tend(room)
        return room, seat

    def until_change(self, room: dict) -> float:
        """Seconds until the next cook here goes quiet long enough to show as away (to tell the others right then)."""
        now = self.clock()
        left = [AWAY - (now - p["seen"]) for p in room["seats"] if p and now - p["seen"] <= AWAY]
        return max(0.2, min(left) + 0.2) if left else float("inf")

    def _away(self, room: dict, seat: int) -> bool:
        p = room["seats"][seat]
        return bool(p) and self.clock() - p.get("seen", self.clock()) > AWAY

    def _pass_lead(self, room: dict, why: str, anyone: bool = False) -> bool:
        """The lead to the next cook here whose game knows parties (`anyone`: or, with nobody here, one who's away).
        A shift on goes on: the new leader's phone takes it over from the last frame ("lead"). False when there's
        nobody to take it."""
        heirs = sorted((self._away(room, s), s) for s, p in enumerate(room["seats"])
                       if p and s != room["host"] and p.get("party"))
        heirs = [s for away, s in heirs if anyone or not away]
        if not heirs:
            return False
        room["host"] = heirs[0]
        if room["state"] == "playing":
            self._add(room, -1, {"t": "lead", "seat": heirs[0], "why": why})
        self._add(room, -1, {"t": "roster"})
        return True

    def _tend(self, room: dict) -> None:
        """The leader's phone gone quiet for a while (battery, signal, closed without leaving): the lead passes to the
        next cook here, as if the leader had left (a shift on goes on, on their phone). The old leader keeps their seat
        and comes back as a cook."""
        lead = room["seats"][room["host"]]
        limit = LEADER_GONE_SHIFT if room["state"] == "playing" else LEADER_GONE
        if lead and self.clock() - lead.get("seen", self.clock()) > limit:
            self._pass_lead(room, "away")

    def leave(self, code, token) -> dict:
        """Leave the party. The leader leaving passes the lead to the next cook whose game knows parties (a shift on
        goes on: their phone takes it over); with none, the party closes."""
        room, seat = self._member(code, token)
        room["ids"].pop(token, None)
        if seat == room["host"]:
            if not self._pass_lead(room, "left", anyone=True):
                self._close(room["code"])
                return {"ok": True}
            room["seats"][seat] = None
        else:
            room["seats"][seat] = None
        self._add(room, -1, {"t": "roster"})
        return {"ok": True}

    # ------------------------------------------------------------------------------------------------ messages
    def _add(self, room: dict, seat: int, msg: dict) -> int:
        room["seq"] += 1
        room["log"].append({"seq": room["seq"], "from": seat, **msg})
        if len(room["log"]) > MAX_LOG:
            del room["log"][: len(room["log"]) - MAX_LOG]
        room["last"] = self.clock()
        room["event"].set()
        room["event"] = asyncio.Event()
        return room["seq"]

    def send(self, code, token, msg, mid=None) -> dict:
        room, seat = self.heard(code, token)
        if mid is not None and not _int(mid, 1, 2**31):
            raise RoomError(400, "Bad message.")
        if mid is not None and mid <= room["ids"].get(token, 0):
            return {"seq": room["seq"], "duplicate": True}   # (this one is here already)
        if len(json.dumps(msg, separators=(",", ":"))) > MAX_MESSAGE_BYTES:
            raise RoomError(413, "Too big.")
        clean = _clean(msg, seat, room["host"])
        if clean["t"] == "handover":   # (the leader quit the shift: the next cook takes it over; with nobody, it ends)
            if not self._pass_lead(room, "left") and room["state"] == "playing":
                room["state"] = "lobby"
                return {"seq": self._add(room, seat, {"t": "lobby"})}
            return {"seq": room["seq"]}
        if clean["t"] == "start":
            room["state"] = "playing"
            room["since"] = room["seq"]   # (someone joining now catches up from here)
        elif clean["t"] in ("lobby", "over"):
            room["state"] = "lobby"
        seq = self._add(room, seat, clean)
        if mid is not None:
            room["ids"][token] = mid
        return {"seq": seq}

    def last_id(self, room: dict, token: str) -> int:
        """The last message id heard from this phone (a phone that reloads goes on from there)."""
        return room["ids"].get(token, 0)

    def replay(self, code, token, after: int = 0) -> dict:
        """The shift in progress from its start: every message since then, from everyone (this phone's too), a page at a
        time from `after` (for a phone joining late, or coming back after a reload). Nothing when no shift is on."""
        room, seat = self.heard(code, token)
        room["last"] = self.clock()
        base = room["since"] if room["state"] == "playing" else room["seq"]
        rest = [m for m in room["log"] if m["seq"] > max(base, after if type(after) is int else 0)]
        page = rest[:MAX_REPLAY]
        return {"messages": page, "more": len(rest) > len(page), "seq": room["seq"],
                "lastId": self.last_id(room, token), "seat": seat, **self._info(room)}

    def news(self, room: dict, seat: int, after: int) -> list:
        """The others' messages since `after` (a phone joining mid-shift gets the setup and every frame so far; one
        joining between shifts gets nothing old, only the day the leader has picked: never a finished shift to replay)."""
        picked = []
        if after <= 0:
            if room["state"] == "playing":
                after = room["since"]
            else:   # (from when this phone joined: a party's old shift is never replayed to someone new)
                after = room["seats"][seat].get("joined", 0)
                picked = [m for m in room["log"] if m["t"] == "day" and m["from"] != seat and m["seq"] <= after][-1:]
        return (picked + [m for m in room["log"] if m["seq"] > after and m["from"] != seat])[:MAX_PULL]

    def member(self, code, token) -> tuple[dict, int]:
        """The room and the seat of the phone with this token (or a RoomError: 404 closed, 403 not in it)."""
        return self._member(code, token)

    def info(self, room: dict) -> dict:
        return self._info(room)

    def live(self) -> dict:
        """👑 For the owner: the parties open right now (sizes and whether a shift is on; no names or codes)."""
        self._sweep()
        rooms = [r for r in self.rooms.values() if any(r["seats"])]
        here = lambda r: [s for s, p in enumerate(r["seats"]) if p and not self._away(r, s)]
        return {"parties": len(rooms), "cooks": sum(sum(1 for p in r["seats"] if p) for r in rooms),
                "playing": sum(1 for r in rooms if r["state"] == "playing"),
                "rooms": sorted(({"cooks": sum(1 for p in r["seats"] if p), "here": len(here(r)), "state": r["state"],
                                  "idle": round(self.clock() - r["last"])} for r in rooms), key=lambda x: -x["cooks"])}

    async def pull(self, code, token, after: int) -> dict:
        """News from the others since `after` (waits up to WAIT seconds for some)."""
        room, seat = self.heard(code, token)
        deadline = self.clock() + WAIT
        while True:
            room["last"] = self.clock()
            news = self.news(room, seat, after)
            remaining = deadline - self.clock()
            if news or remaining <= 0 or room["closed"]:
                if room["closed"]:
                    raise RoomError(404, "The stall has closed.")
                return {"messages": news, "seq": room["seq"], "lastId": self.last_id(room, token), **self._info(room)}
            try:
                await asyncio.wait_for(room["event"].wait(), remaining)
            except asyncio.TimeoutError:
                pass

    def _info(self, room: dict) -> dict:
        return {"state": room["state"], "host": room["host"],
                "players": [{"seat": s, "name": p["name"], **({"away": True} if self._away(room, s) else {}),
                             **({"user": p["user"]} if p.get("user") else {}), **({"look": p["look"]} if p.get("look") else {})}
                            for s, p in enumerate(room["seats"]) if p]}
