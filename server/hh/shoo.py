"""Shoo! tickets and per-device leaderboards, verified with the browser's engine in Node."""
import datetime as dt
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess

from .arcade import Arcade, M32, TICKET_HOURS, clean_arcade_name
from .replay_budget import RUNNERS, SHOO_RUNNERS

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
STARTUP_GRACE_SECONDS = 10
TICKS_PER_SECOND = 120
RENAMES_PER_DAY = 5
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


def replay(seed: int, taps: list[int], drops: list[int]) -> dict[str, int] | None:
    if not _valid_ticks(taps, MAX_TAPS) or not _valid_ticks(drops, MAX_DROPS):
        return None
    node = shutil.which(os.environ.get("HH_ARCADE_NODE", "node"))
    if not node or not SHOO_RUNNERS.acquire(blocking=False):
        raise RuntimeError(UNAVAILABLE)
    try:
        if not RUNNERS.acquire(blocking=False):
            raise RuntimeError(UNAVAILABLE)
        try:
            result = subprocess.run(
                [node, "--max-old-space-size=48", str(RULES / "verify.mjs")], env={},
                input=json.dumps({"seed": seed, "taps": taps, "drops": drops}), text=True,
                capture_output=True, timeout=4, check=True,
            )
            return json.loads(result.stdout)
        finally:
            RUNNERS.release()
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError) as exc:
        raise RuntimeError(UNAVAILABLE) from exc
    finally:
        SHOO_RUNNERS.release()


def _device(device: str) -> str:
    if not isinstance(device, str) or not re.fullmatch(r"[0-9a-f]{32}", device):
        raise ValueError("This device ID is invalid. Refresh the game and try again.")
    return device


def _today(now: float) -> dt.date:
    return dt.datetime.fromtimestamp(now, SINGAPORE).date()


def _monday(day: dt.date) -> dt.date:
    return day - dt.timedelta(days=day.weekday())


