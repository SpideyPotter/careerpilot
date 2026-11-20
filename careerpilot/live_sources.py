"""Fixed-origin public job feeds; cached across short-lived MCP processes."""
import asyncio
from datetime import datetime, timezone
import fcntl
import hashlib
import html
import json
import os
from pathlib import Path
import re
import time
from urllib.parse import urlsplit

import httpx
from pydantic import ValidationError

from .contracts import Job
from .discovery import SearchQuery, SearchResult, search_jobspy

FEEDS = {
    'remotive': ('https://remotive.com/api/remote-jobs', {}, 21600),
    'jobicy': ('https://jobicy.com/api/jobs', {'count': 200}, 3600),
    'arbeitnow': ('https://www.arbeitnow.com/api/job-board-api', {'page': 1}, 3600),
    'razorpay': ('https://boards-api.greenhouse.io/v1/boards/razorpaysoftwareprivatelimited/jobs', {'content': 'true'}, 3600),
    'freshworks': ('https://api.smartrecruiters.com/v1/companies/Freshworks/postings', {'limit': 100}, 3600),
    'himalayas_india': ('https://himalayas.app/jobs/api/search',
                       {'country': 'India', 'exclude_worldwide': 'true', 'limit': 20}, 3600),
}
WARNINGS = {
    'remotive': ['Remote listings; geographic restrictions still apply. Remotive delays public API listings by 24 hours.'],
    'jobicy': ['Remote listings from the latest API page; geographic restrictions still apply.'],
    'arbeitnow': ['Latest API page only; coverage is primarily Germany and Europe.'],
    'razorpay': ['Official Razorpay careers. Only recognized Indian locations are included; requirements still need verification. Publication age is unavailable when the board omits first_published.'],
    'freshworks': ['Official Freshworks careers, country=in; up to 100 current listings. Full posting details and application links are retrieved for matching roles.'],
    'himalayas_india': ['Himalayas remote jobs explicitly including India; worldwide-only matches are excluded. Latest matching API page only.'],
}


def plain(value):
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]*>', ' ', html.unescape(str(value or ''))))).strip()


def fetch_feed(source, cache_dir='data/job-source-cache', query=None):
    detail = source.startswith('freshworks:') and source.split(':', 1)[1].isdigit()
    if detail:
        url = 'https://api.smartrecruiters.com/v1/companies/Freshworks/postings/' + source.split(':', 1)[1]
        params, ttl = {}, 3600
    else:
        url, params, ttl = FEEDS[source]  # Never accept an arbitrary fetch URL.
    cache_key = source.replace(':', '-')
    if source == 'himalayas_india':
        params = {**params, 'q': query.search_term if query else '', 'page': 1}
        cache_key += '-' + hashlib.sha256(json.dumps(params, sort_keys=True).encode()).hexdigest()[:24]
    root = Path(cache_dir)
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = root / (cache_key + '.json')
    with (root / (cache_key + '.lock')).open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            cached = json.loads(path.read_text())
        except (OSError, ValueError):
            cached = {}
        now = time.time()
        if cached.get('payload') is not None and now - cached.get('fetched_at', 0) < ttl:
            return cached['payload']
        if now - cached.get('last_attempt', 0) < (ttl if source == 'remotive' else 300):
            raise RuntimeError('Source is cooling down after a failed request')
        def save(value):
            temporary = root / (cache_key + f'.{os.getpid()}.tmp')
            temporary.write_text(json.dumps(value))
            temporary.chmod(0o600)
            temporary.replace(path)
        save({**cached, 'last_attempt': now})
        with httpx.Client(timeout=20, follow_redirects=False,
                          headers={'User-Agent': 'CareerPilot/0.1 (personal job discovery)'}) as client:
            with client.stream('GET', url, params=params) as response:
                response.raise_for_status()
                data = bytearray()
                for chunk in response.iter_bytes():
                    data.extend(chunk)
                    if len(data) > 8_000_000:
                        raise ValueError('Job feed exceeds size limit')
        payload = json.loads(data)
        key = 'data' if source == 'arbeitnow' else 'content' if source == 'freshworks' else 'jobs'
        if not isinstance(payload, dict) or (not detail and not isinstance(payload.get(key), list)) or (
            detail and str(payload.get('id')) != source.split(':', 1)[1]):
            raise ValueError('Unexpected job feed schema')
        save({'fetched_at': now, 'last_attempt': now, 'payload': payload})
        return payload


