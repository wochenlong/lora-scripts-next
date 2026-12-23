from __future__ import annotations

import copy
import hashlib
import json
import math
import os
import re
import threading
from pathlib import Path
from urllib.parse import urlparse

from .contracts import LLMCapability, LLMConfigConflict, LLMContractError, LLMProfile, LLMSource
from .secrets import read_configuration, write_configuration

CURRENT_CONFIG_VERSION = 5
DEFAULT_CAPTION_TRANSLATION_SETTINGS = {"concurrency": 3, "max_tokens": 2048, "temperature": 0.7}
SECRET_MASK = "********"
_ALLOWED_SOURCES = {"remote", "local-endpoint", "managed-local"}
_ALLOWED_CAPABILITIES = {"text", "vision"}
_CONFIG_LOCKS: dict[str, threading.RLock] = {}
_LOCKS_GUARD = threading.Lock()


def validate_caption_translation_settings(raw: dict) -> dict:
    if not isinstance(raw, dict) or set(raw) != set(DEFAULT_CAPTION_TRANSLATION_SETTINGS):
        raise LLMContractError("caption_translation requires concurrency, max_tokens and temperature")
    for name, minimum, maximum in (("concurrency", 1, 8), ("max_tokens", 128, 8192)):
        value = raw[name]
        if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
            raise LLMContractError(f"caption_translation.{name} must be an integer between {minimum} and {maximum}")
    temperature = raw["temperature"]
    if (isinstance(temperature, bool) or not isinstance(temperature, (int, float))
            or not 0 <= temperature <= 2 or not math.isfinite(temperature)):
        raise LLMContractError("caption_translation.temperature must be a finite number between 0 and 2")
    return {"concurrency": raw["concurrency"], "max_tokens": raw["max_tokens"], "temperature": float(temperature)}


def configuration_lock(path):
    key = os.path.normcase(str(Path(path).resolve()))
    with _LOCKS_GUARD:
        return _CONFIG_LOCKS.setdefault(key, threading.RLock())


def _string(value, name: str, limit: int) -> str:
    if not isinstance(value, str):
        raise LLMContractError(f"{name} must be a string")
    value = value.strip()
    if len(value) > limit:
        raise LLMContractError(f"{name} is too long")
    return value


def _validate_endpoint(value: str) -> str:
    try:
        parsed = urlparse(value)
        valid_host = bool(parsed.hostname) and (parsed.port is None or 1 <= parsed.port <= 65535)
    except ValueError:
        valid_host = False
    if not valid_host:
        raise LLMContractError("endpoint requires a valid host and port")
    loopback = parsed.scheme == "http" and parsed.hostname in {"127.0.0.1", "localhost", "::1"}
    if not (parsed.scheme == "https" or loopback):
        raise LLMContractError("endpoint must use HTTPS or loopback HTTP")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise LLMContractError("endpoint must not contain credentials, query, or fragment")
    if not parsed.path.endswith("/chat/completions"):
        raise LLMContractError("endpoint must end with /chat/completions")
    return value