def _next_midnight(day: dt.date) -> float:
    return dt.datetime.combine(day + dt.timedelta(days=1), dt.time(), SINGAPORE).timestamp()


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
                CREATE INDEX IF NOT EXISTS shoo_runs_identity ON shoo_runs(device, at DESC, id DESC);
                CREATE TABLE IF NOT EXISTS shoo_receipts (
                    ticket TEXT PRIMARY KEY, payload TEXT NOT NULL, result TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS shoo_requests (
                    kind TEXT NOT NULL, device TEXT NOT NULL, expires REAL NOT NULL
                );
                CREATE INDEX IF NOT EXISTS shoo_requests_device ON shoo_requests(kind, device);
                CREATE INDEX IF NOT EXISTS shoo_requests_expiry ON shoo_requests(kind, expires);
            """)

            db.execute("BEGIN IMMEDIATE")
            if not db.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'shoo_bests'").fetchone():
                db.execute("""
                    CREATE TABLE shoo_bests (
                        mode TEXT NOT NULL, engine INTEGER NOT NULL, period TEXT NOT NULL,
                        device TEXT NOT NULL, name TEXT NOT NULL, score INTEGER NOT NULL, at REAL NOT NULL,
                        PRIMARY KEY (mode, engine, period, device)
                    )
                """)
                db.execute("""
                    INSERT INTO shoo_bests (mode, engine, period, device, name, score, at)
                    WITH periods AS (
                        SELECT *, CASE WHEN mode = 'daily' THEN day
                                       ELSE date(day, '-6 days', 'weekday 1') END AS period
                        FROM shoo_runs
                        UNION ALL
                        SELECT *, 'all' FROM shoo_runs WHERE mode = 'endless'
                    ), ranked AS (
                        SELECT *, ROW_NUMBER() OVER (
                            PARTITION BY mode, engine, period, device ORDER BY score DESC, at, id
                        ) AS place
                        FROM periods WHERE score > 0
                    )
                    SELECT mode, engine, period, device, name, score, at FROM ranked WHERE place = 1
                """)
            db.execute("""
                CREATE INDEX IF NOT EXISTS shoo_bests_rank
                ON shoo_bests(mode, engine, period, score DESC, at, device)
            """)

    @staticmethod
    def _record_request(db, kind: str, device: str, now: float, expires: float, limit: int, detail: str) -> None:
        db.execute("DELETE FROM shoo_requests WHERE kind = ? AND expires <= ?", (kind, now))
        count = db.execute("SELECT COUNT(*) FROM shoo_requests WHERE kind = ? AND device = ?",
                           (kind, device)).fetchone()[0]
        if count >= limit:
            raise ShooRateLimit(detail)
        db.execute("INSERT INTO shoo_requests VALUES (?, ?, ?)", (kind, device, expires))

    def _limit(self, kind: str, device: str, now: float, expires: float, limit: int, detail: str) -> None:
        with self.arcade._db() as db:
            db.execute("BEGIN IMMEDIATE")
            self._record_request(db, kind, device, now, expires, limit, detail)

    def _sign(self, body: str) -> str:
        return self.arcade._sign(f"shoo:v3:ticket:{ENGINE}:{body}")

    def ticket(self, device: str, mode: str = "endless", seed: int | None = None) -> dict:
        device = _device(device)
        now = self.arcade.clock()
        today = _today(now)
        self._limit("ticket", device, now, _next_midnight(today), TICKETS_PER_DAY,
                    "This device has started too many runs today. Try again tomorrow!")
        day = today.isoformat()
        if mode == "daily":
            seed = int(self.arcade._sign(f"shoo:v2:daily:{day}")[:8], 16)
        elif seed is None:
            seed = secrets.randbits(32)
        body = f"{mode}.{day}.{device}.{seed}.{int(now * 1_000_000)}.{secrets.token_hex(16)}"
        return {"mode": mode, "seed": seed, "ticket": f"{body}.{self._sign(body)}", "engine": ENGINE,
                **({"day": day} if mode == "daily" else {})}

    def _check_ticket(self, ticket: str, seed: int, mode: str, device: str, now: float) -> float:
        parts = re.fullmatch(
            r"(endless|daily)\.([0-9]{4}-[0-9]{2}-[0-9]{2})\.([0-9a-f]{32})\.([0-9]{1,10})"
            r"\.([0-9]{1,18})\.[0-9a-f]{32}\.([0-9a-f]{32})", ticket,
        ) if isinstance(ticket, str) else None
        if parts is None or not 0 <= seed <= M32:
            raise ValueError(INVALID_TICKET)
        issued_mode, day, issued_device, issued_seed, stamp, signature = parts.groups()
        if (issued_mode != mode or issued_device != device or int(issued_seed) != seed
                or not hmac.compare_digest(self._sign(ticket.rsplit(".", 1)[0]), signature)):
            raise ValueError(INVALID_TICKET)
        if mode == "daily" and day != _today(now).isoformat():
            raise ValueError(EXPIRED_DAILY)
        age = (int(now * 1_000_000) - int(stamp)) / 1_000_000
        if not 0 <= age <= TICKET_HOURS * 3600:
            raise ValueError("That run is too old to save. Play a new one!")

        return age

    @staticmethod
    def _receipt(db, ticket_digest: str, payload_digest: str) -> dict | None:
        receipt = db.execute("SELECT payload, result FROM shoo_receipts WHERE ticket = ?",
                             (ticket_digest,)).fetchone()
        if receipt is None:
            return None
        if receipt["payload"] != payload_digest:
            raise ValueError(USED_TICKET)
        return json.loads(receipt["result"])

    def submit(self, body: dict) -> dict:
        device = _device(body.get("device"))
        now = self.arcade.clock()
        ticket, mode = body.get("ticket"), body.get("mode")
        ticket_digest = None
        if isinstance(ticket, str) and len(ticket) <= 150 and ticket.isascii():
            ticket_digest = hashlib.sha256(ticket.encode()).hexdigest()
        payload_digest = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
        if ticket_digest is not None:
            with self.arcade._db() as db:
                receipt = self._receipt(db, ticket_digest, payload_digest)
            if receipt is not None:
                return receipt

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
        if ticket_digest is None:
            raise ValueError(INVALID_TICKET)
        age = self._check_ticket(ticket, seed, mode, device, now)
        got = replay(seed, body.get("taps"), body.get("drops"))
        if got is None or got["score"] != score:
            raise ValueError(INVALID_RUN)
        if got["ticks"] > (age + STARTUP_GRACE_SECONDS) * TICKS_PER_SECOND:
            raise ValueError(INVALID_RUN)
        with self.arcade._db() as db:
            db.execute("BEGIN IMMEDIATE")
            receipt = self._receipt(db, ticket_digest, payload_digest)
            if receipt is not None:
                return receipt
            saved_at = self.arcade.clock()
            today = _today(saved_at)
            if mode == "daily" and today != _today(now):
                raise ValueError(EXPIRED_DAILY)
            if score > 0:
                monday = _monday(today)
                week_start = dt.datetime.combine(monday, dt.time(), SINGAPORE).timestamp()
                previous = db.execute("""
                    SELECT name FROM shoo_runs WHERE device = ? AND at >= ?
                    ORDER BY at DESC, id DESC LIMIT 1
                """, (device, week_start)).fetchone()
                if previous is not None and previous["name"] != clean:
                    self._record_request(db, "rename", device, saved_at, _next_midnight(today), RENAMES_PER_DAY,
                                         "This device has changed names too many times today.")
                db.execute("INSERT INTO shoo_runs (mode, engine, day, device, name, score, at) "
                           "VALUES (?, ?, ?, ?, ?, ?, ?)",
                           (mode, ENGINE, today.isoformat(), device, clean, score, saved_at))
                periods = (today.isoformat(),) if mode == "daily" else (monday.isoformat(), "all")
                db.executemany("""
                    INSERT INTO shoo_bests (mode, engine, period, device, name, score, at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT (mode, engine, period, device) DO UPDATE
                    SET name = excluded.name, score = excluded.score, at = excluded.at
                    WHERE excluded.score > shoo_bests.score
                       OR (excluded.score = shoo_bests.score AND excluded.at < shoo_bests.at)
                """, [(mode, ENGINE, period, device, clean, score, now) for period in periods])
            _, boards, rank = self._boards(db, today, device, RANK_LIMIT)
            result = {"saved": score > 0, "name": clean, "score": score, "rank": rank, **boards}
            db.execute("INSERT INTO shoo_receipts VALUES (?, ?, ?)",
                       (ticket_digest, payload_digest, json.dumps(result)))
        return result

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
        week_from = _monday(today).isoformat()
        boards, rank = {}, {}
        for key, mode, period in (
            ("week", "endless", week_from),
            ("all", "endless", "all"),
            ("daily", "daily", today.isoformat()),
        ):
            rows = db.execute("""
                WITH leaders AS (
                    SELECT device, score, at FROM shoo_bests
                    WHERE mode = :mode AND engine = :engine AND period = :period
                    ORDER BY score DESC, at, device LIMIT :limit
                )
                SELECT device, score, (
                    SELECT name FROM shoo_runs
                    WHERE engine = :engine AND device = leaders.device
                    ORDER BY at DESC, id DESC LIMIT 1
                ) AS name
                FROM leaders ORDER BY score DESC, at, device
            """, {"mode": mode, "engine": ENGINE, "period": period, "limit": limit}).fetchall()
            rank[key] = next((i for i, row in enumerate(rows, 1) if row["device"] == device), None)
            boards[key] = [
                {"place": i, "name": row["name"], "score": row["score"],
                 **({"you": True} if row["device"] == device else {})}
                for i, row in enumerate(rows[:BOARD_SIZE], 1)
            ]
        return week_from, boards, rank
