"""Product workflow: shortlist first, then inspect the actual selected form.

No speculative cover letter or motivation question is inserted into this path.
"""
from pydantic import Field
from careerpilot.contracts import Contract, MatchBatch, Job, JobBatch, Profile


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


def get_application_job(store, run_id, *, job_id=None, url=None):
    saved = store.get_kind(run_id, 'jobs')
    postings = store.get_kind(run_id, 'official-postings') if url is not None else None
    if saved:
        for job in JobBatch.model_validate(saved[0]).jobs:
            if job_id is not None and job.id == job_id:
                return job
            if url is not None:
                posting = postings[0].get(job.id, {}) if postings else {}
                if posting.get('status') == 'official_posting_found' and posting.get('url') == url:
                    return job
    raise KeyError('Job is not part of this assessment')


def official_destination(store, run_id, job):
    from careerpilot.store import Conflict

    saved = store.get_kind(run_id, 'official-postings')
    posting = saved[0].get(job.id, {}) if saved else {}
    if posting.get('status') != 'official_posting_found':
        raise Conflict('No matching posting was verified through the employer careers site')
    return posting['url']


def application_eligibility(store, run_id, job):
    from careerpilot.policy import digest
    from careerpilot.job_pool import JobPool
    from careerpilot.store import Conflict

    saved = store.get_kind(run_id, 'matches')
    match = next((item for item in MatchBatch.model_validate(saved[0]).matches if item.job_id == job.id), None) if saved else None
    if match is None:
        raise Conflict('Wait for this job to finish assessment')
    pool = JobPool(store)
    version = digest(job.model_dump())
    latest = pool.offer(job.url)
    if latest and latest['status'] == 'expired':
        raise Conflict('This listing is closed')
    if latest and digest(Job.model_validate(latest['payload']).model_dump()) != version:
        raise Conflict('The listing changed. Review it in a new assessment.')
    user_id = store.owner_of(run_id)
    confirmed = bool(user_id and pool.has_confirmation(user_id, job.id, version))
    return match, version, confirmed


def can_review_requirements(match, job, profile):
    if job.synthetic:
        return False
    if match.eligibility == 'unknown':
        return True
    # Older assessments treated a location preference mismatch as a hard rejection.
    return (
        match.eligibility == 'ineligible'
        and 'Location is outside your selected preferences.' in match.reasons
        and (job.min_experience is None or profile.experience_years >= job.min_experience)
    )


def has_automatic_fit(profile, job, match, role_alignment):
    """Check role fit before evaluating evidence for mandatory requirements."""
    import re
    from careerpilot.policy import suspicious
    from careerpilot.fit_requirements import ROLE_ALIGNMENT_MIN, location_matches

    if (job.synthetic or match.eligibility == 'ineligible' or role_alignment < ROLE_ALIGNMENT_MIN
            or suspicious(job.description)
            or (job.min_experience is not None and profile.experience_years < job.min_experience)):
        return False
    if not location_matches(job.location, profile.locations):
        return False
    text = job.description.casefold()
    return bool(match.matched_skills or any(
        re.search(r'(?<!\w)' + re.escape(skill.casefold()) + r'(?!\w)', text) for skill in profile.skills
    ))


def matches_automatic_application(profile, job, match, role_alignment, candidate_evidence=None):
    from careerpilot.fit_requirements import eligibility_checks

    return (has_automatic_fit(profile, job, match, role_alignment)
            and not match.mandatory_checks and not eligibility_checks(job, candidate_evidence))


def automatically_selected(store, run_id, job, match, profile):
    details = store.get_kind(run_id, 'fit-details')
    if not details:
        return False
    detail = next((entry for entry in details[0]['matches'] if entry['match']['job_id'] == job.id), None)
    if detail is None:
        return False
    evidence = store.get_kind(run_id, 'candidate-evidence')
    return matches_automatic_application(profile, job, match, detail['score_components']['role'] * 4,
                                         evidence[0] if evidence else None)


