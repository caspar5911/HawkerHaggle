"""👋 Hawker Rush friends, status, party invites and chat (friends only), through the public gateway like a phone."""
import sqlite3

from fastapi.testclient import TestClient
import pytest

from hh.accounts import Accounts
from hh.ai import AI
from hh.api import create_app
from hh.arcade import Arcade
from hh.chat_filter import clean_chat, ChatError
from hh.store import Store

ORIGIN = {"Origin": "https://caspar5911.github.io"}
SOCIAL = "/ai/arcade/hawker-rush/social/"
ACCOUNT = "/ai/arcade/hawker-rush/account/"
ROOM = "/ai/arcade/hawker-rush/room/"


@pytest.fixture
def setup(tmp_path):
    arcade = Arcade(tmp_path / "arcade.db", secret=b"k" * 32)
    with TestClient(create_app(Store(":memory:"), AI(base_url=""), Accounts(tmp_path / "accounts.db"), arcade=arcade,
                               gate=True)) as c:
        yield c, arcade


def post(client, path, body=None, token=None, status=200):
    headers = {**ORIGIN, **({"Authorization": "Bearer " + token} if token else {})}
    r = client.post(path, json=body or {}, headers=headers)
    assert r.status_code == status, r.text
    return r.json()


def player(client, name):
    return post(client, ACCOUNT + "signup", {"username": name, "password": "secret-" + name})["token"]


def poll(client, token, **body):
    return post(client, SOCIAL + "poll", body, token)


def friends(client):
    mei, boo = player(client, "Mei"), player(client, "Boo")
    post(client, SOCIAL + "add", {"name": "boo"}, mei)
    post(client, SOCIAL + "accept", {"name": "Mei"}, boo)
    return mei, boo


def test_friends_ask_and_say_yes_then_see_each_other_and_what_they_are_cooking(setup):
    client, _ = setup
    mei, boo = player(client, "Mei"), player(client, "Boo")
    post(client, SOCIAL + "poll", {}, None, 401)
    assert post(client, SOCIAL + "add", {"name": "nobody"}, mei, 404)["detail"] == "No player with that username."
    assert post(client, SOCIAL + "add", {"name": "mei"}, mei, 400)["detail"] == "That's you!"
    assert post(client, SOCIAL + "add", {"name": "boo"}, mei) == {"state": "sent", "name": "Boo"}
    assert poll(client, mei)["sent"] == ["Boo"] and poll(client, boo)["asked"] == ["Mei"]
    # not friends yet: no status, no messages, no invites
    assert poll(client, mei)["friends"] == []
    post(client, SOCIAL + "say", {"to": "Boo", "text": "hi"}, mei, 403)
    assert post(client, SOCIAL + "accept", {"name": "Mei"}, boo) == {"state": "friends", "name": "Mei"}
    poll(client, boo, status={"state": "shift", "stall": "laksa", "day": 4, "together": True})
    assert poll(client, mei)["friends"] == [{"name": "Boo", "online": True, "state": "shift", "stall": "laksa", "day": 4,
                                            "together": True}]
    # status is only known words: anything else is dropped
    poll(client, boo, status={"state": "shift", "stall": "come to my house", "day": "lol", "x": "hi"})
    assert poll(client, mei)["friends"][0] == {"name": "Boo", "online": True, "state": "shift"}
    poll(client, boo, status={"state": "<b>hi</b>"})
    assert poll(client, mei)["friends"][0]["state"] == "home"
    # asking someone who asked you first: friends at once
    cy = player(client, "Cyd")
    post(client, SOCIAL + "add", {"name": "Mei"}, cy)
    assert post(client, SOCIAL + "add", {"name": "Cyd"}, mei)["state"] == "friends"
    # unfriending: gone for both
    post(client, SOCIAL + "remove", {"name": "Cyd"}, mei)
    assert [f["name"] for f in poll(client, cy)["friends"]] == []


