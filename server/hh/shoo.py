"""Shoo! tickets and leaderboards, verified with the browser's engine in Node."""
import datetime as dt
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import sqlite3
import subprocess
from threading import BoundedSemaphore

from .arcade import Arcade, M32, TICKET_HOURS, clean_arcade_name

ENGINE = 1
GAME = "shoo"
MAX_TAPS = 20_000
MAX_TICKS = 20 * 60 * 120
WORKER = Path(__file__).with_name("shoo_rules") / "verify.mjs"
RUNNERS = BoundedSemaphore(2)
INVALID_RUN = "That run didn't check out, so it wasn't saved."
UNAVAILABLE = "Replay verification is unavailable. Try saving again shortly."
INVALID_TICKET = "This run wasn't started online, so it can't go on the board."
USED_TICKET = "That run is already saved."


def replay(seed: int, taps: list[int]) -> int | None:
    if (not isinstance(taps, list) or len(taps) > MAX_TAPS
            or any(type(t) is not int or not 0 <= t <= MAX_TICKS for t in taps)
            or any(b < a for a, b in zip(taps, taps[1:]))):
        return None
    node = shutil.which(os.environ.get("HH_ARCADE_NODE", "node"))
    if not node or not RUNNERS.acquire(blocking=False):
        raise RuntimeError(UNAVAILABLE)
    try:
        result = subprocess.run(
            [node, "--max-old-space-size=48", str(WORKER)], env={},
            input=json.dumps({"seed": seed, "taps": taps}), text=True,
            capture_output=True, timeout=4, check=True,
        )
        return json.loads(result.stdout)
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError) as exc:
        raise RuntimeError(UNAVAILABLE) from exc
    finally:
        RUNNERS.release()


class Shoo:
    def __init__(self, arcade: Arcade):
        self.arcade = arcade

    def _sign(self, body: str) -> str:
        return self.arcade._sign(f"{GAME}:{ENGINE}:{body}")

    def ticket(self, seed: int | None = None) -> dict:
        seed = secrets.randbits(32) if seed is None else seed & M32
        body = f"{seed}.{int(self.arcade.clock())}"
        return {"seed": seed, "ticket": f"{body}.{self._sign(body)}", "engine": ENGINE}

    def _check_ticket(self, ticket: str, seed: int) -> None:
        parts = re.fullmatch(r"([0-9]{1,10})\.([0-9]{1,12})\.([0-9a-f]{32})", ticket) if isinstance(ticket, str) else None
        if parts is None or not 0 <= seed <= M32:
            raise ValueError(INVALID_TICKET)
        issued_seed, stamp, signature = parts.groups()
        if int(issued_seed) != seed or not hmac.compare_digest(self._sign(f"{issued_seed}.{stamp}"), signature):
            raise ValueError(INVALID_TICKET)
        if self.arcade.clock() - int(stamp) > TICKET_HOURS * 3600:
            raise ValueError("That run is too old to save. Play a new one!")

    def submit(self, ticket: str, seed: int, taps: list[int], score: int, name: str, engine: int,
               today: dt.date) -> dict:
        if engine != ENGINE:
            raise ValueError("The game was updated. Refresh the page to save scores again.")
        clean = clean_arcade_name(name)
        if not clean:
            raise ValueError("Pick a name: 2 to 16 letters or numbers, and keep it friendly.")
        self._check_ticket(ticket, seed)
        with self.arcade._db() as db:
            if db.execute("SELECT 1 FROM used WHERE ticket = ?", (ticket,)).fetchone():
                raise ValueError(USED_TICKET)
        got = replay(seed, taps)
        if got is None or got != score:
            raise ValueError(INVALID_RUN)
        now = self.arcade.clock()
        with self.arcade._db() as db:
            db.execute("DELETE FROM used WHERE at < ?", (now - TICKET_HOURS * 3600 * 2,))
            try:
                db.execute("INSERT INTO used (ticket, at) VALUES (?, ?)", (ticket, now))
            except sqlite3.IntegrityError:
                raise ValueError(USED_TICKET) from None
            if score > 0:
                db.execute("INSERT INTO scores (game, name, floor, day, at) VALUES (?, ?, ?, ?, ?)",
                           (GAME, clean, score, today.isoformat(), now))
        board = self.board(today, clean)
        return {"saved": score > 0, "name": clean, "score": score, "week": board["week"], "all": board["all"]}

    def board(self, today: dt.date, you: str = "") -> dict:
        board = self.arcade.board(GAME, today, you)
        for rows in (board["week"], board["all"]):
            for row in rows:
                row["score"] = row.pop("floor")
        return board