INDIA_CITIES = {'bengaluru', 'bangalore', 'hyderabad', 'chennai', 'mumbai', 'pune', 'delhi',
                'gurgaon', 'gurugram', 'noida', 'kolkata', 'ahmedabad', 'kochi', 'jaipur'}


def location_matches(location, query, remote=False):
    location = location.casefold()
    wanted = query.location.casefold()
    # City aliases do not change the original employer location shown to the user.
    for alias, canonical in [('bangalore', 'bengaluru'), ('gurgaon', 'gurugram')]:
        location, wanted = location.replace(alias, canonical), wanted.replace(alias, canonical)
    if query.is_remote and not remote:
        return False
    if wanted == 'remote':
        return remote
    if wanted in {'anywhere', 'worldwide', 'global'}:
        return True
    india = bool(re.search(r'\bindia\b', location)) or any(city in location for city in INDIA_CITIES)
    return (wanted in location or (wanted in {'india', 'in'} and india) or
            (remote and (location in {'worldwide', 'anywhere', 'global'} or query.country.casefold() in location)))


def normalize_feed(source, payload, query, now=None):
    now = time.time() if now is None else now
    rows = payload['data' if source == 'arbeitnow' else 'content' if source == 'freshworks' else 'jobs']
    tokens = re.findall(r'[\w+#]+', query.search_term.casefold()) if query else []
    jobs = {}
    for row in rows[:500]:
        if not isinstance(row, dict):
            continue
        if source == 'razorpay':
            location = str(row.get('location', {}).get('name', ''))
            if query and not (re.search(r'\bindia\b', location, re.I) or any(city in location.casefold() for city in INDIA_CITIES)):
                continue
            row = {**row, 'company_name': 'Razorpay', 'url': row.get('absolute_url'),
                'description': row.get('content'), 'location': location,
                'remote': bool(re.search(r'\bremote\b', location, re.I)),
                'publication_date': row.get('first_published')}
        elif source == 'freshworks':
            loc = row.get('location', {})
            country = loc.get('country') or ''
            is_india = country.casefold() in {'in', 'india'}
            if (query and not is_india) or row.get('active') is False:
                continue
            sections = row.get('jobAd', {}).get('sections', {})
            row = {**row, 'title': row.get('name'), 'company_name': 'Freshworks',
                'url': row.get('postingUrl') or (f'https://jobs.smartrecruiters.com/Freshworks/{row["id"]}' if row.get('id') else ''), 'description': ' '.join(s.get('text', '') for s in sections.values()),
                'location': loc.get('fullLocation') or ', '.join(filter(None, [loc.get('city'), loc.get('region'), 'India' if is_india else country])),
                'remote': loc.get('remote') is True, 'publication_date': row.get('releasedDate')}
        elif source == 'himalayas_india':
            locations = row.get('locationRestrictions', [])
            if not isinstance(locations, list) or not any(str(loc).casefold() in {'india', 'in'} for loc in locations):
                continue
            if row.get('expiryDate') and row['expiryDate'] < now:
                continue
            row = {**row, 'company_name': row.get('companyName'), 'url': row.get('applicationLink'),
                   'location': ', '.join(locations), 'remote': True, 'publication_date': row.get('pubDate')}
        title = plain(row.get('jobTitle') if source == 'jobicy' else row.get('title'))
        company = plain(row.get('companyName') if source == 'jobicy' else row.get('company_name'))
        description = plain(row.get('jobDescription') if source == 'jobicy' else row.get('description'))
        url = str(row.get('url') or '')
        parsed = urlsplit(url)
        if parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password:
            continue
        search_text = title if source in {'razorpay','freshworks'} else title + ' ' + description
        if not title or not company or not all(t in search_text.casefold() for t in tokens):
            continue
        remote = row.get('remote') is True if source in {'arbeitnow','razorpay','freshworks'} else True
        location = plain(row.get('candidate_required_location') if source == 'remotive'
                         else row.get('jobGeo') if source == 'jobicy' else row.get('location')) or 'Unknown'
        # Retain the actual geographic restriction, even for remote roles.
        if query and not location_matches(location, query, remote):
            continue
        published = row.get('created_at') if source == 'arbeitnow' else row.get('pubDate' if source == 'jobicy' else 'publication_date')
        if query and published:
            try:
                if isinstance(published, (int, float)):
                    timestamp = float(published)
                else:
                    date = datetime.fromisoformat(str(published).replace('Z', '+00:00'))
                    timestamp = (date if date.tzinfo else date.replace(tzinfo=timezone.utc)).timestamp()
                if timestamp < now - query.hours_old * 3600:
                    continue
            except (ValueError, OverflowError):
                continue
        try:
            jobs[url] = Job(id=source + ':' + hashlib.sha256(url.encode()).hexdigest()[:24],
                title=title[:300], company=company[:300], location=location[:300], skills=[],
                min_experience=None, description=description[:20000], source=source, url=url,
                company_url={'remotive':'https://remotive.com','jobicy':'https://jobicy.com',
                    'arbeitnow':'https://www.arbeitnow.com', 'razorpay':'https://razorpay.com/careers/',
                    'freshworks':'https://www.freshworks.com/company/careers/',
                    'himalayas_india':'https://himalayas.app/jobs/countries/india'}[source], synthetic=False)
        except ValidationError:
            continue
    return list(jobs.values())[:query.results_wanted] if query else list(jobs.values())


