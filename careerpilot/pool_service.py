"""Backend collection, matching and application preparation from the offer pool."""
import asyncio
import re
from urllib.parse import urlsplit
import httpx
from pydantic import Field,model_validator
from careerpilot.contracts import Contract,Profile,Job,JobBatch,MatchBatch
from careerpilot.discovery import SearchQuery
from careerpilot.application_workflow import CandidateEvidence,prepare_actual_application
from careerpilot.job_pool import JobPool


class WorkspaceSettings(Contract):
    profile:Profile
    candidate_evidence:CandidateEvidence|None=None
    search:SearchQuery
    collection_enabled:bool=True
    interval_seconds:int=Field(default=1800,ge=300,le=86400)
    prepare_applications:bool=True

    @model_validator(mode='after')
    def verified_evidence(self):
        if self.candidate_evidence is not None and not self.candidate_evidence.verified:
            raise ValueError('Verify resume and project information before saving')
        return self


async def collect_once(store,call):
    pool=JobPool(store);saved=pool.settings()
    if not saved:return
    settings=WorkspaceSettings.model_validate(saved['payload'])
    if not settings.collection_enabled:return
    if not pool.claim_collection():return
    try:
        locations=list(dict.fromkeys(part.strip() for part in settings.search.location.split(',') if part.strip()))[:5]
        combined=[];errors={};warnings={}
        for location in locations:
            query=settings.search.model_copy(update={'location':settings.search.country if location.casefold()=='remote' else location,
                                                     'is_remote':location.casefold()=='remote'})
            try:
                part=await call('jobs','search_jobspy',{'search':query.model_dump()})
                combined.extend(part.get('jobs',[]))
                errors.update({location+':'+k:v for k,v in part.get('source_errors',{}).items()})
                warnings.update(part.get('source_warnings',{}))
                if part.get('status')=='failed':errors[location]='Source search failed'
            except Exception as exc:errors[location]=type(exc).__name__
        response={'jobs':list({job['url']:job for job in combined}.values()),
                  'status':('partial' if combined else 'failed') if errors else 'completed',
                  'source_errors':errors,'source_warnings':warnings,'locations_searched':locations}
        if response.get('status')=='failed':raise RuntimeError('Discovery sources failed')
        jobs=JobBatch.model_validate({'jobs':response['jobs']})
        pool.observe(jobs.jobs)
        # Assess the persistent active pool, not just the latest search response.
        active=pool.list('active')
        if active:
            request={'profile':settings.profile.model_dump(),'source':'pool','architecture':'sequential',
                     'candidate_evidence':settings.candidate_evidence.model_dump() if settings.candidate_evidence else None}
            run_id=store.create_run(request)
            store.put(run_id,'jobs',JobBatch(jobs=[Job.model_validate(r['payload']) for r in active]).model_dump(),'backend.pool')
            store.put(run_id,'collection',response,'backend.collector')
        pool.finish_collection(settings.interval_seconds)
    except Exception as exc:
        pool.finish_collection(settings.interval_seconds,type(exc).__name__)


async def verify_workday_active(url):
    parsed=urlsplit(url)
    if parsed.scheme!='https' or not parsed.hostname or not parsed.hostname.endswith('.myworkdayjobs.com') or parsed.username:
        return 'unknown'
    # Read-only CXS detail endpoint for supported Workday job URLs.
    parts=parsed.path.strip('/').split('/')
    if 'job' not in parts or len(parts)<4:return 'unknown'
    index=parts.index('job')
    site=parts[index-1]
    tenant=parsed.hostname.split('.')[0]
    if not re.fullmatch(r'[\w-]+',site):return 'unknown'
    endpoint=f'https://{parsed.netloc}/wday/cxs/{tenant}/{site}/'+ '/'.join(parts[index:])
    try:
        async with httpx.AsyncClient(timeout=15,follow_redirects=False) as client:
            response=await client.get(endpoint)
        if response.status_code in {404,410}:return 'expired'
        response.raise_for_status();info=response.json().get('jobPostingInfo',{})
        if info.get('canApply') is True and info.get('posted') is True:return 'active'
        if info.get('canApply') is False:return 'expired'
    except Exception:return 'unknown'
    return 'unknown'


async def prepare_next(store,browser,verify=verify_workday_active):
    pool=JobPool(store);item=pool.pending()
    if not item:return
    jobs=JobBatch.model_validate(store.get_kind(item['run_id'],'jobs')[0])
    job=next(j for j in jobs.jobs if j.id==item['job_id'])
    try:
        status=await verify(job.url);pool.mark(job.url,status)
        if status!='active':
            pool.outcome(item['id'],'expired' if status=='expired' else 'needs_input',{'reason':'Job activity could not be confirmed','activity':status});return
        async with browser.lock:
            result=await prepare_actual_application(store,browser,item['run_id'],job.id)
        pool.outcome(item['id'],result['status'],result)
    except Exception as exc:pool.outcome(item['id'],'needs_input',{'error_type':type(exc).__name__})


async def background_loop(store,browser,call):
    while True:
        await collect_once(store,call)
        JobPool(store).list()  # Expire freshness even when collection is paused.
        await prepare_next(store,browser)
        await asyncio.sleep(15)
