import asyncio

from careerpilot import form_memory
from careerpilot.application_workflow import autofill_application_fields
from careerpilot.store import Conflict

URL = 'https://job-boards.greenhouse.io/embed/job_app?for=x&token=1'
PROFILE = {'name': 'Test Person', 'email': 'person@example.com', 'role': 'Software Intern', 'skills': ['Python'],
           'experience_years': 0, 'locations': ['Bengaluru'], 'verified': True}


def field(key, label, kind='text', widget=None):
    return {'key': key, 'label': label, 'type': kind, 'widget': widget, 'group': '', 'required': True,
            'disabled': False, 'options': [], 'value': ''}


def test_searchable_dropdowns_are_remembered_as_typed_answers():
    school = form_memory.question_definition(field('f1', 'School*', 'combobox', 'select-input'), URL)
    assert school and school['label'] == 'School' and school['field_type'] == 'combobox'
    # A dropdown whose options we cannot see or search is still not remembered.
    assert form_memory.question_definition(field('f2', 'School*', 'combobox'), URL) is None
    assert form_memory.field_answer(field('f1', 'School*', 'combobox', 'select-input'), 'Other') == 'Other'


def test_one_unmatched_answer_does_not_stop_the_rest(monkeypatch):
    fields = [field('f1', 'School*', 'combobox', 'select-input'), field('f2', 'Phone*', 'tel')]
    form = {'url': URL, 'fields': fields, 'findings': [], 'schema_hash': 'h', 'can_submit': True,
            'can_advance': False, 'application_open': False}
    saved = {form_memory.question_definition(f, URL)['id']: value
             for f, value in zip(fields, ['Unlisted University', '+91 90000 00000'])}
    monkeypatch.setattr(form_memory, 'remembered_answers', lambda store, user: saved)

    class Store:
        def owner_of(self, run_id):
            return 'user'

        def get_kind(self, run_id, kind):
            return [PROFILE] if kind == 'profile' else []

    class Executor:
        mock_origins = {'https://job-boards.greenhouse.io'}
        filled = {}

        def state(self, run_id, sid):
            return {'origin': 'https://job-boards.greenhouse.io'}

        async def inspect(self, run_id, sid):
            return {**form, 'fields': [{**f, 'value': self.filled.get(f['key'], '')} for f in fields]}

        async def fill(self, run_id, sid, schema_hash, answers):
            (key, value), = answers.items()
            if key == 'f1':
                raise Conflict('Dropdown option is ambiguous or unavailable')
            self.filled[key] = value
            return await self.inspect(run_id, sid)

    executor = Executor()
    result = asyncio.run(autofill_application_fields(Store(), executor, 'run', 'sid', form))
    assert executor.filled == {'f2': '+91 90000 00000'}
    assert [f['value'] for f in result['fields']] == ['', '+91 90000 00000']


def test_planner_never_offers_a_similar_but_different_saved_answer(monkeypatch):
    from careerpilot.agents import form_planner
    from careerpilot.contracts import Profile

    monkeypatch.setenv('CP_INFERENCE', 'model')
    monkeypatch.setenv('CP_REVIEW_MODEL', 'test-model')
    monkeypatch.setattr(form_planner, 'onboarding_questions', lambda store, user: [
        {'id': 'cf', 'label': 'Codeforces Rating', 'field_type': 'text', 'options': [], 'answer': '1100'},
        {'id': 'ph', 'label': 'Phone', 'field_type': 'text', 'options': [], 'answer': '+91 90000 00000'}])
    asked = []

    async def choose(model, fields, sources):
        asked.extend(fields)
        return form_planner.FormPlan(fills=[form_planner.FillDecision(field='f2', answer='ph')])

    monkeypatch.setattr(form_planner, 'choose_answers', choose)
    form = {'url': URL, 'schema_hash': 'h',
            'fields': [field('f1', 'Codechef Rating*'), field('f2', 'Phone Number*')]}
    store = type('Store', (), {'log': lambda self, *args, **kwargs: None})()
    plan = asyncio.run(form_planner.plan_fills(store, 'run', 'user', Profile(**PROFILE), form, {}))
    assert [f['id'] for f in asked] == ['f2'] and plan == {'f2': '+91 90000 00000'}


def test_greenhouse_security_code_is_read_only_from_greenhouse_for_this_company():
    import base64
    from careerpilot.browser.email_verification import extract_greenhouse_code

    def message(sender, subject, body, at=2_000):
        data = base64.urlsafe_b64encode(body.encode()).decode()
        return {'internalDate': str(at * 1000), 'payload': {'mimeType': 'text/plain', 'body': {'data': data},
                'headers': [{'name': 'From', 'value': sender}, {'name': 'Subject', 'value': subject}]}}

    body = 'Copy and paste this code into the security code field on your application: aB3dE9xQ\n'
    assert extract_greenhouse_code(message('no-reply@greenhouse.io', 'Security code for Rubrik', body), 1_990, 'Rubrik') == 'aB3dE9xQ'
    assert extract_greenhouse_code(message('attacker@example.com', 'Security code for Rubrik', body), 1_990, 'Rubrik') is None
    assert extract_greenhouse_code(message('no-reply@greenhouse.io', 'Security code for Stripe', body), 1_990, 'Rubrik') is None
    assert extract_greenhouse_code(message('no-reply@greenhouse.io', 'Security code for Rubrik', body, at=100), 1_990, 'Rubrik') is None
