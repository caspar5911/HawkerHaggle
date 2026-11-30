"""📊 Anonymous Hawker Rush play stats: strictly checked, capped, no names or addresses kept."""
import datetime as dt
import sqlite3

from fastapi.testclient import TestClient
import pytest

from hh.accounts import Accounts
from hh.ai import AI
from hh.api import create_app
from hh.arcade import Arcade
from hh.rush_stats import RushStats
from hh.store import Store

URL = "/ai/arcade/hawker-rush/stats"
ORIGIN = {"Origin": "https://caspar5911.github.io"}
PHONE = "aZ09_-aZ09_-aZ09_-xy"
SHIFT = {"id": PHONE, "event": "shift", "mode": "day", "level": 11, "stars": 2, "served": 18, "lost": 3,
         "seconds": 121, "quit": False, "players": 1, "theme": "sakura", "build": 150}
TODAY = dt.date(2026, 11, 28)


@pytest.fixture
def arcade(tmp_path):
    return Arcade(tmp_path / "arcade.db", secret=b"k" * 32)


@pytest.fixture
def client(arcade, tmp_path):
    with TestClient(create_app(Store(":memory:"), AI(base_url=""), Accounts(tmp_path / "accounts.db"),
                               arcade=arcade, gate=True)) as c:
        yield c


def rows(arcade):
    with sqlite3.connect(arcade.path) as db:
        return db.execute("SELECT * FROM rush_stats").fetchall()


def test_a_phone_sends_events_through_the_public_gateway_and_no_id_is_kept(client, arcade):
    r = client.post(URL, json=SHIFT, headers=ORIGIN)
    assert r.status_code == 200 and r.json() == {"ok": True}
    assert r.headers["access-control-allow-origin"] == ORIGIN["Origin"]
    assert client.post(URL, json={"id": PHONE, "event": "open", "level": 3, "theme": "latte", "build": 150},
                       headers=ORIGIN).status_code == 200
    saved = rows(arcade)
    assert len(saved) == 2
    assert all(PHONE not in str(row) for row in saved)        # (only a keyed hash of the id)
    assert saved[0][2] == saved[1][2]                          # (the same phone, the same hash)


@pytest.mark.parametrize("bad", [
    {**SHIFT, "id": "short"}, {**SHIFT, "id": "has spaces in it, quite a few"}, {**SHIFT, "event": "tap"},
    {**SHIFT, "stars": 4}, {**SHIFT, "quit": 1}, {**SHIFT, "mode": "battle"}, {**SHIFT, "served": -1},
    {**SHIFT, "level": True}, {**SHIFT, "theme": "<b>"}, {**SHIFT, "seconds": 99999}, {**SHIFT, "players": 5},
    ["not", "an", "object"],
])
def test_anything_else_is_refused(client, arcade, bad):
    assert client.post(URL, json=bad, headers=ORIGIN).status_code == 400
    assert rows(arcade) == []


def test_extra_fields_are_dropped_and_big_bodies_refused(client, arcade):
    assert client.post(URL, json={**SHIFT, "name": "Mei", "email": "x@y.z"}, headers=ORIGIN).status_code == 200
    assert "Mei" not in str(rows(arcade)) and "x@y.z" not in str(rows(arcade))
    assert client.post(URL, json={**SHIFT, "pad": "x" * 2000}, headers=ORIGIN).status_code == 413


def test_each_phone_is_capped_per_day_and_the_table_pruned(arcade):
    stats = RushStats(arcade, max_rows=50, per_device=5)
    for _ in range(9):
        stats.record(SHIFT, TODAY)
    assert len(rows(arcade)) == 5                              # (a phone's cap for the day)
    stats.record(SHIFT, TODAY + dt.timedelta(days=1))
    assert len(rows(arcade)) == 6                              # (a new day)
    for k in range(80):
        stats.record({**SHIFT, "id": f"phone-number-{k:06d}"}, TODAY)
    assert len(rows(arcade)) <= 50                             # (oldest pruned)


def test_the_owners_summary(arcade):
    stats = RushStats(arcade)
    stats.record(SHIFT, TODAY)
    stats.record({**SHIFT, "level": 12, "stars": 0, "quit": True}, TODAY + dt.timedelta(days=1))
    stats.record({**SHIFT, "id": "another-phone-0000", "mode": "speed", "level": 3}, TODAY)
    s = stats.summary(30, TODAY + dt.timedelta(days=2))
    assert s["players"] == 2 and s["came_back"] == 1
    assert s["funnel"] == {"opened": 2, "played": 2, "finished": 2, "came_back": 1, "week_later": 0}
    assert s["stalls"][0]["stall"] == "?" and s["stalls"][0]["shifts"] == 2 and s["stalls"][0]["quit"] == 1  # (an older game: no stall)
    assert s["modes"]["day"]["shifts"] == 2 and s["modes"]["speed"]["shifts"] == 1 and s["themes"] == {"sakura": 2}
    assert s["platforms"] == {"web": 2}


