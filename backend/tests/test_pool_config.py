from types import SimpleNamespace

from backend import database


def test_postgres_transaction_pool_disables_prepared_statements(monkeypatch):
    options = {}
    monkeypatch.setattr(database, 'settings', lambda: SimpleNamespace(
        database_url='postgresql+psycopg://example',
        postgres_pool_mode='transaction',
    ))
    def fake_engine(url, **kwargs):
        options.update(kwargs)
        return object()
    monkeypatch.setattr(database, 'create_engine', fake_engine)
    database.make_engine()
    assert options['connect_args']['prepare_threshold'] is None


def test_postgres_session_pool_keeps_driver_default(monkeypatch):
    options = {}
    monkeypatch.setattr(database, 'settings', lambda: SimpleNamespace(
        database_url='postgresql+psycopg://example',
        postgres_pool_mode='session',
    ))
    def fake_engine(url, **kwargs):
        options.update(kwargs)
        return object()
    monkeypatch.setattr(database, 'create_engine', fake_engine)
    database.make_engine()
    assert 'prepare_threshold' not in options['connect_args']
