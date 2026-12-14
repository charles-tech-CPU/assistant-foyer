from collections.abc import Iterator
from datetime import datetime
from zoneinfo import ZoneInfo

import httpx
import pytest
import respx
from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.db import new_session
from app.deps import get_http_client, get_now
from app.main import create_app

PARIS = ZoneInfo("Europe/Paris")
# Un mardi matin.
NOW = datetime(2027, 1, 19, 6, 0, tzinfo=PARIS)

CAL = "http://cal.test"
CAM = "http://cam.test"
FOOT = "http://foot.test"
TENNIS = "http://tennis.test"
LOL = "http://lol.test"
OLLAMA = "http://ollama.test"


@pytest.fixture
def settings() -> Settings:
    return Settings(
        database_url="sqlite://",
        calendar_url=CAL,
        camera_url=CAM,
        football_url=FOOT,
        tennis_url=TENNIS,
        lol_url=LOL,
        football_teams="Lyon,Paris Saint-Germain",
        lol_teams="Karmine Corp",
        child_name="Lea",
        # IA desactivee par defaut : les tests qui la veulent mettent settings.ollama_url = OLLAMA.
        ollama_url="",
        _env_file=None,
    )


@pytest.fixture
def clock() -> dict:
    """Heure courante modifiable par un test : clock["now"] = ..."""
    return {"now": NOW}


@pytest.fixture
def mock_http() -> Iterator[respx.MockRouter]:
    with respx.mock(assert_all_called=False) as router:
        yield router


@pytest.fixture
def client(settings: Settings, clock: dict, mock_http: respx.MockRouter) -> Iterator[TestClient]:
    app = create_app(settings, scheduler=False)
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_now] = lambda: clock["now"]

    def http() -> Iterator[httpx.Client]:
        with httpx.Client() as c:
            yield c

    app.dependency_overrides[get_http_client] = http
    with TestClient(app) as c:
        yield c


@pytest.fixture
def session(client: TestClient):
    with new_session() as s:
        yield s
