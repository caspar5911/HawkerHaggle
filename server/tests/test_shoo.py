"""Shoo! replays through Node before a score can reach the arcade board."""
import asyncio
import datetime as dt
import subprocess
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from hh import hawker_rush
from hh.accounts import Accounts
from hh.ai import AI
from hh.api import create_app
from hh.arcade import Arcade, TICKET_HOURS
from hh.shoo import ENGINE, MAX_DROPS, MAX_TAPS, SINGAPORE, Shoo, replay
from hh.store import Store

PATH = "/ai/arcade/shoo"
GATEWAY = {"Tailscale-User-Login": "friend@example.com", "Origin": "https://caspar5911.github.io"}
DEVICE = "1" * 32
OTHER = "2" * 32
MONDAY = dt.datetime(2026, 12, 14, tzinfo=SINGAPORE)
SEED = 1
TAPS = [60, 120, 180, 240]
SCORE = 20  # Node replay of these taps with the release engine (6).


@pytest.fixture
def web(tmp_path):
    clock = [MONDAY.timestamp()]
    arcade = Arcade(tmp_path / "arcade.db", secret=b"k" * 32, clock=lambda: clock[0])
    client = TestClient(create_app(Store(":memory:"), AI(base_url=""), Accounts(tmp_path / "accounts.db"),
                                   gate=True, gateway_logins={"friend@example.com"}, arcade=arcade),
                        headers=GATEWAY)
    return client, arcade, clock


@pytest.fixture
def run(web):
    _, arcade, _ = web
    return {**Shoo(arcade).ticket(DEVICE, seed=SEED), "device": DEVICE, "taps": TAPS, "drops": [], "score": SCORE, "name": "  Ah  Boy "}


def test_ticket_round_trip_and_cors(web):
    client, _, _ = web
    response = client.post(f"{PATH}/ticket", json={"device": DEVICE})
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == GATEWAY["Origin"]
    ticket = response.json()
    assert set(ticket) == {"mode", "seed", "ticket", "engine"}
    assert ticket["engine"] == ENGINE
    assert ticket["mode"] == "endless"
    assert 0 <= ticket["seed"] <= 0xffffffff
    assert client.options(f"{PATH}/score", headers={"Access-Control-Request-Method": "POST"}).status_code == 204


def test_verified_score_receipt_returns_original_result(web, run, monkeypatch):
    client, arcade, _ = web
    response = client.post(f"{PATH}/score", json=run)
    assert response.status_code == 200, response.text
    row = {"place": 1, "name": "Ah Boy", "score": SCORE, "you": True}
    assert response.json() == {
        "saved": True, "name": "Ah Boy", "score": SCORE,
        "rank": {"week": 1, "all": 1, "daily": None}, "week": [row], "all": [row], "daily": [],
    }
    response = client.post(f"{PATH}/top", json={"device": DEVICE, "name": "Different"})
    assert response.status_code == 200
    board = response.json()
    assert board["week"] == board["all"] == [row]
    assert board["day"] == board["week_from"] == MONDAY.date().isoformat()
    assert board["cutoff"] == {"week": 0, "all": 0, "daily": 0}
    assert "you" not in client.post(f"{PATH}/top", json={"name": "Ah Boy"}).json()["all"][0]
    assert arcade.board("ceiling-punch", dt.date.today())["all"] == []
    monkeypatch.setattr("hh.shoo.replay", lambda *args: {"score": SCORE + 1, "ticks": 0})
    ticket = Shoo(arcade).ticket(OTHER, seed=SEED)
    later = client.post(f"{PATH}/score", json={**run, **ticket, "device": OTHER, "score": SCORE + 1})
    assert later.status_code == 200
    assert client.post(f"{PATH}/score", json=run).json() == {
        "saved": True, "name": "Ah Boy", "score": SCORE,
        "rank": {"week": 1, "all": 1, "daily": None}, "week": [row], "all": [row], "daily": [],
    }
    response = client.post(f"{PATH}/score", json={**run, "drops": [100]})
    assert response.status_code == 400
    assert "already saved" in response.json()["detail"]


