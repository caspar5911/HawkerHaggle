"""Hawker Rush co-op over a WebSocket: messages pushed the moment they arrive, the same rules as send and pull."""
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
import pytest

import hh.api as api
from hh.accounts import Accounts
from hh.ai import AI
from hh.api import create_app
from hh.arcade import Arcade
from hh.store import Store

ROOM = "/ai/arcade/hawker-rush/room/"
WS = ROOM + "ws"
ORIGIN = {"Origin": "https://caspar5911.github.io"}
SPEC = {"day": 3, "seed": "coop-ws", "mode": "day", "upgrades": {}, "players": 2, "rules": 11, "stall": "kopitiam"}


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(Store(":memory:"), AI(base_url=""), Accounts(tmp_path / "accounts.db"),
                               arcade=Arcade(tmp_path / "arcade.db", secret=b"k" * 32), gate=True)) as c:
        yield c


def call(client, what, body, status=200):
    if what in ("create", "join") and "party" not in body:
        body = {**body, "party": 2}   # (today's game; an older one is turned away)
    r = client.post(ROOM + what, json=body, headers=ORIGIN)
    assert r.status_code == status, r.text
    return r.json()


def room(client):
    host = call(client, "create", {"name": "Mei"})
    guest = call(client, "join", {"code": host["code"], "name": "Bo"})
    return host, guest


def until(ws, key):
    """The next message with `key` (skipping keep-alive pings)."""
    for _ in range(20):
        m = ws.receive_json()
        if key in m:
            return m
    raise AssertionError(f"no {key}")


def test_friends_hear_each_other_at_once_both_ways(client):
    host, guest = room(client)
    with client.websocket_connect(f"{WS}?code={host['code']}&token={guest['token']}", headers=ORIGIN) as ws:
        first = until(ws, "messages")
        assert first["state"] == "lobby" and [p["name"] for p in first["players"]] == ["Mei", "Bo"]
        # the host starts (over HTTP): pushed to the friend
        call(client, "send", {"code": host["code"], "token": host["token"], "msg": {"t": "start", "spec": SPEC}})
        news = until(ws, "messages")
        assert [m["t"] for m in news["messages"]] == ["start"] and news["state"] == "playing"
        # the friend taps (over the WebSocket): acknowledged, and the host hears it once, even when it's sent twice
        tap = {"t": "act", "kind": "base", "a": "cup", "b": 4}
        ws.send_json({"id": 1, "msg": tap})
        assert until(ws, "ack") == {"ack": 1}
        ws.send_json({"id": 1, "msg": tap})   # (resent after a dropped connection: already here)
        assert until(ws, "ack") == {"ack": 1}
        heard = call(client, "pull", {"code": host["code"], "token": host["token"], "after": 2})
        assert [(m["t"], m.get("a"), m["from"]) for m in heard["messages"]] == [("act", "cup", 1)]
        # never its own messages; frames from the host arrive pushed
        call(client, "send", {"code": host["code"], "token": host["token"],
                              "msg": {"t": "frames", "upTo": 31, "actions": [[30, "base", "cup", 4, 1]]}})
        frames = until(ws, "messages")
        assert [m["t"] for m in frames["messages"]] == ["frames"]


def test_after_picks_up_where_the_phone_left_off(client):
    host, guest = room(client)
    call(client, "send", {"code": host["code"], "token": host["token"], "msg": {"t": "start", "spec": SPEC}})
    seq = call(client, "send", {"code": host["code"], "token": host["token"], "msg": {"t": "frames", "upTo": 10, "actions": []}})["seq"]
    call(client, "send", {"code": host["code"], "token": host["token"], "msg": {"t": "frames", "upTo": 20, "actions": []}})
    with client.websocket_connect(f"{WS}?code={host['code']}&token={guest['token']}&after={seq}", headers=ORIGIN) as ws:
        assert [m["upTo"] for m in until(ws, "messages")["messages"]] == [20]
    # (no `after`, mid-shift: the setup and every frame so far, like a pull)
    with client.websocket_connect(f"{WS}?code={host['code']}&token={guest['token']}", headers=ORIGIN) as ws:
        assert [m["t"] for m in until(ws, "messages")["messages"]] == ["start", "frames", "frames"]


