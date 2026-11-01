"""Product workflow: shortlist first, then inspect the actual selected form.

No speculative cover letter or motivation question is inserted into this path.
"""
from pydantic import Field
from careerpilot.contracts import Contract, MatchBatch, JobBatch, Profile


class ProjectEvidence(Contract):
    name: str
    description: str
    technologies: list[str]


class CandidateEvidence(Contract):
    resume_text: str = Field(max_length=30000)
    projects: list[ProjectEvidence] = Field(default_factory=list)
    education: list[str] = Field(default_factory=list)
    experience: list[str] = Field(default_factory=list)
    confirmed_facts: dict[str,str] = Field(default_factory=dict)
    verified: bool


async def prepare_actual_application(store, executor, run_id, job_id):
    """Called after explicit job selection. All unknown fields cause handoff."""
    jobs = JobBatch.model_validate(store.get_kind(run_id,'jobs')[0])
    matches = MatchBatch.model_validate(store.get_kind(run_id,'matches')[0])
    job = next(j for j in jobs.jobs if j.id == job_id)
    match = next(m for m in matches.matches if m.job_id == job_id)
    if match.eligibility != 'eligible':
        return {'status':'needs_input','stage':'eligibility','job_id':job_id,'findings':match.reasons}
    profile = Profile.model_validate(store.get_kind(run_id,'profile')[0])
    opened = await executor.open(run_id,job.url)
    sid = opened['session_id']
    form = await executor.start_application(run_id,sid)
    fields = form.get('fields',[])
    # Exact factual mappings only. Never paste an answer into the first textarea.
    saved_evidence = store.get_kind(run_id,'candidate-evidence')
    confirmed = saved_evidence[0].get('confirmed_facts',{}) if saved_evidence else {}
    confirmed = {key.strip().rstrip('*').strip().casefold():value for key,value in confirmed.items()}
    answers = {}
    for field in fields:
        label = field['label'].strip().rstrip('*').strip().casefold()
        if label in {'email','email address'}:
            answers[field['key']] = profile.email
        elif label in {'full name','legal name','name'}:
            answers[field['key']] = profile.name
        elif label in confirmed:
            answer=confirmed[label]
            if field.get('type') in {'checkbox','radio'}:
                if answer.casefold() in {'yes','true','no','false'}:
                    answers[field['key']] = answer.casefold() in {'yes','true'}
            else:
                answers[field['key']] = answer
    if answers and not any(f.get('code') in {'login_required','captcha'} for f in form.get('findings',[])):
        form = await executor.fill(run_id,sid,form['schema_hash'],answers)
    ref = store.put(run_id,'application-form:'+sid,form,'browser.inspection')
    return {'status':form['status'],'stage':'actual_form','job_id':job_id,'session_id':sid,
            'form_ref':ref.model_dump(),'form':form,
            'next_action':'Resolve actual required fields, then review the filled payload. No submission has occurred.'}