def validate_profile(raw: dict, previous: dict | None = None, *, stored=False) -> dict:
    if not isinstance(raw, dict):
        raise LLMContractError("profile must be an object")
    profile_id = _string(raw.get("id", ""), "profile.id", 80)
    name = _string(raw.get("name", profile_id), "profile.name", 120)
    endpoint = _validate_endpoint(_string(raw.get("endpoint", ""), "profile.endpoint", 500))
    model = _string(raw.get("model", ""), "profile.model", 200)
    if not profile_id or not name or not model:
        raise LLMContractError("profile id, name and model are required")
    source = raw.get("source", "remote")
    if source not in _ALLOWED_SOURCES:
        raise LLMContractError("profile.source is invalid")
    raw_capabilities = raw.get("capabilities", ["text"])
    if not isinstance(raw_capabilities, (list, tuple)) or any(not isinstance(item, str) for item in raw_capabilities):
        raise LLMContractError("profile.capabilities must be an array of strings")
    capabilities = tuple(dict.fromkeys(raw_capabilities))
    if not capabilities or any(item not in _ALLOWED_CAPABILITIES for item in capabilities):
        raise LLMContractError("profile.capabilities is invalid")
    raw_languages = raw.get("languages", ["en"])
    if not isinstance(raw_languages, (list, tuple)) or any(not isinstance(item, str) for item in raw_languages):
        raise LLMContractError("profile.languages must be an array of strings")
    languages = tuple(dict.fromkeys(raw_languages))
    if not languages or len(languages) > 32 or any(item != "*" and not re.fullmatch(r"[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*", item) for item in languages):
        raise LLMContractError("profile.languages is invalid")
    api_key = _string(raw.get("api_key", previous.get("api_key", "") if previous else ""), "profile.api_key", 1000)
    if previous and endpoint != previous.get("endpoint") and ("api_key" not in raw or api_key == SECRET_MASK):
        api_key = ""
    if api_key == SECRET_MASK and previous:
        api_key = str(previous.get("api_key", ""))
    elif api_key == SECRET_MASK:
        raise LLMContractError("a masked API key requires an existing profile")
    asset_id = raw.get("asset_id")
    if asset_id is not None:
        asset_id = _string(asset_id, "profile.asset_id", 200)
    if asset_id == "qwen3.5-0.8b-local" and (source != "managed-local" or capabilities != ("text",)):
        raise LLMContractError("managed text-only model cannot declare vision capability")
    revision = raw.get("revision")
    if revision is not None:
        revision = _string(revision, "profile.revision", 200)
    for flag in ("enabled", "ready"):
        if flag in raw and not isinstance(raw[flag], bool):
            raise LLMContractError(f"profile.{flag} must be a boolean")
    supplied_secret_revision = raw.get("secret_revision", 0)
    if isinstance(supplied_secret_revision, bool) or not isinstance(supplied_secret_revision, int) or supplied_secret_revision < 0:
        raise LLMContractError("profile.secret_revision must be a non-negative integer")
    secret_revision = (previous or (raw if stored else {})).get("secret_revision", 0)
    if isinstance(secret_revision, bool) or not isinstance(secret_revision, int) or secret_revision < 0:
        raise LLMContractError("profile.secret_revision must be a non-negative integer")
    metadata = raw.get("metadata", {})
    if metadata is None:
        metadata = {}
    if not isinstance(metadata, dict):
        raise LLMContractError("profile.metadata must be an object")
    if "translation_system_prompt" in metadata:
        _string(metadata["translation_system_prompt"], "profile.metadata.translation_system_prompt", 20_000)
    if "reasoning_effort" in metadata and (not isinstance(metadata["reasoning_effort"], str) or metadata["reasoning_effort"] not in {"disabled", "high", "max"}):
        raise LLMContractError("profile.metadata.reasoning_effort must be disabled, high, or max")
    if (previous and api_key != previous.get("api_key", "")) or (not previous and not stored and api_key):
        secret_revision += 1
    result = {
        "id": profile_id,
        "name": name,
        "endpoint": endpoint,
        "model": model,
        "source": source,
        "capabilities": list(capabilities),
        "languages": list(languages),
        "api_key": api_key,
        "asset_id": asset_id,
        "revision": revision,
        "enabled": bool(raw.get("enabled", True)),
        "ready": False,
        "metadata": copy.deepcopy(metadata),
        "secret_revision": secret_revision,
    }
    verification = copy.deepcopy((raw if stored else previous or {}).get("verification", {}))
    fingerprint = config_revision(result)
    if not isinstance(verification, dict) or verification.get("fingerprint") != fingerprint:
        verification = {}
    capabilities_verified = verification.get("capabilities", [])
    if not isinstance(capabilities_verified, list) or any(cap not in capabilities for cap in capabilities_verified):
        verification = {}
        capabilities_verified = []
    result["verification"] = verification
    result["verified_capabilities"] = list(capabilities_verified)
    result["ready"] = profile_ready(result)
    return result