@pytest.mark.parametrize(("change", "message"), [
    ({"score": SCORE + 1}, "didn't check out"),
    ({"engine": ENGINE + 1}, "The game was updated. Refresh the page to save scores again."),
    ({"name": "Fuck you"}, "Pick a name"),
    ({"device": OTHER}, "wasn't started online"),
    ({"mode": "daily"}, "wasn't started online"),
    ({"seed": SEED + 1}, "wasn't started online"),
])
def test_invalid_scores_are_refused(web, run, change, message):
    client, _, _ = web
    response = client.post(f"{PATH}/score", json={**run, **change})
    assert response.status_code == 400
    assert message in response.json()["detail"]


def test_ceiling_punch_ticket_is_refused(web, run):
    client, arcade, _ = web
    response = client.post(f"{PATH}/score", json={**run, "ticket": arcade.ticket(SEED)["ticket"]})
    assert response.status_code == 400
    assert "wasn't started online" in response.json()["detail"]


def test_old_ticket_is_refused(web, run):
    client, _, clock = web
    clock[0] += TICKET_HOURS * 3600 + 1
    response = client.post(f"{PATH}/score", json=run)
    assert response.status_code == 400
    assert "too old" in response.json()["detail"]


def test_missing_node_returns_service_unavailable(web, run, monkeypatch, tmp_path):
    client, _, _ = web
    monkeypatch.setenv("HH_ARCADE_NODE", str(tmp_path / "missing-node"))
    response = client.post(f"{PATH}/score", json=run)
    assert response.status_code == 503
    assert "Replay verification is unavailable" in response.json()["detail"]


@pytest.mark.parametrize("taps", [[True], [1.5], [2, 1], [0] * (MAX_TAPS + 1)])
def test_bad_taps_are_rejected_before_starting_node(web, run, monkeypatch, tmp_path, taps):
    client, _, _ = web
    monkeypatch.setenv("HH_ARCADE_NODE", str(tmp_path / "missing-node"))
    response = client.post(f"{PATH}/score", json={**run, "taps": taps})
    assert response.status_code == 400
    assert "didn't check out" in response.json()["detail"]


def test_large_request_is_refused(web):
    client, _, _ = web
    assert client.post(f"{PATH}/score", content=b"x" * (177 * 1024)).status_code == 413


def test_daily_tickets_and_singapore_rollover(web):
    client, _, clock = web
    clock[0] += 86400 - 1
    first = client.post(f"{PATH}/daily", json={"device": DEVICE})
    assert first.status_code == 200
    assert first.headers["access-control-allow-origin"] == GATEWAY["Origin"]
    assert client.options(f"{PATH}/daily", headers={"Access-Control-Request-Method": "POST"}).status_code == 204
    daily = first.json()
    retry = client.post(f"{PATH}/daily", json={"device": DEVICE}).json()
    other = client.post(f"{PATH}/daily", json={"device": OTHER}).json()
    assert daily["day"] == MONDAY.date().isoformat()
    assert daily["mode"] == "daily"
    assert daily["seed"] == retry["seed"] == other["seed"]
    assert len({daily["ticket"], retry["ticket"], other["ticket"]}) == 3
    run = {**daily, "device": DEVICE, "taps": [], "drops": [],
           "score": replay(daily["seed"], [], [])["score"], "name": "Daily Bird"}
    saved = client.post(f"{PATH}/score", json=run)
    assert saved.status_code == 200, saved.text
    assert saved.json()["rank"] == {"week": None, "all": None, "daily": 1}
    assert saved.json()["daily"][0]["you"] is True

    clock[0] += 1
    tomorrow = client.post(f"{PATH}/daily", json={"device": DEVICE}).json()
    assert tomorrow["day"] == (MONDAY.date() + dt.timedelta(days=1)).isoformat()
    assert tomorrow["seed"] != daily["seed"]
    response = client.post(f"{PATH}/score", json={**run, **retry})
    assert response.status_code == 400
    assert "challenge has ended" in response.json()["detail"]
    assert client.post(f"{PATH}/top", json={"device": DEVICE}).json()["daily"] == []
    assert client.post(f"{PATH}/score", json=run).json() == saved.json()


