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
    from . import models  # noqa: F401  (registers every table on Base.metadata)
    Base.metadata.create_all(bind=engine)
    if not settings.database_url.startswith("sqlite"):
        return
    inspector = inspect(engine)
    migrations = []
    for table in Base.metadata.sorted_tables:
        existing = {column["name"] for column in inspector.get_columns(table.name)}
        for column in table.columns:
            if column.name in existing: continue
            statement = f"ALTER TABLE {table.name} ADD COLUMN {column.name} {column.type.compile(engine.dialect)}"
            default = column.default.arg if column.default is not None and column.default.is_scalar else None
            if isinstance(default, bool): statement += f" DEFAULT {int(default)}"
            elif isinstance(default, (int, float)): statement += f" DEFAULT {default}"
            elif isinstance(default, str): statement += " DEFAULT '" + default.replace("'", "''") + "'"
            migrations.append(statement)
    if migrations:
        with engine.begin() as connection:
            for statement in migrations: connection.execute(text(statement))
def get_db():
    db=SessionLocal()
    try: yield db
    finally: db.close()
