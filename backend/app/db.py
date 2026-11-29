from flask import current_app
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Shared SQLAlchemy metadata for application models and Alembic."""


def init_db(app):
    url = app.config["DATABASE_URL"]
    connect_args = {"connect_timeout": 3} if str(url).startswith("postgresql") else {}
    app.extensions["db_engine"] = create_engine(
        url, pool_pre_ping=True, connect_args=connect_args,
    )


def get_engine() -> Engine:
    return current_app.extensions["db_engine"]
