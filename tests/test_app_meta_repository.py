from pathlib import Path

from mecs.infrastructure.db import Base, create_db_engine, make_session_factory
from mecs.infrastructure.repositories import SqlAlchemyAppMetaRepository


def _session(tmp_path: Path):
    engine = create_db_engine(f"sqlite:///{tmp_path / 'test.sqlite'}")
    Base.metadata.create_all(engine)
    return make_session_factory(engine)()


def test_set_then_get_returns_value(tmp_path: Path):
    repo = SqlAlchemyAppMetaRepository(_session(tmp_path))
    assert repo.get("schema_ready") is None
    repo.set("schema_ready", "yes")
    assert repo.get("schema_ready") == "yes"


def test_set_is_upsert(tmp_path: Path):
    repo = SqlAlchemyAppMetaRepository(_session(tmp_path))
    repo.set("k", "v1")
    repo.set("k", "v2")
    assert repo.get("k") == "v2"
