from collections.abc import Iterator

from sqlmodel import Session, SQLModel, create_engine

from .config import ROOT, get_settings

(ROOT / "data").mkdir(exist_ok=True)
(ROOT / "data" / "uploads").mkdir(exist_ok=True)

engine = create_engine(get_settings().database_url, connect_args={"check_same_thread": False})


def init_db() -> None:
    from . import models  # noqa: F401  register tables

    SQLModel.metadata.create_all(engine)
    _add_missing_columns()


def _add_missing_columns() -> None:
    """Add columns introduced for the terminal UI on databases created earlier."""
    from sqlalchemy import inspect, text

    alters = {
        "candidates": [
            ("terminal_status", "VARCHAR"),
            ("source", "VARCHAR"),
            ("slug", "VARCHAR"),
            ("assignee_id", "VARCHAR"),
            ("duplicate_cluster_id", "VARCHAR"),
            ("cv_file_name", "VARCHAR"),
            ("open_points_ack_at", "DATETIME"),
            ("open_points_ack_by", "VARCHAR"),
        ],
        "decisions": [
            ("reason_codes", "TEXT"),
            ("profile_version", "VARCHAR"),
            ("override_open_points", "INTEGER NOT NULL DEFAULT 0"),
            ("override_reason", "VARCHAR"),
        ],
    }
    insp = inspect(engine)
    tables = set(insp.get_table_names())
    with engine.begin() as conn:
        for table, cols in alters.items():
            if table not in tables:
                continue
            have = {col["name"] for col in insp.get_columns(table)}
            for name, ddl in cols:
                if name not in have:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))


def get_session() -> Iterator[Session]:
    with Session(engine) as session:
        yield session
