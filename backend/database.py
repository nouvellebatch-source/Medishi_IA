from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from backend.config import settings


def make_engine():
    url = settings().database_url
    if url.startswith('sqlite'):
        engine = create_engine(url, pool_pre_ping=True, connect_args={'check_same_thread': False})

        @event.listens_for(engine, 'connect')
        def sqlite_foreign_keys(connection, _):
            connection.execute('PRAGMA foreign_keys=ON')

        return engine
    connect_args = {'connect_timeout': 5}
    if settings().postgres_pool_mode == 'transaction':
        connect_args['prepare_threshold'] = None
    return create_engine(url, pool_pre_ping=True, pool_size=5, max_overflow=2, pool_timeout=10,
                         connect_args=connect_args)


engine = make_engine()
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def get_db():
    with SessionLocal() as session:
        yield session
