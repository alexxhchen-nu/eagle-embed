import pytest

from eagle_search.store import MemoryStore, SqliteStore
from tests.fakes import FakeEmbedder, FakeLibrary


@pytest.fixture
def embedder() -> FakeEmbedder:
    return FakeEmbedder()


@pytest.fixture
def library() -> FakeLibrary:
    return FakeLibrary()


@pytest.fixture(params=["memory", "sqlite"])
def store(request, tmp_path):
    """Every Store adapter; used by the Indexer and Searcher tests."""
    return MemoryStore() if request.param == "memory" else SqliteStore(tmp_path / "v.db")
