"""Local Agent grants. Pair/revoke from a trusted terminal, never over HTTP."""
from __future__ import annotations

import argparse
import hashlib
import ipaddress
import json
import logging
import os
import re
import secrets
import stat
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.routing import APIRoute
from pydantic.schema import field_schema

from mikazuki.instance_identity import INSTANCE_ID

SCOPES = frozenset({
    "resources.read", "datasets.read", "datasets.write", "training.start",
    "assets.download", "images.send", "jobs.read", "jobs.cancel",
    "engines.install", "training.resume", "artifacts.read",
})
_ROOT = Path.home() / ".next-trainer" / "agent" / INSTANCE_ID
_ID = re.compile(r"[0-9a-f]{32}")
_TOKEN = re.compile(r"Bearer nta1_([0-9a-f]{32})\.([A-Za-z0-9_-]{43})")
logger = logging.getLogger(__name__)
router = APIRouter(prefix="/agent", tags=["external-agent"])


def _safe_root(root: Path) -> Path:
    if not root.is_absolute() or ".." in root.parts or root.drive.startswith("\\\\"):
        raise ValueError("Expected an absolute local directory")
    for part in (*reversed(root.parents), root):
        entry = part.lstat()
        if (stat.S_ISLNK(entry.st_mode) or getattr(entry, "st_file_attributes", 0) & 0x400
                or not stat.S_ISDIR(entry.st_mode)):
            raise ValueError("Expected a directory without links")
    return root.resolve(strict=True)


@dataclass(frozen=True)
class Principal:
    client_id: str
    client: str
    scopes: frozenset[str]
    roots: tuple[Path, ...]

    def require(self, scope: str) -> None:
        if scope not in self.scopes:
            raise HTTPException(403, detail={"code": "SCOPE_DENIED"})

    def directory(self, root_index: int, relative: str = ".", *, write: bool = False) -> Path:
        """Check existing local directories only. A grant never authorizes raw shell access."""
        self.require("datasets.write" if write else "datasets.read")
        try:
            if not 0 <= root_index < len(self.roots):
                raise ValueError
            root = self.roots[root_index]
            parts = relative.replace("\\", "/").split("/")
            if any(not p or p == ".." or ":" in p or "\0" in p or
                   (p != "." and p.endswith((" ", "."))) for p in parts):
                raise ValueError
            candidate = _safe_root(root.joinpath(*parts))
            if candidate.is_relative_to(root):
                return candidate
        except (ValueError, OSError, RuntimeError):
            pass
        raise HTTPException(403, detail={"code": "DIRECTORY_DENIED"})


