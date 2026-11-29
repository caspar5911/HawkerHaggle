"""Hawker Rush co-op rooms: a fast in-memory mailbox between friends' phones."""
import asyncio
import threading
import time

from fastapi.testclient import TestClient
import pytest

from hh.accounts import Accounts
from hh.ai import AI
from hh.api import create_app
from hh.arcade import Arcade
from hh.rush_rooms import RoomError, RushRooms, ROOM_IDLE
from hh.store import Store

ROOM = "/ai/arcade/hawker-rush/room/"
ORIGIN = {"Origin": "https://caspar5911.github.io"}
SPEC = {"day": 6, "seed": "coop-abc123", "mode": "day", "upgrades": {"fan": 1}, "players": 2, "rules": 12, "stall": "laksa"}  # (rules and stall: passed on, so friends play the same shift)


@pytest.fixture
def client(tmp_path):
    arcade = Arcade(tmp_path / "arcade.db", secret=b"k" * 32)
    # (one event loop for every request, like the real server: long-polls wake on news from other requests)
    with TestClient(create_app(Store(":memory:"), AI(base_url=""), Accounts(tmp_path / "accounts.db"),
                               arcade=arcade, gate=True)) as c:
        yield c


def call(client, what, body, status=200):
    if what in ("create", "join") and "party" not in body:
        body = {**body, "party": 2}   # (today's game; an older one is turned away)
    r = client.post(ROOM + what, json=body, headers=ORIGIN)
    assert r.status_code == status, r.text
    return r.json()


def test_friends_share_a_stall_through_the_public_gateway(client):
    host = call(client, "create", {"name": "Mei"})
    assert host["seat"] == 0 and len(host["code"]) == 5 and host["state"] == "lobby"
    guest = call(client, "join", {"code": host["code"].lower(), "name": "  Ah  Boy!! "})
    assert guest["seat"] == 1 and [p["name"] for p in guest["players"]] == ["Mei", "Ah Boy"]
    # the host hears the new friend
    news = call(client, "pull", {"code": host["code"], "token": host["token"], "after": 0})
    assert [m["t"] for m in news["messages"]] == ["roster"] and len(news["players"]) == 2
    # the host starts; the friend taps; the host plays it and sends frames
    call(client, "send", {"code": host["code"], "token": host["token"], "msg": {"t": "start", "spec": SPEC}})
    call(client, "send", {"code": host["code"], "token": guest["token"], "msg": {"t": "act", "kind": "base", "a": "cup", "b": -1}})
    heard = call(client, "pull", {"code": host["code"], "token": host["token"], "after": news["seq"]})
    assert [m for m in heard["messages"]] == [{"seq": 3, "from": 1, "t": "act", "kind": "base", "a": "cup", "b": -1}]
    call(client, "send", {"code": host["code"], "token": host["token"],
                          "msg": {"t": "frames", "upTo": 40, "actions": [[31, "base", "cup", -1, 1]]}})
    seen = call(client, "pull", {"code": host["code"], "token": guest["token"], "after": 0})
    assert [m["t"] for m in seen["messages"]] == ["start", "frames"]   # (never its own messages)
    assert seen["messages"][0]["spec"] == SPEC and seen["state"] == "playing"
    r = client.post(ROOM + "pull", json={"code": host["code"], "token": guest["token"]}, headers=ORIGIN)
    assert r.headers["access-control-allow-origin"] == ORIGIN["Origin"]


def test_names_seats_and_codes(client):
    assert call(client, "create", {"name": "x"}, 400)["detail"].startswith("Choose a name")
    host = call(client, "create", {"name": "Mei"})
    for name in ["Bo", "Cy", "Di"]:
        call(client, "join", {"code": host["code"], "name": name})
    assert "four cooks" in call(client, "join", {"code": host["code"], "name": "Ed"}, 409)["detail"]
    call(client, "join", {"code": "ZZZZZ", "name": "Ed"}, 404)
    call(client, "pull", {"code": host["code"], "token": "not-a-real-token-at-all"}, 403)
    call(client, "pull", {"code": host["code"], "token": None}, 403)
    call(client, "nothing", {}, 404)


