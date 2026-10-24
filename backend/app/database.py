from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from .config import get_settings
settings=get_settings(); engine=create_engine(settings.database_url,connect_args={"check_same_thread":False} if settings.database_url.startswith("sqlite") else {},pool_pre_ping=True); SessionLocal=sessionmaker(bind=engine,autoflush=False,autocommit=False)
class Base(DeclarativeBase): pass

def initialize_schema():
    """Create new tables and safely add fields introduced during local development.

    PostgreSQL deployments should use a versioned migration tool; this compatibility
    step prevents a classroom SQLite database from breaking when the starter evolves.
    """
    Base.metadata.create_all(bind=engine)
    if not settings.database_url.startswith("sqlite"):
        return
    inspector = inspect(engine)
    if not inspector.has_table("users"):
        return
    user_columns = {column["name"] for column in inspector.get_columns("users")}
    audit_columns = {column["name"] for column in inspector.get_columns("audit_events")} if inspector.has_table("audit_events") else set()
    migrations = []
    if "failed_login_count" not in user_columns: migrations.append("ALTER TABLE users ADD COLUMN failed_login_count INTEGER NOT NULL DEFAULT 0")
    if "locked_until" not in user_columns: migrations.append("ALTER TABLE users ADD COLUMN locked_until DATETIME")
    if "old_value" not in audit_columns and audit_columns: migrations.append("ALTER TABLE audit_events ADD COLUMN old_value TEXT")
    if "new_value" not in audit_columns and audit_columns: migrations.append("ALTER TABLE audit_events ADD COLUMN new_value TEXT")
    if migrations:
        with engine.begin() as connection:
            for statement in migrations: connection.execute(text(statement))
def get_db():
    db=SessionLocal()
    try: yield db
    finally: db.close()
