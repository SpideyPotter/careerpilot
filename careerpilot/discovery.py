"""Optional JobSpy connector; source records remain untrusted and unverified."""
import asyncio
import hashlib
import math
from urllib.parse import urlsplit
from typing import Literal
from pydantic import Field
from careerpilot.contracts import Contract, RunRequest, Job, JobBatch


SearchSite = Literal['linkedin', 'indeed', 'naukri', 'remotive', 'jobicy', 'arbeitnow',
                     'razorpay', 'freshworks', 'himalayas_india']


class SearchQuery(Contract):
    sites: list[SearchSite] = Field(
        default_factory=lambda: ['indeed', 'naukri', 'razorpay', 'freshworks', 'himalayas_india'], min_length=1, max_length=9)
    search_term: str = Field(min_length=2, max_length=200)
    location: str = Field(min_length=2, max_length=150)
    country: str = Field(default='India', min_length=2, max_length=80)
    results_wanted: int = Field(default=10, ge=1, le=30)
    hours_old: int = Field(default=168, ge=1, le=720)
    is_remote: bool = False


class SearchResult(JobBatch):
    status: Literal['completed', 'partial', 'failed'] = 'completed'
    source_errors: dict[str, str] = Field(default_factory=dict)
    source_warnings: dict[str, list[str]] = Field(default_factory=dict)


from careerpilot.application_workflow import CandidateEvidence


class DiscoveryRunRequest(RunRequest):
    source: Literal['fixtures', 'greenhouse', 'jobspy', 'pool'] = 'fixtures'
    search: SearchQuery | None = None
    candidate_evidence: CandidateEvidence | None = None
    ranking_only: bool = False


def text(value, default=''):
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return default
    return str(value).strip()


def normalize_rows(rows):
    jobs = {}
    for row in rows:
        # Only public HTTP(S) links are retained; browser execution separately validates origins.
        url = text(row.get('job_url_direct')) or text(row.get('job_url'))
        parsed = urlsplit(url)
        if parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password:
            continue
        title, company = text(row.get('title')), text(row.get('company'))
        if not title or not company:
            continue
        key = hashlib.sha256(url.encode()).hexdigest()[:24]
        jobs[url] = Job(id='jobspy:' + key, title=title[:300], company=company[:300],
            location=text(row.get('location'), 'Unknown'), skills=[], min_experience=None,
            description=text(row.get('description'))[:20000], source='jobspy:' + text(row.get('site'), 'unknown'),
            url=url, synthetic=False)
    return JobBatch(jobs=list(jobs.values()))


async def search_jobspy(query: SearchQuery):
    def scrape():
        try:
            from jobspy import scrape_jobs
        except ImportError as exc:
            raise RuntimeError('Install CareerPilot discovery dependencies to enable JobSpy') from exc
        frame = scrape_jobs(site_name=[s for s in query.sites if s in {'indeed','linkedin','naukri'}], search_term=query.search_term,
            location=query.location, country_indeed=query.country, results_wanted=query.results_wanted,
            hours_old=query.hours_old, is_remote=query.is_remote, description_format='plain', verbose=0)
        batch = normalize_rows(frame.to_dict(orient='records'))
        attrs = getattr(frame, 'attrs', {})
        errors = {site: 'Source returned an error; results may be incomplete' for site in attrs.get('errors', {})}
        return SearchResult(jobs=batch.jobs, source_errors=errors,
            source_warnings=attrs.get('warnings', {}),
            status=('partial' if batch.jobs else 'failed') if errors else 'completed')
    # Hard process lifetime is bounded by the MCP client; a timed-out thread cannot commit outputs.
    return await asyncio.wait_for(asyncio.to_thread(scrape), timeout=60)
