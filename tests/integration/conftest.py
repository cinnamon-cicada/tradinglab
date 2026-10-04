import os

import pytest
from sqlalchemy import create_engine, text

from tradinglab_core.settings import Settings
from tradinglab_database.models import Base
from tradinglab_worker.jobs import bootstrap

TEST_URL = os.environ.get("TL_TEST_DATABASE_URL", "postgresql+psycopg://tl:tl@localhost:5432/tradinglab_test")


@pytest.fixture
def settings(tmp_path) -> Settings:
    try:
        engine = create_engine(TEST_URL)
        with engine.connect() as conn:
            conn.execute(text("select 1"))
    except Exception:  # pragma: no cover - environment dependent
        pytest.skip("PostgreSQL test database is unavailable")
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    engine.dispose()
    settings = Settings(database_url=TEST_URL, data_mode="database", connector_replay=True, _env_file=None)
    bootstrap(settings)
    return settings