@pytest.mark.parametrize("device", [None, "", "a" * 31, "A" * 32, "g" * 32, 12])
def test_device_validation(web, run, device):
    client, _, _ = web
    for endpoint in ("ticket", "daily", "score", "top"):
        response = client.post(f"{PATH}/{endpoint}", json={**run, "device": device})
        assert response.status_code == 400
        assert "device ID" in response.json()["detail"]


def test_ticket_limit_is_shared_by_modes_and_resets_at_midnight(web):
    client, arcade, clock = web
    shoo = Shoo(arcade)
    for _ in range(399):
        shoo.ticket(DEVICE)
    assert client.post(f"{PATH}/daily", json={"device": DEVICE}).status_code == 200
    response = client.post(f"{PATH}/ticket", json={"device": DEVICE})
    assert response.status_code == 429
    assert "too many runs" in response.json()["detail"]
    assert client.post(f"{PATH}/ticket", json={"device": OTHER}).status_code == 200
    clock[0] += 86400
    assert client.post(f"{PATH}/ticket", json={"device": DEVICE}).status_code == 200


def test_score_limit_counts_attempts_by_device(web, run):
    client, _, clock = web
    for _ in range(40):
        assert client.post(f"{PATH}/score", json={**run, "ticket": "bad"}).status_code == 400
    response = client.post(f"{PATH}/score", json=run)
    assert response.status_code == 429
    assert "too many scores" in response.json()["detail"]
    assert client.post(f"{PATH}/score", json={**run, "device": OTHER}).status_code == 400
    clock[0] += 3600
    assert client.post(f"{PATH}/score", json=run).status_code == 200


def test_one_best_per_device_uses_latest_name_and_breaks_ties_by_first_best(web, run, monkeypatch):
    client, arcade, clock = web
    monkeypatch.setattr("hh.shoo.replay", lambda *args: {"score": 20, "ticks": 0})
    assert client.post(f"{PATH}/score", json={**run, "score": 20}).status_code == 200

    def save(device, name, score):
        clock[0] += 1
        monkeypatch.setattr("hh.shoo.replay", lambda *args: {"score": score, "ticks": 0})
        ticket = Shoo(arcade).ticket(device, seed=SEED)
        response = client.post(f"{PATH}/score", json={**run, **ticket, "device": device, "name": name, "score": score})
        assert response.status_code == 200
        return response.json()

    save(OTHER, "Same Name", 25)
    save(DEVICE, "Second", 25)
    save(OTHER, "Same Name", 25)
    result = save(DEVICE, "Same Name", 1)
    assert result["rank"] == {"week": 2, "all": 2, "daily": None}
    assert result["all"] == [
        {"place": 1, "name": "Same Name", "score": 25},
        {"place": 2, "name": "Same Name", "score": 25, "you": True},
    ]


