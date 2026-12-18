from collections.abc import Iterator

from sqlmodel import Session, SQLModel, create_engine

from .config import ROOT, get_settings

(ROOT / "data").mkdir(exist_ok=True)
(ROOT / "data" / "uploads").mkdir(exist_ok=True)
(ROOT / "data" / "snapshots").mkdir(exist_ok=True)

engine = create_engine(get_settings().database_url, connect_args={"check_same_thread": False})


def init_db() -> None:
    from . import models  # noqa: F401  register tables

    SQLModel.metadata.create_all(engine)


def get_session() -> Iterator[Session]:
    with Session(engine) as session:
        yield session
