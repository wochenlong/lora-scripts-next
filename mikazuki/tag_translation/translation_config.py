# This file is adapted from ComfyUI-Autocomplete-Aaalice.
# Source snapshot: 37cabccf9b4d799b7b53a1e2d74f2cd214fe91d0
# License: MIT; see docs/third_party/comfyui-autocomplete-aaalice-MIT.txt.
# Next Trainer changes are tracked in git history.

import copy
import json
import os
import tempfile
from urllib.parse import urlparse


DEFAULT_SYSTEM_PROMPT = (
    "You are a Danbooru tag translation expert. Translate every supplied tag into the requested language. "
    "Preserve names and established terminology accurately. Return JSON only in the requested schema."
)

DEFAULT_CONFIG = {
    "version": 4,
    "features": {
        "danbooru_completion": True,
        "translation": True,
    },
    "deepseek": {
        "endpoint": "https://api.deepseek.com/chat/completions",
        "api_key": "",
        "model": "deepseek-v4-flash",
        "reasoning_effort": "disabled",
        "system_prompt": DEFAULT_SYSTEM_PROMPT,
        "concurrency": 4,
        "batch_size": 20,
        "max_retries": 3,
        "timeout_seconds": 180,
    },
    "llm_mode": "remote",
    "active_remote_id": "default",
    "remote_profiles": [
        {
            "id": "default",
            "name": "默认远程接口",
            "endpoint": "https://api.deepseek.com/chat/completions",
            "api_key": "",
            "model": "deepseek-v4-flash",
            "reasoning_effort": "disabled",
            "system_prompt": DEFAULT_SYSTEM_PROMPT,
        }
    ],
    "local": {
        "enabled": False,
        "endpoint": "internal://dataset-translation",
        "runtime_path": "",
        "port": 0,
        "context_length": 2048,
    },
}

SECRET_MASK = "********"


def local_proxy_endpoint():
    port = os.environ.get("MIKAZUKI_PORT", "0")
    return f"http://127.0.0.1:{port}/api/dataset/translate/v1/chat/completions"


