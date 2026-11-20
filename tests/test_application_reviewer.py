import asyncio
import pytest
from careerpilot.contracts import Profile, JobBatch, Draft, AgentResult
from careerpilot.fixtures import fixture_jobs
from careerpilot.policy import assess, make_draft
from careerpilot.store import Store
from careerpilot.agents.application_reviewer import (coordinate_application, review_draft,
    Questions, Question, ReviewResult, Finding)


@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.setenv('CP_INFERENCE', 'fixture')
    store = Store('sqlite:///' + str(tmp_path / 'review.db'))
    run = store.create_run({})
    profile = Profile(name='Alex', email='alex@example.test', role='Backend intern',
                      skills=['Python', 'SQL', 'Git'], experience_years=0, locations=['Remote'], verified=True)
    jobs = JobBatch(jobs=fixture_jobs('board_a'))
    p = store.put(run, 'profile', profile.model_dump(), 'test')
    j = store.put(run, 'jobs', jobs.model_dump(), 'test')
    return store, run, profile, jobs, p, j


def remote_for(setup, answers=None, fail=None):
    store, run, profile, jobs, p, j = setup
    calls = []
    async def remote(request, db):
        calls.append(request)
        if fail == request.operation:
            raise ConnectionError('remote unavailable')
        refs = [r.id for r in request.inputs]
        if request.operation == 'rank':
            payload = assess(profile, jobs.jobs, refs)
            kind = 'matches'
        else:
            revision = any(db.resolve(run, r)[0].startswith('review:') for r in request.inputs)
            payload = make_draft(profile, jobs.jobs[0], refs)
            if answers:
                payload = payload.model_copy(update={'answer': answers[int(revision)]})
            kind = 'draft:atlas-python' + (':revision:1' if revision else '')
        return AgentResult(output=db.put(run, kind, payload.model_dump(), 'test', refs), inference='fixture')
    return remote, calls


def coordinate(setup, **kwargs):
    store, run, _, _, p, j = setup
    if store.get_kind(run,'application_questions') is None:
        store.put(run,'application_questions',Questions(questions=[Question(id='answer',text='Controlled form question')]).model_dump(),'fixture_form')
    return asyncio.run(coordinate_application(store, run, p, j, 'atlas-python', **kwargs))


def test_valid_draft(setup):
    remote, calls = remote_for(setup)
    report = coordinate(setup, delegate_call=remote)
    assert report['status'] == 'pass' and report['revision_count'] == 0
    assert [r.operation for r in calls] == ['rank', 'draft']
    assert setup[0].application_list(setup[1]) == []


def test_unsupported_claim_and_successful_revision(setup):
    remote, calls = remote_for(setup, ['I have 12 years of experience.', 'My verified skills include Python.'])
    report = coordinate(setup, delegate_call=remote)
    assert report['status'] == 'pass' and report['revision_count'] == 1
    assert report['reviews'][0]['findings'][0]['code'] == 'unsupported_claim'
    assert len(calls) == 3


def test_revision_limit_and_unresolved_findings(setup):
    remote, calls = remote_for(setup, ['I have 12 years of experience.'] * 2)
    report = coordinate(setup, delegate_call=remote)
    assert report['status'] == 'revise' and report['revision_count'] == 1
    assert len(report['reviews']) == 2 and len(calls) == 3
    assert report['reviews'][-1]['findings']
    # Completed reports are durable and do not dispatch another revision on replay.
    assert coordinate(setup, delegate_call=remote) == report
    assert len(calls) == 3


def test_missing_required_answer_needs_input(setup):
    store, run, *_ = setup
    store.put(run, 'application_questions', Questions(questions=[Question(id='authorization',
        text='Are you authorized to work here?')]).model_dump(), 'test')
    remote, calls = remote_for(setup)
    report = coordinate(setup, delegate_call=remote)
    assert report['status'] == 'needs_input'
    assert len(calls) == 2
    assert any(f['code'] == 'required_answer_missing' for f in report['reviews'][0]['findings'])


@pytest.mark.parametrize('stage', ['rank', 'draft'])
def test_remote_failure_persisted(setup, stage):
    remote, _ = remote_for(setup, fail=stage)
    report = coordinate(setup, delegate_call=remote)
    assert report['status'] == 'failed'
    assert report['errors'][0]['type'] == 'ConnectionError'
    assert setup[0].get_kind(setup[1], 'application_report:atlas-python')[0] == report


