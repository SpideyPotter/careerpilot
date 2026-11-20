import asyncio
from datetime import datetime, timezone
import json
import time

import httpx
import pytest

from careerpilot.discovery import SearchQuery, SearchResult
from careerpilot.live_sources import fetch_feed, normalize_feed, search_live


def query(**kwargs):
    return SearchQuery(search_term='Python engineer', location='Remote', sites=['remotive'], **kwargs)


def remotive(**kwargs):
    return {'id': 1, 'title': 'Python engineer', 'company_name': 'Live employer',
        'description': '<p>Build Python services</p>', 'candidate_required_location': 'Worldwide',
        'url': 'https://remotive.com/remote-jobs/software/123',
        'publication_date': datetime.now(timezone.utc).isoformat(), **kwargs}


def test_public_sources_remain_live_unverified_and_keep_original_links():
    cases = [
        ('remotive', {'jobs': [remotive()]}),
        ('jobicy', {'jobs': [{'jobTitle': 'Python engineer', 'companyName': 'Company',
            'jobDescription': '<b>Python</b> services', 'jobGeo': 'Worldwide',
            'url': 'https://jobicy.com/jobs/123', 'pubDate': datetime.now(timezone.utc).isoformat()}]}),
        ('arbeitnow', {'data': [{'title': 'Python engineer', 'company_name': 'Company',
            'description': 'Python services', 'location': 'Berlin', 'remote': True,
            'url': 'https://www.arbeitnow.com/jobs/123', 'created_at': time.time()}]})]
    for source, payload in cases:
        jobs = normalize_feed(source, payload, query())
        assert len(jobs) == 1
        assert jobs[0].source == source and not jobs[0].synthetic
        assert jobs[0].min_experience is None and jobs[0].skills == []
        assert '<' not in jobs[0].description
        assert jobs[0].url == payload['data' if source == 'arbeitnow' else 'jobs'][0]['url']


def test_feed_filters_relevance_age_geography_and_invalid_urls():
    rows = [remotive(), remotive(title='Sales representative', description='Sales'),
        remotive(publication_date='2000-01-01'), remotive(url='https://user:secret@remotive.com/job'),
        remotive(url='javascript:alert(1)'), remotive(candidate_required_location='United States',
            url='https://remotive.com/remote-jobs/us-only')]
    value = SearchQuery(search_term='Python engineer', location='India', country='India', sites=['remotive'])
    jobs = normalize_feed('remotive', {'jobs': rows}, value)
    assert len(jobs) == 1 and jobs[0].location == 'Worldwide'


def test_cache_survives_new_call_and_remotive_failure_cooldown(tmp_path, monkeypatch):
    real_client = httpx.Client
    calls = []
    def handler(request):
        calls.append(request.url)
        return httpx.Response(200, json={'jobs': [remotive()]})
    monkeypatch.setattr('careerpilot.live_sources.httpx.Client', lambda **kw: real_client(
        transport=httpx.MockTransport(handler), **kw))
    first = fetch_feed('remotive', tmp_path)
    assert fetch_feed('remotive', tmp_path) == first and len(calls) == 1
    failed = tmp_path / 'jobicy.json'
    failed.write_text(json.dumps({'last_attempt': time.time()}))
    with pytest.raises(RuntimeError, match='cooling down'):
        fetch_feed('jobicy', tmp_path)
    assert len(calls) == 1


def test_failing_api_does_not_hide_successful_live_results(monkeypatch):
    def feed(source):
        if source == 'jobicy':
            raise RuntimeError('private transport detail')
        return {'jobs': [remotive()]}
    monkeypatch.setattr('careerpilot.live_sources.fetch_feed', feed)
    result = asyncio.run(search_live(SearchQuery(search_term='Python engineer', location='Remote',
        sites=['remotive', 'jobicy'])))
    assert result.status == 'partial' and len(result.jobs) == 1
    assert result.source_errors == {'jobicy': 'RuntimeError'}
    assert 'private transport detail' not in result.model_dump_json()
    assert '24 hours' in result.source_warnings['remotive'][0]


def test_scraper_and_public_feeds_merge_and_deduplicate(monkeypatch):
    async def scrape(value):
        return SearchResult(jobs=normalize_feed('remotive', {'jobs': [remotive()]}, value))
    monkeypatch.setattr('careerpilot.live_sources.search_jobspy', scrape)
    monkeypatch.setattr('careerpilot.live_sources.fetch_feed', lambda source: {'jobs': [remotive()]})
    result = asyncio.run(search_live(SearchQuery(search_term='Python engineer', location='Remote',
        sites=['indeed', 'remotive'])))
    assert result.status == 'completed' and len(result.jobs) == 1


