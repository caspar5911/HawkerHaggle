"""Shoo! tickets and per-device leaderboards, verified with the browser's engine in Node."""
import datetime as dt
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
from threading import BoundedSemaphore

from .arcade import Arcade, M32, TICKET_HOURS, clean_arcade_name

RULES = Path(__file__).with_name("shoo_rules")
_version = re.search(r"^export const ENGINE_VERSION = ([0-9]+);$", (RULES / "engine.mjs").read_text(),
                     re.MULTILINE)
if _version is None:
    raise RuntimeError("Shoo! engine snapshot is missing ENGINE_VERSION")
ENGINE = int(_version[1])
SINGAPORE = dt.timezone(dt.timedelta(hours=8))
MAX_TAPS = 20_000
MAX_DROPS = 2_000
MAX_TICKS = 20 * 60 * 120
TICKETS_PER_DAY = 400
SCORES_PER_HOUR = 40
BOARD_SIZE = 10
RANK_LIMIT = 100
RUNNERS = BoundedSemaphore(2)
INVALID_RUN = "That run didn't check out, so it wasn't saved."
UNAVAILABLE = "Replay verification is unavailable. Try saving again shortly."
INVALID_TICKET = "This run wasn't started online, so it can't go on the board."
USED_TICKET = "That run is already saved."
EXPIRED_DAILY = "That daily challenge has ended. Try today's challenge!"


class ShooRateLimit(ValueError):
    pass


def _valid_ticks(ticks: list[int], limit: int) -> bool:
    return (isinstance(ticks, list) and len(ticks) <= limit
            and all(type(t) is int and 0 <= t <= MAX_TICKS for t in ticks)
            and all(a <= b for a, b in zip(ticks, ticks[1:])))


def replay(seed: int, taps: list[int], drops: list[int]) -> int | None:
    if not _valid_ticks(taps, MAX_TAPS) or not _valid_ticks(drops, MAX_DROPS):
        return None
    node = shutil.which(os.environ.get("HH_ARCADE_NODE", "node"))
    if not node or not RUNNERS.acquire(blocking=False):
        raise RuntimeError(UNAVAILABLE)
    try:
        result = subprocess.run(
            [node, "--max-old-space-size=48", str(RULES / "verify.mjs")], env={},
            input=json.dumps({"seed": seed, "taps": taps, "drops": drops}), text=True,
            capture_output=True, timeout=4, check=True,
        )
        return json.loads(result.stdout)
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError) as exc:
        raise RuntimeError(UNAVAILABLE) from exc
    finally:
        RUNNERS.release()


def _device(device: str) -> str:
    if not isinstance(device, str) or not re.fullmatch(r"[0-9a-f]{32}", device):
        raise ValueError("This device ID is invalid. Refresh the game and try again.")
    return device


def _today(now: float) -> dt.date:
    return dt.datetime.fromtimestamp(now, SINGAPORE).date()


