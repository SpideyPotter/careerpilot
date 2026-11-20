"""Find postings through employer-owned careers pages."""
import asyncio
import json
import os
import re
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

from careerpilot.contracts import Job
from careerpilot.policy import digest

import httpx


CAREERS = {
    'cisco': 'https://careers.cisco.com/global/en/search-results',
    'supabase': 'https://supabase.com/careers',
    'razorpay': 'https://razorpay.com/careers/',
    'freshworks': 'https://www.freshworks.com/company/careers/',
    'people tech technology': 'https://resource.peopletech.com/careers/',
    'meraki labs': 'https://jobs.ashbyhq.com/Meraki-Labs',
    # Indian employers with public applicant-tracking feeds (India roles only).
    'paytm': 'https://jobs.lever.co/paytm',
    'sarvam ai': 'https://jobs.ashbyhq.com/sarvam',
    'meesho': 'https://jobs.lever.co/meesho',
    'highradius': 'https://job-boards.greenhouse.io/highradius',
    'hackerrank': 'https://job-boards.greenhouse.io/hackerrank',
    'mindtickle': 'https://jobs.lever.co/mindtickle',
    'cred': 'https://jobs.lever.co/cred',
    'druva': 'https://job-boards.greenhouse.io/druva',
    'groww': 'https://job-boards.greenhouse.io/groww',
    'observe ai': 'https://job-boards.greenhouse.io/observeai',
    # Employers with India intern/trainee roles on public feeds (India roles only).
    'rubrik': 'https://job-boards.greenhouse.io/rubrik',
    'stripe': 'https://job-boards.greenhouse.io/stripe',
    'fampay': 'https://jobs.lever.co/fampay',
    'sigmoid': 'https://job-boards.greenhouse.io/sigmoid',
}
DISPLAY_NAMES = {
    'cisco': 'Cisco', 'supabase': 'Supabase', 'sarvam ai': 'Sarvam AI', 'highradius': 'HighRadius',
    'hackerrank': 'HackerRank', 'cred': 'CRED', 'observe ai': 'Observe.AI', 'fampay': 'FamPay',
}
INDIA_ONLY = {'paytm', 'sarvam ai', 'meesho', 'highradius', 'hackerrank', 'mindtickle', 'cred', 'druva', 'groww', 'observe ai',
              'rubrik', 'stripe', 'fampay', 'sigmoid'}
INDIA = re.compile(r'\b(?:india|bengaluru|bangalore|mumbai|pune|hyderabad|delhi|new delhi|gurgaon|gurugram|noida|'
                   r'chennai|kolkata|ahmedabad|jaipur|kochi|coimbatore|indore|chandigarh)\b', re.I)
BOARD_DOMAINS = {'indeed.com', 'naukri.com', 'jobicy.com', 'remotive.com', 'linkedin.com', 'himalayas.app', 'arbeitnow.com'}
ATS_DOMAINS = {
    'jobs.ashbyhq.com', 'boards.greenhouse.io', 'job-boards.greenhouse.io',
    'jobs.lever.co', 'jobs.smartrecruiters.com',
}


def words(value):
    return ' '.join(re.findall(r'\w+', value.casefold()))


def public_https(url):
    try:
        parsed = urlsplit(url)
        host = parsed.hostname
        if (parsed.scheme != 'https' or not host or parsed.username or parsed.password
                or parsed.port not in {None, 443} or parsed.fragment
                or any(host == board or host.endswith('.' + board) for board in BOARD_DOMAINS)):
            return None
        return parsed
    except ValueError:
        return None


