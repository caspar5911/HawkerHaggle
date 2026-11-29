"""🏪 Hawker Rush accounts: their own usernames, passwords and logins (separate from Hawker Haggle's), and progress."""
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from fastapi.testclient import TestClient
import pytest

from hh import rush_accounts as rush_accounts_module
from hh.accounts import Accounts
from hh.ai import AI
from hh.api import create_app
from hh.arcade import Arcade
from hh.rush_accounts import RushAccounts, RushAccountError
from hh.store import Store

ORIGIN = {"Origin": "https://caspar5911.github.io"}
ACCOUNT = "/ai/arcade/hawker-rush/account/"
LOAD, SAVE = "/ai/arcade/hawker-rush/progress", "/ai/arcade/hawker-rush/progress/save"
SHARED = "/ai/arcade/account/"
FIT = "/ai/arcade/will-it-fit/progress"


@pytest.fixture
def setup(tmp_path):
    hh_accounts = Accounts(tmp_path / "accounts.db")
    arcade = Arcade(tmp_path / "arcade.db", secret=b"k" * 32)
    with TestClient(create_app(Store(":memory:"), AI(base_url=""), hh_accounts, arcade=arcade, gate=True)) as c:
        yield c, hh_accounts, arcade


def post(client, path, body=None, token=None, status=200):
    headers = {**ORIGIN, **({"Authorization": "Bearer " + token} if token else {})}
    r = client.post(path, json=body or {}, headers=headers)
    assert r.status_code == status, r.text
    return r.json()


def test_a_player_signs_up_through_the_public_gateway_and_keeps_progress_on_any_phone(setup):
    client, _, _ = setup
    me = post(client, ACCOUNT + "signup", {"username": "MeiLing", "password": "kopi-o-kosong"})
    assert me["username"] == "MeiLing" and me["token"].startswith("hr_")
    assert post(client, ACCOUNT + "me", token=me["token"]) == {"username": "MeiLing"}
    assert post(client, LOAD, token=me["token"]) == {"data": None, "rev": 0}
    save = json.dumps({"version": 2, "day": 7, "wallet": 120.5})
    assert post(client, SAVE, {"data": save, "rev": 0}, me["token"]) == {"rev": 1}
    # another phone logs in (any capitals) and gets the same progress
    other = post(client, ACCOUNT + "login", {"username": "meiling", "password": "kopi-o-kosong"})
    assert post(client, LOAD, token=other["token"]) == {"data": save, "rev": 1}
    # a phone saving from an older copy is told a newer one exists
    post(client, SAVE, {"data": save, "rev": 0}, other["token"], status=409)
    assert post(client, SAVE, {"data": save, "rev": 1}, other["token"]) == {"rev": 2}
    post(client, ACCOUNT + "logout", token=other["token"])
    post(client, LOAD, token=other["token"], status=401)
    assert post(client, LOAD, token=me["token"])["rev"] == 2          # (the first phone is still in)


def test_completely_separate_from_hawker_haggle_accounts(setup):
    client, hh_accounts, _ = setup
    post(client, "/ai/accounts/signup", {"username": "Siti", "password": "password1"})       # (a Hawker Haggle account)
    post(client, ACCOUNT + "login", {"username": "Siti", "password": "password1"}, status=401)  # (not a Hawker Rush one)
    rush = post(client, ACCOUNT + "signup", {"username": "siti", "password": "another-pw"})   # (the name is free here)
    post(client, "/ai/accounts/progress", token=rush["token"], status=401)                   # (no Hawker Haggle access)
    assert [p["username"] for p in hh_accounts.list() if p["username"] != "admin"] == ["Siti"]  # (the admin list is unchanged)
    post(client, ACCOUNT + "signup", {"username": "SITI", "password": "password2"}, status=409)


@pytest.mark.parametrize("body", [{"username": "x", "password": "password1"}, {"username": "ok_name", "password": "123"},
                                  {"username": "has space", "password": "password1"}, {"username": 5, "password": "password1"},
                                  {"username": "fine.name", "password": ["no"]}])
def test_bad_sign_ups_are_refused(setup, body):
    post(setup[0], ACCOUNT + "signup", body, status=400)


