import pytest

from careerpilot import accounts, form_memory
from careerpilot.store import Store


@pytest.fixture
def test_account():
    credentials = {'email': 'candidate@example.test', 'password': 'fixture-password'}

    def create(store):
        accounts.metadata.create_all(store.engine)
        with store.engine.begin() as connection:
            owner = accounts.create_account(connection, **credentials)
        return owner, credentials

    return create


@pytest.fixture
def account_client(tmp_path, monkeypatch, test_account):
    from fastapi.testclient import TestClient
    from careerpilot.api import app

    store = Store('sqlite:///' + str(tmp_path / 'api.db'))
    monkeypatch.setattr(app.state, 'store', store, raising=False)
    owner, credentials = test_account(store)
    form_memory.metadata.create_all(store.engine)
    client = TestClient(app)
    response = client.post('/api/session', json=credentials)
    assert response.status_code == 200
    try:
        yield client, store, owner
    finally:
        client.close()
        store.engine.dispose()