def test_newer_games_say_the_stall_platform_local_parties_and_purchases(arcade):
    stats = RushStats(arcade)
    stats.record({**SHIFT, "stall": "laksa", "platform": "android"}, TODAY)
    stats.record({**SHIFT, "mode": "coop", "players": 3, "stall": "laksa", "local": True}, TODAY)
    stats.record({"id": PHONE, "event": "buy", "level": 4, "item": "chefs-hat", "cat": "outfits", "cost": 350, "theme": None, "build": 300}, TODAY)
    for bad in ({**SHIFT, "platform": "xbox"}, {**SHIFT, "stall": "<b>"}, {**SHIFT, "local": "yes"},
                {"id": PHONE, "event": "buy", "level": 4, "item": "Chef's hat", "cat": "outfits", "cost": 350},
                {"id": PHONE, "event": "buy", "level": 4, "item": "hat", "cat": "outfits", "cost": -1}):
        with pytest.raises(ValueError):
            stats.record(bad, TODAY)
    s = stats.summary(30, TODAY)
    assert s["stalls"][0]["stall"] == "laksa" and s["stalls"][0]["shifts"] == 2
    assert s["modes"]["local"]["size"] == 3 and s["party_sizes"] == {3: 1}
    assert s["shop"]["items"] == [{"item": "chefs-hat", "cat": "outfits", "bought": 1, "coins": 350}]
    assert s["platforms"] == {"android": 1, "web": 1} and s["builds"][0]["build"] == 300
    assert stats.summary(30, TODAY, "android")["players"] == 1


def test_an_older_stats_table_gets_the_new_columns(tmp_path):
    path = tmp_path / "old.db"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE rush_stats (id INTEGER PRIMARY KEY, day TEXT NOT NULL, device TEXT NOT NULL, event TEXT NOT NULL,"
                   " mode TEXT, level INTEGER, stars INTEGER, served INTEGER, lost INTEGER, seconds INTEGER, quit INTEGER,"
                   " players INTEGER, theme TEXT, build INTEGER)")
        db.execute("INSERT INTO rush_stats (day, device, event, level) VALUES ('2026-11-28', 'x', 'open', 1)")
    stats = RushStats(Arcade(path, secret=b"k" * 32))
    stats.record({**SHIFT, "stall": "kopitiam"}, TODAY)
    assert stats.summary(30, TODAY)["players"] == 2


def test_the_daily_summary_counts_one_day_and_sends_only_with_a_bot(arcade, monkeypatch):
    from hh import rush_digest
    stats = RushStats(arcade)
    stats.record({"id": PHONE, "event": "open", "level": 1, "theme": None, "build": 300}, TODAY - dt.timedelta(days=1))
    stats.record({**SHIFT, "stall": "laksa"}, TODAY)
    stats.record({**SHIFT, "id": "another-phone-0000", "mode": "coop", "players": 2, "stall": "laksa"}, TODAY)
    stats.record({"id": "third-phone-000000", "event": "open", "level": 1, "theme": None, "build": 300}, TODAY)
    stats.record({**SHIFT, "stall": "kopitiam"}, TODAY + dt.timedelta(days=1))   # (the next day: not counted)
    text = rush_digest.digest(arcade, TODAY)
    assert "3 devices (2 new, 1 came back) · 2 shifts" in text and "2 of 3 played a shift (67%)" in text
    assert "1 party shifts" in text and "Most played: Laksa (2 shifts)" in text and "0 reports waiting" in text
    sent = []
    monkeypatch.setattr(rush_digest.urllib.request, "urlopen", lambda *a, **k: sent.append(a))
    assert sent == []   # (nothing goes out unless asked, with the owner's own bot)


def test_the_owners_own_phones_are_left_out_unless_asked(arcade):
    stats = RushStats(arcade)
    stats.record(SHIFT, TODAY)
    stats.record({**SHIFT, "id": "owners-phone-00000", "owner": True}, TODAY)
    with pytest.raises(ValueError):
        stats.record({**SHIFT, "owner": "yes"}, TODAY)
    assert stats.summary(30, TODAY)["players"] == 1 and stats.summary(30, TODAY)["platforms"] == {"web": 1}
    assert stats.summary(30, TODAY, mine=True)["players"] == 2
