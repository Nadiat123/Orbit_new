"""SQLite engine and session helpers."""

from collections.abc import Iterator

from sqlalchemy import event
from sqlmodel import Session, SQLModel, create_engine

from . import config

_engine = None


def get_engine():
    global _engine
    if _engine is None:
        config.ensure_dirs()
        _engine = create_engine(
            f"sqlite:///{config.DB_PATH}",
            connect_args={"check_same_thread": False},
        )

        @event.listens_for(_engine, "connect")
        def _sqlite_pragmas(dbapi_conn, _record):  # pragma: no cover - trivial
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA foreign_keys=ON")  # enforce session/point links
            cur.execute("PRAGMA journal_mode=WAL")
            cur.close()

    return _engine


def reset_engine() -> None:
    """Used by tests to point at a fresh database."""
    global _engine
    if _engine is not None:
        _engine.dispose()
    _engine = None


def init_db() -> None:
    from . import models  # noqa: F401  (register tables)

    engine = get_engine()
    SQLModel.metadata.create_all(engine)
    with engine.begin() as connection:
        for table, columns in {
            "survey_session": {"survey_mode": "TEXT", "survey_ssid": "TEXT"},
            "measurement": {"link_rtt_ms": "REAL", "download_mbps": "REAL", "upload_mbps": "REAL", "link_jitter_ms": "REAL", "packet_loss_pct": "REAL"},
        }.items():
            existing = {row[1] for row in connection.exec_driver_sql(f"PRAGMA table_info({table})")}
            for name, kind in columns.items():
                if name not in existing:
                    connection.exec_driver_sql(f"ALTER TABLE {table} ADD COLUMN {name} {kind}")


def get_db() -> Iterator[Session]:
    with Session(get_engine()) as session:
        yield session