def test_friends_go_offline_when_their_phone_stops_checking_in(setup):
    client, _ = setup
    mei, boo = friends(client)
    poll(client, boo)
    assert poll(client, mei)["friends"][0]["online"] is True
    # (no clock to wind: make Boo's last word long ago)
    social = next(c.cell_contents for r in client.app.routes if getattr(r, "path", "") == SOCIAL + "{what}"
                  for c in (r.endpoint.__closure__ or []) if type(c.cell_contents).__name__ == "RushSocial")
    for k, (t, s) in list(social.seen.items()):
        social.seen[k] = (t - 60, s)
    assert poll(client, mei)["friends"][0] == {"name": "Boo", "online": False}


def test_chat_between_friends_is_cleaned_and_kept_a_week(setup):
    client, _ = setup
    mei, boo = friends(client)
    sent = post(client, SOCIAL + "say", {"to": "Boo", "text": "need eggs! www.evil.com or call 9123 4567, fuck"}, mei)
    assert sent["text"] == "need eggs! ••• or call •••, ****"
    got = poll(client, boo)
    assert [(m["from"], m["to"], m["text"]) for m in got["messages"]] == [("Mei", "Boo", sent["text"])]
    # the cursor: only newer ones next time
    assert poll(client, boo, after=got["cursor"])["messages"] == []
    assert post(client, SOCIAL + "say", {"to": "Boo", "text": "   "}, mei, 400)["detail"] == "Type a message first."
    assert "under 200" in post(client, SOCIAL + "say", {"to": "Boo", "text": "a" * 201}, mei, 400)["detail"]
    # one a second at most
    post(client, SOCIAL + "say", {"to": "Mei", "text": "ok"}, boo)
    assert post(client, SOCIAL + "say", {"to": "Mei", "text": "ok again"}, boo, 429)["detail"] == "Slow down a little!"


def test_a_block_is_silent_and_stops_everything(setup):
    client, _ = setup
    mei, boo = friends(client)
    post(client, SOCIAL + "say", {"to": "Mei", "text": "hello"}, boo)
    post(client, SOCIAL + "block", {"name": "Boo"}, mei)
    me = poll(client, mei)
    assert me["friends"] == [] and me["blocked"] == ["Boo"] and me["messages"] == []
    # Boo: Mei's just not a friend any more; can't message; a new request looks sent but never arrives
    assert poll(client, boo)["friends"] == []
    post(client, SOCIAL + "say", {"to": "Mei", "text": "hey"}, boo, 403)
    assert post(client, SOCIAL + "add", {"name": "Mei"}, boo)["state"] == "sent"
    assert poll(client, mei)["asked"] == []
    assert "blocked" in post(client, SOCIAL + "add", {"name": "Boo"}, mei, 400)["detail"]
    # unblocking: back to strangers (friends again only if both say yes)
    post(client, SOCIAL + "unblock", {"name": "Boo"}, mei)
    assert poll(client, mei)["blocked"] == [] and poll(client, mei)["friends"] == []


def test_party_invites_only_from_a_friend_in_a_real_party(setup):
    client, _ = setup
    mei, boo = friends(client)
    cy = player(client, "Cyd")
    room = post(client, ROOM + "create", {"name": "Mei", "party": 2})
    body = {"to": "Boo", "code": room["code"], "room": room["token"]}
    post(client, SOCIAL + "invite", {**body, "to": "Cyd"}, mei, 403)
    post(client, SOCIAL + "invite", {**body, "room": "x" * 24}, mei, 404)
    post(client, SOCIAL + "invite", body, mei)
    [invite] = poll(client, boo)["invites"]
    assert (invite["from"], invite["code"]) == ("Mei", room["code"])
    assert poll(client, boo)["invites"] == [invite]    # (still there: the phone shows each id once)
    post(client, SOCIAL + "invite", body, mei)         # (asked again: a new one, the old one replaced)
    assert [i["id"] for i in poll(client, boo)["invites"]] != [invite["id"]]
    for k in range(3):
        post(client, ROOM + "join", {"code": room["code"], "name": f"P{k}", "party": 2})
    assert post(client, SOCIAL + "invite", body, mei, 400)["detail"] == "Your party is full."
    assert poll(client, cy)["invites"] == []