def test_http_sends_with_ids_are_passed_on_once(client):
    host, guest = room(client)
    tap = {"t": "act", "kind": "add", "a": "kopi", "b": 0}
    first = call(client, "send", {"code": host["code"], "token": guest["token"], "id": 7, "msg": tap})
    again = call(client, "send", {"code": host["code"], "token": guest["token"], "id": 7, "msg": tap})
    assert again == {"seq": first["seq"], "duplicate": True}
    call(client, "send", {"code": host["code"], "token": guest["token"], "id": 8, "msg": tap})
    acts = [m for m in call(client, "pull", {"code": host["code"], "token": host["token"], "after": 0})["messages"] if m["t"] == "act"]
    assert len(acts) == 2
    call(client, "send", {"code": host["code"], "token": guest["token"], "id": "x", "msg": tap}, 400)
    # (no id: as before)
    call(client, "send", {"code": host["code"], "token": guest["token"], "msg": tap})


def test_refused_strangers_and_closed_rooms(client):
    host, guest = room(client)
    # another website: no
    with pytest.raises(WebSocketDisconnect) as exc:
        with client.websocket_connect(f"{WS}?code={host['code']}&token={guest['token']}", headers={"Origin": "https://evil.example"}) as ws:
            ws.receive_json()
    assert exc.value.code == 4403
    # not in the room
    with client.websocket_connect(f"{WS}?code={host['code']}&token={'x' * 24}", headers=ORIGIN) as ws:
        assert until(ws, "closed")["status"] == 403
    # the host leaves: the friend leads now (told at once); then the friend leaves too: the party is closed, and the
    # friend's connection is told so
    with client.websocket_connect(f"{WS}?code={host['code']}&token={guest['token']}", headers=ORIGIN) as ws:
        until(ws, "messages")
        call(client, "leave", {"code": host["code"], "token": host["token"]})
        assert until(ws, "messages")["host"] == guest["seat"]
        call(client, "leave", {"code": host["code"], "token": guest["token"]})
        assert until(ws, "closed")["status"] in (403, 404)


def test_bad_big_and_too_many_messages(client, monkeypatch):
    host, guest = room(client)
    with client.websocket_connect(f"{WS}?code={host['code']}&token={guest['token']}", headers=ORIGIN) as ws:
        until(ws, "messages")
        ws.send_text("not json")
        assert until(ws, "error")["status"] == 400
        ws.send_json({"id": 1, "msg": {"t": "start", "spec": SPEC}})   # (a friend can't start the shift)
        assert until(ws, "error") == {"error": "Only the host can do that.", "status": 403, "ack": 1}
        ws.send_json({"id": 2, "msg": {"t": "emote", "e": "nice"}})   # (and it's still in the room)
        assert until(ws, "ack") == {"ack": 2}
    # (that refusal is about this message only: the phone is still in the room)
    with client.websocket_connect(f"{WS}?code={host['code']}&token={guest['token']}", headers=ORIGIN) as ws:
        until(ws, "messages")
        ws.send_text("x" * (17 * 1024))
        assert until(ws, "closed")["status"] == 413
    monkeypatch.setattr(api, "RUSH_ROOM_CALLS_PER_MINUTE", 3)
    with client.websocket_connect(f"{WS}?code={host['code']}&token={guest['token']}", headers=ORIGIN) as ws:
        until(ws, "messages")
        replies = []
        for i in range(5):
            ws.send_json({"id": 100 + i, "msg": {"t": "emote", "e": "nice"}})
            replies.append(ws.receive_json())
        assert sum("nack" in r for r in replies) >= 2   # (too many: not passed on, and the phone is told)


