import os

from sqlalchemy import Engine, create_engine


def database_url() -> str:
    url = os.environ.get("STORMWATCH_DATABASE_URL")
    if not url:
        raise RuntimeError("Set STORMWATCH_DATABASE_URL to a postgresql+psycopg connection URL")
    return url


def make_engine(url: str | None = None) -> Engine:
    return create_engine(
        url or database_url(),
        pool_pre_ping=True,
        hide_parameters=True,
        connect_args={"options": "-c timezone=UTC"},
    )