def test_a_report_keeps_the_conversation_for_the_owner_and_deleting_an_account_forgets_its_friends(setup):
    client, arcade = setup
    mei, boo = friends(client)
    post(client, SOCIAL + "say", {"to": "Mei", "text": "send me a photo"}, boo)
    post(client, SOCIAL + "report", {"name": "Boo"}, mei)
    social = next(c.cell_contents for r in client.app.routes if getattr(r, "path", "") == SOCIAL + "{what}"
                  for c in (r.endpoint.__closure__ or []) if type(c.cell_contents).__name__ == "RushSocial")
    [report] = social.reports()
    assert (report["reporter"], report["target"]) == ("Mei", "Boo")
    assert [(m["from"], m["text"]) for m in report["messages"]] == [("Boo", "send me a photo")]
    social.dismiss(report["id"])
    assert social.reports() == []
    # Boo deletes his account: his friendships, blocks and messages go too (the report stays, by name)
    post(client, SOCIAL + "block", {"name": "Boo"}, mei)
    post(client, ACCOUNT + "delete", {"password": "secret-Boo"}, boo)
    with sqlite3.connect(arcade.path) as db:
        for table in ("rush_friends", "rush_blocks", "rush_messages"):
            assert db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 0, table
        assert db.execute("SELECT COUNT(*) FROM rush_reports").fetchone()[0] == 1
    assert poll(client, mei)["blocked"] == []


def test_the_filter_leaves_ordinary_chat_alone():
    for ok in ("Need eggs!", "Dickson's cocktail class in Essex", "shiitake on the claypot", "day 12, 3 stars",
               "I scored 150 today", "Fukuoka trip", "Chee Keong is here", "wah sial so fast"):
        assert clean_chat(ok) == ok
    for rude, out in (("f u c k off", "* * * * off"), ("sh!t", "****"), ("knn la", "*** la"), ("CB", "**"),
                      ("fuuuuck", "*******"), ("add me tele: @kid", "add me •••"), ("a.b@gmail.com pls", "••• pls"),
                      ("mysite dot com", "•••")):
        assert clean_chat(rude) == out
    with pytest.raises(ChatError):
        clean_chat("​​")


def test_a_username_strangers_will_see_is_nothing_rude_and_no_contact_details(setup):
    client, _ = setup
    for bad in ("fuck.you", "add.me.on.tele", "tele_kid123", "whatsapp4fun", "kid.com", "call-91234567", "c.b", "knn_boy"):
        for path in (ACCOUNT, "/ai/arcade/account/"):
            r = post(client, path + "signup", {"username": bad, "password": "secret-123"}, status=400)
            assert "another username" in r["detail"], bad
    for ok in ("Mei", "chee_keong", "Dickson88", "shiitake.fan", "telemachus"):
        post(client, ACCOUNT + "signup", {"username": ok, "password": "secret-123"})


def test_lookalike_letters_accents_and_symbols_do_not_get_past_the_filter():
    for sneaky, out in (("fuсk you", "**** you"),          # (Cyrillic с)
                        ("ѕһіт happens", "**** happens"),   # (all Cyrillic)
                        ("ｆｕｃｋ", "****"), ("𝐟𝐮𝐜𝐤 off", "**** off"), ("fúck", "****"), ("ρorn", "****"),
                        ("кnn", "***"), ("sh#t", "****"), ("what the f**k", "what the ****"), ("f*cking hell", "****ing hell"),
                        ("go www.еvil.cοm", "go •••")):
        assert clean_chat(sneaky) == out, sneaky
    # other languages, accents, emoji and maths come through exactly as typed
    for fine in ("我们一起玩吧！今天的鸡饭很好吃，你要来吗？", "நான் வருகிறேன்", "Saya nak main", "José and Zoë", "👍🎉",
                 "привет друг", "Γειά σου φίλε", "naïve café", "5*3=15", "a*b"):
        assert clean_chat(fine) == fine, fine