@pytest.mark.parametrize("msg,status", [
    ({"t": "start", "spec": SPEC}, 403), ({"t": "frames", "upTo": 1, "actions": []}, 403), ({"t": "pause"}, 403),
    ({"t": "act", "kind": "launch", "a": "cup"}, 400), ({"t": "act", "kind": "add", "a": "<b>"}, 400),
    ({"t": "act", "kind": "serve", "a": 0, "b": 99}, 400), ({"t": "act", "kind": "add", "a": {"x": 1}}, 400),
    ({"t": "emote", "e": "rude words"}, 400), ({"t": "say", "text": "hi"}, 400), ("act", 400), ({"t": "act", "kind": "add", "a": "x" * 5000}, 413),
])
def test_friends_can_only_send_moves_and_cheers(client, msg, status):
    host = call(client, "create", {"name": "Mei"})
    guest = call(client, "join", {"code": host["code"], "name": "Bo"})
    call(client, "send", {"code": host["code"], "token": guest["token"], "msg": msg}, status)
    call(client, "send", {"code": host["code"], "token": guest["token"], "msg": {"t": "emote", "e": "help"}})


@pytest.mark.parametrize("msg", [
    {"t": "start", "spec": {**SPEC, "players": 5}}, {"t": "start", "spec": {**SPEC, "mode": "speed"}},
    {"t": "start", "spec": {**SPEC, "seed": "bad seed!"}}, {"t": "start", "spec": {**SPEC, "upgrades": {"fan": 99}}},
    {"t": "start", "spec": {**SPEC, "rules": "5"}}, {"t": "start", "spec": {**SPEC, "rules": 0}},
    {"t": "start", "spec": {**SPEC, "stall": "ban mian!"}}, {"t": "start", "spec": {**SPEC, "stall": 3}},
    {"t": "day", "day": 2, "stall": "x" * 30}, {"t": "day", "day": 2, "stall": ["kopitiam"]},
    {"t": "frames", "upTo": 10, "actions": [[11, "base", "cup", -1, 0]]},
    {"t": "frames", "upTo": 10, "actions": [[5, "base", "cup", -1, 0], [4, "add", "kopi", -1, 0]]},
    {"t": "frames", "upTo": 10, "actions": [[5, "base", "cup", -1, 7]]}, {"t": "frames", "upTo": -1},
    {"t": "act", "kind": "base", "a": "cup"},   # (the host plays its own taps; only friends send moves)
])
def test_host_messages_are_checked(client, msg):
    host = call(client, "create", {"name": "Mei"})
    call(client, "send", {"code": host["code"], "token": host["token"], "msg": msg}, 400)


def test_pull_wakes_as_soon_as_there_is_news(client):
    host = call(client, "create", {"name": "Mei"})
    guest = call(client, "join", {"code": host["code"], "name": "Bo"})
    got = {}

    def wait():
        start = time.monotonic()
        got["body"] = call(client, "pull", {"code": host["code"], "token": guest["token"], "after": 1})
        got["took"] = time.monotonic() - start

    t = threading.Thread(target=wait)
    t.start()
    time.sleep(.3)
    call(client, "send", {"code": host["code"], "token": host["token"], "msg": {"t": "day", "day": 4, "stall": "drinks"}})
    t.join(5)
    assert got["body"]["messages"][0]["day"] == 4 and got["body"]["messages"][0]["stall"] == "drinks" and got["took"] < 2


