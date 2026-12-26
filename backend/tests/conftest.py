import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.db.base import Base
from app.db.session import engine
from app.llm.base import KbEntryForPrompt
from app.main import app


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture
def entries() -> list[KbEntryForPrompt]:
    # Deliberately out of order: code must sort by id.
    return [
        KbEntryForPrompt(3, "How do I buy shares?", "Through a broker."),
        KbEntryForPrompt(1, "When are dividends paid?", "Once a year."),
        KbEntryForPrompt(2, "Where is the annual report?", "On the investor site."),
    ]


@pytest.fixture(scope="session")
def database() -> None:
    """Skips tests marked db when DATABASE_URL is unreachable (CI provides Postgres)."""
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except OperationalError:
        pytest.skip("database not reachable")


@pytest.fixture
def sqlite_engine(tmp_path):
    """A file database, so a second Session only sees committed rows (unlike :memory:)."""
    test_engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}")
    Base.metadata.create_all(test_engine)
    yield test_engine
    test_engine.dispose()


@pytest.fixture
def db(sqlite_engine):
    with Session(sqlite_engine, expire_on_commit=False) as session:
        yield session