def _profile_from_legacy(section: dict, profile_id: str, source: LLMSource = "remote") -> dict:
    return {
        "id": profile_id,
        "name": section.get("name") or "默认远程接口",
        "endpoint": section["endpoint"],
        "model": section["model"],
        "source": source,
        "capabilities": ["text"],
        "languages": ["en", "zh", "zh-CN", "zh-TW", "ja"],
        "api_key": section.get("api_key", ""),
        "enabled": True,
        "ready": True,
        "metadata": {
            "migrated_from": "tag_translation.v4",
            **({"translation_system_prompt": section["system_prompt"]} if "system_prompt" in section else {}),
            **({"reasoning_effort": section["reasoning_effort"]} if "reasoning_effort" in section else {}),
        },
    }


def migrate_legacy_translation_config(raw: dict | None) -> dict:
    """Convert v4 translation settings to a unified v5 profile document.

    The function is pure and does not write files. Existing callers can keep
    their v4 persistence until the shared facade is wired in.
    """
    raw = copy.deepcopy(raw or {})
    if not isinstance(raw, dict):
        raise LLMContractError("configuration must be an object")
    if raw.get("version") == CURRENT_CONFIG_VERSION and isinstance(raw.get("profiles"), list):
        profiles = [validate_profile(item, stored=True) for item in raw["profiles"]]
        return {
            "version": CURRENT_CONFIG_VERSION,
            "profiles": profiles,
            "routes": dict(raw.get("routes") or {}),
            "prompt_presets": copy.deepcopy(raw.get("prompt_presets") or []),
            "cache": copy.deepcopy(raw.get("cache") or {"translation": True, "caption": True}),
            "local_fallback_enabled": raw.get("local_fallback_enabled", True),
            "caption_translation": validate_caption_translation_settings(raw.get("caption_translation", DEFAULT_CAPTION_TRANSLATION_SETTINGS)),
        }

    profiles: list[dict] = []
    legacy_profiles = raw.get("remote_profiles") or []
    previous = {item.get("id"): item for item in legacy_profiles if isinstance(item, dict)}
    for item in legacy_profiles:
        profiles.append(validate_profile(_profile_from_legacy(item, item.get("id", "remote-default")), previous.get(item.get("id"))))
    if not profiles:
        deepseek = raw.get("deepseek") or {}
        if deepseek:
            profiles.append(validate_profile(_profile_from_legacy(deepseek, "remote-default")))
    if not profiles:
        raise LLMContractError("legacy configuration has no usable remote profile")

    active_remote = raw.get("active_remote_id") or profiles[0]["id"]
    if not any(profile["id"] == active_remote for profile in profiles):
        active_remote = profiles[0]["id"]
    local = raw.get("local") or {}
    local_endpoint = local.get("endpoint")
    if local.get("enabled") and isinstance(local_endpoint, str) and local_endpoint.startswith("http"):
        local_profile = validate_profile(
            {
                "id": "managed-local-legacy",
                "name": "迁移的本地接口",
                "endpoint": local_endpoint,
                "model": local.get("model") or "local",
                "source": "managed-local",
                "capabilities": ["text"],
                "languages": ["en", "zh", "zh-CN", "zh-TW", "ja"],
                "asset_id": "legacy-local",
            }
        )
        profiles.append(local_profile)

    return {
        "version": CURRENT_CONFIG_VERSION,
        "profiles": profiles,
        "routes": {"translation": active_remote, "caption": active_remote},
        "prompt_presets": [],
        "cache": {"translation": True, "caption": True},
        "local_fallback_enabled": (raw.get("local") or {}).get("enabled", True),
        "caption_translation": validate_caption_translation_settings(raw.get("caption_translation", DEFAULT_CAPTION_TRANSLATION_SETTINGS)),
    }


def mask_profiles(config: dict) -> dict:
    masked = copy.deepcopy(config)
    for profile in masked.get("profiles", []):
        configured = bool(profile.get("api_key"))
        profile["api_key"] = SECRET_MASK if configured else ""
        profile["api_key_configured"] = configured
    return masked


