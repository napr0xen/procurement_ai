import itertools
import os

# Tests need a throwaway PostgreSQL database; it is wiped on every run.
os.environ["PV_DATABASE_URL"] = os.environ.get(
    "PV_TEST_DATABASE_URL", "postgresql+psycopg://pv:devpass@127.0.0.1:55432/pv_test"
)
os.environ["PV_SECRET_KEY"] = "test-only-secret-key-0123456789abcdef"
os.environ["PV_STORAGE_DIR"] = "storage/test"

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.db import engine
from app.main import app
from app.security import login_limit

_emails = itertools.count(1)


@pytest.fixture(scope="session")
def database():
    assert engine.url.database.endswith("_test"), "refusing to wipe a database that is not a test database"
    with engine.begin() as conn:
        conn.execute(text("drop schema public cascade; create schema public"))
    command.upgrade(Config("alembic.ini"), "head")


class Api:
    def __init__(self, client, token=None):
        self.client, self.token = client, token

    def request(self, method, path, expect=None, **kw):
        headers = {"Authorization": f"Bearer {self.token}"} if self.token else {}
        r = self.client.request(method, f"/api{path}", headers=headers, **kw)
        if expect is None:
            assert r.status_code < 300, f"{method} {path} -> {r.status_code} {r.text}"
        else:
            assert r.status_code == expect, f"{method} {path} -> {r.status_code} {r.text}"
        return r.json() if r.headers.get("content-type", "").startswith("application/json") else r.content

    get = lambda self, p, **kw: self.request("GET", p, **kw)
    post = lambda self, p, **kw: self.request("POST", p, **kw)
    patch = lambda self, p, **kw: self.request("PATCH", p, **kw)
    put = lambda self, p, **kw: self.request("PUT", p, **kw)

    def upload(self, name, data, expect=None, **form):
        return self.request(
            "POST",
            "/documents",
            expect=expect,
            files={"file": (name, data)},
            data={k: str(v) for k, v in form.items()},
        )

    def add_user(self, role):
        role_id = next(r["id"] for r in self.get("/roles") if r["name"] == role)
        email = f"user{next(_emails)}@example.com"
        self.post(
            "/users",
            json={"name": role, "email": email, "password": "correct horse battery", "role_id": role_id},
        )
        login_limit.hits.clear()
        token = Api(self.client).post(
            "/auth/login", json={"email": email, "password": "correct horse battery"}
        )["token"]
        return Api(self.client, token)


@pytest.fixture(scope="session")
def client(database):
    with TestClient(app) as c:
        yield c


@pytest.fixture
def new_org(client):
    def make(name="Test Org"):
        login_limit.hits.clear()
        body = {
            "organisation": name,
            "name": "Admin",
            "email": f"admin{next(_emails)}@example.com",
            "password": "correct horse battery",
        }
        return Api(client, Api(client).post("/auth/register", json=body)["token"])

    return make
