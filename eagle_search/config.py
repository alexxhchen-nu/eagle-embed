"""Settings: which embedding model to use, where its API lives, where data is kept.

Precedence for every value: environment variable > config file > provider default.
Config file: ~/.config/eagle-embed/config.toml (override the path with EAGLE_EMBED_CONFIG).

    [embed]
    provider    = "gemini"                  # "gemini" or "jina"
    model       = "gemini-embedding-2"
    dim         = 1536
    base_url    = "https://generativelanguage.googleapis.com/v1beta"   # your own proxy or gateway works too
    api_key_env = "GEMINI_API_KEY"          # the NAME of the variable that holds the key
    [store]
    path = '~/.local/share/eagle-embed/embeddings.db'
    [eagle]
    url = "http://localhost:41595"
    [serve]
    host = "127.0.0.1"                      # loopback only
    port = 8737

API keys are never read from this file. The file names a variable (`api_key_env`); the key comes from
that environment variable or from a `NAME=value` line in ~/.config/mise/secrets.env
(override the path with EAGLE_EMBED_SECRETS).

The Eagle plugin edits the same [embed] section through `serve` (see settings_api.py); both ways write this file.

One database holds one embedding space. Changing provider, model or dim makes the index look empty
until `index` rebuilds it (every image is embedded again); old vectors stay until then.
"""
from __future__ import annotations

import os
import re
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

CONFIG_PATH = Path.home() / ".config/eagle-embed/config.toml"
SECRETS = Path.home() / ".config/mise/secrets.env"
TOKEN_PATH = Path.home() / ".config/eagle-embed/serve.token"
DEFAULT_DB = Path.home() / ".local/share/eagle-embed/embeddings.db"
LOOPBACK = {"127.0.0.1", "localhost", "::1"}

# What each provider needs by default, and what every supported model accepts.
PROVIDER_DEFAULTS: dict[str, dict[str, Any]] = {
    "gemini": {
        "model": "gemini-embedding-2",
        "dim": 1536,
        "api_key_env": "GEMINI_API_KEY",
        "base_url": "https://generativelanguage.googleapis.com/v1beta",
    },
    "jina": {
        "model": "jina-embeddings-v4",
        "dim": 1024,
        "api_key_env": "JINA_API_KEY",
        "base_url": "https://api.jina.ai/v1",
    },
}
# (provider, model) -> (min dim, max dim). Only models that embed images AND text are listed.
MODEL_DIMS: dict[tuple[str, str], tuple[int, int]] = {
    ("gemini", "gemini-embedding-2"): (128, 3072),
    ("jina", "jina-embeddings-v4"): (1, 2048),
    ("jina", "jina-clip-v2"): (1, 1024),
    ("jina", "jina-embeddings-v5-omni-small"): (1, 1024),
    ("jina", "jina-embeddings-v5-omni-nano"): (1, 1024),
}


# [embed] field -> the environment variable that overrides it (and so locks it against edits through `serve`)
EMBED_ENV = {
    "provider": "EAGLE_EMBED_PROVIDER",
    "model": "EAGLE_EMBED_MODEL",
    "dim": "EAGLE_EMBED_DIM",
    "base_url": "EAGLE_EMBED_BASE_URL",
    "api_key_env": "EAGLE_EMBED_API_KEY_ENV",
}


class ConfigError(Exception):
    pass


@dataclass(frozen=True)
class EmbedSettings:
    provider: str
    model: str
    dim: int
    base_url: str
    api_key_env: str  # name of the variable holding the key; never the key itself


@dataclass(frozen=True)
class Settings:
    embed: EmbedSettings
    db_path: Path
    eagle_url: str
    host: str
    port: int


def config_path(env: Mapping[str, str] | None = None) -> Path:
    env = os.environ if env is None else env
    return Path(env.get("EAGLE_EMBED_CONFIG") or CONFIG_PATH)


def secrets_path(env: Mapping[str, str] | None = None) -> Path:
    env = os.environ if env is None else env
    return Path(env.get("EAGLE_EMBED_SECRETS") or SECRETS)


def token_path(env: Mapping[str, str] | None = None) -> Path:
    env = os.environ if env is None else env
    return Path(env.get("EAGLE_EMBED_TOKEN_FILE") or TOKEN_PATH)


def read_secret(name: str, env: Mapping[str, str] | None = None, secrets: Path | None = None) -> str | None:
    """The value of `name` from the environment, else from `secrets` (default: EAGLE_EMBED_SECRETS or SECRETS);
    None when missing or a placeholder."""
    env = os.environ if env is None else env
    secrets = secrets or secrets_path(env)
    value = env.get(name, "").strip()
    if not value and secrets.exists():
        m = re.search(rf"^{re.escape(name)}=(.*)$", secrets.read_text(encoding="utf-8"), re.M)
        value = m.group(1).strip().strip("\"'") if m else ""
    return None if not value or "PASTE_YOUR_KEY" in value else value


