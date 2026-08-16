from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base
from sqlalchemy.pool import StaticPool
from app.core.config import settings

# Handle sqlite vs postgres
connect_args = {}
pool_kwargs = {}
if settings.database_url.startswith("sqlite"):
    connect_args = {"check_same_thread": False}
    # Use StaticPool for sqlite memory, but file-based needs default pool
    if ":memory:" in settings.database_url:
        pool_kwargs = {"poolclass": StaticPool}
    engine = create_engine(settings.database_url, connect_args=connect_args, **pool_kwargs, echo=False)
else:
    engine = create_engine(settings.database_url, pool_pre_ping=True, echo=False)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def create_tables():
    # import models to register
    import app.models  # noqa: F401
    Base.metadata.create_all(bind=engine)
