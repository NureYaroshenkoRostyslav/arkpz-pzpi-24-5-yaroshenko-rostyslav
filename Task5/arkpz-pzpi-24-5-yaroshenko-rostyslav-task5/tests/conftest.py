from collections.abc import Callable, Iterator
from datetime import date, datetime
from io import BytesIO
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import get_password_hasher
from app.core.config import Settings, get_settings
from app.core.constants import Defaults
from app.core.enums import UserRole
from app.db.session import build_engine, build_session_factory, get_session
from app.main import create_app
from app.models import Base, User

API = get_settings().api_prefix
DEFAULT_PASSWORD = "Str0ngPassw0rd"


def make_jpeg(size: tuple[int, int] = (60, 40)) -> bytes:
    buffer = BytesIO()
    Image.new("RGB", size, "white").save(buffer, "JPEG")
    return buffer.getvalue()


def local_today() -> date:
    return datetime.now(ZoneInfo(Defaults.TIMEZONE)).date()


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    settings = get_settings()
    url = settings.test_database_url
    if not url:
        pytest.skip("TEST_DATABASE_URL is not configured")
    if url == settings.database_url:
        pytest.fail("TEST_DATABASE_URL must point to a separate database: the suite drops all tables")
    test_engine = build_engine(url)
    with test_engine.begin() as connection:
        connection.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))
    Base.metadata.drop_all(test_engine)
    Base.metadata.create_all(test_engine)
    yield test_engine
    test_engine.dispose()


@pytest.fixture
def session_factory(engine: Engine) -> Iterator[sessionmaker[Session]]:
    yield build_session_factory(engine)
    tables = ", ".join(table.name for table in Base.metadata.sorted_tables)
    with engine.begin() as connection:
        connection.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))


@pytest.fixture
def db(session_factory: sessionmaker[Session]) -> Iterator[Session]:
    session = session_factory()
    yield session
    session.close()


@pytest.fixture
def test_settings(tmp_path: Path) -> Settings:
    return get_settings().model_copy(
        update={"upload_dir": tmp_path / "uploads", "backup_dir": tmp_path / "backups"}
    )


@pytest.fixture
def client(session_factory: sessionmaker[Session], test_settings: Settings) -> Iterator[TestClient]:
    app = create_app(test_settings)

    def override_session() -> Iterator[Session]:
        session = session_factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_session] = override_session
    app.dependency_overrides[get_settings] = lambda: test_settings
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def create_user(db: Session) -> Callable[..., User]:
    def factory(
        email: str = "user@example.com",
        role: UserRole = UserRole.USER,
        password: str = DEFAULT_PASSWORD,
    ) -> User:
        user = User(
            email=email,
            password_hash=get_password_hasher().hash(password),
            full_name=email.split("@", maxsplit=1)[0],
            role=role,
        )
        db.add(user)
        db.commit()
        return user

    return factory


@pytest.fixture
def login(client: TestClient) -> Callable[[str], dict[str, str]]:
    def do_login(email: str, password: str = DEFAULT_PASSWORD) -> dict[str, str]:
        response = client.post(f"{API}/auth/login", json={"email": email, "password": password})
        assert response.status_code == 200, response.text
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    return do_login


@pytest.fixture
def user_headers(create_user: Callable[..., User], login: Callable[[str], dict[str, str]]) -> dict[str, str]:
    create_user("user@example.com")
    return login("user@example.com")


@pytest.fixture
def admin_headers(create_user: Callable[..., User], login: Callable[[str], dict[str, str]]) -> dict[str, str]:
    create_user("admin@example.com", UserRole.ADMIN)
    return login("admin@example.com")


@pytest.fixture
def drug(client: TestClient, admin_headers: dict[str, str]) -> dict[str, object]:
    response = client.post(
        f"{API}/drugs",
        headers=admin_headers,
        json={
            "trade_name": "Парацетамол",
            "dosage_form": "таблетки",
            "strength": "500 мг",
            "barcode": "4820000000017",
            "storage_temp_max": 25,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()
