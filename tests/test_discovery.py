import asyncio
from types import SimpleNamespace
import sys
import pytest
from careerpilot.discovery import normalize_rows, SearchQuery, search_jobspy, DiscoveryRunRequest
from pydantic import ValidationError


def test_search_results_deduplicate_and_never_invent_requirements():
    row = {'title':'Intern','company':'Employer','location':'Hyderabad','job_url':'https://example.test/jobs/1',
           'job_url_direct':float('nan'),'description':'Python experience wanted','site':'indeed'}
    results = normalize_rows([row,row,{**row,'job_url':'javascript:alert(1)'},
                              {**row,'job_url':'https://user:password@example.test/1'}])
    assert len(results.jobs) == 1
    assert results.jobs[0].synthetic is False
    assert results.jobs[0].skills == [] and results.jobs[0].min_experience is None
    assert results.jobs[0].url == row['job_url']


def test_search_filters_reach_jobspy(monkeypatch):
    seen = {}
    def scrape(**kwargs):
        seen.update(kwargs)
        return SimpleNamespace(to_dict=lambda **kw: [])
    monkeypatch.setitem(sys.modules,'jobspy',SimpleNamespace(scrape_jobs=scrape))
    query = SearchQuery(search_term='software intern',location='Hyderabad',sites=['naukri'])
    assert asyncio.run(search_jobspy(query)).jobs == []
    assert seen['site_name']==['naukri'] and seen['country_indeed']=='India'
    assert seen['results_wanted']==10 and seen['location']=='Hyderabad'


def test_search_errors_are_not_reported_as_empty(monkeypatch):
    def scrape(**kwargs):
        raise RuntimeError('source unavailable')
    monkeypatch.setitem(sys.modules,'jobspy',SimpleNamespace(scrape_jobs=scrape))
    with pytest.raises(RuntimeError):
        asyncio.run(search_jobspy(SearchQuery(search_term='intern',location='Hyderabad')))


def test_search_budget_and_site_validation():
    for change in [{'results_wanted':1000},{'sites':['untrusted']},{'hours_old':0}]:
        with pytest.raises(ValidationError):
            SearchQuery(search_term='intern',location='Hyderabad',**change)


def test_upstream_partial_failures_survive_normalization(monkeypatch):
    def scrape(**kwargs):
        return SimpleNamespace(attrs={'errors':{'indeed':'blocked'},'warnings':{}},
                               to_dict=lambda **kw: [])
    monkeypatch.setitem(sys.modules,'jobspy',SimpleNamespace(scrape_jobs=scrape))
    output=asyncio.run(search_jobspy(SearchQuery(search_term='intern',location='Hyderabad')))
    assert output.status=='failed' and 'indeed' in output.source_errors
    assert output.jobs==[]
