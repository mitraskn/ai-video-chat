import pytest


# make_user is a shared fixture in conftest.py


def send(sender, receiver):
    return sender.client.post("/friend-requests", json={"receiver_id": receiver.id})


def incoming_ids(user):
    return [r["id"] for r in user.client.get("/friend-requests/incoming").json()]


def friend_names(user):
    return [f["name"] for f in user.client.get("/friends").json()]


def relationship_with(user, other):
    people = user.client.get("/users").json()
    return next(p["relationship"] for p in people if p["id"] == other.id)


# ---------- Not logged in ----------


@pytest.mark.parametrize(
    "method, path",
    [
        ("get", "/users"),
        ("post", "/friend-requests"),
        ("get", "/friend-requests/incoming"),
        ("get", "/friend-requests/outgoing"),
        ("post", "/friend-requests/1/accept"),
        ("post", "/friend-requests/1/reject"),
        ("get", "/friends"),
    ],
)
def test_not_logged_in_401(client, method, path):
    if method == "post":
        response = client.post(path, json={"receiver_id": 1})
    else:
        response = client.get(path)

    assert response.status_code == 401


# ---------- Sending requests ----------


def test_send_request(make_user):
    alice, bob = make_user("Alice"), make_user("Bob")

    response = send(alice, bob)

    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "pending"
    assert body["receiver_id"] == bob.id
    assert body["sender"] == {"id": alice.id, "name": "Alice"}  # no email: not friends yet


def test_cannot_send_twice(make_user):
    alice, bob = make_user("Alice"), make_user("Bob")
    send(alice, bob)

    response = send(alice, bob)

    assert response.status_code == 400
    assert response.json() == {"detail": "Friend request already sent"}


def test_cannot_send_back_when_pending_from_other_side(make_user):
    alice, bob = make_user("Alice"), make_user("Bob")
    send(alice, bob)

    response = send(bob, alice)

    assert response.status_code == 400
    assert "already sent you a friend request" in response.json()["detail"]


def test_cannot_send_to_self(make_user):
    alice = make_user("Alice")

    response = send(alice, alice)

    assert response.status_code == 400
    assert response.json() == {"detail": "You can't send a friend request to yourself"}


def test_cannot_send_to_unknown_user(make_user):
    alice = make_user("Alice")

    response = alice.client.post("/friend-requests", json={"receiver_id": 9999})

    assert response.status_code == 404


def test_cannot_send_to_unverified_user(make_user):
    alice, carol = make_user("Alice"), make_user("Carol", verified=False)

    assert send(alice, carol).status_code == 404


def test_cannot_send_when_already_friends(make_user):
    alice, bob = make_user("Alice"), make_user("Bob")
    request_id = send(alice, bob).json()["id"]
    bob.client.post(f"/friend-requests/{request_id}/accept")

    # Neither direction is allowed now
    assert send(alice, bob).json() == {"detail": "You are already friends"}
    assert send(bob, alice).json() == {"detail": "You are already friends"}


def test_can_send_again_after_rejection(make_user):
    alice, bob = make_user("Alice"), make_user("Bob")
    request_id = send(alice, bob).json()["id"]
    bob.client.post(f"/friend-requests/{request_id}/reject")

    response = send(alice, bob)

    assert response.status_code == 201
    assert response.json()["id"] != request_id  # a new request
    assert incoming_ids(bob) == [response.json()["id"]]


# ---------- Incoming, accept, reject ----------


def test_incoming_shows_pending_requests_to_me(make_user):
    alice, bob, carol = make_user("Alice"), make_user("Bob"), make_user("Carol")
    request_id = send(alice, bob).json()["id"]
    send(carol, alice)  # sent to Alice, not Bob

    incoming = bob.client.get("/friend-requests/incoming").json()

    assert [r["id"] for r in incoming] == [request_id]
    assert incoming[0]["sender"]["name"] == "Alice"
    assert incoming_ids(alice) != []  # Alice sees Carol's request instead


def test_outgoing_shows_my_pending_requests(make_user):
    alice, bob, carol = make_user("Alice"), make_user("Bob"), make_user("Carol")
    request_id = send(alice, bob).json()["id"]
    send(carol, alice)  # sent TO Alice: not in her outgoing list

    outgoing = alice.client.get("/friend-requests/outgoing").json()

    assert [r["id"] for r in outgoing] == [request_id]
    assert outgoing[0]["receiver"] == {"id": bob.id, "name": "Bob"}  # no email: not friends yet
    assert bob.client.get("/friend-requests/outgoing").json() == []


def test_outgoing_hides_answered_requests(make_user):
    alice, bob, carol = make_user("Alice"), make_user("Bob"), make_user("Carol")
    to_bob = send(alice, bob).json()["id"]
    to_carol = send(alice, carol).json()["id"]
    bob.client.post(f"/friend-requests/{to_bob}/accept")
    carol.client.post(f"/friend-requests/{to_carol}/reject")

    assert alice.client.get("/friend-requests/outgoing").json() == []


def test_accept(make_user):
    alice, bob = make_user("Alice"), make_user("Bob")
    request_id = send(alice, bob).json()["id"]

    response = bob.client.post(f"/friend-requests/{request_id}/accept")

    assert response.status_code == 200
    assert response.json()["status"] == "accepted"
    assert incoming_ids(bob) == []  # no longer pending


def test_reject(make_user):
    alice, bob = make_user("Alice"), make_user("Bob")
    request_id = send(alice, bob).json()["id"]

    response = bob.client.post(f"/friend-requests/{request_id}/reject")

    assert response.status_code == 200
    assert response.json()["status"] == "rejected"
    assert incoming_ids(bob) == []
    assert friend_names(alice) == [] and friend_names(bob) == []