class Shoo:
    def __init__(self, arcade: Arcade):
        self.arcade = arcade
        with self.arcade._db() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS shoo_runs (
                    id INTEGER PRIMARY KEY, mode TEXT NOT NULL, engine INTEGER NOT NULL, day TEXT NOT NULL,
                    device TEXT NOT NULL, name TEXT NOT NULL, score INTEGER NOT NULL, at REAL NOT NULL
                );
                CREATE INDEX IF NOT EXISTS shoo_runs_by_date ON shoo_runs(engine, mode, day, device, score, at);
                CREATE INDEX IF NOT EXISTS shoo_runs_by_device ON shoo_runs(engine, mode, device, score, at);
                CREATE INDEX IF NOT EXISTS shoo_runs_latest ON shoo_runs(engine, device, at DESC, id DESC);
                CREATE TABLE IF NOT EXISTS shoo_requests (
                    kind TEXT NOT NULL, device TEXT NOT NULL, expires REAL NOT NULL
                );
                CREATE INDEX IF NOT EXISTS shoo_requests_device ON shoo_requests(kind, device);
                CREATE INDEX IF NOT EXISTS shoo_requests_expiry ON shoo_requests(kind, expires);
            """)

    def _limit(self, kind: str, device: str, now: float, expires: float, limit: int, detail: str) -> None:
        with self.arcade._db() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("DELETE FROM shoo_requests WHERE kind = ? AND expires <= ?", (kind, now))
            count = db.execute("SELECT COUNT(*) FROM shoo_requests WHERE kind = ? AND device = ?",
                               (kind, device)).fetchone()[0]
            if count >= limit:
                raise ShooRateLimit(detail)
            db.execute("INSERT INTO shoo_requests VALUES (?, ?, ?)", (kind, device, expires))

    def _sign(self, body: str) -> str:
        return self.arcade._sign(f"shoo:v2:ticket:{ENGINE}:{body}")

    def ticket(self, device: str, mode: str = "endless", seed: int | None = None) -> dict:
        device = _device(device)
        now = self.arcade.clock()
        today = _today(now)
        midnight = dt.datetime.combine(today + dt.timedelta(days=1), dt.time(), SINGAPORE).timestamp()
        self._limit("ticket", device, now, midnight, TICKETS_PER_DAY,
                    "This device has started too many runs today. Try again tomorrow!")
        day = today.isoformat() if mode == "daily" else "-"
        if mode == "daily":
            seed = int(self.arcade._sign(f"shoo:v2:daily:{day}")[:8], 16)
        elif seed is None:
            seed = secrets.randbits(32)
        body = f"{mode}.{day}.{device}.{seed}.{int(now)}.{secrets.token_hex(16)}"
        return {"mode": mode, "seed": seed, "ticket": f"{body}.{self._sign(body)}", "engine": ENGINE,
                **({"day": day} if mode == "daily" else {})}

    def _check_ticket(self, ticket: str, seed: int, mode: str, device: str, now: float) -> None:
        parts = re.fullmatch(
            r"(endless|daily)\.(-|[0-9]{4}-[0-9]{2}-[0-9]{2})\.([0-9a-f]{32})\.([0-9]{1,10})"
            r"\.([0-9]{1,12})\.[0-9a-f]{32}\.([0-9a-f]{32})", ticket,
        ) if isinstance(ticket, str) else None
        if parts is None or not 0 <= seed <= M32:
            raise ValueError(INVALID_TICKET)
        issued_mode, day, issued_device, issued_seed, stamp, signature = parts.groups()
        if (issued_mode != mode or issued_device != device or int(issued_seed) != seed
                or not hmac.compare_digest(self._sign(ticket.rsplit(".", 1)[0]), signature)):
            raise ValueError(INVALID_TICKET)
        if mode == "daily" and day != _today(now).isoformat():
            raise ValueError(EXPIRED_DAILY)
        if not 0 <= now - int(stamp) <= TICKET_HOURS * 3600:
            raise ValueError("That run is too old to save. Play a new one!")

    def submit(self, body: dict) -> dict:
        device = _device(body.get("device"))
        now = self.arcade.clock()
        self._limit("score", device, now, now + 3600, SCORES_PER_HOUR,
                    "This device has submitted too many scores. Try again in a little while!")
        seed, score, engine = body.get("seed"), body.get("score"), body.get("engine")
        if not all(type(value) is int for value in (seed, score, engine)):
            raise ValueError("The score request is missing valid run details.")
        if engine != ENGINE:
            raise ValueError("The game was updated. Refresh the page to save scores again.")
        clean = clean_arcade_name(body.get("name"))
        if not clean:
            raise ValueError("Pick a name: 2 to 16 letters or numbers, and keep it friendly.")
        ticket, mode = body.get("ticket"), body.get("mode")
        self._check_ticket(ticket, seed, mode, device, now)
        with self.arcade._db() as db:
            if db.execute("SELECT 1 FROM used WHERE ticket = ?", (ticket,)).fetchone():
                raise ValueError(USED_TICKET)
        got = replay(seed, body.get("taps"), body.get("drops"))
        if got is None or got != score:
            raise ValueError(INVALID_RUN)
        with self.arcade._db() as db:
            db.execute("BEGIN IMMEDIATE")
            saved_at = self.arcade.clock()
            today = _today(saved_at)
            if mode == "daily" and today != _today(now):
                raise ValueError(EXPIRED_DAILY)
            db.execute("DELETE FROM used WHERE at < ?", (saved_at - TICKET_HOURS * 3600 * 2,))
            used = db.execute("INSERT OR IGNORE INTO used (ticket, at) VALUES (?, ?)", (ticket, saved_at))
            if not used.rowcount:
                raise ValueError(USED_TICKET)
            if score > 0:
                db.execute("INSERT INTO shoo_runs (mode, engine, day, device, name, score, at) "
                           "VALUES (?, ?, ?, ?, ?, ?, ?)",
                           (mode, ENGINE, today.isoformat(), device, clean, score, saved_at))
            _, boards, rank = self._boards(db, today, device, RANK_LIMIT)
        return {"saved": score > 0, "name": clean, "score": score, "rank": rank, **boards}

    def board(self, body: dict) -> dict:
        device = _device(body["device"]) if "device" in body else ""
        today = _today(self.arcade.clock())
        with self.arcade._db() as db:
            db.execute("BEGIN")
            week_from, boards, _ = self._boards(db, today, device, BOARD_SIZE)
        return {**boards, "week_from": week_from, "day": today.isoformat(),
                "cutoff": {key: rows[-1]["score"] if len(rows) == BOARD_SIZE else 0
                           for key, rows in boards.items()}}

    @staticmethod
    def _boards(db, today: dt.date, device: str, limit: int) -> tuple[str, dict, dict]:
        monday = today - dt.timedelta(days=today.weekday())
        sunday = monday + dt.timedelta(days=6)
        week_from = monday.isoformat()
        day = today.isoformat()
        boards, rank = {}, {}
        for key, mode, since, until in (
            ("week", "endless", week_from, sunday.isoformat()),
            ("all", "endless", "0000", "9999-12-31"),
            ("daily", "daily", day, day),
        ):
            rows = db.execute("""
                WITH eligible AS (
                    SELECT device, score, at FROM shoo_runs
                    WHERE engine = :engine AND mode = :mode AND day BETWEEN :since AND :until
                ), best AS (
                    SELECT device, MAX(score) AS score FROM eligible GROUP BY device
                ), leaders AS (
                    SELECT best.device, best.score, MIN(eligible.at) AS first_best
                    FROM best JOIN eligible USING (device, score)
                    GROUP BY best.device, best.score
                    ORDER BY best.score DESC, first_best, best.device
                    LIMIT :limit
                )
                SELECT device, score, (
                    SELECT name FROM shoo_runs
                    WHERE engine = :engine AND device = leaders.device
                    ORDER BY at DESC, id DESC LIMIT 1
                ) AS name
                FROM leaders ORDER BY score DESC, first_best, device
            """, {"engine": ENGINE, "mode": mode, "since": since, "until": until, "limit": limit}).fetchall()
            rank[key] = next((i for i, row in enumerate(rows, 1) if row["device"] == device), None)
            boards[key] = [
                {"place": i, "name": row["name"], "score": row["score"],
                 **({"you": True} if row["device"] == device else {})}
                for i, row in enumerate(rows[:BOARD_SIZE], 1)
            ]
        return week_from, boards, rank