def test_a_phone_coming_back_goes_on_from_its_last_message_id(client):
    host, guest = room(client)
    tap = {"t": "act", "kind": "base", "a": "cup", "b": 4}
    for i in (1, 2, 3):
        call(client, "send", {"code": host["code"], "token": guest["token"], "id": i, "msg": tap})
    # (the friend's page reloads: it asks where it was, then its next message gets through)
    back = call(client, "replay", {"code": host["code"], "token": guest["token"], "after": 2**31 - 1})
    assert back["lastId"] == 3 and back["seat"] == 1 and back["messages"] == []
    assert call(client, "pull", {"code": host["code"], "token": guest["token"], "after": 0})["lastId"] == 3
    with client.websocket_connect(f"{WS}?code={host['code']}&token={guest['token']}", headers=ORIGIN) as ws:
        assert until(ws, "seq")["lastId"] == 3
        ws.send_json({"id": back["lastId"] + 1, "msg": tap})
        assert until(ws, "ack") == {"ack": 4}
    acts = [m for m in call(client, "pull", {"code": host["code"], "token": host["token"], "after": 0})["messages"] if m["t"] == "act"]
    assert len(acts) == 4


def test_replay_is_the_shift_from_its_start_for_a_late_joiner_or_a_reloaded_host(client, monkeypatch):
    import hh.rush_rooms as rooms
    host, guest = room(client)
    call(client, "send", {"code": host["code"], "token": host["token"], "msg": {"t": "day", "day": 2}})   # (before the shift)
    assert call(client, "replay", {"code": host["code"], "token": guest["token"]})["messages"] == []    # (no shift on)
    call(client, "send", {"code": host["code"], "token": host["token"], "msg": {"t": "start", "spec": SPEC}})
    for k in range(5):
        call(client, "send", {"code": host["code"], "token": host["token"], "msg": {"t": "frames", "upTo": 10 * (k + 1), "actions": []}})
    call(client, "send", {"code": host["code"], "token": guest["token"], "msg": {"t": "act", "kind": "base", "a": "cup", "b": 4}})
    # every message since the start, from everyone, the host's own frames too
    whole = call(client, "replay", {"code": host["code"], "token": host["token"]})
    assert [m["t"] for m in whole["messages"]] == ["start"] + ["frames"] * 5 + ["act"] and not whole["more"]
    # a page at a time
    monkeypatch.setattr(rooms, "MAX_REPLAY", 4)
    first = call(client, "replay", {"code": host["code"], "token": guest["token"]})
    rest = call(client, "replay", {"code": host["code"], "token": guest["token"], "after": first["messages"][-1]["seq"]})
    assert first["more"] and not rest["more"] and [m["seq"] for m in first["messages"] + rest["messages"]] == [m["seq"] for m in whole["messages"]]
    # strangers: no
    call(client, "replay", {"code": host["code"], "token": "x" * 24}, 403)


def test_the_leader_leaving_passes_the_lead_and_the_shift_goes_on(client):
    host = call(client, "create", {"name": "Mei"})
    cy = call(client, "join", {"code": host["code"], "name": "Cy"})
    bo = call(client, "join", {"code": host["code"], "name": "Bo"})
    assert host["host"] == 0
    call(client, "send", {"code": host["code"], "token": host["token"], "msg": {"t": "start", "spec": SPEC}})
    call(client, "leave", {"code": host["code"], "token": host["token"]})
    news = call(client, "pull", {"code": host["code"], "token": bo["token"], "after": 0})
    # Cy leads now (the next cook) and the shift goes on, on Cy's phone; the party goes on
    assert news["host"] == cy["seat"] == 1 and news["state"] == "playing"
    lead = [m for m in news["messages"] if m["t"] == "lead"]
    assert lead == [{"seq": lead[0]["seq"], "from": -1, "t": "lead", "seat": 1, "why": "left"}]
    assert [p["name"] for p in news["players"]] == ["Cy", "Bo"]
    # the new leader sends the frames now; the others can't, and the leader can't send a friend's tap
    call(client, "send", {"code": host["code"], "token": cy["token"], "msg": {"t": "frames", "upTo": 9, "actions": []}})
    call(client, "send", {"code": host["code"], "token": bo["token"], "msg": {"t": "frames", "upTo": 9, "actions": []}}, 403)
    call(client, "send", {"code": host["code"], "token": cy["token"], "msg": {"t": "start", "spec": SPEC}})
    call(client, "send", {"code": host["code"], "token": bo["token"], "msg": {"t": "start", "spec": SPEC}}, 403)
    call(client, "send", {"code": host["code"], "token": cy["token"], "msg": {"t": "act", "kind": "base", "a": "cup", "b": -1}}, 400)
    call(client, "send", {"code": host["code"], "token": bo["token"], "msg": {"t": "act", "kind": "base", "a": "cup", "b": -1}})
    # someone else leaving: the lead stays
    call(client, "leave", {"code": host["code"], "token": bo["token"]})
    assert call(client, "pull", {"code": host["code"], "token": cy["token"], "after": 0})["host"] == 1


