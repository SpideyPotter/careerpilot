"""Reuse owner-scoped role judgments when their ranking evidence is unchanged."""
from sqlalchemy import select
from careerpilot.policy import digest
from careerpilot.store import artifacts, runs, run_owners

ELIGIBILITY_FACTS = {'current student status', 'public github profile', 'authorized to work in india'}


def ranking_evidence(evidence):
    if not evidence:
        return None
    return {**evidence, 'confirmed_facts': {
        key: value for key, value in evidence.get('confirmed_facts', {}).items()
        if key.strip().casefold() not in ELIGIBILITY_FACTS
    }}


def ranking_profile(profile):
    """The profile fields that decide fit; a new contact email does not change any role's score."""
    return {key: value for key, value in (profile or {}).items() if key != 'email'}


def reusable_roles(store, run_id, profile, jobs, evidence, refs, configuration):
    from careerpilot.agents.fit_analyst import RoleAssessment

    owner = store.owner_of(run_id)
    if not owner:
        return {}
    wanted = {job.id: digest(job.model_dump()) for job in jobs}
    found = {}
    with store.engine.connect() as connection:
        prior = connection.execute(select(runs.c.id, runs.c.request).join(
            run_owners, runs.c.id == run_owners.c.run_id,
        ).where(run_owners.c.user_id == owner, runs.c.id != run_id)
          .order_by(runs.c.created.desc()).limit(100)).all()
    for old_id, request in prior:
        old_configuration = store.get_kind(old_id, 'fit-configuration')
        if not old_configuration or old_configuration[0] != configuration:
            continue
        if (ranking_profile(request.get('profile')) != ranking_profile(profile.model_dump())
                or ranking_evidence(request.get('candidate_evidence')) != ranking_evidence(evidence)):
            continue
        old_jobs = store.get_kind(old_id, 'jobs')
        if not old_jobs:
            continue
        compatible = {job['id'] for job in old_jobs[0]['jobs']
                      if wanted.get(job['id']) == digest(job) and job['id'] not in found}
        if not compatible:
            continue
        with store.engine.connect() as connection:
            checkpoints = connection.execute(select(artifacts.c.payload).where(
                artifacts.c.run_id == old_id, artifacts.c.kind.like('fit-checkpoint:%'),
            )).scalars().all()
        for payload in checkpoints:
            role = RoleAssessment.model_validate(payload)
            if role.job_id in compatible:
                role.evidence_refs = refs
                found[role.job_id] = role
        if len(found) == len(wanted):
            break
    return found
