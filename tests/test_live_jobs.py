import asyncio

import httpx

from careerpilot.mcp_servers import jobs


def test_live_jobs_preserve_employer_links_and_unknown_requirements(monkeypatch):
    def handle(request):
        if request.url.path.endswith('/jobs'):
            return httpx.Response(200, json={'jobs': [{
                'id': 123, 'title': 'Engineer', 'location': {'name': 'Remote'},
                'content': '<p>Build software.</p>',
                'absolute_url': 'https://careers.employer.test/jobs/123',
            }]})
        return httpx.Response(200, json={'name': 'Employer Inc.'})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handle))
    monkeypatch.setattr(jobs.httpx, 'AsyncClient', lambda **kwargs: client)
    result = asyncio.run(jobs.search_jobs('greenhouse', 'employer'))['jobs'][0]
    assert result['company'] == 'Employer Inc.'
    assert result['url'] == 'https://careers.employer.test/jobs/123'
    assert result['company_url'] == 'https://job-boards.greenhouse.io/employer'
    assert result['synthetic'] is False
    assert result['min_experience'] is None
    assert result['skills'] == []
