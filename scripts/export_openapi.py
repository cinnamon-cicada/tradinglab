"""Write the OpenAPI document that the web client types are generated from."""

import json
from pathlib import Path

from tradinglab_api.main import create_app
from tradinglab_core.settings import Settings

ROOT = Path(__file__).resolve().parents[1]
app = create_app(Settings(data_mode="fixtures"))
(ROOT / "apps" / "api" / "openapi.json").write_text(json.dumps(app.openapi(), indent=2) + "\n")
print("wrote apps/api/openapi.json")