def test_friends_can_leave_and_the_last_one_out_closes_the_party(client):
    host = call(client, "create", {"name": "Mei"})
    guest = call(client, "join", {"code": host["code"], "name": "Bo"})
    friend = call(client, "join", {"code": host["code"], "name": "Cy"})
    call(client, "leave", {"code": host["code"], "token": friend["token"]})
    assert [p["name"] for p in call(client, "pull", {"code": host["code"], "token": guest["token"]})["players"]] == ["Mei", "Bo"]
    # (the leader leaving passes the lead: the party goes on with Bo; Bo leaving last closes it)
    call(client, "leave", {"code": host["code"], "token": host["token"]})
    assert call(client, "pull", {"code": host["code"], "token": guest["token"]})["host"] == guest["seat"]
    call(client, "leave", {"code": host["code"], "token": guest["token"]})
    assert call(client, "pull", {"code": host["code"], "token": guest["token"]}, 404)["detail"] == "The stall has closed."


def test_joining_mid_shift_catches_up_and_idle_rooms_close():
    clock = [1000.0]
    rooms = RushRooms(clock=lambda: clock[0])

    async def play():
        host = rooms.create("Mei")
        rooms.send(host["code"], host["token"], {"t": "day", "day": 3})
        rooms.send(host["code"], host["token"], {"t": "start", "spec": SPEC})
        rooms.send(host["code"], host["token"], {"t": "frames", "upTo": 30, "actions": []})
        late = rooms.join(host["code"], "Bo")
        news = await rooms.pull(host["code"], late["token"], 0)
        assert [m["t"] for m in news["messages"]] == ["start", "frames", "roster"]
        clock[0] += ROOM_IDLE + 1
        with pytest.raises(RoomError):
            await rooms.pull(host["code"], late["token"], 0)

    asyncio.run(play())


