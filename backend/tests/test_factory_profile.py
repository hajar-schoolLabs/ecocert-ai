"""The factory profile: each factory reads and edits only its own."""
EMAIL = "profile@example.com"

NEW_PROFILE = {
    "name": "Atlas Works",
    "sector": "Steel",
    "country": "Morocco",
    "address": "Industrial zone, Agadir",
    "technical_contact": "Sara",
    "phone": "+212600000000",
}


def test_get_returns_the_own_profile(client, register_and_login):
    response = client.get("/api/factories/me", headers=register_and_login(EMAIL))

    assert response.status_code == 200
    assert response.json()["name"] == "Test Factory"


def test_put_updates_the_profile(client, register_and_login):
    headers = register_and_login(EMAIL)

    response = client.put("/api/factories/me", json=NEW_PROFILE, headers=headers)

    assert response.status_code == 200
    assert response.json()["sector"] == "Steel"
    assert client.get("/api/factories/me", headers=headers).json()["address"] == NEW_PROFILE["address"]


def test_put_refuses_an_empty_required_field(client, register_and_login):
    payload = {**NEW_PROFILE, "name": "   "}

    response = client.put("/api/factories/me", json=payload, headers=register_and_login(EMAIL))

    assert response.status_code == 422


def test_put_only_changes_the_own_factory(client, register_and_login):
    headers_a = register_and_login("a@example.com")
    headers_b = register_and_login("b@example.com")

    client.put("/api/factories/me", json=NEW_PROFILE, headers=headers_a)

    assert client.get("/api/factories/me", headers=headers_b).json()["name"] == "Test Factory"


def test_profile_needs_a_token(client):
    assert client.get("/api/factories/me").status_code == 401
