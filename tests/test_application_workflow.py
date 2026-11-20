import asyncio
import pytest
from types import SimpleNamespace
from careerpilot.application_workflow import prepare_actual_application
from careerpilot.store import Conflict, Store
from careerpilot.contracts import Profile,Job,JobBatch
from careerpilot.policy import assess


def setup(tmp_path,eligible=True):
    store=Store('sqlite:///'+str(tmp_path/'flow.db'));run=store.create_run({})
    profile=Profile(name='Alex',email='alex@example.test',role='Intern',skills=['Python'],experience_years=0.0,locations=['Remote'],verified=True)
    job=Job(id='j',title='Intern',company='Employer',location='Remote',skills=['Python'],min_experience=0.0 if eligible else 10.0,description='Build software',source='test',url='https://employer.myworkdayjobs.com/job/j')
    for kind,value in [('profile',profile.model_dump()),('jobs',JobBatch(jobs=[job]).model_dump()),('matches',assess(profile,[job],[]).model_dump())]:store.put(run,kind,value,'test')
    store.put(run, 'official-postings', {'j': {'status': 'official_posting_found', 'url': job.url}}, 'test')
    return store,run


def test_ineligible_job_never_opens_browser(tmp_path):
    store,run=setup(tmp_path,False)
    with pytest.raises(Conflict, match='Review and confirm'):
        asyncio.run(prepare_actual_application(store,SimpleNamespace(),run,'j'))


def test_actual_form_is_inspected_and_required_answers_remain_blank(tmp_path):
    store,run=setup(tmp_path);seen={}
    class Browser:
        async def open(self,r,url):seen['url']=url;return {'session_id':'session'}
        async def start_application(self, r, s):
            return {'status': 'needs_input', 'schema_hash': 'schema', 'fields': [
                {'key': 'f0', 'label': 'Email *', 'value': ''},
                {'key': 'f1', 'label': 'Salary expectation *', 'value': ''},
            ], 'findings': []}
    result=asyncio.run(prepare_actual_application(store,Browser(),run,'j'))
    assert result['stage']=='actual_form' and result['status']=='needs_input'
    assert seen['url'] == 'https://employer.myworkdayjobs.com/job/j'
    assert all(field['value'] == '' for field in result['form']['fields'])
    assert store.get_kind(run,'application-form:session')
    assert not store.get_kind(run,'application_questions')


def test_project_evidence_is_in_fit_prompt():
    from careerpilot.agents.fit_analyst import prompt
    profile=Profile(name='Alex',email='alex@example.test',role='Intern',skills=['Python'],experience_years=0.0,locations=['Remote'],verified=True)
    text=prompt(profile,[],['resume'],{'projects':[{'name':'Backend project','description':'Built a Go API'}]})
    assert 'Backend project' in text and 'Built a Go API' in text