async def search_live(query: SearchQuery):
    jobs, errors, warnings = {}, {}, {}
    async def collect(source):
        try:
            if source == 'jobspy':
                return source, await search_jobspy(query), None
            if source == 'himalayas_india':
                payload = await asyncio.wait_for(asyncio.to_thread(fetch_feed, source, query=query), timeout=45)
            else:
                payload = await asyncio.wait_for(asyncio.to_thread(fetch_feed, source), timeout=45)
            if source == 'freshworks':
                tokens = re.findall(r'[\w+#]+', query.search_term.casefold())
                candidates = [row for row in payload['content'] if isinstance(row, dict)
                    and row.get('location', {}).get('country', '').casefold() in {'in','india'}
                    and all(t in plain(row.get('name')).casefold() for t in tokens)
                    and location_matches(row.get('location', {}).get('fullLocation') or
                        row.get('location', {}).get('city', '') + ', India', query,
                        row.get('location', {}).get('remote') is True)
                    and str(row.get('id', '')).isdigit()][:query.results_wanted]
                details = await asyncio.gather(*(asyncio.to_thread(fetch_feed, 'freshworks:' + str(row['id']))
                    for row in candidates), return_exceptions=True)
                failures = sum(isinstance(row, Exception) for row in details)
                payload = {'content': [row for row in details if not isinstance(row, Exception)]}
                if failures:
                    result = SearchResult(jobs=normalize_feed(source, payload, query),
                        source_errors={source: f'{failures} matching posting details unavailable'},
                        source_warnings={source: WARNINGS[source]})
                    return source, result, None
            return source, SearchResult(jobs=normalize_feed(source, payload, query),
                source_warnings={source: WARNINGS[source]}), None
        except Exception as exc:
            return source, None, type(exc).__name__
    sources = list(dict.fromkeys(s for s in query.sites if s in FEEDS))
    if any(s in {'indeed','linkedin','naukri'} for s in query.sites):
        sources.append('jobspy')
    for source, result, error in await asyncio.gather(*(collect(s) for s in sources)):
        if error:
            errors[source] = error
        else:
            jobs.update({job.url: job for job in result.jobs})
            errors.update(result.source_errors)
            warnings.update(result.source_warnings)
    return SearchResult(jobs=list(jobs.values()), source_errors=errors, source_warnings=warnings,
        status=('partial' if jobs else 'failed') if errors else 'completed')