def test_stale_artifact_cannot_pass(setup):
    store, run, _, _, p, j = setup
    remote, calls = remote_for(setup)
    report = asyncio.run(coordinate_application(store, run,
        p.model_copy(update={'sha256': '0' * 64}), j, 'atlas-python', delegate_call=remote))
    assert report['status'] == 'failed'


def test_model_review_is_independent_and_checks_survive_model_pass(setup, monkeypatch):
    store, run, profile, jobs, p, j = setup
    draft = make_draft(profile, jobs.jobs[0], [p.id, j.id]).model_copy(update={'answer': 'I have 9 years of experience.'})
    d = store.put(run, 'draft:atlas-python', draft.model_dump(), 'test')
    q = store.put(run, 'application_questions', Questions(questions=[Question(id='answer', text='Why?')]).model_dump(), 'test')
    monkeypatch.setenv('CP_REVIEW_MODEL', 'test-model')
    async def model(context, name, callback):
        assert context['draft']['answer'] == draft.answer
        assert 'expected' not in context and 'findings' not in context
        return ReviewResult(decision='pass', findings=[])
    result, _ = asyncio.run(review_draft(store, run, p, j, d, q, jobs.jobs[0].id,
                                         inference='model', model_call=model))
    assert result.decision == 'revise'


def test_model_unsupported_claim_and_invented_reference(setup, monkeypatch):
    store, run, profile, jobs, p, j = setup
    draft = make_draft(profile, jobs.jobs[0], [p.id, j.id])
    d = store.put(run, 'draft:atlas-python', draft.model_dump(), 'test')
    q = store.put(run, 'application_questions', Questions(questions=[]).model_dump(), 'test')
    monkeypatch.setenv('CP_REVIEW_MODEL', 'test-model')
    async def model(context, name, callback):
        return ReviewResult(decision='revise', findings=[Finding(code='unsupported_claim', field='answer',
            message='No verified degree supports this claim', evidence_refs=['invented'])])
    with pytest.raises(ValueError, match='invented evidence'):
        asyncio.run(review_draft(store, run, p, j, d, q, jobs.jobs[0].id, inference='model', model_call=model))


def test_rich_writer_answers_are_reviewed(setup):
    from careerpilot.agents.application_writer import WriterInput, Question as WriterQuestion, Composition, Selection, finalize
    store, run, profile, jobs, p, j = setup
    match = assess(profile, jobs.jobs, [p.id, j.id]).matches[0]
    m = store.put(run, 'matches', {'matches': [match.model_dump()]}, 'test')
    value = WriterInput(profile=profile, job=jobs.jobs[0], match=match,
                        questions=[WriterQuestion(id='answer', text='Why?', kind='motivation')])
    written = finalize(value, Composition(answers=[Selection(question_id='answer', claim_ids=['motivation', 'skill:0'])]), 'fixture')
    d = store.put(run, 'writer:atlas-python', written.model_dump(), 'test')
    q = store.put(run, 'application_questions', Questions(questions=[Question(id='answer', text='Why?')]).model_dump(), 'test')
    review, _ = asyncio.run(review_draft(store, run, p, j, d, q, 'atlas-python'))
    assert review.decision == 'pass'


def test_rich_writer_cannot_hide_fabricated_text(setup):
    from careerpilot.agents.application_writer import WriterResult, Answer, Claim
    store, run, profile, jobs, p, j = setup
    match = assess(profile, jobs.jobs, [p.id, j.id]).matches[0]
    store.put(run, 'matches', {'matches': [match.model_dump()]}, 'test')
    written = WriterResult(status='prepared', job_id='atlas-python', inference='fixture', missing_facts=[],
        answers=[Answer(question_id='answer', text='I graduated from Harvard.',
                        claims=[Claim(id='degree', text='I graduated from Harvard.', evidence_refs=['profile.name'])])])
    d = store.put(run, 'writer:atlas-python', written.model_dump(), 'test')
    q = store.put(run, 'application_questions', Questions(questions=[Question(id='answer', text='Why?')]).model_dump(), 'test')
    review, _ = asyncio.run(review_draft(store, run, p, j, d, q, 'atlas-python'))
    assert review.decision == 'revise'
    assert any(f.code == 'unsupported_claim' for f in review.findings)