def require_application_eligibility(store, run_id, job):
    from careerpilot.store import Conflict

    match, _, confirmed = application_eligibility(store, run_id, job)
    if match.eligibility == 'eligible':
        return
    profile = Profile.model_validate(store.get_kind(run_id, 'profile')[0])
    if automatically_selected(store, run_id, job, match, profile):
        return
    if not (confirmed and can_review_requirements(match, job, profile)):
        raise Conflict('Review and confirm the employer requirements before preparing this application')


async def autofill_application_fields(store, executor, run_id, sid, form):
    from careerpilot.agents.form_planner import plan_fills
    from careerpilot.form_memory import field_answer, question_definition, remembered_answers
    from careerpilot.store import Conflict

    user_id = store.owner_of(run_id)
    if not user_id or not (form.get('application_open') or form['can_advance'] or form['can_submit']) or any(item['code'] in {'login_required', 'captcha', 'unsupported_field', 'unlabeled_field'}
                          for item in form['findings']):
        return form
    saved_profile = store.get_kind(run_id, 'profile')
    if not saved_profile:
        return form
    profile = Profile.model_validate(saved_profile[0])
    evidence = store.get_kind(run_id, 'candidate-evidence')
    confirmed = evidence[0].get('confirmed_facts', {}) if evidence else {}
    facts = {key.strip().rstrip('*').strip().casefold(): value for key, value in confirmed.items()}
    if 'public github profile' in facts:
        for label in ('github', 'github url', 'github profile', 'github profile url', 'public github profile url'):
            facts.setdefault(label, facts['public github profile'])
    facts.update({'email': profile.email, 'email address': profile.email,
                  'full name': profile.name, 'legal name': profile.name})
    remembered = remembered_answers(store, user_id)
    state = executor.state(run_id, sid)
    for _ in range(3):
        original_schema = form['schema_hash']
        planned = {}
        if state['origin'] not in executor.mock_origins:
            planned = await plan_fills(store, run_id, user_id, profile, form, state.setdefault('form_plans', {}))
        for field in form['fields']:
            if field['disabled'] or field['value'] not in ('', [], None, False) or field['type'] in {'file', 'password', 'checkbox', 'radio'}:
                continue
            label = field['label'].strip().rstrip('*').strip().casefold()
            definition = question_definition(field, form['url'])
            saved = remembered.get(definition['id']) if definition else None
            if saved is not None:
                value = field_answer(field, saved)
            elif field.get('group') == '_systemfield_name':
                value = profile.name
            else:
                value = planned.get(field['key'], facts.get(label))
            if value is None:
                continue
            try:
                form = await executor.fill(run_id, sid, original_schema, {field['key']: value})
            except (ValueError, Conflict):
                # One answer that does not fit (e.g. no matching dropdown option) leaves only that
                # field for the user; the remaining fields are still filled.
                form = await executor.inspect(run_id, sid)
                if form['schema_hash'] != original_schema:
                    break
                continue
            if form['schema_hash'] != original_schema:
                break
        else:
            break
        if any(item['code'] in {'login_required', 'captcha', 'unsupported_field', 'unlabeled_field'}
               for item in form['findings']):
            break
    return form


async def prepare_actual_application(store, executor, run_id, job_id):
    job = get_application_job(store, run_id, job_id=job_id)
    require_application_eligibility(store, run_id, job)
    opened = await executor.open(run_id, official_destination(store, run_id, job))
    sid = opened['session_id']
    form = await executor.start_application(run_id,sid)
    ref = store.put(run_id,'application-form:'+sid,form,'browser.inspection')
    return {'status':form['status'],'stage':'actual_form','job_id':job_id,'session_id':sid,
            'form_ref':ref.model_dump(),'form':form,
            'next_action':'Resolve actual required fields, then review the filled payload. No submission has occurred.'}
