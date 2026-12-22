"""Regression tests for #531. Only loopback servers and synthetic images."""
import asyncio
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from PIL import Image

from mikazuki.llm.config import UnifiedConfigStore, config_revision
from mikazuki.llm.http import LLMRequestError
from mikazuki.llm.service import UnifiedLLMService
from mikazuki.tagger.caption_job import CaptionJobManager
from mikazuki.tagger.caption_store import CaptionJobStore


@pytest.fixture
def endpoints(tmp_path):
    hits = []
    servers = []
    for code in (401, 200):
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                if b"image_url" in body:
                    hits.append(self.server.status)
                self.send_response(self.server.status)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"choices": [{
                    "message": {"content": json.dumps({"caption": "A white square.", "language": "en"})},
                    "finish_reason": "stop",
                }]}).encode())

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        server.status = code
        threading.Thread(target=server.serve_forever, daemon=True).start()
        servers.append(server)

    image = tmp_path / "test.png"
    Image.new("RGB", (32, 32), "white").save(image)
    store = UnifiedConfigStore(tmp_path / "profiles.json")

    def configure(*routes):
        store.save({"local_fallback_enabled": False, "profiles": [
            {"id": name, "model": "vision", "source": source, "capabilities": ["vision"],
             "languages": ["en"], "endpoint": f"http://127.0.0.1:{servers[index].server_port}/v1/chat/completions"}
            for name, source, index in routes]})
        for profile in store.load()["profiles"]:
            store.record_verification(profile["id"], config_revision(profile), "vision")

    try:
        yield UnifiedLLMService(store), configure, image, hits
    finally:
        for server in servers:
            server.shutdown()
            server.server_close()


@pytest.mark.parametrize("fallback", [False, True])
def test_explicit_remote_never_sends_to_second_remote(endpoints, fallback):
    service, configure, image, hits = endpoints
    configure(("a", "remote", 0), ("b", "remote", 1))
    with pytest.raises(LLMRequestError):
        asyncio.run(service.complete_vision(image, "Describe.", profile_id="a", language="en",
                                            allow_local_fallback=fallback))
    assert hits == [401]


@pytest.mark.parametrize("restart", [False, True])
@pytest.mark.parametrize("source", ["managed-local", "remote"])
def test_legacy_retry_rejects_changed_destination(endpoints, tmp_path, restart, source):
    service, configure, image, hits = endpoints
    configure(("same", source, 0))
    jobs = CaptionJobStore(tmp_path / "jobs.sqlite3")
    manager = CaptionJobManager(service=service, job_store=jobs)
    manager.start({"profile_id": "same", "paths": [str(image)], "language": "en", "mode": "natural"})
    manager._thread.join(10)
    assert hits == [401]
    configure(("same", "remote", 1))
    if restart:
        manager = CaptionJobManager(service=service, job_store=jobs)
    try:
        manager.retry_failed()
    except RuntimeError as exc:
        assert "视觉模型配置已变化" in str(exc)
    else:
        manager._thread.join(10)
        pytest.fail(f"changed route accepted, image recipients: {hits}")
    assert hits == [401]
    assert not image.with_suffix(".txt").exists()


def test_retry_with_unchanged_local_profile_remains_available(endpoints, tmp_path):
    service, configure, image, hits = endpoints
    configure(("same", "managed-local", 0))
    jobs = CaptionJobStore(tmp_path / "retry.sqlite3")
    manager = CaptionJobManager(service=service, job_store=jobs)
    manager.start({"profile_id": "same", "paths": [str(image)], "mode": "natural"})
    manager._thread.join(10)
    restarted = CaptionJobManager(service=service, job_store=jobs)
    restarted.retry_failed()
    restarted._thread.join(10)
    assert hits == [401, 401]


def test_missing_snapshot_does_not_authorize_retry(endpoints):
    service, configure, image, hits = endpoints
    configure(("same", "remote", 1))
    manager = CaptionJobManager(service=service)
    with pytest.raises(RuntimeError, match="视觉模型配置已变化"):
        manager.start({"paths": [str(image)], "mode": "natural", "profile_id": "same"},
                      retry_failed=True)
    assert hits == []
