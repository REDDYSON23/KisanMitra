import sys
import asyncio
from pathlib import Path

import httpx
import pytest

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))


def api_request(method, path, **kwargs):
    """Send an in-process ASGI request without binding a test socket."""
    from app.main import app

    async def send():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.request(method, path, **kwargs)

    return asyncio.run(send())


@pytest.fixture(autouse=True)
def reset_provider_state(monkeypatch, tmp_path):
    """Keep API tests isolated from developer provider configuration and prior calls."""
    monkeypatch.setenv("FARM_DB_PATH", str(tmp_path / "farms.sqlite3"))
    monkeypatch.setenv("MARKET_DB_PATH", str(tmp_path / "market.sqlite3"))
    from app.api import routes
    from app import main as main_app
    from app.database import Database
    from app.providers.base import UnconfiguredProvider
    from app.repositories import ObservationRepository
    from app.providers.registry import SOURCE_TYPES

    for source in SOURCE_TYPES:
        monkeypatch.delenv(f"{source.upper()}_API_URL", raising=False)
        monkeypatch.delenv(f"{source.upper()}_API_KEY", raising=False)
        monkeypatch.delenv(f"{source.upper()}_PROVIDER", raising=False)
    routes.registry.providers = {source: UnconfiguredProvider(source) for source in SOURCE_TYPES}
    routes.ingestion._last_successful.clear()
    routes.ingestion._last_observation.clear()
    routes.ingestion._connection.clear()
    routes.ingestion._last_attempt.clear()
    routes.ingestion._cached_results.clear()
    repository = ObservationRepository(Database("sqlite://"))
    repository.initialize()
    monkeypatch.setattr(routes, "repository", repository)
    monkeypatch.setattr(main_app, "repository", repository)
    yield