@pytest.mark.parametrize("action", ["accept", "reject"])
def test_only_receiver_can_answer(make_user, action):
    alice, bob, carol = make_user("Alice"), make_user("Bob"), make_user("Carol")
    request_id = send(alice, bob).json()["id"]

    # The sender can't answer their own request, and neither can an outsider
    for not_receiver in (alice, carol):
        response = not_receiver.client.post(f"/friend-requests/{request_id}/{action}")
        assert response.status_code == 403
        assert response.json() == {"detail": "Only the receiver can accept or reject this request"}

    assert incoming_ids(bob) == [request_id]  # still pending


def test_cannot_answer_twice(make_user):
    alice, bob = make_user("Alice"), make_user("Bob")
    request_id = send(alice, bob).json()["id"]
    bob.client.post(f"/friend-requests/{request_id}/accept")

    response = bob.client.post(f"/friend-requests/{request_id}/reject")

    assert response.status_code == 400
    assert response.json() == {"detail": "This request was already answered"}


def test_answer_unknown_request_404(make_user):
    bob = make_user("Bob")

    assert bob.client.post("/friend-requests/9999/accept").status_code == 404


# ---------- Friends list ----------


def test_friends_list_shows_both_sides(make_user):
    alice, bob, carol = make_user("Alice"), make_user("Bob"), make_user("Carol")
    request_id = send(alice, bob).json()["id"]
    bob.client.post(f"/friend-requests/{request_id}/accept")
    send(alice, carol)  # still pending: not a friend yet

    assert friend_names(alice) == ["Bob"]
    assert friend_names(bob) == ["Alice"]
    assert friend_names(carol) == []
    # No password data leaks in the list
    assert set(alice.client.get("/friends").json()[0]) == {"id", "name", "email"}


# ---------- GET /users (search + relationship) ----------


def test_users_lists_verified_users_except_me(make_user):
    alice = make_user("Alice")
    make_user("Bob")
    make_user("Carol", verified=False)

    names = [p["name"] for p in alice.client.get("/users").json()]

    assert names == ["Bob"]  # not Alice herself, not unverified Carol


def test_search_by_name_case_insensitive(make_user):
    alice = make_user("Alice")
    make_user("Bob")
    make_user("Bobby")
    make_user("Carol")

    names = [p["name"] for p in alice.client.get("/users", params={"search": "BOB"}).json()]

    assert names == ["Bob", "Bobby"]


def test_search_by_full_exact_email(make_user):
    alice = make_user("Alice")
    make_user("Bob")
    make_user("Carol")

    people = alice.client.get("/users", params={"search": "  Carol@Example.com "}).json()

    assert [p["name"] for p in people] == ["Carol"]  # capitals and spaces don't matter


@pytest.mark.parametrize("partial", ["carol@exa", "@example.com", "carol@", "example.com"])
def test_part_of_an_email_finds_nobody(make_user, partial):
    alice = make_user("Alice")
    make_user("Carol")

    assert alice.client.get("/users", params={"search": partial}).json() == []


def test_search_results_never_contain_emails(make_user):
    alice = make_user("Alice")
    make_user("Bob")
    make_user("Carol")

    for search in ["", "o", "carol@example.com"]:
        for person in alice.client.get("/users", params={"search": search}).json():
            assert set(person) == {"id", "name", "relationship"}
            assert "@" not in str(person)


def test_friend_requests_never_contain_emails(make_user):
    alice, bob = make_user("Alice"), make_user("Bob")
    send(alice, bob)

    for user, path in [(bob, "/friend-requests/incoming"), (alice, "/friend-requests/outgoing")]:
        assert "@" not in user.client.get(path).text


def test_friends_still_see_each_others_email(make_user):
    alice, bob = make_user("Alice"), make_user("Bob")
    request_id = send(alice, bob).json()["id"]
    bob.client.post(f"/friend-requests/{request_id}/accept")

    assert alice.client.get("/friends").json() == [{"id": bob.id, "name": "Bob", "email": "bob@example.com"}]


def test_search_no_match(make_user):
    alice = make_user("Alice")
    make_user("Bob")

    assert alice.client.get("/users", params={"search": "zzz"}).json() == []


def test_search_percent_sign_is_not_a_wildcard(make_user):
    alice = make_user("Alice")
    make_user("Bob")

    assert alice.client.get("/users", params={"search": "%"}).json() == []


def test_users_show_relationship(make_user):
    alice, bob, carol, dave = make_user("Alice"), make_user("Bob"), make_user("Carol"), make_user("Dave")
    request_id = send(alice, bob).json()["id"]
    bob.client.post(f"/friend-requests/{request_id}/accept")
    send(alice, carol)
    send(dave, alice)

    people = {p["name"]: p["relationship"] for p in alice.client.get("/users").json()}

    assert people == {
        "Bob": "friends",
        "Carol": "request_sent",
        "Dave": "request_received",
    }
    # And from the other side
    assert relationship_with(carol, alice) == "request_received"
    assert relationship_with(dave, alice) == "request_sent"


def test_relationship_back_to_none_after_rejection(make_user):
    alice, bob = make_user("Alice"), make_user("Bob")
    request_id = send(alice, bob).json()["id"]
    bob.client.post(f"/friend-requests/{request_id}/reject")

    assert relationship_with(alice, bob) == "none"
    assert relationship_with(bob, alice) == "none"
