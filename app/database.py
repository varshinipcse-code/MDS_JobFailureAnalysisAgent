import logging

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker, declarative_base

from app.config import settings

logger = logging.getLogger(__name__)

# Get SSL connect_args from settings
connect_args = settings.get_ssl_args()

logger.info(
    "Initializing database engine: host=%s, port=%d, database=%s, ssl=%s",
    settings.db_host, settings.db_port, settings.db_name, bool(connect_args)
)

engine = create_engine(
    settings.db_connection_url,
    echo=False,
    pool_pre_ping=True,
    pool_recycle=3600,
    pool_size=10,
    max_overflow=20,
    connect_args=connect_args,
)

SessionLocal = sessionmaker(
    bind=engine,
    autocommit=False,
    autoflush=False,
)

Base = declarative_base()


def get_db() -> Session:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_db_session() -> Session:
    return SessionLocal()