def test_model_timeout_is_recorded(setup, monkeypatch):
    store, run, profile, jobs, p, j = setup
    d = store.put(run, 'draft:atlas-python', make_draft(profile, jobs.jobs[0], [p.id, j.id]).model_dump(), 'test')
    q = store.put(run, 'application_questions', Questions(questions=[]).model_dump(), 'test')
    monkeypatch.setenv('CP_REVIEW_MODEL', 'test-model')
    monkeypatch.setenv('CP_REVIEW_TIMEOUT', '0.001')
    async def model(*args):
        await asyncio.sleep(1)
    with pytest.raises(TimeoutError):
        asyncio.run(review_draft(store, run, p, j, d, q, 'atlas-python', inference='model', model_call=model))
    assert store.event_list(run)[-1]['detail']['error_type'] == 'TimeoutError'
    assert store.event_list(run)[-1]['detail']['reported_token_usage'] is None


def test_real_adk_review_runner_with_fixture_model():
    pytest.importorskip('google.adk')
    from google.adk.models.base_llm import BaseLlm
    from google.adk.models.llm_response import LlmResponse
    from google.genai import types
    from careerpilot.agents.application_reviewer import model_review

    class FixtureModel(BaseLlm):
        async def generate_content_async(self, llm_request, stream=False):
            assert llm_request.contents
            yield LlmResponse(content=types.Content(role='model', parts=[types.Part(
                text='{"decision":"pass","findings":[]}')]),
                usage_metadata=types.GenerateContentResponseUsageMetadata(prompt_token_count=10, candidates_token_count=5))
    events = []
    result = asyncio.run(model_review({'profile': {'verified': True}}, FixtureModel(model='fixture'), events.append))
    assert result.decision == 'pass'
    assert any(event.usage_metadata is not None for event in events)


def test_missing_profile_evidence_is_rejected(setup):
    store, run, profile, jobs, p, j = setup
    draft = make_draft(profile, jobs.jobs[0], [j.id])
    d = store.put(run, 'draft:atlas-python', draft.model_dump(), 'test')
    q = store.put(run, 'application_questions', Questions(questions=[]).model_dump(), 'test')
    review, _ = asyncio.run(review_draft(store, run, p, j, d, q, 'atlas-python'))
    assert any(f.code == 'missing_evidence' for f in review.findings)


@pytest.mark.parametrize('supported', [True, False])
def test_supervisor_gates_preparation_on_review(setup, monkeypatch, supported):
    pytest.importorskip('google.adk')
    from sqlalchemy import update
    from careerpilot.store import runs
    from careerpilot.agents.supervisor import run_workflow
    store, run, profile, *_ = setup
    with store.engine.begin() as connection:
        connection.execute(update(runs).where(runs.c.id == run).values(request={
            'profile': profile.model_dump(), 'source': 'fixtures', 'architecture': 'sequential'}))
    remote, calls = remote_for(setup, None if supported else ['I have 20 years of experience.'] * 2)
    monkeypatch.setattr('careerpilot.agents.supervisor.delegate', remote)
    monkeypatch.setattr('careerpilot.a2a_client.delegate', remote)
    asyncio.run(run_workflow(store, run))
    applications = store.application_list(run)
    assert applications == []
    assert store.run(run)['status'] == 'completed'
    assert [call.operation for call in calls] == ['rank']
    assert store.get_kind(run,'shortlist') is not None


@pytest.mark.parametrize('recover', [True, False])
def test_provider_retry_is_bounded_and_does_not_repeat_completed_stages(setup, recover):
    working_remote, _ = remote_for(setup)
    calls = []
    class Overloaded(Exception):
        code = 503
    async def remote(request, store):
        calls.append(request.operation)
        if request.operation == 'draft' and (not recover or calls.count('draft') == 1):
            raise Overloaded('provider unavailable')
        return await working_remote(request, store)
    report = coordinate(setup, delegate_call=remote)
    assert calls == ['rank', 'draft', 'draft']
    assert report['status'] == ('pass' if recover else 'failed')
    assert report['revision_count'] == 0
    if not recover:
        assert report['errors'][0]['reason'] == 'provider_overloaded'


