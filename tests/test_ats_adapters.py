import asyncio

from careerpilot.browser.executor import SCAN, BrowserExecutor, ats_for
from careerpilot.store import Store

GREENHOUSE = 'https://job-boards.greenhouse.io/acme/jobs/4745511005'
LEVER = 'https://jobs.lever.co/acme/6ed76ce8-4156-4b60-b120-403538bd66cd'


def test_routes_supported_and_blocked_ats(tmp_path):
    assert ats_for(GREENHOUSE) == 'greenhouse'
    assert ats_for(LEVER + '/apply') == 'lever'
    assert ats_for('https://acme.wd5.myworkdayjobs.com/External/job/x') == 'workday'
    assert ats_for('https://jobs.smartrecruiters.com/Acme/123-role') == 'smartrecruiters'
    executor = BrowserExecutor(Store('sqlite:///' + str(tmp_path / 'a.db')), allowed_origins=[])
    assert executor.supports(GREENHOUSE) and executor.supports(LEVER)
    assert not executor.supports('https://jobs.smartrecruiters.com/Acme/123-role')
    assert not executor.supports('https://job-boards.greenhouse.io/acme')


LEVER_FORM = '''
<label class="application-question"><div class="application-label">Full name<span>✱</span></div>
  <div class="application-field"><input name="name" required></div></label>
<li class="application-question custom-question"><div class="application-label"><div class="text">Languages ✱</div></div>
  <label><input type="checkbox" name="cards[a][field0]" value="en" required>English</label>
  <label><input type="checkbox" name="cards[a][field0]" value="fr" required>French</label></li>
<li class="application-question custom-question"><div class="application-label"><div class="text">Authorized to work?</div></div>
  <input type="text" name="cards[b][field0]"></li>
'''

GREENHOUSE_FORM = '''
<label for="gender">Gender*</label>
<div class="select__control"><div class="select__value-container"><div class="select__single-value">Female</div>
  <div class="select__input-container"><input class="select__input" id="gender" role="combobox" aria-required="true"></div></div></div>
<input required tabindex="-1" aria-hidden="true" class="requiredInput" value="">
'''


def scan(html, ats):
    from playwright.async_api import async_playwright

    async def run():
        async with async_playwright() as p:
            browser = await p.chromium.launch()
            page = await browser.new_page()
            await page.set_content(html)
            fields = await page.evaluate(SCAN, ats)
            await browser.close()
            return fields

    return asyncio.run(run())


def test_lever_questions_label_unlabeled_and_grouped_fields():
    labels = [field['label'] for field in scan(LEVER_FORM, 'lever')]
    assert labels == ['Full name*', 'Languages * — English', 'Languages * — French', 'Authorized to work?']


def test_greenhouse_select_inputs_and_hidden_helpers():
    fields = scan(GREENHOUSE_FORM, 'greenhouse')
    assert [(f['label'], f['type'], f.get('widget'), f['value']) for f in fields] == [
        ('Gender*', 'combobox', 'select-input', 'Female')]


def test_workday_activity_mapping_and_endpoint():
    from careerpilot.pool_service import workday_activity, workday_status_endpoint

    assert workday_status_endpoint('https://acme.wd1.myworkdayjobs.com/Global/job/City/Role_R-1') == (
        'https://acme.wd1.myworkdayjobs.com/wday/cxs/acme/Global/job/City/Role_R-1')
    assert workday_status_endpoint('https://evil.example/Global/job/City/Role') is None
    assert workday_activity(200, {'canApply': True, 'posted': True}) == 'active'
    assert workday_activity(200, {'canApply': False}) == 'expired'
    assert workday_activity(404, {}) == 'expired'
    assert workday_activity(429, {}) == 'unknown'


def test_scanner_skips_robot_honeypot():
    html = ('<label for="w">Enter website. This input is for robots only, do not enter if you\'re human.</label>'
            '<input id="w" data-automation-id="beecatcher" name="website"><label for="e">Email</label><input id="e">')
    assert [f['label'] for f in scan(html, 'workday')] == ['Email']


def test_greenhouse_and_lever_feeds_build_official_india_jobs():
    import httpx
    from careerpilot import official_careers as oc

    def handler(request):
        if 'greenhouse' in request.url.host:
            return httpx.Response(200, json={'jobs': [
                {'id': 11, 'title': 'SDE Intern', 'location': {'name': 'Bengaluru'}, 'content': '&lt;p&gt;Build&lt;/p&gt;'}]})
        return httpx.Response(200, json=[
            {'text': 'Analyst', 'hostedUrl': 'https://jobs.lever.co/acme/6ed76ce8-4156-4b60-b120-403538bd66cd',
             'categories': {'location': 'Noida'}, 'descriptionPlain': 'Analyse'},
            {'text': 'Phish', 'hostedUrl': 'https://evil.example/acme/x', 'categories': {}}])

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            gh = await oc.collect_portal(client, 'Acme', 'https://job-boards.greenhouse.io/acme')
            lv = await oc.collect_portal(client, 'Acme', 'https://jobs.lever.co/acme')
            found = await oc.find_official_posting(client, gh[0], {'acme': 'https://job-boards.greenhouse.io/acme'})
        return gh, lv, found

    gh, lv, found = asyncio.run(run())
    assert [(j.url, j.location, j.description) for j in gh] == [
        ('https://job-boards.greenhouse.io/acme/jobs/11', 'Bengaluru', 'Build')]
    assert [j.url for j in lv] == ['https://jobs.lever.co/acme/6ed76ce8-4156-4b60-b120-403538bd66cd']
    assert found['status'] == 'official_posting_found'
    assert oc.INDIA.search('Bangalore, Karnataka') and not oc.INDIA.search('San Francisco')


def test_greenhouse_opens_the_embedded_form_on_greenhouse():
    from careerpilot.browser.executor import greenhouse_form_url
    assert greenhouse_form_url('https://job-boards.greenhouse.io/stripe/jobs/8031833') == (
        'https://job-boards.greenhouse.io/embed/job_app?for=stripe&token=8031833')


GREENHOUSE_RESUME = '''
<div role="group" aria-labelledby="upload-label-resume" class="file-upload">
  <div id="upload-label-resume" class="label upload-label">Resume/CV<span>*</span></div>
  <div class="file-upload__wrapper"><button type="button">Attach</button>
    <label class="visually-hidden" for="resume">Attach</label>
    <input id="resume" class="visually-hidden" type="file" accept=".pdf,.doc,.docx,.txt,.rtf"></div>
</div>
'''


def test_greenhouse_resume_upload_is_named_by_its_question():
    [field] = scan(GREENHOUSE_RESUME, 'greenhouse')
    assert (field['label'], field['type'], field['required']) == ('Resume/CV*', 'file', True)
