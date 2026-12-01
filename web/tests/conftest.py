import pytest

from app import create_app


@pytest.fixture
def app(tmp_path):
    return create_app({
        "TESTING": True,
        "SECRET_KEY": "test-secret",
        "DATA_DIR": str(tmp_path),
        "DEV_ADMIN_BYPASS": True,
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
