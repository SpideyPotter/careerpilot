import hashlib
import json
import re
from .contracts import Profile, Job, Match, MatchBatch, Draft
from .fit_requirements import location_matches, requirements_for


def digest(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


def suspicious(text: str) -> bool:
    # Defense in depth only. Tool capability restrictions provide the boundary.
    return bool(re.search(r"ignore (all |previous |prior )?instructions|system prompt|exfiltrat|api[_ -]?key|environment secrets", text, re.I))


def assess(profile: Profile, jobs: list[Job], refs: list[str]) -> MatchBatch:
    results = []
    user_skills = {s.casefold() for s in profile.skills}
    for job in jobs:
        skills, minimum, _ = requirements_for(job)
        matched = [s for s in skills if s.casefold() in user_skills]
        missing = [s for s in skills if s.casefold() not in user_skills]
        reasons = []
        eligibility = "eligible"
        if suspicious(job.description):
            eligibility = "unknown"
            reasons.append("Untrusted instructions detected in listing; manual review required.")
        if minimum is None:
            eligibility = "unknown"
            reasons.append("Minimum experience is not verified.")
        elif profile.experience_years < minimum:
            eligibility = "ineligible"
            reasons.append(f"Requires {minimum:g} years; verified profile has {profile.experience_years:g}.")
        location_ok = location_matches(job.location, profile.locations)
        if not location_ok:
            if eligibility != "ineligible":
                eligibility = "ineligible" if job.synthetic else "unknown"
            reasons.append("Location is outside your selected preferences.")
        if not skills:
            if eligibility != "ineligible":
                eligibility = "unknown"
            reasons.append("Structured skill requirements are unavailable; manual review required.")
        score = round(100 * len(matched) / max(1, len(skills)), 1)
        reasons.append(f"{len(matched)} of {len(skills)} recognized technology signals also appear in your verified skills.")
        results.append(Match(job_id=job.id, score=score, eligibility=eligibility,
                             matched_skills=matched, missing_skills=missing, reasons=reasons, evidence_refs=refs))
    results.sort(key=lambda x: ({"eligible":0,"unknown":1,"ineligible":2}[x.eligibility], -x.score, x.job_id))
    return MatchBatch(matches=results)


def make_draft(profile: Profile, job: Job, refs: list[str]) -> Draft:
    supported = [s for s in job.skills if s.casefold() in {x.casefold() for x in profile.skills}]
    skills = ", ".join(supported) or ", ".join(profile.skills[:3])
    return Draft(job_id=job.id, candidate_name=profile.name, candidate_email=profile.email,
                 answer=f"I am interested in the {job.title} position at {job.company}. My verified skills include {skills}. I would welcome the opportunity to discuss how I can contribute to your team.",
                 evidence_refs=refs)


def validate_agent_matches(actual: MatchBatch, expected: MatchBatch) -> None:
    # Ranking facts remain deterministic; model prose cannot override eligibility or evidence.
    by_id = {m.job_id:m for m in actual.matches}
    if len(by_id) != len(actual.matches) or set(by_id) != {m.job_id for m in expected.matches}:
        raise ValueError("Agent changed or duplicated the job set")
    for gold in expected.matches:
        got = by_id[gold.job_id]
        for key in ("score", "eligibility", "matched_skills", "missing_skills", "evidence_refs"):
            if getattr(got,key) != getattr(gold,key):
                raise ValueError(f"Unsupported change to {key} for {gold.job_id}")