def document_revision(config: dict) -> str:
    """Stable CAS identity includes key generations, never key bytes."""
    canonical = copy.deepcopy(config)
    canonical.pop("revision", None)
    for profile in canonical.get("profiles", []):
        profile.pop("api_key", None)
        profile.pop("api_key_configured", None)
    return hashlib.sha256(json.dumps(canonical, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:24]


def profile_ready(profile: dict) -> bool:
    endpoint = urlparse(profile.get("endpoint", ""))
    anonymous_loopback = endpoint.scheme == "http" and endpoint.hostname in {"localhost", "127.0.0.1", "::1"}
    has_credentials = profile.get("source") != "remote" or bool(profile.get("api_key")) or anonymous_loopback
    verification = profile.get("verification", {})
    verified = profile.get("verified_capabilities", [])
    return bool(profile.get("enabled", True) and has_credentials and verified and isinstance(verification, dict)
                and verification.get("fingerprint") == config_revision(profile)
                and all(cap in profile.get("capabilities", []) for cap in verified))


def validate_options(config: dict) -> None:
    config["caption_translation"] = validate_caption_translation_settings(config.get("caption_translation", DEFAULT_CAPTION_TRANSLATION_SETTINGS))
    if not isinstance(config.get("local_fallback_enabled", True), bool):
        raise LLMContractError("local_fallback_enabled must be a boolean")
    routes = config.get("routes", {})
    if not isinstance(routes, dict) or any(key not in {"translation", "caption"} or not isinstance(value, str) for key, value in routes.items()):
        raise LLMContractError("routes must map translation or caption to a profile id")
    cache = config.get("cache")
    if not isinstance(cache, dict) or any(key not in {"caption", "translation"} or not isinstance(value, bool) for key, value in cache.items()):
        raise LLMContractError("cache must contain boolean caption and translation flags")
    presets = config.get("prompt_presets")
    if not isinstance(presets, list) or len(presets) > 24:
        raise LLMContractError("prompt_presets must be an array of at most 24 presets")
    seen = set()
    for preset in presets:
        if not isinstance(preset, dict) or set(preset) - {"id", "name", "template", "language", "max_length", "revision"}:
            raise LLMContractError("prompt preset has invalid fields")
        identifier = _string(preset.get("id", ""), "prompt.id", 80)
        name = _string(preset.get("name", ""), "prompt.name", 120)
        template = _string(preset.get("template", ""), "prompt.template", 8000)
        if not identifier or identifier in seen or not name or not template:
            raise LLMContractError("prompt preset requires a unique id, name and template")
        if preset.get("language") not in {"zh-CN", "zh-TW", "en", "ja"}:
            raise LLMContractError("prompt preset language is unsupported")
        maximum = preset.get("max_length", 2000)
        if isinstance(maximum, bool) or not isinstance(maximum, int) or not 1 <= maximum <= 2000:
            raise LLMContractError("prompt max_length must be an integer between 1 and 2000")
        preset["max_length"] = maximum
        preset["revision"] = hashlib.sha256(json.dumps({"template": template, "language": preset["language"], "max_length": maximum}, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:24]
        variables = re.findall(r"\{\{([^{}]*)\}\}", template)
        if any(variable not in {"language", "mode", "image_name", "existing_caption", "existing_tags"} for variable in variables):
            raise LLMContractError("prompt preset contains an unknown variable")
        seen.add(identifier)


def config_revision(profile: dict | LLMProfile, prompt_revision: str | None = None) -> str:
    if isinstance(profile, LLMProfile):
        data = {
            "id": profile.id,
            "endpoint": profile.endpoint,
            "model": profile.model,
            "source": profile.source,
            "capabilities": profile.capabilities,
            "languages": profile.languages,
            "asset_id": profile.asset_id,
            "revision": profile.revision,
            "secret_revision": profile.metadata.get("secret_revision", 0),
            "metadata": {key: value for key, value in profile.metadata.items() if key != "secret_revision"},
        }
    else:
        data = {
            key: profile.get(key)
            for key in ("id", "endpoint", "model", "source", "capabilities", "languages", "asset_id", "revision", "secret_revision", "metadata")
        }
    # Tuples from dataclass profiles serialize identically to stored lists.
    data.setdefault("metadata", {})
    data["prompt_revision"] = prompt_revision
    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:24]


class UnifiedConfigStore:
    """Persist the shared LLM document beside the legacy translation config."""

    def __init__(self, path: str | os.PathLike[str]):
        self.path = Path(path)

    def _read_document(self) -> dict:
        if not self.path.is_file():
            return {}
        try:
            payload = read_configuration(self.path)
        except (OSError, json.JSONDecodeError) as exc:
            raise LLMContractError("shared LLM configuration is unreadable") from exc
        if not isinstance(payload, dict):
            raise LLMContractError("shared LLM configuration must be an object")
        return payload

    def load(self) -> dict:
        with configuration_lock(self.path):
            config = self._load()
            config["revision"] = document_revision(config)
            return config

    def current_revision(self) -> str:
        return self.load()["revision"]

    def save_if_current(self, payload: dict, expected_revision: str) -> dict:
        return self.save({**payload, "revision": expected_revision})

    def _load(self) -> dict:
        document = self._read_document()
        raw = document.get("llm")
        if isinstance(raw, dict):
            if not isinstance(raw.get("profiles"), list) or len(raw["profiles"]) > 24 or any(not isinstance(item, dict) for item in raw["profiles"]):
                raise LLMContractError("stored profiles must be an array of at most 24 objects")
            profiles = [
                validate_profile(item, None, stored=True)
                for item in raw.get("profiles", [])
                if isinstance(item, dict)
            ]
            if len({profile["id"] for profile in profiles}) != len(profiles):
                raise LLMContractError("stored profile ids must be unique")
            if isinstance(raw.get("profiles"), list):
                config = {
                    "version": CURRENT_CONFIG_VERSION,
                    "profiles": profiles,
                    "routes": copy.deepcopy(raw.get("routes", {})),
                    "prompt_presets": copy.deepcopy(raw.get("prompt_presets", [])),
                    "cache": copy.deepcopy(raw.get("cache", {"translation": True, "caption": True})),
                    "local_fallback_enabled": raw.get("local_fallback_enabled", True),
                    "caption_translation": copy.deepcopy(raw.get("caption_translation", DEFAULT_CAPTION_TRANSLATION_SETTINGS)),
                }
                validate_options(config)
                return config
        if not document:
            return {
                "version": CURRENT_CONFIG_VERSION,
                "profiles": [],
                "routes": {},
                "prompt_presets": [],
                "cache": {"translation": True, "caption": True},
                "local_fallback_enabled": True,
                "caption_translation": copy.deepcopy(DEFAULT_CAPTION_TRANSLATION_SETTINGS),
            }
        return migrate_legacy_translation_config(document)

    def load_masked(self) -> dict:
        return mask_profiles(self.load())

    def save(self, payload: dict, *, legacy_settings: dict | None = None) -> dict:
        with configuration_lock(self.path):
            return self._save(payload, legacy_settings=legacy_settings)

    def _save(self, payload: dict, *, legacy_settings: dict | None = None) -> dict:
        if not isinstance(payload, dict):
            raise LLMContractError("shared LLM configuration must be an object")
        current = self.load()
        if "revision" in payload and payload["revision"] != current["revision"]:
            raise LLMConfigConflict("shared LLM configuration revision conflict")
        if "caption_translation" in payload and set(payload) <= {"caption_translation", "revision"} and legacy_settings is None:
            # A translation-only update must not rewrite Tag adapter settings,
            # route selection, profile verification or unrelated document fields.
            settings = validate_caption_translation_settings(payload["caption_translation"])
            document = self._read_document()
            existing = document.get("llm")
            document["llm"] = copy.deepcopy(existing if isinstance(existing, dict) else {key: value for key, value in current.items() if key != "revision"})
            document["llm"]["caption_translation"] = settings
            write_configuration(self.path, document)
            return self.load()
        previous = {item["id"]: item for item in current.get("profiles", [])}
        raw_profiles = payload.get("profiles", current.get("profiles", []))
        if not isinstance(raw_profiles, list) or len(raw_profiles) > 24:
            raise LLMContractError("profiles must contain at most 24 profiles")
        if any(not isinstance(item, dict) for item in raw_profiles):
            raise LLMContractError("each profile must be an object")
        profiles = [validate_profile(item, previous.get(str(item.get("id")))) for item in raw_profiles]
        ids = {profile["id"] for profile in profiles}
        if len(ids) != len(profiles):
            raise LLMContractError("profile ids must be unique")
        raw_routes = payload.get("routes", {})
        if not isinstance(raw_routes, dict) or any(key not in {"translation", "caption"} or not isinstance(value, str) for key, value in raw_routes.items()):
            raise LLMContractError("routes must map translation or caption to a profile id")
        routes = dict(current.get("routes") or {})
        routes.update(raw_routes)
        remote_ids = [profile["id"] for profile in profiles if profile["source"] == "remote"]
        for route_name in ("translation", "caption"):
            if not profiles:
                routes.pop(route_name, None)
                continue
            selected = routes.get(route_name)
            if selected == "":
                continue  # Explicit automatic routing, including when no remote is ready.
            if selected not in ids:
                routes[route_name] = remote_ids[0] if remote_ids else profiles[0]["id"]
        config = {
            "version": CURRENT_CONFIG_VERSION,
            "profiles": profiles,
            "routes": routes,
            "prompt_presets": copy.deepcopy(payload.get("prompt_presets", current.get("prompt_presets", []))),
            "cache": copy.deepcopy(payload.get("cache", current.get("cache", {"translation": True, "caption": True}))),
            "local_fallback_enabled": payload.get("local_fallback_enabled", current.get("local_fallback_enabled", True)),
            "caption_translation": copy.deepcopy(payload.get("caption_translation", current["caption_translation"])),
        }
        validate_options(config)
        document = self._read_document()
        if legacy_settings is not None:
            allowed = {"batch", "timeout", "concurrency", "features", "local", "llm_mode", "source", "dictionary", "deepseek"}
            if not isinstance(legacy_settings, dict) or set(legacy_settings) - allowed:
                raise LLMContractError("legacy settings contain non-adapter fields")
            for section in ("deepseek", "local"):
                settings = legacy_settings.get(section, {})
                if not isinstance(settings, dict):
                    raise LLMContractError("legacy adapter settings must be objects")
                if section == "deepseek" and set(settings) - {"batch_size", "max_retries", "timeout_seconds", "concurrency"}:
                    raise LLMContractError("legacy adapter cannot overwrite shared remote credentials or model")
                if section == "local" and set(settings) & {"endpoint", "model", "api_key", "asset_id", "ready", "verified_capabilities"}:
                    raise LLMContractError("legacy adapter cannot overwrite shared local runtime identity")
            for key, value in legacy_settings.items():
                if isinstance(value, dict):
                    document[key] = {**copy.deepcopy(document.get(key, {})), **copy.deepcopy(value)}
                else:
                    document[key] = copy.deepcopy(value)
        document.setdefault("local", {})["enabled"] = config["local_fallback_enabled"]
        document["llm_mode"] = "remote"
        document["llm"] = config
        self._sync_legacy_translation_fields(document, profiles, routes)
        write_configuration(self.path, document)
        return self.load()

    def record_verification(self, profile_id: str, fingerprint: str, capability: LLMCapability, *, successful=True) -> dict:
        """Only server-side probes call this method, never incoming profile payloads."""
        with configuration_lock(self.path):
            current = self.load()
            selected = next((item for item in current["profiles"] if item["id"] == profile_id), None)
            if selected is None or config_revision(selected) != fingerprint:
                raise LLMConfigConflict("profile changed while capability verification was running")
            if capability not in selected["capabilities"]:
                raise LLMContractError("verification capability was not declared")
            verified = set(selected.get("verified_capabilities", []))
            if successful:
                verified.add(capability)
            else:
                verified.discard(capability)
            selected["verification"] = {"fingerprint": fingerprint, "capabilities": sorted(verified)}
            # Bypass public profile payload validation solely for this trusted server result.
            document = self._read_document()
            document["llm"] = {key: value for key, value in current.items() if key != "revision"}
            self._sync_legacy_translation_fields(document, current["profiles"], current["routes"])
            write_configuration(self.path, document)
            return self.load()

    def record_capability_detection(self, profile_id: str, fingerprint: str, capabilities: list[str]) -> dict:
        """Enable only capabilities proven by server probes, with one atomic CAS write."""
        with configuration_lock(self.path):
            current = self.load()
            selected = next((item for item in current["profiles"] if item["id"] == profile_id), None)
            if selected is None or config_revision(selected) != fingerprint:
                raise LLMConfigConflict("profile changed while capability verification was running")
            if not capabilities or set(capabilities) - _ALLOWED_CAPABILITIES:
                raise LLMContractError("detected capabilities are invalid")
            selected["capabilities"] = sorted(set(capabilities))
            selected["verified_capabilities"] = list(selected["capabilities"])
            selected["verification"] = {
                "fingerprint": config_revision(selected), "capabilities": list(selected["capabilities"]),
            }
            document = self._read_document()
            document["llm"] = {key: value for key, value in current.items() if key != "revision"}
            self._sync_legacy_translation_fields(document, current["profiles"], current["routes"])
            write_configuration(self.path, document)
            return self.load()

    @staticmethod
    def _sync_legacy_translation_fields(document: dict, profiles: list[dict], routes: dict) -> None:
        from mikazuki.tag_translation.translation_config import DEFAULT_CONFIG
        previous = {profile["id"]: profile for profile in document.get("remote_profiles", [])}
        remotes = [profile for profile in profiles if profile["source"] == "remote"]
        selected_id = routes.get("translation")
        selected = next((profile for profile in remotes if profile["id"] == selected_id), None)
        if selected is None and remotes:
            selected = remotes[0]
            # The legacy remote-only view must never override a shared local route.
        if selected is None:
            if not remotes:
                document["remote_profiles"] = copy.deepcopy(DEFAULT_CONFIG["remote_profiles"])
                document["active_remote_id"] = DEFAULT_CONFIG["active_remote_id"]
                document["deepseek"] = copy.deepcopy(DEFAULT_CONFIG["deepseek"])
            return
        document["version"] = 4
        document["active_remote_id"] = selected["id"]
        document["remote_profiles"] = [
            {
                "id": profile["id"],
                "name": profile["name"],
                "endpoint": profile["endpoint"],
                "api_key": profile.get("api_key", ""),
                "model": profile["model"],
                "reasoning_effort": profile.get("metadata", {}).get("reasoning_effort", previous.get(profile["id"], {}).get("reasoning_effort", "disabled")),
                "system_prompt": profile.get("metadata", {}).get("translation_system_prompt", previous.get(profile["id"], {}).get("system_prompt", DEFAULT_CONFIG["deepseek"]["system_prompt"])),
            }
            for profile in remotes
        ]
        document["deepseek"] = {
            **copy.deepcopy(DEFAULT_CONFIG["deepseek"]),
            **document.get("deepseek", {}),
            "endpoint": selected["endpoint"],
            "api_key": selected.get("api_key", ""),
            "model": selected["model"],
            "reasoning_effort": selected.get("metadata", {}).get("reasoning_effort", previous.get(selected["id"], {}).get("reasoning_effort", "disabled")),
            "system_prompt": selected.get("metadata", {}).get("translation_system_prompt", previous.get(selected["id"], {}).get("system_prompt", document.get("deepseek", {}).get("system_prompt", DEFAULT_CONFIG["deepseek"]["system_prompt"]))),
        }