def test_progress_is_checked(setup):
    client, _, _ = setup
    token = post(client, ACCOUNT + "signup", {"username": "Ahmad", "password": "teh-tarik"})["token"]
    post(client, LOAD, status=401)
    post(client, LOAD, token="hr_not-a-real-token", status=401)
    post(client, SAVE, {"data": "[1, 2]", "rev": 0}, token, status=400)                     # (progress is an object)
    post(client, SAVE, {"data": "{}", "rev": "0"}, token, status=400)
    post(client, SAVE, {"data": "{not json", "rev": 0}, token, status=400)
    post(client, SAVE, {"data": json.dumps({"x": "y" * 70000}), "rev": 0}, token, status=413)


def test_passwords_logins_and_deleting(setup):
    client, _, arcade = setup
    a = post(client, ACCOUNT + "signup", {"username": "Boon", "password": "first-pw"})
    b = post(client, ACCOUNT + "login", {"username": "boon", "password": "first-pw"})
    post(client, ACCOUNT + "password", {"old": "wrong", "new": "second-pw"}, a["token"], status=401)
    post(client, ACCOUNT + "password", {"old": "first-pw", "new": "second-pw"}, a["token"])
    post(client, ACCOUNT + "me", token=b["token"], status=401)                               # (other phones logged out)
    post(client, ACCOUNT + "login", {"username": "boon", "password": "first-pw"}, status=401)
    post(client, SAVE, {"data": "{}", "rev": 0}, a["token"])
    post(client, ACCOUNT + "delete", {"password": "nope"}, a["token"], status=401)
    post(client, ACCOUNT + "delete", {"password": "second-pw"}, a["token"])
    post(client, ACCOUNT + "login", {"username": "boon", "password": "second-pw"}, status=401)
    import sqlite3
    with sqlite3.connect(arcade.path) as db:
        assert db.execute("SELECT COUNT(*) FROM rush_progress").fetchone()[0] == 0


def test_wrong_passwords_lock_a_name_for_a_while_and_sign_ups_are_capped(tmp_path, monkeypatch):
    t = [0.0]
    accts = RushAccounts(tmp_path / "a.db", clock=lambda: t[0])
    accts.signup("Lily", "right-pw")
    for _ in range(5):
        with pytest.raises(RushAccountError):
            accts.login("lily", "wrong")
    with pytest.raises(RushAccountError) as err:
        accts.login("lily", "right-pw")
    assert err.value.code == 429
    t[0] += 16 * 60
    assert accts.login("lily", "right-pw")["username"] == "Lily"
    monkeypatch.setattr(rush_accounts_module, "SIGNUPS_PER_DAY", 2)
    accts.signup("Two2", "password")
    with pytest.raises(RushAccountError) as err:
        accts.signup("Three3", "password")
    assert err.value.code == 429


def test_only_the_newest_ten_phones_stay_logged_in(tmp_path):
    accts = RushAccounts(tmp_path / "a.db")
    tokens = [accts.signup("Rajan", "password")["token"]] + [accts.login("rajan", "password")["token"] for _ in range(11)]
    with pytest.raises(RushAccountError):
        accts.me(tokens[0])
    assert accts.me(tokens[-1]) == {"username": "Rajan"}


def test_shared_account_aliases_keep_legacy_logins_and_separate_saves(setup):
    c, _, _ = setup
    user = {"username": "OldPlayer", "password": "first-pw"}
    a = post(c, ACCOUNT + "signup", user)["token"]
    post(c, SAVE, {"data": '{"wallet":99}', "rev": 0}, a)
    b = post(c, SHARED + "login", user)["token"]
    assert post(c, SHARED + "me", token=a) == {"username": "OldPlayer"}
    assert post(c, FIT, token=b) == {"data": None, "rev": 0}
    assert post(c, FIT + "/save", {"data": '{"bags":3}', "rev": 0}, a) == {"rev": 1}
    assert post(c, FIT, token=b) == {"data": '{"bags":3}', "rev": 1}
    assert post(c, LOAD, token=b) == {"data": '{"wallet":99}', "rev": 1}
    other = post(c, SHARED + "signup", {"username": "NewPlayer", "password": "another-pw"})["token"]
    assert post(c, FIT, token=other) == {"data": None, "rev": 0}
    post(c, SHARED + "password", {"old": "first-pw", "new": "second-pw"}, a)
    post(c, FIT, token=b, status=401)
    post(c, SHARED + "logout", token=other)
    post(c, ACCOUNT + "me", token=other, status=401)
    preflight = c.options(FIT + "/save", headers={**ORIGIN, "Access-Control-Request-Headers": "authorization"})
    assert preflight.status_code == 204 and preflight.headers["Access-Control-Allow-Origin"] == ORIGIN["Origin"]
    post(c, "/ai/arcade/unknown/progress", token=a, status=404)
    post(c, SHARED + "unknown", token=a, status=404)