class CareersPage(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.headings = []
        self.href = None
        self.heading = None
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag == 'a':
            self.href = dict(attrs).get('href')
            self.parts = []
        elif tag in {'h1', 'title'} and self.href is None:
            self.heading = tag
            self.parts = []

    def handle_data(self, data):
        if self.href is not None or self.heading is not None:
            self.parts.append(data)

    def handle_endtag(self, tag):
        if tag == 'a' and self.href is not None:
            self.links.append((self.href, ' '.join(' '.join(self.parts).split())))
            self.href = None
        elif tag == self.heading:
            self.headings.append(words(' '.join(self.parts)))
            self.heading = None


async def read_page(client, url):
    try:
        async with client.stream('GET', url) as response:
            response.raise_for_status()
            data = bytearray()
            async for chunk in response.aiter_bytes():
                data.extend(chunk)
                if len(data) > 4_000_000:
                    return None
        page = CareersPage()
        page.feed(data.decode(response.encoding or 'utf-8', errors='replace'))
        return page
    except (httpx.HTTPError, ValueError, LookupError):
        return None


async def find_official_posting(client, job, portals):
    portal = portals.get(words(job.company))
    trusted = public_https(portal) if portal else None
    if not trusted:
        return {'status': 'official_portal_unknown'}
    if job.source == 'razorpay' and job.url.startswith((
        'https://boards.greenhouse.io/razorpaysoftwareprivatelimited/jobs/',
        'https://job-boards.greenhouse.io/razorpaysoftwareprivatelimited/jobs/',
    )):
        return {'status': 'official_posting_found', 'url': job.url}
    if (job.source == 'freshworks' and job.url.startswith('https://jobs.smartrecruiters.com/Freshworks/')):
        return {'status': 'official_posting_found', 'url': job.url}
    if trusted.hostname in ATS_DOMAINS and job.url.startswith(portal.rstrip('/') + '/'):
        return {'status': 'official_posting_found', 'url': job.url}
    title = words(job.title)
    direct = public_https(job.url)
    if direct and direct.hostname == trusted.hostname and direct.path != trusted.path:
        page = await read_page(client, job.url)
        if page and any(heading == title for heading in page.headings):
            return {'status': 'official_posting_found', 'url': job.url}

    page = await read_page(client, portal)
    if page is None:
        return {'status': 'official_portal_unavailable'}
    candidates = set()
    for href, label in page.links:
        label = words(label)
        if label != title and not label.startswith(title + ' '):
            continue
        target = urljoin(portal, href)
        parsed = public_https(target)
        if parsed and parsed.path not in {'', '/'} and target != portal and (
            parsed.hostname == trusted.hostname or parsed.hostname in ATS_DOMAINS
            or parsed.hostname.endswith('.myworkdayjobs.com')
        ):
            candidates.add(target)
    if len(candidates) == 1:
        return {'status': 'official_posting_found', 'url': candidates.pop()}
    return {'status': 'official_posting_ambiguous' if candidates else 'official_posting_not_found'}


def configured_portals():
    configured = json.loads(os.getenv('CP_OFFICIAL_CAREERS', '{}'))
    return {**CAREERS, **{words(company): url for company, url in configured.items() if isinstance(url, str)}}


async def find_official_postings(jobs):
    portals = configured_portals()
    limit = asyncio.Semaphore(4)
    async with httpx.AsyncClient(timeout=8, follow_redirects=False, trust_env=False) as client:
        async def find(job):
            async with limit:
                return job.id, await find_official_posting(client, job, portals)

        return dict(await asyncio.gather(*(find(job) for job in jobs)))

def portal_job(company, portal, url, title, location='', description=''):
    return Job(
        id='official:' + digest(url)[:24], title=title[:300], company=company[:300],
        location=location[:300] or 'Unknown', skills=[], description=description[:20000],
        source='official:' + words(company).replace(' ', '-'), url=url, company_url=portal, synthetic=False,
    )


async def collect_ashby(client, company, portal, board):
    url = f'https://api.ashbyhq.com/posting-api/job-board/{board}'
    async with client.stream('GET', url) as response:
        response.raise_for_status()
        data = bytearray()
        async for chunk in response.aiter_bytes():
            data.extend(chunk)
            if len(data) > 8_000_000:
                raise ValueError('Employer feed exceeds size limit')
    results = {}
    for row in json.loads(data)['jobs']:
        url = row.get('jobUrl') or ''
        parsed = public_https(url)
        title = row.get('title')
        if (row.get('isListed') is not True or not title or not parsed
                or parsed.hostname != 'jobs.ashbyhq.com' or not parsed.path.startswith(f'/{board}/')):
            continue
        results[url] = portal_job(company, portal, url, title, row.get('location') or '',
                                  row.get('descriptionPlain') or '')
    return list(results.values())


async def read_json(client, url):
    async with client.stream('GET', url) as response:
        response.raise_for_status()
        data = bytearray()
        async for chunk in response.aiter_bytes():
            data.extend(chunk)
            if len(data) > 8_000_000:
                raise ValueError('Employer feed exceeds size limit')
    return json.loads(data)


def plain_text(value):
    import html as markup

    return ' '.join(re.sub(r'<[^>]+>', ' ', markup.unescape(value or '')).split())


async def collect_greenhouse(client, company, portal, board):
    rows = (await read_json(client, f'https://boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true'))['jobs']
    results = {}
    for row in rows:
        if not row.get('title') or not str(row.get('id', '')).isdigit():
            continue
        # The canonical hosted form, which the browser adapter supports.
        url = f'https://job-boards.greenhouse.io/{board}/jobs/{row["id"]}'
        results[url] = portal_job(company, portal, url, row['title'], (row.get('location') or {}).get('name', ''),
                                  plain_text(row.get('content')))
    return list(results.values())


async def collect_lever(client, company, portal, board):
    rows = await read_json(client, f'https://api.lever.co/v0/postings/{board}?mode=json')
    results = {}
    for row in rows:
        url = row.get('hostedUrl') or ''
        parsed = public_https(url)
        if not row.get('text') or not parsed or parsed.hostname != 'jobs.lever.co' or not parsed.path.startswith(f'/{board}/'):
            continue
        categories = row.get('categories') or {}
        location = ' / '.join(dict.fromkeys([categories.get('location') or '', *(categories.get('allLocations') or [])]))
        results[url] = portal_job(company, portal, url, row['text'], location.strip(' /'),
                                  row.get('descriptionPlain') or plain_text(row.get('description')))
    return list(results.values())


async def collect_portal(client, company, portal):
    from careerpilot.live_sources import fetch_feed, normalize_feed

    origin = public_https(portal)
    if origin is None:
        raise ValueError('Invalid official careers URL')
    board = re.fullmatch(r'/([A-Za-z0-9_-]+)/?', origin.path)
    if origin.hostname == 'jobs.ashbyhq.com' and board:
        return await collect_ashby(client, company, portal, board[1])
    if origin.hostname in {'job-boards.greenhouse.io', 'boards.greenhouse.io'} and board:
        return await collect_greenhouse(client, company, portal, board[1])
    if origin.hostname == 'jobs.lever.co' and board:
        return await collect_lever(client, company, portal, board[1])
    if company.casefold() in {'razorpay', 'freshworks'} and CAREERS[company.casefold()] == portal:
        feed = company.casefold()
        data = await asyncio.to_thread(fetch_feed, feed)
        rows = normalize_feed(feed, data, None)
        return [portal_job(job.company, portal, job.url, job.title, job.location, job.description)
                for job in rows]

    page = await read_page(client, portal)
    if page is None:
        raise RuntimeError('Employer careers page unavailable')
    links = [(urljoin(portal, href), label) for href, label in page.links if label]
    boards = {
        match[1] for url, _ in links
        if (match := re.fullmatch(r'https://jobs\.ashbyhq\.com/([A-Za-z0-9_-]+)(?:/[^?#]*)?', url))
    }
    if len(boards) == 1:
        return await collect_ashby(client, company, portal, boards.pop())

    results = {}
    for url, label in links:
        parsed = public_https(url)
        if not parsed or (parsed.hostname != origin.hostname
                          and not parsed.hostname.endswith('.myworkdayjobs.com')):
            continue
        if not re.search(r'/jobs?/[^/]+(?:/[^/]+)*$', parsed.path, re.I):
            continue
        if words(label) in {'apply', 'apply now', 'view job', 'learn more', 'view details', 'search jobs'}:
            continue
        results[url] = portal_job(company, portal, url, label)
    return list(results.values())


async def collect_official_jobs():
    limit = asyncio.Semaphore(4)
    async with httpx.AsyncClient(timeout=12, follow_redirects=False, trust_env=False) as client:
        async def collect(name, portal):
            async with limit:
                company = DISPLAY_NAMES.get(name, name.title())
                try:
                    postings = await collect_portal(client, company, portal)
                    if name in INDIA_ONLY:
                        postings = [job for job in postings if INDIA.search(job.location)]
                    return name, postings, None
                except (httpx.HTTPError, ValueError, KeyError, RuntimeError) as exc:
                    return name, [], type(exc).__name__

        results = await asyncio.gather(*(collect(name, portal) for name, portal in configured_portals().items()))
    jobs = {job.url: job for _, postings, _ in results for job in postings}
    errors = {name: error for name, _, error in results if error}
    return jobs.values(), errors