def validate_config(raw_config, current_config=None):
    """Validate translation settings while discarding retired live-scan fields."""
    if raw_config is None:
        raw_config = {}
    if not isinstance(raw_config, dict):
        raise ValueError("Configuration must be an object")

    config = copy.deepcopy(current_config or DEFAULT_CONFIG)
    config.setdefault("features", copy.deepcopy(DEFAULT_CONFIG["features"]))
    config.setdefault("deepseek", copy.deepcopy(DEFAULT_CONFIG["deepseek"]))
    config.setdefault("local", copy.deepcopy(DEFAULT_CONFIG["local"]))
    config.setdefault("llm_mode", "remote")
    config.setdefault("active_remote_id", "default")
    config.setdefault("remote_profiles", copy.deepcopy(DEFAULT_CONFIG["remote_profiles"]))
    config["version"] = DEFAULT_CONFIG["version"]
    raw_features = raw_config.get("features", {})
    if not isinstance(raw_features, dict):
        raise ValueError("features must be an object")
    for key in ("danbooru_completion", "translation"):
        if key not in raw_features:
            continue
        if not isinstance(raw_features[key], bool):
            raise ValueError(f"features.{key} must be a boolean")
        config["features"][key] = raw_features[key]

    raw_deepseek = raw_config.get("deepseek", {})
    if not isinstance(raw_deepseek, dict):
        raise ValueError("deepseek must be an object")

    if ("endpoint" in raw_deepseek and raw_deepseek["endpoint"] != config["deepseek"].get("endpoint")
            and raw_deepseek.get("api_key", SECRET_MASK) == SECRET_MASK):
        config["deepseek"]["api_key"] = ""
    _apply_secret(config["deepseek"], raw_deepseek, "api_key")
    for key, maximum_length in (("endpoint", 500), ("model", 200), ("system_prompt", 20_000)):
        if key not in raw_deepseek:
            continue
        value = _validate_string(raw_deepseek[key], f"deepseek.{key}", maximum_length).strip()
        if not value:
            raise ValueError(f"deepseek.{key} cannot be empty")
        if key == "endpoint":
            parsed = urlparse(value)
            local_http = parsed.scheme == "http" and parsed.hostname in {"127.0.0.1", "localhost", "::1"}
            if not (parsed.scheme == "https" or local_http) or parsed.username or parsed.password or parsed.query or parsed.fragment:
                raise ValueError("deepseek.endpoint must use HTTPS or local loopback HTTP")
            if not parsed.path.endswith("/chat/completions"):
                raise ValueError("deepseek.endpoint must end with /chat/completions")
        config["deepseek"][key] = value

    if "reasoning_effort" in raw_deepseek:
        reasoning_effort = raw_deepseek["reasoning_effort"]
        if reasoning_effort not in {"disabled", "high", "max"}:
            raise ValueError("deepseek.reasoning_effort must be disabled, high, or max")
        config["deepseek"]["reasoning_effort"] = reasoning_effort

    numeric_limits = {
        "concurrency": (1, 300),
        "batch_size": (1, 200),
        "max_retries": (0, 10),
        "timeout_seconds": (10, 600),
    }
    for key, (minimum, maximum) in numeric_limits.items():
        if key not in raw_deepseek:
            continue
        value = raw_deepseek[key]
        if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
            raise ValueError(f"deepseek.{key} must be between {minimum} and {maximum}")
        config["deepseek"][key] = value

    raw_profiles = raw_config.get("remote_profiles")
    if raw_profiles is not None:
        if not isinstance(raw_profiles, list) or not raw_profiles or len(raw_profiles) > 12:
            raise ValueError("remote_profiles must contain between 1 and 12 profiles")
        previous_profiles = {
            item.get("id"): item
            for item in config.get("remote_profiles", [])
            if isinstance(item, dict)
        }
        config["remote_profiles"] = [
            _validate_remote_profile(item, previous_profiles.get(item.get("id")))
            for item in raw_profiles
        ]
        if len({profile["id"] for profile in config["remote_profiles"]}) != len(config["remote_profiles"]):
            raise ValueError("remote profile ids must be unique")
    else:
        # Keep the legacy deepseek form as a compatible editor for the active
        # profile until every client has migrated to the profile list.
        if "deepseek" in raw_config or not config.get("remote_profiles"):
            config["remote_profiles"] = [_profile_from_deepseek(config["deepseek"], config.get("active_remote_id", "default"))]
    raw_active = raw_config.get("active_remote_id", config.get("active_remote_id", "default"))
    if not isinstance(raw_active, str) or not raw_active.strip():
        raise ValueError("active_remote_id must be a non-empty string")
    if not any(profile["id"] == raw_active for profile in config["remote_profiles"]):
        raise ValueError("active_remote_id does not exist")
    config["active_remote_id"] = raw_active
    raw_mode = raw_config.get("llm_mode", config.get("llm_mode", "remote"))
    if raw_mode not in {"remote", "local"}:
        raise ValueError("llm_mode must be remote or local")
    config["llm_mode"] = raw_mode
    active_profile = next(profile for profile in config["remote_profiles"] if profile["id"] == raw_active)
    config["deepseek"].update({
        key: active_profile[key]
        for key in ("endpoint", "api_key", "model", "reasoning_effort", "system_prompt")
    })

    raw_local = raw_config.get("local", {})
    if not isinstance(raw_local, dict):
        raise ValueError("local must be an object")
    if "enabled" in raw_local:
        if not isinstance(raw_local["enabled"], bool):
            raise ValueError("local.enabled must be a boolean")
        config["local"]["enabled"] = raw_local["enabled"]
    for key, maximum_length in (("endpoint", 500), ("runtime_path", 2000)):
        if key not in raw_local:
            continue
        value = _validate_string(raw_local[key], f"local.{key}", maximum_length).strip()
        if key == "endpoint":
            value = "internal://dataset-translation"
        config["local"][key] = value
    for key, (minimum, maximum) in (("port", (0, 65535)), ("context_length", (256, 32768))):
        if key not in raw_local:
            continue
        value = raw_local[key]
        if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
            raise ValueError(f"local.{key} must be between {minimum} and {maximum}")
        config["local"][key] = value
    # The selected route is a single global switch. A local model and a remote
    # profile can both be stored, but only one is ever active.
    config["local"]["enabled"] = config["llm_mode"] == "local"
    config["local"]["endpoint"] = "internal://dataset-translation"
    config["local"]["port"] = 0
    return config