def test_ranks_cutoffs_and_legacy_run_backfill(web, run, monkeypatch):
    client, arcade, clock = web
    day = MONDAY.date()
    with arcade._db() as db:
        db.execute("DROP TABLE shoo_bests")  # Simulate the schema before the migration.
        db.execute("INSERT INTO scores (game, name, floor, day, at) VALUES ('shoo', 'Legacy', 9999, ?, ?)",
                   (day.isoformat(), clock[0]))
        db.executemany("INSERT INTO shoo_runs (mode, engine, day, device, name, score, at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                       [("endless", ENGINE, day.isoformat(), f"{i + 100:032x}", "Bird", 200 - i, clock[0])
                        for i in range(100)] + [
                           ("endless", ENGINE + 1, day.isoformat(), OTHER, "Future", 9999, clock[0]),
                           ("endless", ENGINE, (day - dt.timedelta(days=1)).isoformat(),
                            OTHER, "Sunday", 999, clock[0] - 1),
                       ])
    Shoo(arcade)  # Migrate the existing database before serving requests.
    board = client.post(f"{PATH}/top", json={"device": OTHER}).json()
    assert board["cutoff"] == {"week": 191, "all": 192, "daily": 0}
    assert board["all"][0] == {"place": 1, "name": "Sunday", "score": 999, "you": True}
    assert board["week"][0]["score"] == 200
    result = client.post(f"{PATH}/score", json=run).json()
    assert result["rank"] == {"week": None, "all": None, "daily": None}
    monkeypatch.setattr("hh.shoo.replay", lambda *args: {"score": 102, "ticks": 0})
    ticket = Shoo(arcade).ticket(DEVICE, seed=SEED)
    result = client.post(f"{PATH}/score", json={**run, **ticket, "score": 102}).json()
    assert result["rank"] == {"week": 100, "all": None, "daily": None}
    assert len(result["week"]) == 10


def test_previous_engine_ticket_is_refused(web, run, monkeypatch):
    client, arcade, _ = web
    with monkeypatch.context() as patch:
        patch.setattr("hh.shoo.ENGINE", ENGINE - 1)
        ticket = Shoo(arcade).ticket(DEVICE, seed=SEED)["ticket"]
    response = client.post(f"{PATH}/score", json={**run, "ticket": ticket})
    assert response.status_code == 400
    assert "wasn't started online" in response.json()["detail"]


@pytest.mark.parametrize("drops", [None, [True], [1.5], [2, 1], [-1], [0] * (MAX_DROPS + 1)])
def test_bad_drops_are_rejected_before_starting_node(web, run, monkeypatch, tmp_path, drops):
    client, _, _ = web
    monkeypatch.setenv("HH_ARCADE_NODE", str(tmp_path / "missing-node"))
    response = client.post(f"{PATH}/score", json={**run, "drops": drops})
    assert response.status_code == 400
    assert "didn't check out" in response.json()["detail"]


def test_drops_change_the_replayed_score(web):
    client, arcade, clock = web
    seed = 4245
    ticket = Shoo(arcade).ticket(DEVICE, seed=seed)
    # Recorded with the release engine's (6) autopilot: it steals, then drops a present.
    taps = [72,  138,  198,  264,  330,  390,  462,  528,  588,  648,  714,  762,  816,  876,  942,  1002,  1068,  1134,  1194,  1260,  1320,  1386,  1452,  1518,  1572,  1632,  1692,  1740,  1800,  1854,  1908,  1968,  2016,  2076,  2124,  2172,  2232,  2292,  2346,  2412,  2466,  2526,  2580,  2634,  2688,  2748,  2808,  2862,  2916,  2958,  3012,  3084,  3138,  3192,  3264,  3312,  3372,  3420,  3474,  3522,  3552,  3570,  3612,  3660,  3714,  3756,  3798,  3846,  3888,  3936,  3978,  4026,  4074,  4128,  4170,  4206,  4224,  4266,  4314,  4350,  4368,  4374,  4422,  4464,  4524,  4572,  4608,  4638,  4686,  4746,  4794,  4842,  4890,  4932,  4980,  5028,  5088,  5148,  5190,  5244,  5286,  5340,  5400,  5448,  5484,  5508,  5550,  5598,  5634,  5646,  5688,  5724,  5736,  5772,  5820,  5862,  5898,  5940,  5988,  6048,  6102,  6150,  6204,  6252,  6300,  6348,  6384,  6426,  6474,  6504,  6528,  6570,  6618,  6660,  6702,  6750,  6792,  6834,  6876,  6930,  6978,  7014,  7050,  7092,  7134,  7176,  7224,  7266,  7314,  7356,  7404,  7452,  7488,  7530,  7572,  7614,  7656,  7698,  7734,  7776,  7818,  7860,  7908,  7950,  7992,  8034,  8076,  8124,  8160,  8202,  8250,  8292,  8328,  8376,  8424,  8472,  8520,  8562,  8598,  8640,  8682,  8724,  8772,  8820,  8868,  8916,  8964,  8994,  9000,  9030,  9072,  9108,  9150,  9192,  9228,  9276,  9324,  9372,  9420,  9468,  9510,  9552,  9600,  9648,  9696,  9744,  9786,  9828,  9882,  9924,  9966,  10020,  10026,  10074,  10122,  10170,  10212,  10242,  10260,  10308,  10362,  10404,  10410,  10416,  10422,  10458,  10500,  10560,  10602,  10626,  10632,  10662,  10704,  10740,  10776,  10800,  10824,  10890,  10932,  10962,  11028,  11058,  11094,  11100,  11106,  11112,  11130,  11178,  11238,  11280]
    drops = [10200]
    assert replay(seed, taps, []) == {'score': 3600, 'ticks': 10412}
    assert replay(seed, taps, drops) == {'score': 4907, 'ticks': 11333}
    clock[0] += 11333 / 120 + 1
    run = {**ticket, "device": DEVICE, "name": "Bird", "taps": taps, "score": 4907}
    assert client.post(f"{PATH}/score", json={**run, "drops": []}).status_code == 400
    saved = client.post(f"{PATH}/score", json={**run, "drops": drops})
    assert saved.status_code == 200, saved.text
    assert saved.json()["all"][0]["score"] == 4907


