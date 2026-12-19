import json
import sys
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings
from app.core.security import hash_password
from app.database.base import Base
from app.database.session import get_db
from app.main import app
from app.models import Role, User


@pytest.fixture(scope="module")
def test_db_path(tmp_path_factory):
    return tmp_path_factory.mktemp("tw_test") / "test.db"


@pytest.fixture(scope="module")
def client(test_db_path):
    settings = get_settings()
    settings.ENVIRONMENT = "test"
    test_engine = create_engine(f"sqlite:///{test_db_path.as_posix()}", connect_args={"check_same_thread": False})
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)
    Base.metadata.create_all(bind=test_engine)

    db = TestingSession()
    r_admin = Role(name="ADMIN", description="Admin")
    r_off = Role(name="LAND_OFFICER", description="Officer")
    r_view = Role(name="VIEWER", description="Viewer")
    db.add_all([r_admin, r_off, r_view])
    db.flush()
    db.add_all([
        User(email="admin@test.local", full_name="Test Admin", password_hash=hash_password("AdminPass123"), role_id=r_admin.id, is_active=True),
        User(email="officer@test.local", full_name="Test Officer", password_hash=hash_password("OfficerPass123"), role_id=r_off.id, is_active=True),
        User(email="viewer@test.local", full_name="Test Viewer", password_hash=hash_password("ViewerPass123"), role_id=r_view.id, is_active=True),
    ])
    db.commit()
    db.close()

    def override_get_db():
        s = TestingSession()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as tc:
        yield tc
    app.dependency_overrides.clear()


def _login(client: TestClient, email: str, password: str) -> dict:
    r = client.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture(scope="module")
def admin_headers(client):
    tok = _login(client, "admin@test.local", "AdminPass123")["access_token"]
    return {"Authorization": f"Bearer {tok}"}


@pytest.fixture(scope="module")
def officer_headers(client):
    tok = _login(client, "officer@test.local", "OfficerPass123")["access_token"]
    return {"Authorization": f"Bearer {tok}"}


@pytest.fixture(scope="module")
def viewer_headers(client):
    tok = _login(client, "viewer@test.local", "ViewerPass123")["access_token"]
    return {"Authorization": f"Bearer {tok}"}
