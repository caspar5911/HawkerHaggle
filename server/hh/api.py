"""The game server's HTTP API (/v1). The app only ever talks to this.

Auth: POST /v1/device once, keep the token, send it as `Authorization: Bearer <token>`."""
from __future__ import annotations

import asyncio
import contextlib
import datetime as dt
import json
import math
import os
import random
import re
import secrets
import time
from collections import defaultdict, deque
from dataclasses import asdict
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ValidationError, Field

from .accounts import SAVE_MAX, AccountError, Accounts
from .arcade import Arcade
from .hawker_rush import HawkerRush
from .shoo import Shoo, ShooRateLimit
from .rush_accounts import FIT_SAVE_MAX, RushAccountError, RushAccounts
from .rush_stats import RushStats
from .rush_feedback import RushFeedback
from .rush_rooms import RoomError, RushRooms
from .rush_social import RushSocial, SocialError
from .coop import CoopError, Rooms
from .ai import AI, Heard, fast_offer, heard_by_rules, money, plain_yes, rules
from .engine import Haggle, Item, Personality, State
from .store import Store

ROOT = Path(__file__).resolve().parents[2]
CONTENT = json.loads((ROOT / "content" / "stalls.json").read_text(encoding="utf-8"))
STALLS = {s["id"]: s for s in CONTENT["stalls"]}
PLAYER_LINES = CONTENT["player"]
# No daily AI limit. The GX10 is protected by the AI class (2 calls at once, never queued) and MOVES_PER_MINUTE.
# "live_left" stays in responses only so older test builds of the app keep working.
OLD_APP_LIVE_LEFT = 999
MOVES_PER_MINUTE = 40
TRUSTED_PROXIES = {"127.0.0.1", "::1"}
DOWNLOADS = Path(os.environ.get("HH_DOWNLOADS", str(ROOT / "server" / "var" / "downloads")))
WEB = Path(os.environ.get("HH_WEB", str(ROOT / "server" / "var" / "web")))   # the web version of the game (built)
RELAY_PER_MINUTE = 60
# Web pages elsewhere that may use the AI relay (the game's GitHub Pages copy). Everything else stays same-origin.
RELAY_ORIGINS = [o for o in os.environ.get("HH_RELAY_ORIGINS", "https://caspar5911.github.io").split(",") if o]       # tailscale serve / a relay on this machine
# The public gateway (a friend's domain forwarding here over Tailscale). With HH_GATE=1 every request that `tailscale
# serve` didn't tag with a person's login (tagged devices, anything not through serve), or that comes from one of
# HH_GATEWAY_LOGINS, counts as public: it may only use the account endpoints and the AI relay, and the relay needs an
# approved account. Tailscale users keep playing with no account. uvicorn listens on 127.0.0.1 only, so every real
# request comes through serve, which replaces any login or address header a client sends.
GATE = os.environ.get("HH_GATE") == "1"
GATEWAY_LOGINS = {x.strip().lower() for x in os.environ.get("HH_GATEWAY_LOGINS", "").split(",") if x.strip()}
# The admin account works only from these Tailscale logins (the owner's), never from friends on the tailnet or the
# public side. Empty: nobody can use it. Kept in server/.env, not in the repo.
ADMIN_LOGINS = {x.strip().lower() for x in os.environ.get("HH_ADMIN_LOGINS", "").split(",") if x.strip()}
SOCIAL_CALLS = ("poll", "add", "accept", "remove", "block", "unblock", "say", "invite", "report")
PUBLIC_PATHS = {"/ai/v1/chat/completions", "/ai/accounts/signup", "/ai/accounts/login", "/ai/accounts/me",
                "/ai/accounts/logout", "/ai/accounts/password", "/ai/accounts/progress", "/ai/accounts/progress/save",
                "/ai/accounts/progress/delete", "/ai/accounts/board", "/ai/admin/players", "/ai/admin/decide", "/ai/admin/stats", "/ai/legendary",
                "/ai/admin/legend", "/ai/admin/legend/create", "/ai/admin/legend/delete",
                "/ai/coop/create", "/ai/coop/join", "/ai/coop/send", "/ai/coop/pull", "/ai/coop/leave",
                # 🏆 the arcade's leaderboards (Caspar's Arcade on GitHub Pages)
                "/ai/arcade/ceiling-punch/ticket", "/ai/arcade/ceiling-punch/score", "/ai/arcade/ceiling-punch/top",
                "/ai/arcade/shoo/ticket", "/ai/arcade/shoo/daily", "/ai/arcade/shoo/score", "/ai/arcade/shoo/top",
                "/ai/arcade/hawker-rush/ticket", "/ai/arcade/hawker-rush/score", "/ai/arcade/hawker-rush/top",
                # 👫 Hawker Rush co-op rooms (friends sharing one stall)
                "/ai/arcade/hawker-rush/room/create", "/ai/arcade/hawker-rush/room/join", "/ai/arcade/hawker-rush/room/send",
                "/ai/arcade/hawker-rush/room/pull", "/ai/arcade/hawker-rush/room/leave", "/ai/arcade/hawker-rush/room/ws",
                "/ai/arcade/hawker-rush/room/replay",
                # 📊 anonymous play stats (no names or addresses; players can switch it off)
                "/ai/arcade/hawker-rush/stats", "/ai/arcade/hawker-rush/feedback",
                # 🏪 Hawker Rush accounts (its own, separate from Hawker Haggle's) and their progress
                "/ai/arcade/hawker-rush/account/signup", "/ai/arcade/hawker-rush/account/login",
                "/ai/arcade/hawker-rush/account/me", "/ai/arcade/hawker-rush/account/logout",
                "/ai/arcade/hawker-rush/account/password", "/ai/arcade/hawker-rush/account/delete",
                "/ai/arcade/hawker-rush/progress", "/ai/arcade/hawker-rush/progress/save",
                "/ai/arcade/account/signup", "/ai/arcade/account/login", "/ai/arcade/account/me",
                "/ai/arcade/account/logout", "/ai/arcade/account/password", "/ai/arcade/account/delete",
                "/ai/arcade/will-it-fit/progress", "/ai/arcade/will-it-fit/progress/save",
                # 👋 Hawker Rush friends and chat (friends only; see rush_social.py)
                *(f"/ai/arcade/hawker-rush/social/{w}" for w in SOCIAL_CALLS)}
