import pytest

from app.agent import ListingSupervisor
from app.config import Settings
from app.llm import OfflineModel
from app.seed import seed
from app.store import MemoryStore

FACTS_OLD_FLOOD = {"address": "100 Demo Street", "city": "Demo City", "state": "DS", "year_built": 1960,
                   "beds": 3, "baths": 2, "sqft": 1600, "flood_zone": True, "hoa": False, "solar_panels": False}
FACTS_NEW_HOA_SOLAR = {"address": "200 Demo Avenue", "city": "Test Town", "state": "DT", "year_built": 2015,
                       "beds": 3, "baths": 2, "sqft": 1500, "flood_zone": False, "hoa": True, "solar_panels": True}


@pytest.fixture
def store():
    s = MemoryStore()
    seed(s)
    return s


@pytest.fixture
def settings():
    return Settings(max_photos=20)


@pytest.fixture
def supervisor(store, settings):
    return ListingSupervisor(store, OfflineModel(), settings)


def photos(n: int, prefix: str = "kit-"):
    return [{"photo_id": f"PH-{i:04d}", "hint": f"{prefix}{i:02d}"} for i in range(n)]
