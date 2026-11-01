import asyncio
from types import SimpleNamespace
from careerpilot.store import Store
from careerpilot.job_pool import JobPool
from careerpilot.contracts import Job,JobBatch
from careerpilot.pool_service import collect_once,prepare_next


def job():
    return Job(id='j',title='Intern',company='Test',location='Hyderabad',skills=[],description='Internship',source='test',url='https://employer.myworkdayjobs.com/site/job/city/id',synthetic=False)


def test_pool_survives_restart_deduplicates_and_tracks_freshness(tmp_path):
    url='sqlite:///'+str(tmp_path/'pool.db');s=Store(url);p=JobPool(s)
    p.observe([job(),job()],now=100,ttl=10)
    assert len(p.list(now=105))==1
    p.observe([],now=106)
    assert p.list(now=106)[0]['status']=='active'
    assert p.list(now=111)[0]['status']=='stale'
    p.mark(job().url,'expired',now=112);p.observe([job()],now=113)
    assert p.list(now=114)[0]['status']=='expired'
    s.engine.dispose();s=Store(url)
    assert JobPool(s).list(now=114)[0]['status']=='expired'


def workspace():
    return {'profile':{'name':'Alex','email':'a@example.test','role':'Intern','skills':['Python'],'experience_years':0.0,'locations':['Hyderabad'],'verified':True},'search':{'search_term':'software intern','location':'Hyderabad'},'collection_enabled':True,'interval_seconds':300,'prepare_applications':True}


def test_collection_is_scheduled_and_creates_pool_assessment(tmp_path):
    s=Store('sqlite:///'+str(tmp_path/'pool.db'));p=JobPool(s);p.save_workspace(workspace());calls=[]
    async def call(*args):calls.append(args);return {'status':'completed','jobs':[job().model_dump()]}
    asyncio.run(collect_once(s,call));asyncio.run(collect_once(s,call))
    assert len(calls)==1
    assert len(p.list('active'))==1
    run=s.list_runs()[0]
    assert run['request']['source']=='pool'
    assert s.get_kind(run['id'],'jobs')[0]['jobs'][0]['id']=='j'


def test_source_failure_keeps_pool_and_records_error(tmp_path):
    s=Store('sqlite:///'+str(tmp_path/'pool.db'));p=JobPool(s);p.observe([job()]);p.save_workspace(workspace())
    async def call(*args):raise RuntimeError('private provider detail')
    asyncio.run(collect_once(s,call))
    assert p.list('active') and p.settings()['error']=='RuntimeError'
    assert s.list_runs()==[]


def test_expired_offer_is_not_opened_and_queue_is_deduplicated(tmp_path):
    s=Store('sqlite:///'+str(tmp_path/'pool.db'));p=JobPool(s);run=s.create_run({})
    s.put(run,'jobs',JobBatch(jobs=[job()]).model_dump(),'test');p.observe([job()])
    assert p.enqueue(run,'j','alex@example.test')
    assert not p.enqueue(run,'j','alex@example.test')
    async def verify(url):return 'expired'
    asyncio.run(prepare_next(s,SimpleNamespace(),verify))
    assert p.applications()[0]['status']=='expired'
    assert p.list()[0]['status']=='expired'
    assert p.pending() is None


def test_workspace_api_persists_candidate_projects_and_answers(tmp_path,monkeypatch):
    from fastapi.testclient import TestClient
    from careerpilot.api import app
    monkeypatch.delenv('CP_API_TOKEN',raising=False)
    store=Store('sqlite:///'+str(tmp_path/'workspace.db'))
    app.state.store=store
    client=TestClient(app)
    body=workspace()
    body['candidate_evidence']={'resume_text':'Candidate resume','projects':[{'name':'API project','description':'Built REST endpoints','technologies':['Python']}],
        'education':['BTech CSE'],'experience':['Internship'],'confirmed_facts':{'Available start date':'January 2027'},'verified':True}
    assert client.put('/api/workspace',json=body).status_code==200
    saved=client.get('/api/workspace').json()
    assert saved['payload']['candidate_evidence']['projects'][0]['name']=='API project'
    assert saved['payload']['candidate_evidence']['confirmed_facts']['Available start date']=='January 2027'
    assert client.get('/api/offers').json()=={'offers':[],'applications':[]}
    assert store.list_runs()==[]  # Saving data schedules background work; it does not search in the request.
    store.engine.dispose()


def test_multiple_locations_and_remote_are_separate_searches(tmp_path):
    s=Store('sqlite:///'+str(tmp_path/'pool.db'));p=JobPool(s);settings=workspace()
    settings['search']['location']='Remote, Bengaluru,Hyderabad';p.save_workspace(settings);seen=[]
    async def call(*args):
        seen.append(args[2]['search']);return {'status':'completed','jobs':[job().model_dump()]}
    asyncio.run(collect_once(s,call))
    assert [q['location'] for q in seen]==['India','Bengaluru','Hyderabad']
    assert [q['is_remote'] for q in seen]==[True,False,False]
    assert len(p.list('active'))==1
