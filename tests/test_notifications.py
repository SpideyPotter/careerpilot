import asyncio
from types import SimpleNamespace

import pytest

from careerpilot.notifications import ask_user, list_questions, form_feedback, get_question
from careerpilot.store import Store, Conflict


def setup(tmp_path):
    store = Store('sqlite:///' + str(tmp_path / 'notifications.db'))
    return store, store.create_run({})


def field(value=''):
    return {'key': 'f0', 'label': 'Available start date *', 'type': 'text', 'value': value}


def test_missing_question_is_deduplicated_persistent_and_resolved_by_readback(tmp_path):
    store, run = setup(tmp_path)
    form = {'fields': [field()], 'schema_hash': 'fresh', 'url': 'https://employer.test/job', 'findings': [{'code': 'required_answer_missing', 'field': 'f0'}]}
    form_feedback(store, run, 'sid', form)
    form_feedback(store, run, 'sid', form)
    questions = list_questions(store)
    assert len(questions) == 1 and 'Available start date' in questions[0]['question']
    url = str(store.engine.url)
    store.engine.dispose()
    store = Store(url)
    assert len(list_questions(store)) == 1
    form_feedback(store, run, 'sid', {'fields': [field('January 2027')], 'findings': []})
    assert not list_questions(store)


def test_uncertain_submission_asks_for_confirmation_not_a_retry(tmp_path):
    store, run = setup(tmp_path)
    form_feedback(store, run, 'sid', {'status': 'uncertain', 'url': 'https://employer.test/job'})
    notice = list_questions(store)[0]
    assert notice['code'] == 'submission_uncertain'
    assert 'will not submit again automatically' in notice['question']


def test_notification_answer_uses_current_form_and_never_approves(account_client, monkeypatch):
    from careerpilot.api import app
    client, store, owner = account_client
    run = store.create_run({}, user_id=owner)
    values = []
    async def inspect(*args):
        return {'schema_hash': 'fresh', 'url': 'https://employer.test/job', 'fields': [field()], 'findings': []}
    async def fill(run_id, sid, schema, answers):
        assert run_id == run and sid == 'sid' and schema == 'fresh'
        values.append(answers)
        return {'fields': [field(answers['f0'])], 'findings': [], 'status': 'ready'}
    browser = SimpleNamespace(lock=asyncio.Lock(), inspect=inspect, fill=fill, has_active_session=lambda *_: True)
    monkeypatch.setattr(app.state, 'browser', browser, raising=False)
    form_feedback(store, run, 'sid', {'fields': [field()], 'schema_hash': 'fresh', 'url': 'https://employer.test/job', 'findings': [
        {'code': 'required_answer_missing', 'field': 'f0'}]})
    notice = list_questions(store)[0]
    assert client.get('/api/notifications').json()['notifications'][0]['id'] == notice['id']
    response = client.post('/api/notifications/' + notice['id'] + '/answer', json={'answer': 'January 2027'})
    assert response.status_code == 200 and values == [{'f0': 'January 2027'}]
    assert not list_questions(store) and store.application_list(run) == []
    assert client.post('/api/notifications/' + notice['id'] + '/answer', json={'answer': 'Again'}).status_code == 409


def test_changed_form_cannot_receive_old_answer_and_manual_notices_cannot_fill(account_client, monkeypatch):
    from careerpilot.api import app
    client, store, owner = account_client
    run = store.create_run({}, user_id=owner)
    async def inspect(*args):
        return {'schema_hash': 'fresh', 'url': 'https://employer.test/job', 'fields': [{**field(), 'label': 'Different question'}], 'findings': []}
    monkeypatch.setattr(app.state, 'browser', SimpleNamespace(lock=asyncio.Lock(), inspect=inspect, has_active_session=lambda *_: True), raising=False)
    form_feedback(store, run, 'sid', {'fields': [field()], 'schema_hash': 'fresh', 'url': 'https://employer.test/job', 'findings': [{'code': 'required_answer_missing', 'field': 'f0'}]})
    key = list_questions(store)[0]['id']
    assert client.post('/api/notifications/' + key + '/answer', json={'answer': 'No'}).status_code == 409
    key = ask_user(store, run, 'submission_uncertain', 'Check receipt', session_id='sid')
    assert client.post('/api/notifications/' + key + '/answer', json={'answer': 'Retry'}).status_code == 409
    assert client.post('/api/notifications/' + key + '/acknowledge', json={}).status_code == 200
    assert get_question(store, key)['status'] == 'acknowledged'