def _profile_from_deepseek(section, profile_id):
    return {
        "id": str(profile_id or "default"),
        "name": "默认远程接口",
        "endpoint": section["endpoint"],
        "api_key": section.get("api_key", ""),
        "model": section["model"],
        "reasoning_effort": section.get("reasoning_effort", "disabled"),
        "system_prompt": section.get("system_prompt", DEFAULT_SYSTEM_PROMPT),
    }


def _validate_remote_profile(raw, previous=None):
    if not isinstance(raw, dict):
        raise ValueError("remote profile must be an object")
    profile_id = _validate_string(raw.get("id", ""), "remote_profiles.id", 80).strip()
    name = _validate_string(raw.get("name", profile_id), "remote_profiles.name", 120).strip()
    endpoint = _validate_string(raw.get("endpoint", ""), "remote_profiles.endpoint", 500).strip()
    model = _validate_string(raw.get("model", ""), "remote_profiles.model", 200).strip()
    api_key = _validate_string(raw.get("api_key", ""), "remote_profiles.api_key", 1000).strip()
    if api_key == SECRET_MASK and previous:
        api_key = str(previous.get("api_key", "")) if endpoint == previous.get("endpoint") else ""
    system_prompt = _validate_string(raw.get("system_prompt", DEFAULT_SYSTEM_PROMPT), "remote_profiles.system_prompt", 20_000).strip()
    if not profile_id or not name or not endpoint or not model:
        raise ValueError("remote profile id, name, endpoint, and model are required")
    parsed = urlparse(endpoint)
    local_http = parsed.scheme == "http" and parsed.hostname in {"127.0.0.1", "localhost", "::1"}
    if not (parsed.scheme == "https" or local_http) or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("remote profile endpoint must use HTTPS or local loopback HTTP")
    if not parsed.path.endswith("/chat/completions"):
        raise ValueError("remote profile endpoint must end with /chat/completions")
    reasoning_effort = raw.get("reasoning_effort", "disabled")
    if reasoning_effort not in {"disabled", "high", "max"}:
        raise ValueError("remote profile reasoning_effort must be disabled, high, or max")
    return {
        "id": profile_id,
        "name": name,
        "endpoint": endpoint,
        "api_key": api_key,
        "model": model,
        "reasoning_effort": reasoning_effort,
        "system_prompt": system_prompt,
    }


def local_llm_endpoint(value):
    parsed = urlparse(str(value or ""))
    return parsed.scheme == "http" and parsed.hostname in {"127.0.0.1", "localhost", "::1"}


def mask_config(config):
    masked = copy.deepcopy(config)
    configured = bool(masked["deepseek"].get("api_key"))
    masked["deepseek"]["api_key"] = SECRET_MASK if configured else ""
    masked["deepseek"]["api_key_configured"] = configured
    for profile in masked.get("remote_profiles", []):
        configured = bool(profile.get("api_key"))
        profile["api_key"] = SECRET_MASK if configured else ""
        profile["api_key_configured"] = configured
    shared = masked.get("llm")
    if isinstance(shared, dict):
        for profile in shared.get("profiles", []):
            configured = bool(profile.get("api_key"))
            profile["api_key"] = SECRET_MASK if configured else ""
            profile["api_key_configured"] = configured
    return masked


