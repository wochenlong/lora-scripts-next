import httpx
import pytest

from mikazuki import agent_access as access
from mikazuki.app.application import app


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_post_contracts_and_exact_scopes(monkeypatch, tmp_path):
    monkeypatch.setattr(access, "_ROOT", tmp_path / "grants")
    transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 12001))
    async with httpx.AsyncClient(transport=transport, base_url="http://localhost:28000") as api:
        async def tools(*scopes):
            grant = access.pair("agent", scopes, [tmp_path])
            api.headers["Authorization"] = "Bearer " + grant["token"]
            result = await api.get("/api/agent/capabilities")
            return {t["id"]: t for t in result.json()["tools"]}

        partial = await tools("training.start", "datasets.read")
        assert "get_training_catalog" in partial
        assert not {"prepare_dataset", "plan_training", "dry_run_training"}.intersection(partial)
        denied = await api.post("/api/engines/kohya/dry-run", json={"config": {}})
        assert denied.status_code == 403
        full = await tools("training.start", "datasets.read", "datasets.write")
        assert set(full["plan_training"]["permissions"]) == {"training.start", "datasets.read", "datasets.write"}
        assert set(full["submit_training"]["input_schema"]["required"]) == {"plan_id", "call_id"}
        assert full["trial_tag"]["input_schema"]["properties"]["body"]["properties"]["mode"]["default"] == "tag"
        assert (await api.get("/api/agent/catalog?root=0&target=full")).status_code == 422
        assert (await api.post("/api/engines/kohya/dry-run", json={"config": {}})).status_code == 422