@pytest.mark.parametrize(("endpoint", "method"), [
    ("ticket", "ticket"), ("daily", "ticket"), ("score", "submit"), ("top", "board"),
])
def test_shoo_work_runs_off_the_event_loop(web, monkeypatch, endpoint, method):
    client, _, _ = web

    def worker(*args):
        with pytest.raises(RuntimeError, match="no running event loop"):
            asyncio.get_running_loop()
        return {"worker": True}

    monkeypatch.setattr(Shoo, method, worker)
    assert client.post(f"{PATH}/{endpoint}", json={"device": DEVICE}).json() == {"worker": True}


@pytest.mark.parametrize("endpoint", ["ticket", "score", "top"])
def test_shoo_and_rush_have_independent_ip_budgets(web, monkeypatch, endpoint):
    client, _, _ = web
    monkeypatch.setattr("hh.api.ARCADE_TICKETS_PER_MINUTE", 1)
    monkeypatch.setattr("hh.api.ARCADE_SCORES_PER_MINUTE", 1)
    shoo_endpoint = "daily" if endpoint == "ticket" else endpoint
    assert client.post(f"{PATH}/{shoo_endpoint}", json={"device": DEVICE}).status_code != 429
    assert client.post(f"{PATH}/{endpoint}", json={"device": DEVICE}).status_code == 429
    rush_path = f"/ai/arcade/hawker-rush/{endpoint}"
    assert client.post(rush_path, json={"mode": "speed"}).status_code != 429
    assert client.post(rush_path, json={"mode": "speed"}).status_code == 429


def test_simulated_duration_is_bounded_by_ticket_age(web, run, monkeypatch):
    client, _, clock = web
    monkeypatch.setattr("hh.shoo.replay", lambda *args: {"score": SCORE, "ticks": 1201})
    response = client.post(f"{PATH}/score", json=run)
    assert response.status_code == 400
    assert "didn't check out" in response.json()["detail"]
    clock[0] += 1
    monkeypatch.setattr("hh.shoo.replay", lambda *args: {"score": SCORE, "ticks": 1320})
    assert client.post(f"{PATH}/score", json=run).status_code == 200