def test_board_and_party_names_read_lookalike_letters_too():
    from hh.arcade import clean_arcade_name
    from hh.chat_filter import unfit_username
    assert clean_arcade_name("Fuсker") == "" and clean_arcade_name("кnn boy") == ""
    assert clean_arcade_name("José") == "José" and clean_arcade_name("Chee Keong") == "Chee Keong"
    assert unfit_username("kаnina") and not unfit_username("Zoe.88")


def test_a_party_shows_who_is_signed_in_so_cooks_can_add_each_other(setup):
    client, _ = setup
    mei, boo = player(client, "Mei"), player(client, "Boo")
    room = post(client, ROOM + "create", {"name": "Mei", "party": 2, "account": mei})
    post(client, ROOM + "join", {"code": room["code"], "name": "Boo", "party": 2, "account": boo})
    post(client, ROOM + "join", {"code": room["code"], "name": "Guest", "party": 2})
    post(client, ROOM + "join", {"code": room["code"], "name": "Faker", "party": 2, "account": "hr_not-a-real-login"})
    info = post(client, ROOM + "pull", {"code": room["code"], "token": room["token"], "after": 0})
    assert [(p["name"], p.get("user")) for p in info["players"]] == [("Mei", "Mei"), ("Boo", "Boo"), ("Guest", None), ("Faker", None)]
    assert post(client, SOCIAL + "add", {"name": "Boo"}, mei)["state"] == "sent"


def test_a_phone_waiting_for_news_hears_at_once(setup, monkeypatch):
    import threading, time as _time
    import hh.api
    client, _ = setup
    mei, boo = friends(client)
    v = poll(client, boo)["v"]
    # nothing new: a waiting check-in is answered after the wait
    monkeypatch.setattr(hh.api, "SOCIAL_WAIT", 0.6)
    t0 = _time.monotonic()
    poll(client, boo, v=v)
    assert _time.monotonic() - t0 >= 0.5
    # an invite while Boo waits: answered at once (well before the wait is up), with the invite
    monkeypatch.setattr(hh.api, "SOCIAL_WAIT", 8)
    room = post(client, ROOM + "create", {"name": "Mei", "party": 2})
    later = threading.Timer(0.5, lambda: post(client, SOCIAL + "invite", {"to": "Boo", "code": room["code"], "room": room["token"]}, mei))
    later.start()
    t0 = _time.monotonic()
    got = poll(client, boo, v=v)
    assert _time.monotonic() - t0 < 2 and [i["from"] for i in got["invites"]] == ["Mei"] and got["v"] != v
    # a message, a friend request, a friend coming on: news too
    v = got["v"]
    post(client, SOCIAL + "say", {"to": "Boo", "text": "hi"}, mei)
    assert poll(client, boo)["v"] != v


def test_a_cooks_outfit_is_passed_on_as_ids_only(setup):
    client, _ = setup
    room = post(client, ROOM + "create", {"name": "Mei", "party": 2, "look": {"hat": "chefHat", "apron": "redApron"}})
    post(client, ROOM + "join", {"code": room["code"], "name": "Boo", "party": 2,
                                 "look": {"hat": "<b>hi</b>", "apron": "x" * 40, "shoes": "redShoes", "extra": "towel"}})
    post(client, ROOM + "join", {"code": room["code"], "name": "Cyd", "party": 2, "look": "not a look"})
    info = post(client, ROOM + "pull", {"code": room["code"], "token": room["token"], "after": 0})
    assert [p.get("look") for p in info["players"]] == [{"hat": "chefHat", "apron": "redApron"}, {"extra": "towel"}, None]


def test_a_title_reaches_friends_as_an_id_only(setup):
    client, _ = setup
    mei, boo = friends(client)
    poll(client, boo, status={"state": "home", "title": "tKopitiam"})
    assert poll(client, mei)["friends"][0]["title"] == "tKopitiam"
    poll(client, boo, status={"state": "home", "title": "<b>rude</b>"})
    assert "title" not in poll(client, mei)["friends"][0]