_ALLOWED = {
    "embed": {"provider", "model", "dim", "base_url", "api_key_env"},
    "store": {"path"},
    "eagle": {"url"},
    "serve": {"host", "port"},
}


def _read_file(path: Path) -> dict[str, dict[str, Any]]:
    if not path.exists():
        return {}
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"{path}: {e}") from e
    for section, values in data.items():
        if section not in _ALLOWED or not isinstance(values, dict):
            raise ConfigError(f"{path}: unknown section [{section}]; allowed: {', '.join(_ALLOWED)}")
        for key in values:
            if key in {"api_key", "key", "token", "secret"}:
                raise ConfigError(
                    f"{path}: [{section}] {key}: keys are never read from this file. "
                    "Name the variable with api_key_env and put the key in the environment or secrets.env"
                )
            if key not in _ALLOWED[section]:
                raise ConfigError(f"{path}: unknown key [{section}] {key}; allowed: {', '.join(sorted(_ALLOWED[section]))}")
    return data


def _int(label: str, raw: Any) -> int:
    try:
        return int(raw)
    except (TypeError, ValueError):
        raise ConfigError(f"{label} must be an integer, got {raw!r}") from None


def validate_embed(provider: str, model: str, dim: int, base_url: str, key_env: str) -> EmbedSettings:
    """The rules every source of [embed] settings must pass (file, environment, plugin form)."""
    provider = provider.lower()
    if provider not in PROVIDER_DEFAULTS:
        raise ConfigError(f"unknown provider {provider!r}; known: {', '.join(PROVIDER_DEFAULTS)}")
    base_url = base_url.rstrip("/")
    limits = MODEL_DIMS.get((provider, model))
    if limits is None:
        known = ", ".join(m for p, m in MODEL_DIMS if p == provider)
        raise ConfigError(f"model {model!r} is not supported for provider {provider!r} (it must embed images and text); known: {known}")
    if not limits[0] <= dim <= limits[1]:
        raise ConfigError(f"dim {dim} is outside {limits[0]}..{limits[1]} for {provider}/{model}")
    if not re.fullmatch(r"[A-Z][A-Z0-9_]*", key_env):
        raise ConfigError(f"api_key_env must be a variable NAME like GEMINI_API_KEY, got {key_env!r}")
    if not re.match(r"https?://", base_url):
        raise ConfigError(f"base_url must start with http:// or https://, got {base_url!r}")
    return EmbedSettings(provider, model, dim, base_url, key_env)


def load_with_sources(env: Mapping[str, str] | None = None, path: Path | None = None) -> tuple[Settings, dict[str, str]]:
    """`load`, plus where each [embed] value came from: "env", "file" or "default"."""
    env = os.environ if env is None else env
    file = _read_file(path or config_path(env))
    sources: dict[str, str] = {}

    def pick(env_name: str, section: str, key: str, default: Any) -> Any:
        if env.get(env_name):
            sources[key] = "env"
            return env[env_name]
        if key in file.get(section, {}):
            sources[key] = "file"
            return file[section][key]
        sources[key] = "default"
        return default

    provider = str(pick("EAGLE_EMBED_PROVIDER", "embed", "provider", "gemini")).lower()
    if provider not in PROVIDER_DEFAULTS:
        raise ConfigError(f"unknown provider {provider!r}; known: {', '.join(PROVIDER_DEFAULTS)}")
    d = PROVIDER_DEFAULTS[provider]
    model = str(pick("EAGLE_EMBED_MODEL", "embed", "model", d["model"]))
    dim = _int("embed dim", pick("EAGLE_EMBED_DIM", "embed", "dim", d["dim"]))
    base_url = str(pick("EAGLE_EMBED_BASE_URL", "embed", "base_url", d["base_url"]))
    key_env = str(pick("EAGLE_EMBED_API_KEY_ENV", "embed", "api_key_env", d["api_key_env"]))
    embed = validate_embed(provider, model, dim, base_url, key_env)

    host = str(pick("EAGLE_EMBED_HOST", "serve", "host", "127.0.0.1"))
    if host not in LOOPBACK:
        raise ConfigError(f"serve host must be loopback ({', '.join(sorted(LOOPBACK))}), got {host!r}")
    port = _int("serve port", pick("EAGLE_EMBED_PORT", "serve", "port", 8737))
    if not 1 <= port <= 65535:
        raise ConfigError(f"serve port {port} is out of range")

    settings = Settings(
        embed=embed,
        db_path=Path(str(pick("EAGLE_EMBED_DB", "store", "path", DEFAULT_DB))).expanduser(),
        eagle_url=str(pick("EAGLE_API", "eagle", "url", "http://localhost:41595")).rstrip("/"),
        host=host,
        port=port,
    )
    return settings, {k: sources[k] for k in EMBED_ENV}


def load(env: Mapping[str, str] | None = None, path: Path | None = None) -> Settings:
    return load_with_sources(env, path)[0]
