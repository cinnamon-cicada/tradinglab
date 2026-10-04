import pytest
from fastapi.testclient import TestClient

from tradinglab_api.main import create_app
from tradinglab_core.settings import Settings


@pytest.fixture
def fixture_client() -> TestClient:
    return TestClient(create_app(Settings(data_mode="fixtures")))