def test_node_replay_budget_reserves_a_slot_for_rush(monkeypatch):
    def rush_while_shoo(*args, **kwargs):
        with pytest.raises(RuntimeError, match="Replay verification is unavailable"):
            replay(SEED, [], [])
        monkeypatch.setattr(subprocess, "run", both_slots_busy)
        assert hawker_rush.replay("speed", "2026-12-14", []) == {}
        return SimpleNamespace(stdout='{"score": 1, "ticks": 1}')

    def both_slots_busy(*args, **kwargs):
        with pytest.raises(RuntimeError, match="Replay verification is unavailable"):
            hawker_rush.replay("speed", "2026-12-14", [])
        with pytest.raises(RuntimeError, match="Replay verification is unavailable"):
            replay(SEED, [], [])
        return SimpleNamespace(stdout="{}")

    def rush_only(*args, **kwargs):
        monkeypatch.setattr(subprocess, "run", both_slots_busy)
        assert hawker_rush.replay("speed", "2026-12-14", []) == {}
        return SimpleNamespace(stdout="{}")

    monkeypatch.setattr(subprocess, "run", rush_while_shoo)
    assert replay(SEED, [], []) == {"score": 1, "ticks": 1}
    monkeypatch.setattr(subprocess, "run", rush_only)
    assert hawker_rush.replay("speed", "2026-12-14", []) == {}


@pytest.mark.parametrize("index", [0, 1, 2, 3, 5])
def test_ticket_fields_are_signed(web, run, index):
    client, _, _ = web
    parts = run["ticket"].split(".")
    replacements = ["daily", "2026-12-13", OTHER, "2", "", "f" * 32]
    parts[index] = replacements[index]
    updates = {0: {"mode": "daily"}, 2: {"device": OTHER}, 3: {"seed": SEED + 1}}
    response = client.post(f"{PATH}/score", json={**run, **updates.get(index, {}), "ticket": ".".join(parts)})
    assert response.status_code == 400
    assert "wasn't started online" in response.json()["detail"]


def test_rename_budget_counts_weekly_identity_changes_per_singapore_day(web, run):
    client, arcade, clock = web
    shoo = Shoo(arcade)
    clock[0] += 86400 - 1
    for i in range(6):
        ticket = shoo.ticket(DEVICE, seed=SEED)
        response = client.post(f"{PATH}/score", json={**run, **ticket, "name": f"Bird {i}"})
        assert response.status_code == 200
    ticket = shoo.ticket(DEVICE, seed=SEED)
    pending = {**run, **ticket, "name": "Bird 6"}
    response = client.post(f"{PATH}/score", json=pending)
    assert response.status_code == 429
    assert "changed names too many times" in response.json()["detail"]
    same_name = {**run, **shoo.ticket(DEVICE, seed=SEED), "name": "Bird 5"}
    assert client.post(f"{PATH}/score", json=same_name).status_code == 200
    clock[0] += 1
    response = client.post(f"{PATH}/score", json=pending)
    assert response.status_code == 200
    assert [row["name"] for row in response.json()["week"]] == ["Bird 6"]


def test_exact_ties_order_by_device(web, run):
    client, arcade, _ = web
    for device, name in [(OTHER, "Second"), (DEVICE, "First")]:
        ticket = Shoo(arcade).ticket(device, seed=SEED)
        response = client.post(f"{PATH}/score", json={**run, **ticket, "device": device, "name": name})
        assert response.status_code == 200
    assert [row["name"] for row in response.json()["week"]] == ["First", "Second"]


def test_board_limits_indexed_bests_before_looking_up_names(web):
    _, arcade, _ = web
    with arcade._db() as db:
        queries = []
        db.set_trace_callback(queries.append)
        Shoo._boards(db, MONDAY.date(), DEVICE, 10)
        db.set_trace_callback(None)
        assert len(queries) == 3
        for query in queries:
            plan = [row["detail"] for row in db.execute("EXPLAIN QUERY PLAN " + query)]
            assert any("SEARCH shoo_bests USING COVERING INDEX shoo_bests_rank" in step for step in plan)
            assert any("SEARCH shoo_runs USING INDEX shoo_runs_latest" in step for step in plan)