@pytest.mark.parametrize('model', ['gemini-3.1-flash-lite', 'gemini-2.5-flash'])
def test_gemini_reviewer_constructs_with_adk_planner(monkeypatch, model):
    pytest.importorskip('google.adk')
    from google.adk.runners import Runner
    from google.adk.events import Event
    from google.genai import types
    from careerpilot.agents.application_reviewer import model_review
    async def responses(self, **kwargs):
        assert self.agent.planner is not None
        assert self.agent.generate_content_config.thinking_config is None
        assert self.agent.generate_content_config.response_json_schema == ReviewResult.model_json_schema()
        assert self.agent.output_schema is None
        yield Event(author=self.agent.name, content=types.Content(role='model',
            parts=[types.Part(text='{"decision":"pass","findings":[]}')]))
    monkeypatch.setattr(Runner, 'run_async', responses)
    assert asyncio.run(model_review({}, model, lambda e: None)).decision == 'pass'


def test_no_application_questions_means_no_speculative_draft(setup):
    store,run,_,_,p,j=setup
    remote,calls=remote_for(setup)
    report=asyncio.run(coordinate_application(store,run,p,j,'atlas-python',delegate_call=remote))
    assert report['status']=='needs_input' and calls==[]
    assert report['reviews'][0]['findings'][0]['code']=='form_not_inspected'
    assert not store.get_kind(run,'application_questions')


def test_reviewer_generation_schema_limits_citations_to_supplied_artifacts(monkeypatch):
    pytest.importorskip('google.adk')
    from google.adk.runners import Runner
    from google.adk.events import Event
    from google.genai import types
    from careerpilot.agents.application_reviewer import model_review

    async def responses(self, **kwargs):
        schema = self.agent.generate_content_config.response_json_schema
        citations = schema['$defs']['Finding']['properties']['evidence_refs']
        assert citations['minItems'] == 1
        assert citations['items']['enum'] == ['profile-artifact', 'questions-artifact']
        yield Event(author=self.agent.name, content=types.Content(role='model', parts=[types.Part(
            text='{"decision":"needs_input","findings":[{"code":"missing_fact",'
                 '"field":"authorization","message":"Ask the candidate.",'
                 '"evidence_refs":["profile-artifact","questions-artifact"],'
                 '"disposition":"needs_input"}]}')]))

    monkeypatch.setattr(Runner, 'run_async', responses)
    result = asyncio.run(model_review({'input_refs': [
        {'id': 'profile-artifact'}, {'id': 'questions-artifact'}]}, 'test-model', lambda e: None))
    assert result.decision == 'needs_input'
    # Per-request constraints must not mutate the shared Pydantic contract.
    assert 'enum' not in ReviewResult.model_json_schema()['$defs']['Finding']['properties']['evidence_refs']['items']


@pytest.mark.parametrize('failure,recover,expected_attempts', [('transient', True, 2),
    ('transient', False, 2), ('invalid', False, 1)])
def test_product_ranking_retry_is_bounded_and_preserves_discovery(setup, monkeypatch, failure, recover, expected_attempts):
    pytest.importorskip('google.adk')
    from sqlalchemy import update
    from careerpilot.store import runs
    from careerpilot.agents.supervisor import run_workflow
    store, run, profile, jobs, *_ = setup
    with store.engine.begin() as connection:
        connection.execute(update(runs).where(runs.c.id == run).values(request={
            'profile': profile.model_dump(), 'source': 'fixtures', 'architecture': 'sequential'}))
    tool_calls = []
    async def tool(server, name, arguments, *args):
        tool_calls.append(name)
        return arguments['profile'] if name == 'validate_profile' else jobs.model_dump()
    remote, calls = remote_for(setup)
    attempts = []
    class Overloaded(Exception):
        code = 503
    async def ranking(request, database):
        attempts.append(request)
        if len(attempts) == 1 or not recover:
            raise Overloaded() if failure == 'transient' else ValueError('invalid evidence')
        return await remote(request, database)
    monkeypatch.setattr('careerpilot.agents.supervisor.call_tool', tool)
    monkeypatch.setattr('careerpilot.agents.supervisor.delegate', ranking)
    if recover:
        asyncio.run(run_workflow(store, run))
        assert store.run(run)['status'] == 'completed'
        assert store.get_kind(run, 'shortlist')
    else:
        with pytest.raises(Overloaded if failure == 'transient' else ValueError):
            asyncio.run(run_workflow(store, run))
        assert store.run(run)['status'] == 'failed'
    assert len(attempts) == expected_attempts
    # Setup already committed discovery; retries must reuse those exact artifacts.
    assert tool_calls == []
    assert store.get_kind(run, 'profile')[1] == setup[4]
    assert store.get_kind(run, 'jobs')[1] == setup[5]