def test_fit_rejects_invalid_data_and_enforces_utf8_size_limit(setup):
    c, _, _ = setup
    a = post(c, ACCOUNT + "signup", {"username": "Example", "password": "first-pw"})["token"]
    post(c, FIT, status=401)
    post(c, FIT + "/save", {"data": "{}", "rev": 0}, status=401)
    for data, rev in [("[]", 0), ("{", 0), ("{}", False), ("{}", -1), ({"v": 1}, 0), ('{"x":NaN}', 0)]:
        post(c, FIT + "/save", {"data": data, "rev": rev}, a, status=400)
    # Escape the wire envelope so a lone surrogate reaches the UTF-8 save validator.
    malformed = json.dumps({"data": '{"x":"' + chr(0xd800) + '"}', "rev": 0})
    assert c.post(FIT + "/save", content=malformed,
                  headers={**ORIGIN, "Authorization": "Bearer " + a, "Content-Type": "application/json"}).status_code == 400
    data = json.dumps({"x": "é" * ((256 * 1024 - 8) // 2)}, ensure_ascii=False, separators=(",", ":"))
    assert len(data.encode()) == 256 * 1024
    assert post(c, FIT + "/save", {"data": data, "rev": 0}, a) == {"rev": 1}
    post(c, FIT + "/save", {"data": data + " ", "rev": 1}, a, status=413)
    post(c, FIT + "/save", {"data": "{}", "rev": 0}, a, status=409)


@pytest.mark.parametrize("initial_rev", [0, 1])
def test_two_fit_saves_from_one_revision_only_accept_one_writer(tmp_path, initial_rev):
    accounts = RushAccounts(tmp_path / "arcade.db")
    token = accounts.signup("Concurrent", "some-password")["token"]
    if initial_rev:
        accounts.save_fit(token, "{}", 0)
    start = Barrier(2)

    def save(n):
        start.wait(timeout=5)
        try:
            return accounts.save_fit(token, json.dumps({"bags": n}), initial_rev)
        except RushAccountError as exc:
            return exc.code

    with ThreadPoolExecutor(2) as threads:
        results = list(threads.map(save, [1, 2]))
    assert 409 in results
    winner = results.index({"rev": initial_rev + 1}) + 1
    assert accounts.load_fit(token) == {"data": json.dumps({"bags": winner}), "rev": initial_rev + 1}


def test_starting_on_a_legacy_database_preserves_rush_progress_and_logins(tmp_path):
    path = tmp_path / "arcade.db"
    accounts = RushAccounts(path)
    token = accounts.signup("Returning", "first-pw")["token"]
    accounts.save(token, '{"wallet":12}', 0)
    # Recreate the pre-Fit schema and restart the account store with that existing player.
    with sqlite3.connect(path) as db:
        db.execute("DROP TRIGGER arcade_delete_game_progress")
        db.execute("DROP TABLE arcade_game_progress")
    upgraded = RushAccounts(path)
    assert upgraded.me(token) == {"username": "Returning"}
    assert upgraded.load_fit(token) == {"data": None, "rev": 0}
    assert upgraded.load(token) == {"data": '{"wallet":12}', "rev": 1}
    upgraded.save_fit(token, "{}", 0)
    # A previous release's admin and self-delete paths both delete this parent row.
    with sqlite3.connect(path) as db:
        db.execute("DELETE FROM rush_accounts WHERE username = 'Returning'")
        assert db.execute("SELECT count(*) FROM arcade_game_progress").fetchone()[0] == 0


@pytest.mark.parametrize("removal", ["player", "admin"])
def test_deletion_removes_every_game_save_and_session(setup, removal):
    c, _, arcade = setup
    a = post(c, ACCOUNT + "signup", {"username": "Departing", "password": "first-pw"})["token"]
    post(c, SAVE, {"data": "{}", "rev": 0}, a)
    post(c, FIT + "/save", {"data": "{}", "rev": 0}, a)
    if removal == "player":
        post(c, SHARED + "delete", {"password": "first-pw"}, a)
    else:
        RushAccounts(arcade.path).remove("Departing")
    post(c, FIT, token=a, status=401)
    with sqlite3.connect(arcade.path) as db:
        for table in ("rush_accounts", "rush_progress", "arcade_game_progress", "rush_logins"):
            assert db.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 0
