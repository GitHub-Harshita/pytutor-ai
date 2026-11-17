def test_signup_login_me(client):
    r = client.post("/api/auth/signup", json={"name": "Priya", "email": "Priya@School.edu", "password": "secret123"})
    assert r.status_code == 201
    assert r.json()["user"]["email"] == "priya@school.edu"  # normalised

    r = client.post("/api/auth/login", json={"email": "priya@school.edu", "password": "secret123"})
    assert r.status_code == 200
    token = r.json()["access_token"]

    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.json()["name"] == "Priya"


def test_duplicate_signup_and_wrong_password(client):
    body = {"name": "Dev", "email": "dev@x.com", "password": "secret123"}
    assert client.post("/api/auth/signup", json=body).status_code == 201
    assert client.post("/api/auth/signup", json=body).status_code == 409
    assert client.post("/api/auth/login", json={"email": "dev@x.com", "password": "nope-nope"}).status_code == 401


def test_protected_routes_need_token(client):
    assert client.get("/api/progress").status_code == 401
    assert client.get("/api/progress", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_validation(client):
    r = client.post("/api/auth/signup", json={"name": "A", "email": "not-an-email", "password": "1"})
    assert r.status_code == 422