ARCADE_TICKETS_PER_MINUTE = 240  # (everyone on the public side shares one address)
ARCADE_SCORES_PER_MINUTE = 90
RUSH_ROOMS_PER_MINUTE = 40     # new rooms and joins (everyone on the public side shares one address)
RUSH_ROOM_CALLS_PER_MINUTE = 1500  # per player in a room (a phone sends and hears several frames a second)
ROOMS_SAVE_EVERY = 15         # seconds between copies of the parties on disk (the live server)
RUSH_PARTY_LEVEL = 2           # the game's party level a phone needs to open or join one (the newest: see coop.mjs PARTY)
RUSH_ACCOUNT_PER_MINUTE = 60   # Hawker Rush sign-ups, logins, password changes (everyone together: one address)
RUSH_SAVES_PER_MINUTE = 30     # per Hawker Rush login (the game saves after shifts and purchases)
SOCIAL_WAIT = 10              # seconds a phone's check-in waits for news (short: proxies may cut long requests)
RUSH_SOCIAL_PER_MINUTE = 120  # per Hawker Rush login (a phone checks in every 15 s, more while a chat is open)
RUSH_STATS_PER_MINUTE = 600    # everyone together (they share one address); each phone is also capped per day
ACCOUNT_PER_MINUTE = 30        # sign-ups and logins (all public players share the gateway's address)
PUBLIC_AI_PER_MINUTE = 20      # per account
PUBLIC_AI_PER_DAY = 600        # per account (a haggle move is about 2 calls)
PUBLIC_AI_DAY_CAP = 5000       # all public players together
COOP_PER_MINUTE = 150         # per account (a co-op phone checks the room about every 1.5 seconds)
SAVES_PER_MINUTE = 30          # per account (the game saves after each haggle)
RELAY_AT_ONCE = 2              # AI calls through the relay at the same time (the GX10 is shared with other work)
RELAY_WAIT = 60                # seconds a call may wait for its turn


class Move(BaseModel):
    pick: int | None = Field(default=None, ge=0, le=2, description="index of a suggested move (tap mode)")
    move: str | None = Field(default=None, description="'walk', 'accept' (asks to confirm) or 'buy' (already confirmed in the app); 'confirm' or 'cancel' when a deal is pending")
    text: str | None = Field(default=None, max_length=300, description="free text (live mode)")


class Start(BaseModel):
    stall: str
    item: str | None = None


class Login(BaseModel):
    username: str = Field(max_length=40)
    password: str = Field(max_length=200)


class NewPassword(BaseModel):
    old: str = Field(max_length=200)
    new: str = Field(max_length=200)


class EventId(BaseModel):
    id: int


class Decide(BaseModel):
    id: int
    action: str = Field(max_length=10)


