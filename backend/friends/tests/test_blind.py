import pytest

from tests_support.factories import make_member, make_user

pytestmark = pytest.mark.django_db


def test_blind_room(api):
    assert api(make_user()).post("/blind/join").status_code == 403
    men = [api(make_member()) for _ in range(6)]
    women = [api(make_member(gender="FEMALE")) for _ in range(5)]
    for person in men + women:
        assert person.get("/blind").json()["state"] == "profile"
        person.post("/blind/prepare")
    first = men[0].post("/blind/join").json()
    assert men[0].post("/blind/join").json() == first
    men[0].post("/me/relationship", {"status": "COUPLE"})
    assert men[0].post("/blind/join").status_code == 403
    men[0].post("/me/relationship", {"status": "LATER"})
    assert men[0].get("/blind").json()["state"] == "profile"
    assert men[0].post("/blind/join").status_code == 403
    assert men[0].post("/blind/prepare").json()["state"] == "idle"
    men[0].post("/blind/join")
    assert men[0].post("/blind/leave").json()["state"] == "idle"
    for person in men + women[:-1]:
        person.post("/blind/join")
    room = men[0].get("/blind").json()
    assert room["state"] == "waiting" and room["men"] == 5 and room["women"] == 4
    message = {"room": room["id"], "body": "이번 주말에 뭐 하세요?"}
    assert men[0].post("/blind/messages", message).status_code == 409
    assert women[-1].post("/blind/join").json()["state"] == "active"
    assert men[-1].post("/blind/messages", message).status_code == 409
    assert men[0].post("/blind/messages", message).json()["messages"][0]["mine"]
    line = women[0].get("/blind").json()["messages"][0]
    assert set(line) == {"id", "alias", "mine", "body"}
    assert not line["mine"] and line["body"] == message["body"]
    target = women[0].get("/blind").json()["alias"]
    choice = {"room": room["id"], "alias": target}
    assert men[0].post("/blind/select", choice).json()["partner"] is None
    assert men[0].post("/blind/select", {**choice, "alias": women[1].get("/blind").json()["alias"]}).status_code == 409
    reciprocal = women[0].post("/blind/select", {**choice, "alias": room["alias"]})
    assert reciprocal.json()["partner"]
    assert men[0].get("/blind").json()["partner"]
    assert not men[1].get("/blind").json()["partner"]
    women[0].post("/me/relationship", {"status": "COUPLE"})
    assert women[0].get("/blind").json()["state"] == "couple"
    assert women[0].post("/blind/messages", message).status_code == 409
    assert women[0].post("/blind/join").status_code == 403
    assert women[0].post("/blind/prepare").status_code == 403
    men[0].post("/blind/leave")
    assert men[0].post("/blind/messages", message).status_code == 409
    assert men[0].get("/blind").json()["messages"] == []
    assert men[0].post("/blind/join").json()["id"] != room["id"]