def pair(client: str, scopes, roots=(), ttl: int = 86400) -> dict:
    granted = frozenset(scopes)
    if not re.fullmatch(r"[\w .-]{1,64}", client) or not client.strip():
        raise ValueError("Invalid client name")
    if not granted or not granted <= SCOPES or not 1 <= ttl <= 30 * 86400:
        raise ValueError("Invalid grant or duration")
    paths = [str(_safe_root(Path(p))) for p in roots]
    if not paths and granted.intersection({"datasets.read", "datasets.write", "training.start", "images.send",
                                          "training.resume", "artifacts.read"}):
        raise ValueError("Please specify an authorized directory")
    _ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    _safe_root(_ROOT)
    client_id, secret = secrets.token_hex(16), secrets.token_urlsafe(32)
    expires = int(time.time()) + ttl
    record = dict(client=client, scopes=sorted(granted), roots=paths, expires_at=expires,
                  digest=hashlib.sha256(secret.encode()).hexdigest())
    fd = os.open(_ROOT / client_id, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(record, f)
    return dict(instance_id=INSTANCE_ID, client_id=client_id, expires_at=expires,
                token=f"nta1_{client_id}.{secret}")


def revoke(client_id: str) -> None:
    if not _ID.fullmatch(client_id):
        raise ValueError("Invalid client ID")
    if _ROOT.exists():
        _safe_root(_ROOT)
        (_ROOT / client_id).unlink(missing_ok=True)


def _local(request: Request) -> bool:
    try:
        if not request.client or not ipaddress.ip_address(request.client.host).is_loopback:
            return False
        if len(request.headers.getlist("host")) != 1:
            return False
        host = request.headers["host"]
        if not re.fullmatch(r"(?:localhost|127\.0\.0\.1|\[::1\])(?::\d{1,5})?", host, re.I):
            return False
        urlsplit("//" + host).port  # reject out-of-range ports
        return not any(name in request.headers for name in (
            "origin", "sec-fetch-site", "forwarded", "x-forwarded-for", "x-forwarded-host"))
    except ValueError:
        return False


def authenticate(request: Request) -> Principal:
    if not _local(request):
        raise HTTPException(403, detail={"code": "LOCAL_CLIENT_REQUIRED"})
    auth = request.headers.getlist("authorization")
    match = _TOKEN.fullmatch(auth[0]) if len(auth) == 1 else None
    if match:
        client_id, secret = match.groups()
        try:
            _safe_root(_ROOT)
            grant = _ROOT / client_id
            if not stat.S_ISREG(grant.lstat().st_mode):
                raise ValueError
            record = json.loads(grant.read_text(encoding="utf-8"))
            if (secrets.compare_digest(record["digest"], hashlib.sha256(secret.encode()).hexdigest())
                    and record["expires_at"] > time.time()):
                return Principal(client_id, record["client"], frozenset(record["scopes"]) & SCOPES,
                                 tuple(map(Path, record["roots"])))
        except (OSError, ValueError, KeyError, TypeError, RuntimeError):
            pass
    raise HTTPException(401, detail={"code": "AGENT_UNAUTHORIZED"})


def require_scope(scope: str):
    if scope not in SCOPES:
        raise ValueError("Unknown scope")

    def check(request: Request, principal: Principal = Depends(authenticate)) -> Principal:
        allowed = scope in principal.scopes
        logger.info("agent access client_id=%s scope=%s allowed=%s", principal.client_id, scope, allowed)
        principal.require(scope)
        return principal
    return check


@router.get("/capabilities")
def capabilities(request: Request, principal: Principal = Depends(authenticate)):
    from mikazuki.update_check import local_version

    tools = []
    for route in request.app.routes:
        if not isinstance(route, APIRoute):
            continue
        meta = route.openapi_extra or {}
        scope = meta.get("agent_scope")
        requires = set(meta.get("agent_requires", []))
        if scope not in principal.scopes or not meta.get("agent_tool") or not requires <= principal.scopes:
            continue
        for method in sorted(route.methods):
            props, required = {}, []
            for field in (*route.dependant.path_params, *route.dependant.query_params):
                props[field.alias] = field_schema(field, model_name_map={})[0]
                if field.required:
                    required.append(field.alias)
            body = route.body_field
            body_schema = meta.get("agent_input")
            if body is not None and hasattr(body.type_, "schema"):
                body_schema = body.type_.schema()
            if body_schema and not props:
                inputs = body_schema
            else:
                if body_schema:
                    props["body"] = body_schema
                    if body is not None and body.required:
                        required.append("body")
                inputs = dict(type="object", properties=props, required=required, additionalProperties=False)
            tools.append(dict(id=meta["agent_tool"], path=route.path, method=method,
                              permission=scope, effect="read" if method == "GET" else "write",
                              permissions=sorted(requires | {scope}), input_schema=inputs,
                              output_schema=meta.get("agent_output", {"type": "object"})))
    return dict(instance_id=INSTANCE_ID, contract_version="1.0", trainer_version=local_version(),
                client_id=principal.client_id,
                scopes=sorted(principal.scopes), roots=[str(p) for p in principal.roots], tools=tools)


@router.get("/resources", openapi_extra={"agent_scope": "resources.read", "agent_tool": "get_resources",
                                         "agent_output": {"type": "object", "properties": {
                                             "gpu": {"type": ["object", "null"]}, "ram": {"type": ["object", "null"]}}}})
def resources(principal: Principal = Depends(require_scope("resources.read"))):
    from mikazuki.system_resources import collect_resources
    return collect_resources()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    issue = actions.add_parser("pair")
    issue.add_argument("client")
    issue.add_argument("--scope", action="append", choices=sorted(SCOPES), required=True)
    issue.add_argument("--root", action="append", default=[])
    issue.add_argument("--ttl", type=int, default=86400, help="seconds, up to 30 days")
    actions.add_parser("revoke").add_argument("client_id")
    args = parser.parse_args()
    try:
        if args.action == "pair":
            print(json.dumps(pair(args.client, args.scope, args.root, args.ttl)))
        else:
            revoke(args.client_id)
    except (OSError, ValueError):
        parser.error("Invalid grant, directory or permissions")


if __name__ == "__main__":
    main()
