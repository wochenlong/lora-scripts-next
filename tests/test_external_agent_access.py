import json
import logging
import os
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI, HTTPException

from mikazuki import agent_access as access


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(access, "_ROOT", tmp_path / "grants")


@pytest.fixture
def anyio_backend():
    return "asyncio"


def auth(grant):
    return {"Authorization": "Bearer " + grant["token"]}


def client(ip="127.0.0.1"):
    app = FastAPI()
    app.include_router(access.router, prefix="/api")
    transport = httpx.ASGITransport(app=app, client=(ip, 10000))
    return httpx.AsyncClient(transport=transport, base_url="http://localhost:28000/api/agent/")


@pytest.mark.anyio
async def test_pair_is_scoped_revocable_and_not_logged(tmp_path, caplog, monkeypatch):
    caplog.set_level(logging.INFO)
    one = access.pair("codex", ["resources.read"])
    two = access.pair("codex", ["jobs.read"])
    assert one["client_id"] != two["client_id"]
    assert one["token"].split(".")[-1] not in (access._ROOT / one["client_id"]).read_text()
    monkeypatch.setattr("mikazuki.system_resources.collect_resources", lambda: {"gpu": None})
    async with client() as api:
        cap = (await api.get("capabilities", headers=auth(one))).json()
        assert cap["instance_id"] == access.INSTANCE_ID
        assert cap["contract_version"] == "1.0"
        assert [t["id"] for t in cap["tools"]] == ["get_resources"]
        assert cap["tools"][0]["input_schema"]["additionalProperties"] is False
        assert (await api.get("resources", headers=auth(one))).json() == {"gpu": None}
        assert not (await api.get("capabilities", headers=auth(two))).json()["tools"]
        assert (await api.get("resources", headers=auth(two))).status_code == 403
        access.revoke(one["client_id"])
        assert (await api.get("resources", headers=auth(one))).status_code == 401
        assert (await api.get("capabilities", headers=auth(two))).status_code == 200
    assert one["token"] not in caplog.text
    assert two["token"] not in caplog.text


@pytest.mark.anyio
async def test_expired_malformed_and_remote_rejected(monkeypatch):
    grant = access.pair("local-reader", ["jobs.read"])
    async with client() as api:
        for header in ({}, {"Authorization": "Bearer internal-plugin"},
                       {"Authorization": "Bearer " + grant["token"][:-1] + "!"}):
            assert (await api.get("capabilities", headers=header)).status_code == 401
        for name in ["Origin", "Sec-Fetch-Site", "X-Forwarded-For", "Host"]:
            result = await api.get("capabilities", headers={**auth(grant), name: "untrusted.invalid"})
            assert result.status_code == 403
        monkeypatch.setattr(access, "time", SimpleNamespace(time=lambda: grant["expires_at"]))
        assert (await api.get("capabilities", headers=auth(grant))).status_code == 401
    async with client("192.0.2.1") as api:
        assert (await api.get("capabilities", headers=auth(grant))).status_code == 403


def test_directories_and_separate_permissions(tmp_path):
    target = tmp_path / "allowed"
    target.mkdir()
    p = access.Principal("id", "codex", frozenset(["datasets.read"]), (tmp_path,))
    assert p.directory(0, "allowed") == target
    for scope in ["training.start", "assets.download", "images.send", "datasets.write", "jobs.cancel"]:
        with pytest.raises(HTTPException):
            p.require(scope)
    for index, path in [(0, "../"), (0, "..\\x"), (0, "/"), (0, "C:config"),
                        (0, "\\\\server\\folder"), (-1, "."), (1, "."), (0, "absent")]:
        with pytest.raises(HTTPException):
            p.directory(index, path)
    with pytest.raises(HTTPException):
        p.directory(0, "allowed", write=True)
    with pytest.raises(ValueError):
        access.pair("client", ["training.start"])
    with pytest.raises(ValueError):
        access.revoke("../file")


def test_reparse_ancestor_denied(tmp_path, monkeypatch):
    subdir = tmp_path / "images"
    subdir.mkdir()
    original = Path.lstat

    def fake(path):
        if path == tmp_path:
            return SimpleNamespace(st_mode=original(path).st_mode, st_file_attributes=0x400)
        return original(path)

    monkeypatch.setattr(Path, "lstat", fake)
    with pytest.raises(ValueError):
        access.pair("client", ["datasets.read"], [subdir])


def test_real_link_is_rejected(tmp_path):
    target = tmp_path / "target"
    target.mkdir()
    link = tmp_path / "link"
    if os.name == "nt":
        import _winapi
        _winapi.CreateJunction(str(target), str(link))
    else:
        link.symlink_to(target, target_is_directory=True)
    p = access.Principal("client", "test", frozenset(["datasets.read"]), (tmp_path,))
    with pytest.raises(HTTPException):
        p.directory(0, "link")


def test_local_pair_cli(monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["agent_access", "pair", "Codex", "--scope", "jobs.read"])
    access.main()
    grant = json.loads(capsys.readouterr().out)
    monkeypatch.setattr("sys.argv", ["agent_access", "revoke", grant["client_id"]])
    access.main()
    assert not (access._ROOT / grant["client_id"]).exists()