def test_razorpay_excludes_foreign_locations_and_uses_publication_not_update_age():
    now = time.time()
    published = datetime.fromtimestamp(now - 3600, timezone.utc).isoformat()
    rows = [{'title': 'Software Engineer', 'location': {'name': loc},
        'absolute_url': 'https://job-boards.greenhouse.io/razorpay/jobs/' + str(i),
        'content': '&lt;p&gt;Build &amp; maintain services.&lt;/p&gt;',
        'first_published': published, 'updated_at': published}
        for i, loc in enumerate(['Bengaluru', 'Mumbai', 'Malaysia'])]
    rows.append({**rows[0], 'absolute_url': 'https://job-boards.greenhouse.io/razorpay/jobs/old',
                 'first_published': '2000-01-01', 'updated_at': published})
    value = SearchQuery(search_term='engineer', location='India', sites=['razorpay'])
    jobs = normalize_feed('razorpay', {'jobs': rows}, value, now=now)
    assert [j.location for j in jobs] == ['Bengaluru', 'Mumbai']
    assert jobs[0].description == 'Build & maintain services.'
    assert all(j.company == 'Razorpay' and not j.synthetic for j in jobs)
    value = value.model_copy(update={'location': 'Bangalore'})
    assert [j.location for j in normalize_feed('razorpay', {'jobs': rows}, value, now=now)] == ['Bengaluru']
    value = value.model_copy(update={'location': 'Remote', 'is_remote': True})
    assert normalize_feed('razorpay', {'jobs': rows}, value, now=now) == []


def freshworks_detail(identifier='123', country='in'):
    return {'id': identifier, 'name': 'Software Engineer', 'active': True,
        'location': {'city': 'Chennai', 'country': country, 'remote': False},
        'releasedDate': datetime.now(timezone.utc).isoformat(),
        'postingUrl': 'https://jobs.smartrecruiters.com/Freshworks/' + identifier + '-software-engineer',
        'jobAd': {'sections': {'jobDescription': {'text': '<p>Build services.</p>'},
                               'qualifications': {'text': '<p>Verified requirements.</p>'}}}}


def test_freshworks_keeps_country_and_official_detail_link():
    value = SearchQuery(search_term='engineer', location='India', sites=['freshworks'])
    payload = {'content': [freshworks_detail(), freshworks_detail('456', 'us'),
                           {**freshworks_detail('789'), 'active': False}]}
    jobs = normalize_feed('freshworks', payload, value)
    assert len(jobs) == 1 and jobs[0].location == 'Chennai, India'
    assert jobs[0].url == freshworks_detail()['postingUrl']
    assert jobs[0].description == 'Build services. Verified requirements.'
    assert jobs[0].min_experience is None and jobs[0].skills == []


def test_freshworks_detail_failure_is_partial_not_a_fabricated_link(monkeypatch):
    def feed(source):
        if source == 'freshworks':
            return {'content': [freshworks_detail('123'), freshworks_detail('456')]}
        if source == 'freshworks:456':
            raise RuntimeError('upstream unavailable')
        return freshworks_detail()
    monkeypatch.setattr('careerpilot.live_sources.fetch_feed', feed)
    result = asyncio.run(search_live(SearchQuery(search_term='engineer', location='India', sites=['freshworks'])))
    assert result.status == 'partial' and len(result.jobs) == 1
    assert result.source_errors == {'freshworks': '1 matching posting details unavailable'}


def test_himalayas_india_rejects_worldwide_us_and_expired_and_keeps_attributed_link():
    now = time.time()
    row = {'title': 'Software Engineer', 'companyName': 'Employer', 'description': 'Build Python services',
        'locationRestrictions': ['India'], 'pubDate': now - 3600, 'expiryDate': now + 86400,
        'applicationLink': 'https://himalayas.app/companies/employer/jobs/engineer?utm_source=api'}
    rows = [row, {**row, 'locationRestrictions': []}, {**row, 'locationRestrictions': ['United States']},
            {**row, 'expiryDate': now - 1}]
    value = SearchQuery(search_term='engineer', location='India', is_remote=True, sites=['himalayas_india'])
    jobs = normalize_feed('himalayas_india', {'jobs': rows}, value, now=now)
    assert len(jobs) == 1 and jobs[0].location == 'India'
    assert jobs[0].url == row['applicationLink'] and not jobs[0].synthetic


def test_himalayas_country_query_and_query_cache_are_explicit(tmp_path, monkeypatch):
    real_client, seen = httpx.Client, []
    def handler(request):
        seen.append(dict(request.url.params))
        return httpx.Response(200, json={'jobs': []})
    monkeypatch.setattr('careerpilot.live_sources.httpx.Client', lambda **kw: real_client(
        transport=httpx.MockTransport(handler), **kw))
    first = SearchQuery(search_term='engineer', location='India', sites=['himalayas_india'])
    fetch_feed('himalayas_india', tmp_path, query=first)
    fetch_feed('himalayas_india', tmp_path, query=first)
    fetch_feed('himalayas_india', tmp_path, query=first.model_copy(update={'search_term': 'designer'}))
    assert len(seen) == 2
    assert all(q['country'] == 'India' and q['exclude_worldwide'] == 'true' for q in seen)
    assert {q['q'] for q in seen} == {'engineer', 'designer'}


def test_india_sources_are_valid_defaults():
    value = SearchQuery(search_term='engineer', location='India')
    assert {'naukri', 'razorpay', 'freshworks', 'himalayas_india'} <= set(value.sites)