def test_a_quiet_phone_shows_away_and_a_gone_leader_passes_the_lead():
    now = [1000.0]
    rooms = RushRooms(clock=lambda: now[0])
    mei = rooms.create("Mei", True)
    bo = rooms.join(mei["code"], "Bo", True)
    cy = rooms.join(mei["code"], "Cy", True)
    code = mei["code"]

    def beat(seconds):   # (Bo's and Cy's phones heard every 5 s; Mei's not at all)
        for _ in range(seconds // 5):
            now[0] += 5
            rooms.heard(code, bo["token"])
            rooms.heard(code, cy["token"])

    # between shifts: 25 s on, Mei shows as away, still leading; after a minute the lead passes to Bo
    beat(25)
    room, _ = rooms.member(code, bo["token"])
    info = rooms.info(room)
    assert [p.get("away", False) for p in info["players"]] == [True, False, False] and info["host"] == 0
    beat(40)
    assert room["host"] == 1 and room["state"] == "lobby"
    assert [p["name"] for p in rooms.info(room)["players"]] == ["Mei", "Bo", "Cy"]   # (Mei keeps her seat)
    # Mei comes back: here again, a cook now; she can't send the leader's messages
    rooms.heard(code, mei["token"])
    assert not rooms.info(room)["players"][0].get("away") and room["host"] == 1
    with pytest.raises(RoomError):
        rooms.send(code, mei["token"], {"t": "frames", "upTo": 5, "actions": []})
    # in a shift, Bo's phone going quiet: after 12 s the next cook here (Mei, back) takes the shift over; it goes on
    rooms.send(code, bo["token"], {"t": "start", "spec": SPEC})
    for _ in range(3):
        now[0] += 5
        rooms.heard(code, cy["token"])
        rooms.heard(code, mei["token"])
    assert room["host"] == 0 and room["state"] == "playing"
    lead = [m for m in room["log"] if m["t"] == "lead"][-1]
    assert (lead["seat"], lead["why"]) == (0, "away")


def test_the_lead_never_passes_to_someone_away_or_to_an_older_game():
    now = [0.0]
    rooms = RushRooms(clock=lambda: now[0])
    mei = rooms.create("Mei", True)
    old = rooms.join(mei["code"], "Old")            # (an older game: never leads)
    bo = rooms.join(mei["code"], "Bo", True)
    now[0] += 61
    rooms.heard(mei["code"], old["token"])          # (Bo is away too: nobody here to take the lead)
    room, _ = rooms.member(mei["code"], old["token"])
    assert room["host"] == 0
    rooms.heard(mei["code"], bo["token"])           # (Bo is back: he takes it)
    assert room["host"] == 2


def test_parties_are_kept_through_a_restart(tmp_path):
    import os
    path = tmp_path / "rooms.json"
    wall = [1_000_000.0]
    rooms = RushRooms(save_to=path, wall=lambda: wall[0])
    mei = rooms.create("Mei", True)
    bo = rooms.join(mei["code"], "Bo", True)
    rooms.send(mei["code"], mei["token"], {"t": "start", "spec": SPEC}, 1)
    rooms.send(mei["code"], mei["token"], {"t": "frames", "upTo": 30, "actions": [[5, "base", "cup", -1, 1]]}, 2)
    rooms.save(clean=True)   # (the server stopping)
    assert oct(os.stat(path).st_mode & 0o777) == "0o600"
    # a new server: same party, same seats and tokens, the shift goes on; message ids carry on (no repeats)
    again = RushRooms(save_to=path, wall=lambda: wall[0] + 5)
    room, seat = again.member(mei["code"], bo["token"])
    assert seat == 1 and room["state"] == "playing" and room["host"] == 0
    assert again.send(mei["code"], mei["token"], {"t": "frames", "upTo": 30, "actions": []}, 2)["duplicate"] is True
    assert [m["t"] for m in again.replay(mei["code"], bo["token"])["messages"]] == ["start", "frames"]
    assert not any(p.get("away") for p in again.info(room)["players"])   # (the downtime doesn't count)
    # the restored copy is now an "along the way" one: if this run died, the shift would end but the party stay
    # (and numbers its messages well past any a phone may have heard after the copy was taken)
    heard_by_bo = room["seq"] + 40
    third = RushRooms(save_to=path, wall=lambda: wall[0] + 10)
    room, _ = third.member(mei["code"], mei["token"])
    assert room["state"] == "lobby" and room["log"][-1]["t"] == "lobby" and room["log"][-1]["why"] == "restart"
    assert [m["t"] for m in third.news(room, 1, heard_by_bo)] == ["lobby"]
    # a copy older than an idle party lasts is forgotten
    fourth = RushRooms(save_to=path, wall=lambda: wall[0] + 3600)
    assert fourth.rooms == {}


def test_no_file_no_saving(tmp_path):
    rooms = RushRooms()
    rooms.create("Mei", True)
    rooms.save(clean=True)
    assert list(tmp_path.iterdir()) == []


def test_a_broken_copy_is_ignored(tmp_path):
    path = tmp_path / "rooms.json"
    path.write_text("{not json")
    assert RushRooms(save_to=path).rooms == {}
    path.write_text('{"saved_at": 1e18, "clean": true, "rooms": [{"code": "X"}]}')
    assert RushRooms(save_to=path).rooms == {}


def test_coming_back_wakes_the_party_and_the_next_away_is_timed():
    now = [0.0]
    rooms = RushRooms(clock=lambda: now[0])
    mei = rooms.create("Mei", True)
    bo = rooms.join(mei["code"], "Bo", True)
    room, _ = rooms.member(mei["code"], mei["token"])
    now[0] += 5
    rooms.heard(mei["code"], mei["token"])
    assert abs(rooms.until_change(room) - 15.2) < 1e-6      # (Bo, heard 5 s ago, turns away in 15 s)
    now[0] += 25
    event = room["event"]
    rooms.heard(mei["code"], bo["token"])                     # (Bo was away: back)
    assert event.is_set()
    event = room["event"]
    rooms.heard(mei["code"], bo["token"])                     # (just here: nothing to tell)
    assert not event.is_set()
