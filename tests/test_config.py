"""Settings: precedence, per-provider defaults, validation, and that keys are never read from the file."""
from __future__ import annotations

from pathlib import Path

import pytest

from eagle_search.config import ConfigError, load, read_secret


def write(tmp_path: Path, text: str) -> Path:
    p = tmp_path / "config.toml"
    p.write_text(text, encoding="utf-8")
    return p


def test_defaults_without_file_or_env(tmp_path):
    s = load(env={}, path=tmp_path / "missing.toml")
    assert (s.embed.provider, s.embed.model, s.embed.dim) == ("gemini", "gemini-embedding-2", 1536)
    assert s.embed.api_key_env == "GEMINI_API_KEY"
    assert s.embed.base_url == "https://generativelanguage.googleapis.com/v1beta"
    assert (s.host, s.port) == ("127.0.0.1", 8737)
    assert s.db_path == Path.home() / ".local/share/eagle-embed/embeddings.db"  # no drive letter: it must work on any machine


def test_a_tilde_in_the_store_path_is_the_home_folder(tmp_path):
    s = load(env={}, path=write(tmp_path, "[store]\npath = '~/vectors/e.db'\n"))
    assert s.db_path == Path.home() / "vectors/e.db"


def test_file_overrides_defaults(tmp_path):
    p = write(tmp_path, '[embed]\ndim = 768\nbase_url = "https://gateway.example/v1beta/"\n[serve]\nport = 9000\n')
    s = load(env={}, path=p)
    assert s.embed.dim == 768
    assert s.embed.base_url == "https://gateway.example/v1beta"  # trailing slash trimmed
    assert s.port == 9000


def test_env_overrides_file(tmp_path):
    p = write(tmp_path, "[embed]\ndim = 768\n")
    assert load(env={"EAGLE_EMBED_DIM": "1024"}, path=p).embed.dim == 1024


def test_switching_provider_takes_that_providers_defaults(tmp_path):
    s = load(env={"EAGLE_EMBED_PROVIDER": "jina"}, path=tmp_path / "none.toml")
    assert (s.embed.model, s.embed.dim, s.embed.api_key_env) == ("jina-embeddings-v4", 1024, "JINA_API_KEY")
    assert s.embed.base_url == "https://api.jina.ai/v1"


def test_own_key_variable_and_base_url(tmp_path):
    s = load(env={"EAGLE_EMBED_API_KEY_ENV": "MY_GATEWAY_KEY", "EAGLE_EMBED_BASE_URL": "http://localhost:9999/v1beta"}, path=tmp_path / "n.toml")
    assert s.embed.api_key_env == "MY_GATEWAY_KEY"
    assert s.embed.base_url == "http://localhost:9999/v1beta"


@pytest.mark.parametrize("key", ["api_key", "key", "token", "secret"])
def test_a_key_in_the_file_is_rejected(tmp_path, key):
    p = write(tmp_path, f'[embed]\n{key} = "sk-should-not-be-here"\n')
    with pytest.raises(ConfigError) as e:
        load(env={}, path=p)
    assert "sk-should-not-be-here" not in str(e.value)  # the secret must not be echoed back


def test_unknown_key_and_section_are_rejected(tmp_path):
    with pytest.raises(ConfigError):
        load(env={}, path=write(tmp_path, "[embed]\nmodle = 'x'\n"))
    with pytest.raises(ConfigError):
        load(env={}, path=write(tmp_path, "[nope]\nx = 1\n"))


def test_invalid_toml_is_a_config_error(tmp_path):
    with pytest.raises(ConfigError):
        load(env={}, path=write(tmp_path, "[embed\n"))


@pytest.mark.parametrize(
    "env",
    [
        {"EAGLE_EMBED_PROVIDER": "nope"},
        {"EAGLE_EMBED_MODEL": "gemini-embedding-001"},  # text-only: cannot embed images
        {"EAGLE_EMBED_DIM": "99999"},
        {"EAGLE_EMBED_DIM": "127"},  # below Gemini's minimum
        {"EAGLE_EMBED_DIM": "abc"},
        {"EAGLE_EMBED_API_KEY_ENV": "lower-case"},
        {"EAGLE_EMBED_BASE_URL": "ftp://x"},
        {"EAGLE_EMBED_HOST": "0.0.0.0"},
        {"EAGLE_EMBED_PORT": "0"},
        {"EAGLE_EMBED_PORT": "70000"},
    ],
)
def test_invalid_values_are_rejected(tmp_path, env):
    with pytest.raises(ConfigError):
        load(env=env, path=tmp_path / "none.toml")


def test_dim_limits_follow_the_chosen_model(tmp_path):
    env = {"EAGLE_EMBED_PROVIDER": "jina", "EAGLE_EMBED_MODEL": "jina-clip-v2"}
    assert load(env={**env, "EAGLE_EMBED_DIM": "1024"}, path=tmp_path / "n.toml").embed.dim == 1024
    with pytest.raises(ConfigError):
        load(env={**env, "EAGLE_EMBED_DIM": "1025"}, path=tmp_path / "n.toml")


def test_read_secret_prefers_env_then_secrets_file(tmp_path):
    secrets = tmp_path / "secrets.env"
    secrets.write_text("OTHER=1\nMY_KEY='from-file'\n", encoding="utf-8")
    assert read_secret("MY_KEY", env={"MY_KEY": "from-env"}, secrets=secrets) == "from-env"
    assert read_secret("MY_KEY", env={}, secrets=secrets) == "from-file"


def test_read_secret_treats_missing_and_placeholder_as_none(tmp_path):
    secrets = tmp_path / "secrets.env"
    secrets.write_text("MY_KEY=PASTE_YOUR_KEY_HERE\n", encoding="utf-8")
    assert read_secret("MY_KEY", env={}, secrets=secrets) is None
    assert read_secret("ABSENT", env={}, secrets=secrets) is None
    assert read_secret("ABSENT", env={}, secrets=tmp_path / "nofile.env") is None


def test_read_secret_does_not_match_a_longer_name(tmp_path):
    secrets = tmp_path / "secrets.env"
    secrets.write_text("MY_KEY_2=other\n", encoding="utf-8")
    assert read_secret("MY_KEY", env={}, secrets=secrets) is None


def test_the_example_config_loads_and_equals_the_defaults(tmp_path):
    example = Path(__file__).resolve().parent.parent / "config.example.toml"
    assert load(env={}, path=example) == load(env={}, path=tmp_path / "none.toml")