def test_an_older_game_is_told_to_update(client):
    for body in ({"name": "Old"}, {"name": "Old", "party": True}, {"name": "Old", "party": 1}):
        r = client.post(ROOM + "create", json=body, headers=ORIGIN)
        assert r.status_code == 426 and "out of date" in r.json()["detail"]
    host = call(client, "create", {"name": "Mei"})
    r = client.post(ROOM + "join", json={"code": host["code"], "name": "Old"}, headers=ORIGIN)
    assert r.status_code == 426 and "out of date" in r.json()["detail"]


def test_with_nobody_to_take_the_lead_the_party_closes(client):
    host = call(client, "create", {"name": "Mei"})
    call(client, "leave", {"code": host["code"], "token": host["token"]})
    call(client, "pull", {"code": host["code"], "token": host["token"], "after": 0}, 404)


def test_the_leader_quitting_the_shift_hands_it_on_or_ends_it(client):
    host = call(client, "create", {"name": "Mei"})
    bo = call(client, "join", {"code": host["code"], "name": "Bo"})
    call(client, "send", {"code": host["code"], "token": host["token"], "msg": {"t": "start", "spec": SPEC}})
    call(client, "send", {"code": host["code"], "token": bo["token"], "msg": {"t": "handover"}}, 403)
    call(client, "send", {"code": host["code"], "token": host["token"], "msg": {"t": "handover"}})
    news = call(client, "pull", {"code": host["code"], "token": bo["token"], "after": 0})
    assert news["host"] == 1 and news["state"] == "playing" and news["messages"][-2]["t"] == "lead"
    # a leader handing it on with nobody else in the party: it ends
    solo = call(client, "create", {"name": "Solo"})
    call(client, "send", {"code": solo["code"], "token": solo["token"], "msg": {"t": "start", "spec": SPEC}})
    call(client, "send", {"code": solo["code"], "token": solo["token"], "msg": {"t": "handover"}})
    news = call(client, "pull", {"code": solo["code"], "token": solo["token"], "after": 0})
    assert news["state"] == "lobby" and news["host"] == 0   # (its own "lobby" isn't sent back to it)


def test_joining_between_shifts_never_replays_the_last_shift(client):
    host = call(client, "create", {"name": "Mei"})
    bo = call(client, "join", {"code": host["code"], "name": "Bo"})
    for msg in ({"t": "day", "day": 2, "stall": "kopitiam"}, {"t": "start", "spec": SPEC},
                {"t": "frames", "upTo": 30, "actions": []}, {"t": "over"}, {"t": "day", "day": 3, "stall": "caifan"}):
        call(client, "send", {"code": host["code"], "token": host["token"], "msg": msg})
    # Bo leaves and joins again (a new seat): only the day Mei has picked, nothing of the finished shift
    call(client, "leave", {"code": host["code"], "token": bo["token"]})
    again = call(client, "join", {"code": host["code"], "name": "Bo"})
    news = call(client, "pull", {"code": host["code"], "token": again["token"], "after": 0})
    assert [(m["t"], m.get("day")) for m in news["messages"]] == [("day", 3), ("roster", None)]   # (its own arrival)
    with client.websocket_connect(f"{WS}?code={host['code']}&token={again['token']}&after=0", headers=ORIGIN) as ws:
        first = ws.receive_json()
        assert not {"start", "frames", "over"} & {m["t"] for m in first["messages"]}