class OnlineServiceConfig:
    def __init__(self, path):
        self.path = path

    def load(self):
        if not os.path.exists(self.path):
            return copy.deepcopy(DEFAULT_CONFIG)
        try:
            from mikazuki.llm.secrets import read_configuration
            raw = read_configuration(self.path)
            config = validate_config(raw)
            if isinstance(raw, dict) and isinstance(raw.get("llm"), dict):
                config["llm"] = copy.deepcopy(raw["llm"])
                # The unified document keeps remote as the primary route and
                # stores local fallback as an explicit boolean. Reflect that
                # opt-in in the legacy facade instead of deriving it from the
                # compatibility-only llm_mode field, which is normalized to
                # remote by the shared store.
                # A unified document that predates the hidden fallback switch
                # adopts the product default (enabled). An explicit stored
                # boolean remains authoritative.
                config["local"]["enabled"] = bool(raw["llm"].get("local_fallback_enabled", True))
            return config
        except (OSError, json.JSONDecodeError, ValueError) as error:
            raise RuntimeError(f"Unable to load translation configuration: {error}") from error

    def save(self, raw_config):
        from mikazuki.llm.config import configuration_lock
        with configuration_lock(self.path):
            return self._save(raw_config)

    def _save(self, raw_config):
        from mikazuki.llm.config import UnifiedConfigStore
        current = self.load()
        config = validate_config(raw_config, current)
        shared_store = UnifiedConfigStore(self.path)
        shared = shared_store.load()
        profiles = copy.deepcopy(shared.get("profiles", []))
        routes = copy.deepcopy(shared.get("routes", {}))
        # A first write through the legacy adapter must migrate its default
        # remote profile into the shared document. Without this bootstrap, a
        # harmless legacy settings save could create an empty shared profile
        # list and silently discard the translation endpoint. The profile is
        # intentionally unverified; capability verification remains a server
        # side operation before generation is allowed.
        existing_document = shared_store._read_document()
        if not profiles and "llm" not in existing_document:
            profiles = [{
                "id": remote["id"],
                "name": remote["name"],
                "endpoint": remote["endpoint"],
                "model": remote["model"],
                "source": "remote",
                "api_key": remote.get("api_key", ""),
                "capabilities": ["text"],
                "languages": ["en", "zh", "zh-CN", "zh-TW", "ja"],
                "metadata": {
                    "translation_system_prompt": remote.get("system_prompt", DEFAULT_SYSTEM_PROMPT),
                    "reasoning_effort": remote.get("reasoning_effort", "disabled"),
                },
            } for remote in config["remote_profiles"]]
            routes["translation"] = config["active_remote_id"]
        update_remote = any(key in raw_config for key in ("deepseek", "remote_profiles", "active_remote_id"))
        if update_remote:
            old_profiles = {profile["id"]: profile for profile in profiles}
            shared_remote = []
            for remote in config["remote_profiles"]:
                previous = old_profiles.get(remote["id"], {})
                shared_remote.append({
                    **previous, "id": remote["id"], "name": remote["name"],
                    "endpoint": remote["endpoint"], "model": remote["model"],
                    "source": "remote", "api_key": remote["api_key"],
                    "capabilities": previous.get("capabilities", ["text"]),
                    "languages": previous.get("languages", ["en", "zh", "zh-CN", "zh-TW", "ja"]),
                    "metadata": {**previous.get("metadata", {}),
                                 "translation_system_prompt": remote["system_prompt"],
                                 "reasoning_effort": remote["reasoning_effort"]},
                })
            profiles = shared_remote + [profile for profile in profiles if profile.get("source") != "remote"]
            if not any(p["id"] == routes.get("translation") and p["source"] != "remote" for p in profiles):
                routes["translation"] = config["active_remote_id"]
            if routes.get("caption") not in {profile["id"] for profile in profiles}:
                routes.pop("caption", None)
        fallback = shared.get("local_fallback_enabled", True)
        if "llm_mode" in raw_config or "enabled" in raw_config.get("local", {}):
            fallback = bool(config["local"].get("enabled"))
        payload = {"profiles": profiles, "routes": routes, "local_fallback_enabled": fallback}
        if "revision" in raw_config:
            payload["revision"] = raw_config["revision"]
        legacy_settings = {
            "features": config["features"],
            "deepseek": {key: config["deepseek"][key] for key in (
                "batch_size", "max_retries", "timeout_seconds", "concurrency")},
        }
        shared_store.save(payload, legacy_settings=legacy_settings)
        return self.load()


def _validate_string(value, name, maximum_length):
    if not isinstance(value, str):
        raise ValueError(f"{name} must be a string")
    if len(value) > maximum_length:
        raise ValueError(f"{name} is too long")
    return value


def _apply_secret(target, raw_section, key):
    if key not in raw_section:
        return
    value = _validate_string(raw_section[key], f"deepseek.{key}", 1000)
    if value != SECRET_MASK:
        target[key] = value.strip()
