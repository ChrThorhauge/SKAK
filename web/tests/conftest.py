import pytest

from app import create_app


@pytest.fixture
def app(tmp_path):
    return create_app({
        "TESTING": True,
        "SECRET_KEY": "test-secret",
        "DATA_DIR": str(tmp_path),
        "DEV_ADMIN_BYPASS": True,
        # The web tests check the game flow, not the engine: use a computer that always
        # returns a legal move, so they don't break while Ingebot.py is being written.
        "AI_VERSIONS": {"Engine": "ai_random", "Random": "ai_random"},
        "DEFAULT_AI_VERSION": "Engine",
    })


@pytest.fixture
def make_client(app):
    """make_client("alice") -> test client logged in as a freshly registered user."""
    def _make(username=None, password="secret123"):
        client = app.test_client()
        if username:
            r = client.post("/register", data={"username": username, "password": password,
                                               "password2": password})
            assert r.status_code == 302, r.data
        return client
    return _make