def create_app(store: Store | None = None, ai: AI | None = None, accounts: Accounts | None = None,
               gate: bool | None = None, gateway_logins: set[str] | None = None,
               admin_logins: set[str] | None = None, arcade: Arcade | None = None,
               rooms_file: str | None = None) -> FastAPI:
    store = store or Store(os.environ.get("HH_DB", str(ROOT / "server" / "var" / "hh.db")))
    ai = ai or AI()
    accounts = accounts or Accounts(os.environ.get("HH_ACCOUNTS_DB", str(ROOT / "server" / "var" / "accounts.db")))
    arcade = arcade or Arcade(os.environ.get("HH_ARCADE_DB", str(ROOT / "server" / "var" / "arcade.db")))
    rush = HawkerRush(arcade)
    shoo = Shoo(arcade)
    rush_stats = RushStats(arcade)
    rush_feedback = RushFeedback(arcade)
    rush_accounts = RushAccounts(arcade.path)
    # 💾 the live server keeps parties through a restart (tests don't: no file unless asked)
    if rooms_file is None:
        rooms_file = os.environ.get("HH_RUSH_ROOMS_FILE") or (
            str(ROOT / "server" / "var" / "rush_rooms.json") if os.environ.get("HH_SERVE") else None)
    rush_rooms = RushRooms(save_to=rooms_file)
    rush_social = RushSocial(rush_accounts, rush_rooms)
    gate = GATE if gate is None else gate
    gateway_logins = GATEWAY_LOGINS if gateway_logins is None else {x.lower() for x in gateway_logins}
    admin_logins = ADMIN_LOGINS if admin_logins is None else {x.lower() for x in admin_logins}
    relay_turns = asyncio.Semaphore(RELAY_AT_ONCE)
    rooms = Rooms()
    @contextlib.asynccontextmanager
    async def lifespan(_app):
        async def keep():   # (a copy along the way, in case the server dies without stopping properly)
            while True:
                await asyncio.sleep(ROOMS_SAVE_EVERY)
                try:
                    rush_rooms.save()
                except OSError:
                    pass
        saver = asyncio.create_task(keep()) if rush_rooms.save_to else None
        try:
            yield
        finally:
            if saver:
                saver.cancel()
            rush_rooms.save(clean=True)   # (stopping: everything is in, so a shift on goes on after the restart)

    app = FastAPI(title="Hawker Haggle", version="1", lifespan=lifespan)

    def from_public(request: Request) -> bool:
        if not gate:
            return False
        login = request.headers.get("tailscale-user-login", "").strip().lower()
        return not login or login in gateway_logins

    def admin_anywhere(request: Request) -> bool:
        """The admin account works from the owner's own Tailscale login; and from anywhere else (the public domain,
        friends' devices) once its default password has been changed. Wrong guesses from elsewhere are rate-limited
        and locked out separately from the owner's own login."""
        return admin_ok(request) or accounts.admin_password_changed()

    def admin_ok(request: Request) -> bool:
        login = request.headers.get("tailscale-user-login", "").strip().lower()
        return not from_public(request) and login in admin_logins

    @app.middleware("http")
    async def relay_cors(request: Request, call_next):
        """Let the GitHub Pages copy of the game call the AI relay (and nothing else). Chrome also asks permission
        before a public page talks to a private (Tailscale) address: say yes for the relay. Public requests (the
        gateway) only ever see the account endpoints and the relay."""
        origin = request.headers.get("origin", "")
        if from_public(request) and request.url.path not in PUBLIC_PATHS:
            return JSONResponse({"detail": "Not Found"}, status_code=404)
        allowed = origin in RELAY_ORIGINS and request.url.path.startswith("/ai/")
        if request.method == "OPTIONS" and request.url.path.startswith("/ai/"):
            from starlette.responses import Response
            resp = Response(status_code=204 if allowed else 403)
        else:
            resp = await call_next(request)
        if allowed:
            resp.headers["Access-Control-Allow-Origin"] = origin
            resp.headers["Vary"] = "Origin"
            resp.headers["Access-Control-Allow-Methods"] = "POST, OPTIONS"
            resp.headers["Access-Control-Allow-Headers"] = "content-type, authorization"
            resp.headers["Access-Control-Max-Age"] = "600"
            if request.headers.get("access-control-request-private-network"):
                resp.headers["Access-Control-Allow-Private-Network"] = "true"
        return resp
    hits: dict[str, deque] = defaultdict(deque)

    def limit(key: str, per_minute: int) -> None:
        q, t = hits[key], time.monotonic()
        while q and t - q[0] > 60:
            q.popleft()
        if len(q) >= per_minute:
            raise HTTPException(429, "Slow down a little!")
        q.append(t)

    def player(authorization: str = Header(default="")) -> dict:
        token = authorization.removeprefix("Bearer ").strip()
        p = store.player(token) if token else None
        if not p:
            raise HTTPException(401, "Unknown player: register with POST /v1/device")
        return p

    # ------------------------------------------------------------------ helpers
    def client_ip(request: Request) -> str:
        """The player's address. Behind a proxy on this machine (tailscale serve, or a relay later) every request
        comes from loopback, so use the address the proxy adds, and only then (anyone could send that header)."""
        peer = request.client.host if request.client else "?"
        fwd = request.headers.get("x-forwarded-for", "")
        if peer in TRUSTED_PROXIES and fwd:
            return fwd.split(",")[-1].strip() or peer
        return peer

    def line(stall: dict, item: dict, event: str, h: Haggle, offer=None, seed: int = 0, chat=()) -> str:
        """A ready-made line, avoiding ones already said in this haggle while there are fresh ones left."""
        options = stall["lines"].get(event) or stall["lines"]["smalltalk"]
        price = money(h.s.deal or h.s.pending or h.s.ask)
        fmt = [o.format(item=item["name"], price=price, offer=money(offer)) for o in options]
        said = {m.get("text") for m in chat if m.get("who") == "them"}
        fresh = [t for t in fmt if t not in said] or fmt
        return fresh[random.Random(f"{seed}-{h.s.rounds}-{event}").randrange(len(fresh))]

    def player_text(move: str, price=None, seed: str = "", who: str = "boss") -> str:
        options = PLAYER_LINES.get(move) or PLAYER_LINES["smalltalk"]
        return random.Random(seed).choice(options).replace("${price}", money(price)).replace("{who}", who)

    def suggestions(h: Haggle, sid: str, who: str = "boss") -> list[dict]:
        return [{"move": s["move"], "price": s["price"],
                 "text": player_text(s["move"], s["price"], f"{sid}-{h.s.rounds}-{i}", who)}
                for i, s in enumerate(h.suggestions())]

    def read(text: str, h: Haggle, chat: list, stall: dict, item: dict) -> Heard:
        """What a typed message means. Plain offers and a bare yes take the fast path (no AI reading); a price
        described in words is worked out here from the real prices, never by the model."""
        base = h.s.pending if h.s.pending is not None else h.s.ask
        fast = fast_offer(text, base)
        if fast is not None:
            heard = Heard("offer", fast, False, reading="plain offer")
        elif h.s.pending is not None and plain_yes(text):
            heard = Heard("accept", None, False, reading="plain yes")
        elif ai.enabled:
            heard = ai.understand(text, chat, h.s.ask, item["name"], stall["name"], pending=h.s.pending,
                                  last_offer=h.s.last_offer, qty=h.s.qty)
        else:
            heard = heard_by_rules(text)
        if heard.rel_op:
            if heard.rel_op == "less" and heard.rel_amount:
                price = base - heard.rel_amount
            elif heard.rel_op == "percent" and heard.rel_amount and 0 < heard.rel_amount < 100:
                price = base * (1 - heard.rel_amount / 100)        # "10% off": a share off her price
            elif heard.rel_op == "halfway" and h.s.last_offer:
                price = (base + h.s.last_offer) / 2
            elif heard.rel_op == "round_down":
                price = math.floor(base) if base != math.floor(base) else (math.ceil(base / 5) - 1) * 5
            else:
                return heard._replace(move="clarify", price=None, unclear="what price they want to pay")
            if price <= 0:
                return heard._replace(move="clarify", price=None, unclear="what price they want to pay")
            heard = heard._replace(move="offer" if heard.move not in ("budget",) else heard.move, price=price)
        if heard.qty and heard.qty > 2 and heard.move in ("bulk", "offer"):
            # The stalls sell at most two per customer: read their price per piece and say so in the reply.
            per_piece = heard.price / heard.qty if heard.price and heard.per == "total" else heard.price
            return heard._replace(move="bulk", price=per_piece, per="each")
        if heard.move == "offer" and heard.price and heard.per == "total" and h.s.qty > 1:
            heard = heard._replace(price=heard.price / 2)     # "two cases, 14" while buying two: $7 each
        if heard.move == "bulk" and heard.price:
            if heard.per == "total":
                heard = heard._replace(price=heard.price / 2)
            elif heard.per != "each":
                return heard._replace(move="clarify", price=None, unclear="whether the price is for both or each")
        return heard

    def view(sid: str, stall: dict, item: dict, h: Haggle, said: str, event: str, out, you: str | None,
             live_left: int, ai_line: bool) -> dict:
        return {"id": sid, "stall": stall["id"], "item": item["id"], "event": event, "line": said,
                "ai_line": ai_line, "you_said": you, "ask": h.s.ask, "opening": h.s.opening,
                "patience": max(0, round(h.s.patience)), "mood": round(h.s.mood, 1), "qty": h.s.qty,
                "done": h.s.done, "result": h.s.result, "deal": h.s.deal, "pending": h.s.pending,
                "stars": out.stars if out else 0, "saved": out.saved if out else 0.0,
                "suggestions": suggestions(h, sid, stall.get("address", "boss")),
                "accept_text": player_text("accept", h.s.ask, sid, stall.get("address", "boss")),
                "walk_text": player_text("walk", None, sid, stall.get("address", "boss")), "live_left": live_left}

    def load(sid: str, p: dict):
        sess = store.session(sid, p["id"])
        if not sess:
            raise HTTPException(404, "No such haggle")
        stall = STALLS[sess["stall"]]
        item = next(i for i in stall["items"] if i["id"] == sess["item"])
        h = Haggle(Item(**{k: item[k] for k in ("id", "name", "fair", "ask", "floor")}, single=bool(item.get("single"))),
                   Personality(**stall["personality"]), state=State(**sess["state"]))
        h.rng.setstate(sess["rng"])
        return sess, stall, item, h

    def today() -> str:
        return dt.datetime.now(dt.timezone.utc).date().isoformat()

    # ------------------------------------------------------------------ routes
    @app.get("/healthz")
    def health():
        return {"ok": True, "ai": ai.enabled}

    @app.post("/v1/device")
    def device(request: Request):
        limit("device:" + client_ip(request), 10)
        token, p = store.new_player()
        return {"token": token, "player": {"name": p["name"]}}

    @app.get("/v1/me")
    def me(p: dict = Depends(player)):
        return {"name": p["name"], **store.stats(p["id"]),
                "live_left": OLD_APP_LIVE_LEFT}

    @app.delete("/v1/me")
    def delete_me(p: dict = Depends(player)):
        store.delete_player(p["id"])
        return {"deleted": True}

    @app.get("/v1/stalls")
    def stalls(p: dict = Depends(player)):
        best = store.best(p["id"])
        return {"stalls": [{
            "id": s["id"], "name": s["name"], "stall": s["stall"], "place": s["place"], "look": s["look"],
            "items": [{"id": i["id"], "name": i["name"], "emoji": i["emoji"], "ask": i["ask"],
                       "stars": best.get((s["id"], i["id"]), 0)} for i in s["items"]]}
            for s in CONTENT["stalls"]]}

    @app.post("/v1/haggle")
    def start(body: Start, p: dict = Depends(player)):
        limit(f"p{p['id']}", MOVES_PER_MINUTE)
        stall = STALLS.get(body.stall)
        if not stall:
            raise HTTPException(404, "No such stall")
        item = next((i for i in stall["items"] if i["id"] == body.item), None) or stall["items"][0]
        sid, seed = secrets.token_urlsafe(12), secrets.randbelow(2**31)
        h = Haggle(Item(**{k: item[k] for k in ("id", "name", "fair", "ask", "floor")}, single=bool(item.get("single"))),
                   Personality(**stall["personality"]), seed=seed)
        said = line(stall, item, "greet", h, seed=seed)
        store.save_session(sid, p["id"], stall["id"], item["id"], seed, asdict(h.s), h.rng.getstate(),
                           chat=[{"who": "them", "text": said, "ask": h.s.ask}])
        return view(sid, stall, item, h, said, "greet", None, None,
                    OLD_APP_LIVE_LEFT, False)

    @app.post("/v1/haggle/{sid}/move")
    def move(sid: str, body: Move, p: dict = Depends(player)):
        limit(f"p{p['id']}", MOVES_PER_MINUTE)
        sess, stall, item, h = load(sid, p)
        if h.s.done:
            raise HTTPException(409, "This haggle is over")
        chat = sess["chat"]
        use_ai, read_ai, unclear, heard = False, False, "", Heard("smalltalk", None, False)
        if body.text:
            heard = read(body.text, h, chat, stall, item)
            kind, price, read_ai, unclear = heard.move, heard.price, heard.ai, heard.unclear
            use_ai = ai.enabled                 # her reply is AI-written even when the reading took the fast path
            you = body.text.strip()
        elif body.move in ("confirm", "cancel"):
            kind, price = body.move, None
            you = ("Deal! " + money(h.s.pending)) if kind == "confirm" and h.s.pending else "Wait, let me think first."
        elif body.move == "buy":
            kind, price = "buy", None
            you = player_text("accept", h.s.pending or h.s.ask, f"{sid}-{h.s.rounds}-x", stall.get("address", "boss"))
        elif body.move in ("walk", "accept"):
            kind, price = body.move, None
            you = player_text(kind, h.s.ask if kind == "accept" else None, f"{sid}-{h.s.rounds}-x",
                              stall.get("address", "boss"))
        elif body.pick is not None:
            sug = suggestions(h, sid, stall.get("address", "boss"))
            if body.pick >= len(sug):
                raise HTTPException(400, "No such suggestion")
            kind, price, you = sug[body.pick]["move"], sug[body.pick]["price"], sug[body.pick]["text"]
        else:
            raise HTTPException(400, "Send pick, move or text")
        if h.s.pending is not None and body.text and (
                (kind == "accept" and not (price and price < h.s.pending)) or (not read_ai and plain_yes(body.text))):
            kind = "confirm"        # a typed yes to "deal at $X, confirm?" (the word rules know a bare "ok lah" too)
        if kind == "accept" and price and price < h.s.ask:
            kind = "offer"          # "ok 24 lah" while they ask 26 is an offer of 24, not a yes to 26
        if kind == "clarify":
            # Not sure what they mean: ask back. Nothing changes: no price move, no patience, no round used.
            out, event = None, "clarify"
        else:
            if heard.also and kind not in ("accept", "confirm", "walk", "buy", "cancel"):
                h.side(heard.also)              # "so nice, 20 can?": the compliment counts too (within its limits)
            out = h.move(kind, price)
            event = out.event
        said, ai_line = None, False
        if use_ai:
            said = ai.say(stall, item, event, {"ask": h.s.ask, "offer": out.offer if out else None,
                                               "deal": h.s.deal or h.s.pending},
                          history=chat, heard=you, also_ok=[m.get("ask") for m in chat] + [h.s.opening],
                          unclear=unclear, budget=h.s.budget, patience=h.s.patience, also=heard.also,
                          note=(f"They asked for {heard.qty}; you only have two left today, so say you can sell "
                                f"them two (prices are per piece)." if heard.qty and heard.qty > 2 else ""))
            ai_line = said is not None
            store.add_ai_use(p["id"], today())          # usage stats only, not a limit
        said = said or line(stall, item, event, h, offer=out.offer if out else None, seed=sess["seed"], chat=chat)
        you_entry = {"who": "you", "text": you[:300], "move": kind}
        if heard.reading or heard.also:
            you_entry.update(reading=heard.reading, also=heard.also)
        chat = chat + [you_entry,
                       {"who": "them", "text": said, "ask": h.s.ask}]
        store.save_session(sid, p["id"], stall["id"], item["id"], sess["seed"], asdict(h.s), h.rng.getstate(), out,
                           chat=chat)
        return view(sid, stall, item, h, said, event, out, you, OLD_APP_LIVE_LEFT, ai_line)

    @app.post("/v1/haggle/{sid}/flag")
    def flag(sid: str, p: dict = Depends(player)):
        """"She misunderstood me": keep the player's last typed message, how it was read, and her reply, so the
        owner can review real misreads and add them to the tests."""
        limit(f"flag{p['id']}", 10)
        sess = store.session(sid, p["id"])
        if not sess:
            raise HTTPException(404, "No such haggle")
        chat = sess["chat"]
        for i in range(len(chat) - 1, 0, -1):
            you, them = chat[i - 1], chat[i]
            if you.get("who") == "you" and them.get("who") == "them":
                store.add_flag(p["id"], sid, {"you": you.get("text"), "read_as": you.get("move"),
                                              "reading": you.get("reading", ""), "also": you.get("also", ""),
                                              "reply": them.get("text"), "context": chat[max(0, i - 7):i - 1]})
                return {"thanks": True}
        raise HTTPException(400, "Nothing to report yet")

    @app.get("/download", response_class=HTMLResponse)
    def downloads():
        """Private test builds for people on the owner's Tailscale (the files live in server/var/downloads, outside
        git). Only .apk files in that folder are listed or served."""
        files = sorted(DOWNLOADS.glob("*.apk"), key=lambda f: f.stat().st_mtime, reverse=True) if DOWNLOADS.is_dir() else []
        rows = "".join(f"<li><a href='/download/{f.name}'>{f.name}</a> ({f.stat().st_size // 1_000_000} MB)</li>"
                       for f in files) or "<li>Nothing here yet.</li>"
        return ("<html><head><meta name='viewport' content='width=device-width,initial-scale=1'></head>"
                "<body style='font-family:sans-serif;max-width:560px;margin:40px auto;padding:0 16px'>"
                "<h2>Hawker Haggle</h2><p><a href='https://caspar5911.github.io/HawkerHaggle/' style='font-size:1.2em'>"
                "🎮 Play in your browser</a></p>"
                f"<h3>Android test builds</h3><ul style='line-height:2'>{rows}</ul>"
                "<p>Tap a file to download it, then open it to install.</p></body></html>")

    @app.get("/download/{name}")
    def download(name: str):
        if not re.fullmatch(r"[A-Za-z0-9._-]+\.apk", name) or not (DOWNLOADS / name).is_file():
            raise HTTPException(404, "No such file")
        return FileResponse(DOWNLOADS / name, media_type="application/vnd.android.package-archive", filename=name)

    # ------------------------------------------------------------------ accounts (for players without Tailscale)
    def bearer(authorization: str) -> str:
        return authorization.removeprefix("Bearer ").strip()

    def account_call(f):
        try:
            return f()
        except AccountError as e:
            raise HTTPException(e.code, e.message)

    @app.post("/ai/accounts/signup")
    def signup(body: Login, request: Request):
        limit("acct:" + client_ip(request), ACCOUNT_PER_MINUTE)
        return account_call(lambda: accounts.signup(body.username, body.password))

    @app.post("/ai/accounts/login")
    def account_login(body: Login, request: Request):
        limit("acct:" + client_ip(request), ACCOUNT_PER_MINUTE)
        return account_call(lambda: accounts.login(body.username, body.password, admin_allowed=admin_anywhere(request), owner=admin_ok(request)))

    @app.post("/ai/accounts/me")
    def account_me(request: Request, authorization: str = Header(default="")):
        out = account_call(lambda: accounts.me(bearer(authorization)))
        if out["admin"] and not admin_anywhere(request):
            raise HTTPException(401, "Please log in again.")
        return out

    @app.post("/ai/accounts/logout")
    def account_logout(authorization: str = Header(default="")):
        accounts.logout(bearer(authorization))
        return {"ok": True}

    @app.post("/ai/accounts/password")
    def account_password(body: NewPassword, request: Request, authorization: str = Header(default="")):
        limit("acct:" + client_ip(request), ACCOUNT_PER_MINUTE)
        row = accounts.who(bearer(authorization))
        if row is not None and row["role"] == "admin" and not admin_anywhere(request):
            raise HTTPException(401, "Please log in again.")
        account_call(lambda: accounts.change_password(bearer(authorization), body.old, body.new))
        return {"ok": True}

    # Game progress belongs to the account (any phone, Tailscale or not, that logs in sees the same progress).
    def saver(request: Request, authorization: str):
        row = accounts.who(bearer(authorization))
        if row is not None and row["role"] == "admin" and not admin_anywhere(request):
            row = None
        if row is None:
            raise HTTPException(401, "Please log in again.")
        limit(f"save:{row['id']}", SAVES_PER_MINUTE)
        return row

    @app.post("/ai/accounts/progress")
    def progress_get(request: Request, authorization: str = Header(default="")):
        row = saver(request, authorization)
        return account_call(lambda: accounts.progress(row))

    @app.post("/ai/accounts/progress/save")
    async def progress_save(request: Request, authorization: str = Header(default="")):
        row = saver(request, authorization)
        if int(request.headers.get("content-length") or 0) > SAVE_MAX + 1024:
            raise HTTPException(413, "That progress is too big to keep.")
        raw = await request.body()
        if len(raw) > SAVE_MAX + 1024:
            raise HTTPException(413, "That progress is too big to keep.")
        try:
            body = json.loads(raw)
            data, rev = body["data"], body["rev"]
            if not isinstance(data, str) or not isinstance(rev, int) or not isinstance(json.loads(data), dict):
                raise ValueError
        except (ValueError, KeyError, TypeError):
            raise HTTPException(400, "Bad progress.")
        return account_call(lambda: accounts.save_progress(row, data, rev))

    @app.post("/ai/accounts/progress/delete")
    def progress_delete(request: Request, authorization: str = Header(default="")):
        row = saver(request, authorization)
        return account_call(lambda: accounts.delete_progress(row))

    @app.post("/ai/accounts/board")
    def friends_board(request: Request, authorization: str = Header(default="")):
        row = saver(request, authorization)
        today = dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).date()     # the market's week: Singapore time
        return account_call(lambda: accounts.board(row, STALLS, today))

    # Live co-op: a mailbox between two logged-in phones (the host's phone runs the haggle and its AI).
    def coop_player(request: Request, authorization: str):
        row = accounts.who(bearer(authorization))
        if row is not None and row["role"] == "admin" and not admin_anywhere(request):
            row = None
        if row is None:
            raise HTTPException(401, "Log in (Settings > Account) to play together.")
        if row["status"] not in ("pending", "approved"):
            raise HTTPException(403, "This account can't play together.")
        limit(f"coop:{row['id']}", COOP_PER_MINUTE)
        return row

    def coop_call(f):
        try:
            return f()
        except CoopError as e:
            raise HTTPException(e.code, e.message)

    @app.post("/ai/coop/create")
    async def coop_create(request: Request, authorization: str = Header(default="")):
        row = coop_player(request, authorization)
        body = await _small_json(request)
        stall, item = str(body.get("stall", ""))[:20], str(body.get("item", ""))[:20]
        if stall not in STALLS or not any(i["id"] == item for i in STALLS[stall]["items"]):
            raise HTTPException(400, "No such stall or item.")
        return coop_call(lambda: rooms.create(row["id"], row["username"], stall, item))

    @app.post("/ai/coop/join")
    async def coop_join(request: Request, authorization: str = Header(default="")):
        row = coop_player(request, authorization)
        body = await _small_json(request)
        return coop_call(lambda: rooms.join(row["id"], row["username"], str(body.get("code", ""))[:10]))

    @app.post("/ai/coop/send")
    async def coop_send(request: Request, authorization: str = Header(default="")):
        row = coop_player(request, authorization)
        body = await _small_json(request)
        return coop_call(lambda: rooms.send(row["id"], str(body.get("code", ""))[:10], body.get("msg")))

    @app.post("/ai/coop/pull")
    async def coop_pull(request: Request, authorization: str = Header(default="")):
        row = coop_player(request, authorization)
        body = await _small_json(request)
        after = body.get("after", 0)
        return coop_call(lambda: rooms.pull(row["id"], str(body.get("code", ""))[:10],
                                            after if isinstance(after, int) else 0))

    @app.post("/ai/coop/leave")
    async def coop_leave(request: Request, authorization: str = Header(default="")):
        row = coop_player(request, authorization)
        body = await _small_json(request)
        return coop_call(lambda: rooms.leave(row["id"], str(body.get("code", ""))[:10]))

    async def _small_json(request: Request, max_bytes: int = 12 * 1024) -> dict:
        raw = bytearray()
        async for chunk in request.stream():
            if len(raw) + len(chunk) > max_bytes:
                raise HTTPException(413, "Too big.")
            raw.extend(chunk)
        try:
            body = json.loads(raw or b"{}")
        except (ValueError, RecursionError):
            raise HTTPException(400, "Bad request.")
        if not isinstance(body, dict):
            raise HTTPException(400, "Bad request.")
        return body

    def admin_only(request: Request, authorization: str) -> None:
        row = accounts.who(bearer(authorization))
        if not admin_anywhere(request) or row is None or row["role"] != "admin":
            raise HTTPException(403, "Admin only")

    @app.post("/ai/admin/players")
    def admin_players(request: Request, authorization: str = Header(default="")):
        admin_only(request, authorization)
        return {"players": accounts.list(), "ai_today": accounts.calls_today(),
                "default_password": bool(accounts.me(bearer(authorization))["default_password"])}

    @app.post("/ai/admin/stats")
    def admin_stats(request: Request, authorization: str = Header(default="")):
        admin_only(request, authorization)
        today = dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).date()
        return accounts.stats(STALLS, today)

    # ✨ legendary events: the admin posts them; every phone (and the web version) reads them, no login needed
    def market_today() -> dt.date:
        return dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).date()

    # ------------------------------------------------------------------ 🏆 arcade leaderboards
    def arcade_game(game: str) -> str:
        if game not in ("ceiling-punch", "hawker-rush", "shoo"):
            raise HTTPException(404, "Not Found")
        return game

    async def rush_call(fn, *args):
        try:
            return await asyncio.to_thread(fn, *args)
        except ShooRateLimit as exc:
            raise HTTPException(429, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(503, str(exc)) from exc

    def arcade_limit(game: str, kind: str, request: Request, budget: int) -> None:
        prefix = "shoo" if game == "shoo" else "arcade"
        limit(f"{prefix}-{kind}:" + client_ip(request), budget)

    @app.post("/ai/arcade/{game}/ticket")
    async def arcade_ticket(game: str, request: Request):
        """A new run's tower: a seed in a signed, one-use ticket (only runs started with one can be saved)."""
        arcade_game(game)
        arcade_limit(game, "ticket", request, ARCADE_TICKETS_PER_MINUTE)
        if game == "hawker-rush":
            body = await _small_json(request)
            return await rush_call(rush.ticket, body.get("mode"))
        if game == "shoo":
            body = await _small_json(request)
            return await rush_call(shoo.ticket, body.get("device"))
        return arcade.ticket()

    @app.post("/ai/arcade/shoo/daily")
    async def shoo_daily(request: Request):
        arcade_limit("shoo", "ticket", request, ARCADE_TICKETS_PER_MINUTE)
        body = await _small_json(request)
        return await rush_call(shoo.ticket, body.get("device"), "daily")

    @app.post("/ai/arcade/{game}/score")
    async def arcade_score(game: str, request: Request):
        """Save a run: it's replayed here from its taps, and only the floor the replay reaches counts."""
        arcade_game(game)
        arcade_limit(game, "score", request, ARCADE_SCORES_PER_MINUTE)
        if game == "hawker-rush":
            body = await _small_json(request, 128 * 1024)
            return await rush_call(rush.submit, body)
        if game == "shoo":
            # Up to 22,000 six-digit ticks, plus separators and the ticket.
            body = await _small_json(request, 176 * 1024)
            return await rush_call(shoo.submit, body)
        body = await _small_json(request, 64 * 1024)
        seed, floor, engine = body.get("seed"), body.get("floor"), body.get("engine")
        if not all(isinstance(v, int) and not isinstance(v, bool) for v in (seed, floor, engine)):
            raise HTTPException(400, "Bad request.")
        try:
            return arcade.submit(game, str(body.get("ticket", ""))[:200], seed, body.get("taps"), floor,
                                 body.get("name", ""), engine, market_today())
        except ValueError as e:
            raise HTTPException(400, str(e))

    @app.post("/ai/arcade/{game}/top")
    async def arcade_top(game: str, request: Request):
        arcade_game(game)
        arcade_limit(game, "top", request, ARCADE_TICKETS_PER_MINUTE)
        body = await _small_json(request)
        name = body.get("name", "")
        if game == "hawker-rush":
            return await rush_call(rush.top, body.get("mode"), name)
        if game == "shoo":
            return await rush_call(shoo.board, body)
        return arcade.board(game, market_today(), name[:20] if isinstance(name, str) else "")

    @app.post("/ai/arcade/hawker-rush/feedback")
    async def rush_feedback_event(request: Request):
        """💬 A player's rating of a shift, and an optional note (see rush_feedback.py)."""
        limit("rush-feedback", RUSH_STATS_PER_MINUTE)
        body = await _small_json(request, 2048)
        return await rush_call(rush_feedback.record, body, market_today())

    @app.post("/ai/arcade/hawker-rush/stats")
    async def rush_stats_event(request: Request):
        """📊 One anonymous play event (see rush_stats.py for exactly what's kept)."""
        limit("rush-stats", RUSH_STATS_PER_MINUTE)
        body = await _small_json(request, 1024)
        return await rush_call(rush_stats.record, body, market_today())

    # 🏪 Hawker Rush accounts: their own usernames and logins (nothing shared with Hawker Haggle's accounts)
    def rush_account_call(fn, *args):
        try:
            return fn(*args)
        except RushAccountError as exc:
            raise HTTPException(exc.code, exc.message) from exc

    @app.post("/ai/arcade/account/{what}")
    @app.post("/ai/arcade/hawker-rush/account/{what}")
    async def rush_account(what: str, request: Request, authorization: str = Header(default="")):
        body = await _small_json(request, 2 * 1024)
        token = bearer(authorization)
        if what in ("signup", "login", "password", "delete"):
            limit("rush-account", RUSH_ACCOUNT_PER_MINUTE)
        if what == "signup":
            return rush_account_call(rush_accounts.signup, body.get("username"), body.get("password"))
        if what == "login":
            return rush_account_call(rush_accounts.login, body.get("username"), body.get("password"))
        if what == "me":
            return rush_account_call(rush_accounts.me, token)
        if what == "logout":
            return rush_account_call(rush_accounts.logout, token)
        if what == "password":
            return rush_account_call(rush_accounts.change_password, token, body.get("old"), body.get("new"))
        if what == "delete":
            return rush_account_call(rush_accounts.delete, token, body.get("password"))
        raise HTTPException(404, "Not Found")

    @app.post("/ai/arcade/hawker-rush/social/{what}")
    async def rush_social_call(what: str, request: Request, authorization: str = Header(default="")):
        """👋 Friends, who's on, party invites and chat (friends only)."""
        if what not in SOCIAL_CALLS:
            raise HTTPException(404, "Not Found")
        token = bearer(authorization)
        limit("rush-social:" + token[:48], RUSH_SOCIAL_PER_MINUTE)
        body = await _small_json(request, 2 * 1024)
        if what == "poll" and type(body.get("v")) is int:
            # (a phone waiting for news: answered as soon as something reaches this player, or after a few seconds)
            try:
                me = await asyncio.to_thread(rush_social.account_id, token)
            except SocialError as exc:
                raise HTTPException(exc.code, exc.message) from exc
            deadline = time.monotonic() + SOCIAL_WAIT
            while rush_social.version(me) == body["v"] and time.monotonic() < deadline:
                await asyncio.sleep(0.2)
                if await request.is_disconnected():   # (the phone gave up on this one: no answer needed)
                    raise HTTPException(499, "Gone.")
        calls = {
            "poll": lambda: rush_social.poll(token, body.get("status"), body.get("after", 0)),
            "add": lambda: rush_social.add(token, body.get("name")),
            "accept": lambda: rush_social.accept(token, body.get("name")),
            "remove": lambda: rush_social.remove(token, body.get("name")),
            "block": lambda: rush_social.block(token, body.get("name")),
            "unblock": lambda: rush_social.unblock(token, body.get("name")),
            "say": lambda: rush_social.say(token, body.get("to"), body.get("text")),
            "invite": lambda: rush_social.invite(token, body.get("to"), body.get("code"), body.get("room")),
            "report": lambda: rush_social.report(token, body.get("name")),
        }
        try:
            return await asyncio.to_thread(calls[what])
        except SocialError as exc:
            raise HTTPException(exc.code, exc.message) from exc

    @app.post("/ai/arcade/hawker-rush/progress")
    async def rush_progress_load(authorization: str = Header(default="")):
        token = bearer(authorization)
        limit("rush-save:" + token[:48], RUSH_SAVES_PER_MINUTE)
        return rush_account_call(rush_accounts.load, token)

    @app.post("/ai/arcade/hawker-rush/progress/save")
    async def rush_progress_store(request: Request, authorization: str = Header(default="")):
        token = bearer(authorization)
        limit("rush-save:" + token[:48], RUSH_SAVES_PER_MINUTE)
        body = await _small_json(request, 66 * 1024)
        return rush_account_call(rush_accounts.save, token, body.get("data"), body.get("rev"))

    async def fit_token(authorization: str = Header(default="")) -> str:
        token = bearer(authorization)
        player = await asyncio.to_thread(rush_account_call, rush_accounts.who, token)
        limit("fit-save:" + str(player["id"]), RUSH_SAVES_PER_MINUTE)
        return token

    @app.post("/ai/arcade/will-it-fit/progress")
    async def fit_progress_load(token: str = Depends(fit_token)):
        return await asyncio.to_thread(rush_account_call, rush_accounts.load_fit, token)

    @app.post("/ai/arcade/will-it-fit/progress/save")
    async def fit_progress_store(request: Request, token: str = Depends(fit_token)):
        # A JSON string can escape one original byte as six wire bytes. Enforce the save's UTF-8
        # cap in save_fit after decoding this bounded envelope.
        body = await _small_json(request, 6 * FIT_SAVE_MAX + 1024)
        return await asyncio.to_thread(rush_account_call, rush_accounts.save_fit, token, body.get("data"), body.get("rev"))

    # 👑 the owner's Hawker Rush admin: only from the owner's own Tailscale login (to anyone else it doesn't exist)
    ADMIN_PAGE = (Path(__file__).with_name("rush_admin.html")).read_text()

    def owner_only(request: Request) -> None:
        if not admin_ok(request):
            raise HTTPException(404, "Not Found")

    @app.get("/ai/arcade/hawker-rush/admin")
    def rush_admin_page(request: Request):
        owner_only(request)
        return HTMLResponse(ADMIN_PAGE, headers={"Cache-Control": "no-store", "X-Robots-Tag": "noindex"})

    @app.post("/ai/arcade/hawker-rush/admin/{what}")
    async def rush_admin(what: str, request: Request):
        owner_only(request)
        body = await _small_json(request, 2 * 1024)
        if what == "overview":
            days = body.get("days", 30)
            platform = body.get("platform")
            if days not in (1, 7, 30, 90, 365) or platform not in (None, "web", "android", "ios", "steam", "desktop"):
                raise HTTPException(400, "Bad view.")
            return {"accounts": rush_accounts.list(), "stats": rush_stats.summary(days, market_today(), platform, mine=body.get("mine") is True),
                    "feedback": rush_feedback.summary(days, market_today(), platform, mine=body.get("mine") is True),
                    "boards": rush.admin_boards(), "reports": rush_social.reports(), "live": rush_rooms.live(),
                    "social": rush_social.counts()}
        if what == "dismiss":
            return rush_social.dismiss(body.get("id"))
        if what == "reset":
            return rush_account_call(rush_accounts.reset_password, body.get("username"))
        if what == "remove":
            return rush_account_call(rush_accounts.remove, body.get("username"))
        if what == "unlist":
            return await rush_call(rush.admin_unlist, body.get("mode"), body.get("period"), body.get("player"))
        raise HTTPException(404, "Not Found")

    @app.post("/ai/arcade/hawker-rush/room/{what}")
    async def rush_room(what: str, request: Request):
        """👫 Co-op rooms for Hawker Rush: create, join, send, pull (waits a few seconds for news), leave."""
        body = await _small_json(request, 16 * 1024)
        token = body.get("token") if isinstance(body.get("token"), str) else ""
        code = body.get("code", "")
        try:
            if what in ("create", "join"):
                limit("rush-room-new:" + client_ip(request), RUSH_ROOMS_PER_MINUTE)
                # (only the newest game into a party: everyone in it plays the same version. An older one is told to
                # update; once it's out of co-op it updates itself on its home page)
                level = body.get("party")
                if type(level) is not int or level < RUSH_PARTY_LEVEL:
                    raise RoomError(426, "Your Hawker Rush is out of date. Close and reopen it to update, then try again.")
                # (a signed-in player: the party knows their username, so the others can add them as a friend.
                # Only from their own login: nobody can claim someone else's)
                user = None
                if isinstance(body.get("account"), str):
                    try:
                        user = rush_accounts.who(body["account"])["username"]
                    except RushAccountError:
                        pass
                return (rush_rooms.create(body.get("name"), True, user, body.get("look")) if what == "create"
                        else rush_rooms.join(code, body.get("name"), True, user, body.get("look")))
            if what not in ("send", "pull", "leave", "replay"):
                raise HTTPException(404, "Not Found")
            limit("rush-room:" + token[:48], RUSH_ROOM_CALLS_PER_MINUTE)
            if what == "send":
                return rush_rooms.send(code, token, body.get("msg"), body.get("id"))
            if what == "pull":
                after = body.get("after", 0)
                return await rush_rooms.pull(code, token, after if type(after) is int else 0)
            if what == "replay":
                return rush_rooms.replay(code, token, body.get("after", 0))
            return rush_rooms.leave(code, token)
        except RoomError as exc:
            raise HTTPException(exc.code, exc.message) from exc

    WS_PATH = "/ai/arcade/hawker-rush/room/ws"
    WS_MAX = 16 * 1024   # (one message, like a send's body)
    WS_PING = 15         # seconds: something every so often, so proxies on the way keep the connection open

    @app.websocket(WS_PATH)
    async def rush_room_ws(ws: WebSocket):
        """👫 A co-op room over a WebSocket: the others' messages are pushed the moment they arrive, and this phone's
        go in without a round trip each. The same rules as send and pull (the HTTP middleware doesn't run for a
        WebSocket, so its checks are made here). A message is {"id": n, "msg": {...}}; each id is acknowledged."""
        if (from_public(ws) and WS_PATH not in PUBLIC_PATHS) or ws.headers.get("origin", "") not in RELAY_ORIGINS:
            await ws.close(code=4403)
            return
        q = ws.query_params
        code, token = q.get("code", ""), q.get("token", "")
        beats = q.get("hb") == "1"   # (a phone that sends heartbeats: it's here while they come; else while connected)
        after = int(q["after"]) if re.fullmatch(r"\d{1,9}", q.get("after", "")) else 0
        await ws.accept()
        sending = asyncio.Lock()

        async def say(data: dict) -> None:
            async with sending:
                await ws.send_text(json.dumps(data, separators=(",", ":")))

        async def bye(exc: RoomError) -> None:
            await say({"closed": exc.message, "status": exc.code})
            await ws.close(code=4404 if exc.code == 404 else 4403)

        try:
            room, seat = rush_rooms.member(code, token)
        except RoomError as exc:
            await bye(exc)
            return

        async def push() -> None:
            nonlocal after
            first = True
            told = None   # (the cooks as this phone was last told)
            while True:
                # (gone: the room closed, or this phone left it. A phone without heartbeats counts as here while connected)
                # (connecting counts as here: a phone coming back shows at once)
                room, seat = rush_rooms.member(code, token) if beats and not first else rush_rooms.heard(code, token)
                room["last"] = rush_rooms.clock()   # (an open connection keeps the room alive)
                news = rush_rooms.news(room, seat, after)
                info = rush_rooms.info(room)
                if news or first:
                    await say({"messages": news, "seq": room["seq"], "lastId": rush_rooms.last_id(room, token), **info})
                    if news:
                        after = news[-1]["seq"]
                    first = False
                    told = info
                    continue
                if info != told:   # (no messages, but the cooks changed: someone came back, or went away)
                    await say({"ping": 1, **info})
                    told = info
                event = room["event"]
                try:
                    # (woken by news, or right when a cook here turns away, or for the keep-alive ping)
                    await asyncio.wait_for(event.wait(), min(WS_PING, rush_rooms.until_change(room)))
                except asyncio.TimeoutError:
                    told = rush_rooms.info(room)
                    await say({"ping": 1, **told})

        async def hear() -> None:
            while True:
                text = await ws.receive_text()
                if len(text) > WS_MAX:
                    raise RoomError(413, "Too big.")
                try:
                    data = json.loads(text)
                except ValueError:
                    data = None
                if not isinstance(data, dict):
                    await say({"error": "Bad message.", "status": 400})
                    continue
                if data.get("ping") == 1 and "msg" not in data:   # (a heartbeat: this phone is here)
                    rush_rooms.heard(code, token)
                    continue
                mid = data.get("id")
                try:
                    limit("rush-room:" + token[:48], RUSH_ROOM_CALLS_PER_MINUTE)
                    rush_rooms.send(code, token, data.get("msg"), mid)
                    await say({"ack": mid})
                except HTTPException as exc:   # (too many: not passed on, and the phone is told so)
                    await say({"error": exc.detail, "status": exc.status_code, "nack": mid})
                except RoomError as exc:
                    rush_rooms.member(code, token)   # (no longer in the room: that ends it; anything else is just this message)
                    await say({"error": exc.message, "status": exc.code, "ack": mid})   # (refused: dropped, as a send)

        tasks = [asyncio.create_task(push()), asyncio.create_task(hear())]
        try:
            done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_EXCEPTION)
            for task in done:
                exc = task.exception()
                if isinstance(exc, RoomError):
                    try:
                        await bye(exc)
                    except (WebSocketDisconnect, RuntimeError):
                        pass
                elif exc and not isinstance(exc, WebSocketDisconnect):
                    raise exc
        except (WebSocketDisconnect, RuntimeError):
            pass
        finally:
            for task in tasks:
                task.cancel()

    @app.post("/ai/legendary")
    def legendary(request: Request):
        limit("legend:" + client_ip(request), RELAY_PER_MINUTE * (20 if from_public(request) else 1))
        return {"events": accounts.legend_events(market_today())}

    @app.post("/ai/admin/legend")
    def admin_legend(request: Request, authorization: str = Header(default="")):
        admin_only(request, authorization)
        return {"events": accounts.legend_events(market_today(), past_days=30)}

    @app.post("/ai/admin/legend/create")
    async def admin_legend_create(request: Request, authorization: str = Header(default="")):
        admin_only(request, authorization)
        try:
            body = await request.json()
        except ValueError:
            raise HTTPException(400, "Bad event.")
        return account_call(lambda: accounts.legend_create(body, STALLS, market_today()))

    @app.post("/ai/admin/legend/delete")
    async def admin_legend_delete(request: Request, authorization: str = Header(default="")):
        admin_only(request, authorization)   # before reading the body: nobody else learns anything
        try:
            body = EventId.model_validate(await request.json())
        except (ValueError, ValidationError):
            raise HTTPException(400, "Bad request.")
        return account_call(lambda: accounts.legend_delete(body.id))

    @app.post("/ai/admin/decide")
    def admin_decide(body: Decide, request: Request, authorization: str = Header(default="")):
        admin_only(request, authorization)
        return account_call(lambda: accounts.decide(body.id, body.action))

    @app.post("/ai/v1/chat/completions")
    async def relay(request: Request, authorization: str = Header(default="")):
        """The web version of the game talks to the AI through here, so the page and the AI share one address (a
        browser won't let a page call another site that doesn't allow it). Only chat completions, size-limited,
        rate-limited per player address, to the AI set in the server's .env. Tailscale users need nothing more;
        public players (the gateway) need an approved account and have daily allowances."""
        limit("relay:" + client_ip(request), RELAY_PER_MINUTE * (10 if from_public(request) else 1))
        if from_public(request):
            row = accounts.who(bearer(authorization))
            if row is None:
                raise HTTPException(401, "Log in (Settings > Account) so the stallholders can chat with AI.")
            if row["role"] == "admin" and not admin_anywhere(request):
                raise HTTPException(401, "Please log in again.")
            if row["status"] == "pending":
                raise HTTPException(403, "Your account is waiting for the admin to approve it.")
            if row["status"] != "approved":
                raise HTTPException(403, "Your account can't use the AI.")
            limit(f"relay-acct:{row['id']}", PUBLIC_AI_PER_MINUTE)
            if accounts.calls_today() >= PUBLIC_AI_DAY_CAP:
                raise HTTPException(429, "The market's AI is resting for today. Come back tomorrow!")
            account_call(lambda: accounts.use_ai(row, PUBLIC_AI_PER_DAY))
        if not ai.enabled:
            raise HTTPException(503, "No AI set on this server")
        body = await request.body()
        if len(body) > 64_000:
            raise HTTPException(413, "Too big")
        try:
            data = json.loads(body)
        except ValueError:
            raise HTTPException(400, "Bad JSON")
        if not isinstance(data, dict) or not isinstance(data.get("messages"), list):
            raise HTTPException(400, "Need messages")
        data["model"] = ai.model                    # always the server's model
        data["stream"] = False
        headers = {"Content-Type": "application/json"}
        if ai.api_key:
            headers["Authorization"] = f"Bearer {ai.api_key}"

        def call():
            return ai.http.post(f"{ai.base_url.rstrip('/')}/chat/completions", json=data, headers=headers, timeout=90)

        try:
            await asyncio.wait_for(relay_turns.acquire(), RELAY_WAIT)
        except asyncio.TimeoutError:
            raise HTTPException(503, "The market's AI is busy. Try again in a moment.")
        try:
            from starlette.concurrency import run_in_threadpool
            r = await run_in_threadpool(call)
        except Exception:                           # noqa: BLE001 - any network trouble is a 502 for the page
            raise HTTPException(502, "The AI didn't answer")
        finally:
            relay_turns.release()
        try:
            return JSONResponse(r.json(), status_code=r.status_code)
        except ValueError:
            raise HTTPException(502, "The AI sent something odd")

    @app.get("/play")
    def play_root():
        return RedirectResponse("/play/")

    if WEB.is_dir():
        app.mount("/play", StaticFiles(directory=str(WEB), html=True), name="play")

    @app.get("/delete", response_class=HTMLResponse)
    def delete_page():
        return ("<html><body style='font-family:sans-serif;max-width:560px;margin:40px auto;padding:0 16px'>"
                "<h2>Delete your Hawker Haggle data</h2><p>Open the app, go to Settings and tap "
                "<b>Delete my data</b>. Everything linked to your device (haggles, chats, stars, name and any 'she misunderstood "
                "me' reports) is removed at once. "
                "There is no account, email or other personal information to delete beyond that.</p></body></html>")

    return app


app = create_app() if os.environ.get("HH_SERVE") else None
