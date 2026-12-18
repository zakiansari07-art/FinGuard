from sqlalchemy import Engine, create_engine, text

from finguard.config import get_settings

engine: Engine = create_engine(get_settings().database_url, pool_pre_ping=True)


def check_database() -> None:
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))


def dispose_database() -> None:
    engine.dispose()
