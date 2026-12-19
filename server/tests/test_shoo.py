"""Shoo! replays through Node before a score can reach the arcade board."""
import datetime as dt

import pytest
from fastapi.testclient import TestClient

from hh.accounts import Accounts
from hh.ai import AI
from hh.api import create_app
from hh.arcade import Arcade, TICKET_HOURS
from hh.shoo import MAX_TAPS, Shoo
from hh.store import Store

PATH = "/ai/arcade/shoo"
GATEWAY = {"Tailscale-User-Login": "friend@example.com", "Origin": "https://caspar5911.github.io"}
SEED = 1
TAPS = [60, 120, 180, 240]
SCORE = 24  # Node replay of these taps with the release engine.


@pytest.fixture
def web(tmp_path):
    clock = [1_800_000_000]
    arcade = Arcade(tmp_path / "arcade.db", secret=b"k" * 32, clock=lambda: clock[0])
    client = TestClient(create_app(Store(":memory:"), AI(base_url=""), Accounts(tmp_path / "accounts.db"),
                                   gate=True, gateway_logins={"friend@example.com"}, arcade=arcade),
                        headers=GATEWAY)
    return client, arcade, clock


@pytest.fixture
def run(web):
    _, arcade, _ = web
    return {**Shoo(arcade).ticket(SEED), "taps": TAPS, "score": SCORE, "name": "  Ah  Boy "}


def test_ticket_round_trip_and_cors(web):
    client, arcade, _ = web
    response = client.post(f"{PATH}/ticket", json={})
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == GATEWAY["Origin"]
    ticket = response.json()
    assert set(ticket) == {"seed", "ticket", "engine"}
    assert ticket["engine"] == 1
    assert 0 <= ticket["seed"] <= 0xffffffff
    assert ticket == Shoo(arcade).ticket(ticket["seed"])
    assert client.options(f"{PATH}/score", headers={"Access-Control-Request-Method": "POST"}).status_code == 204


def test_verified_score_is_saved_ranked_and_cannot_be_reused(web, run):
    client, arcade, _ = web
    response = client.post(f"{PATH}/score", json=run)
    assert response.status_code == 200, response.text
    row = {"place": 1, "name": "Ah Boy", "score": SCORE, "you": True}
    assert response.json() == {"saved": True, "name": "Ah Boy", "score": SCORE, "week": [row], "all": [row]}
    response = client.post(f"{PATH}/top", json={"name": "ah boy"})
    assert response.status_code == 200
    board = response.json()
    assert board["week"] == board["all"] == [row]
    assert dt.date.fromisoformat(board["week_from"]).weekday() == 0
    assert arcade.board("ceiling-punch", dt.date.today())["all"] == []
    response = client.post(f"{PATH}/score", json=run)
    assert response.status_code == 400
    assert "already saved" in response.json()["detail"]


@pytest.mark.parametrize(("change", "message"), [
    ({"score": SCORE + 1}, "didn't check out"),
    ({"engine": 2}, "The game was updated. Refresh the page to save scores again."),
    ({"name": "Fuck you"}, "Pick a name"),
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
    assert client.post(f"{PATH}/score", content=b"x" * (161 * 1024)).status_code == 413
