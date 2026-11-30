"""💬 Players' feedback: checked, cleaned like chat, anonymous, capped; the owner sees it."""
import datetime as dt

from fastapi.testclient import TestClient
import pytest

from hh.accounts import Accounts
from hh.ai import AI
from hh.api import create_app
from hh.arcade import Arcade
from hh.rush_feedback import PER_DEVICE_PER_DAY, RushFeedback
from hh.store import Store

PHONE = "aZ09_-aZ09_-aZ09_-xy"
TODAY = dt.date(2026, 12, 1)


@pytest.fixture
def arcade(tmp_path):
    return Arcade(tmp_path / "arcade.db", secret=b"k" * 32)


def test_a_rating_then_its_note_and_the_note_is_cleaned(arcade):
    fb = RushFeedback(arcade)
    fb.record({"id": PHONE, "fid": "abc123", "rating": 3, "stall": "laksa", "level": 4, "build": 360}, TODAY)
    fb.record({"id": PHONE, "fid": "abc123", "rating": 3, "note": "so fun! add me on insta: @mei.cooks or www.x.com", "stall": "laksa"}, TODAY)
    s = fb.summary(30, TODAY)
    assert s["faces"] == {"fun": 1, "okay": 0, "not_fun": 0}
    assert len(s["notes"]) == 1 and "@mei" not in s["notes"][0]["note"] and "www.x.com" not in s["notes"][0]["note"]
    assert s["notes"][0]["note"].startswith("so fun!")


def test_bad_feedback_is_refused_and_a_phone_is_capped(arcade):
    fb = RushFeedback(arcade)
    for bad in ({"id": "short", "fid": "abc123", "rating": 3}, {"id": PHONE, "fid": "ABC!", "rating": 3}, {"id": PHONE, "fid": "abc123", "rating": 5},
                {"id": PHONE, "fid": "abc123", "rating": 2, "note": "x" * 500}, {"id": PHONE, "fid": "abc123", "rating": 2, "platform": "xbox"}):
        with pytest.raises(ValueError):
            fb.record(bad, TODAY)
    for k in range(PER_DEVICE_PER_DAY + 5):
        fb.record({"id": PHONE, "fid": f"f{k:04d}", "rating": 1}, TODAY)
    assert fb.summary(30, TODAY)["faces"]["not_fun"] == PER_DEVICE_PER_DAY


def test_the_owners_own_feedback_is_left_out_unless_asked(arcade):
    fb = RushFeedback(arcade)
    fb.record({"id": PHONE, "fid": "own001", "rating": 1, "note": "testing", "owner": True}, TODAY)
    assert fb.summary(30, TODAY)["faces"]["not_fun"] == 0 and fb.summary(30, TODAY, mine=True)["faces"]["not_fun"] == 1


def test_phones_send_it_through_the_public_gateway(arcade, tmp_path):
    with TestClient(create_app(Store(":memory:"), AI(base_url=""), Accounts(tmp_path / "accounts.db"), arcade=arcade, gate=True)) as c:
        r = c.post("/ai/arcade/hawker-rush/feedback", json={"id": PHONE, "fid": "pub001", "rating": 2}, headers={"Origin": "https://caspar5911.github.io"})
        assert r.status_code == 200
        assert c.post("/ai/arcade/hawker-rush/feedback", json={"id": PHONE, "fid": "pub001", "rating": 9}).status_code == 400
