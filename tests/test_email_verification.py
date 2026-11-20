import asyncio
import base64
import time

from careerpilot.browser import email_verification as ev
from careerpilot.contracts import Job
from careerpilot.job_pool import JobPool, history
from careerpilot.policy import digest
from careerpilot.store import Store

ORIGIN = 'https://acme.wd5.myworkdayjobs.com'


def message(body, sender='Acme <acme@myworkday.com>', received=None):
    data = base64.urlsafe_b64encode(body.encode()).decode().rstrip('=')
    return {'internalDate': str(int((received or time.time()) * 1000)),
            'payload': {'headers': [{'name': 'From', 'value': sender}], 'mimeType': 'multipart/alternative',
                        'parts': [{'mimeType': 'text/html', 'body': {'data': data}}]}}


def test_extracts_same_origin_link_only():
    body = ('<a href="https://evil.example/activate/x">x</a> '
            f'<a href="{ORIGIN}/en-US/External/activate/abc123?redirect=%2F">Verify</a>')
    assert ev.extract_verification(message(body), ORIGIN, time.time() - 5) == (
        'link', f'{ORIGIN}/en-US/External/activate/abc123?redirect=%2F')
    assert ev.extract_verification(message('<a href="https://evil.example/activate/x">x</a> workday'),
                                   ORIGIN, time.time() - 5) is None


def test_extracts_code_and_ignores_old_or_foreign_messages():
    assert ev.extract_verification(message('Your Workday verification code is 482913.'),
                                   ORIGIN, time.time() - 5) == ('code', '482913')
    old = message('Your verification code is 482913', received=time.time() - 3600)
    assert ev.extract_verification(old, ORIGIN, time.time() - 5) is None
    other = message('Your verification code is 482913', sender='Other <other@myworkday.com>')
    assert ev.extract_verification(other, ORIGIN, time.time() - 5) is None


def test_find_verification_queries_gmail_after_attempt():
    calls = []

    async def gmail(store, owner, path, params=None):
        calls.append((path, params))
        if path == 'messages':
            return {'messages': [{'id': 'm1'}]}
        return message(f'{ORIGIN}/External/activate/tok workday')

    found = asyncio.run(ev.find_verification(None, 'u', ORIGIN, 1000, gmail=gmail))
    assert found == ('link', f'{ORIGIN}/External/activate/tok')
    assert calls[0][1]['q'].startswith('after:880 ')


def test_code_is_entered_on_the_employer_page(tmp_path):
    from playwright.async_api import async_playwright

    async def run():
        async with async_playwright() as p:
            browser = await p.chromium.launch()
            page = await browser.new_page()
            await page.set_content('<input autocomplete="one-time-code"><button onclick="document.body.dataset.done=1">Verify</button>')
            result = await ev.apply_verification({'page': page, 'origin': ORIGIN}, ('code', '123456'))
            assert result == 'code_entered'
            assert await page.locator('input').input_value() == '123456'
            assert await page.evaluate('document.body.dataset.done') == '1'
            assert await ev.apply_verification({'page': page, 'origin': ORIGIN},
                                               ('link', 'https://evil.example/activate/x')) == 'rejected_link'
            await browser.close()

    asyncio.run(run())


def test_pre_queue_history_continues_into_queue(tmp_path):
    store = Store('sqlite:///' + str(tmp_path / 'h.db'))
    pool = JobPool(store)
    rows = [{'job_id': 'j', 'status': 'discovered'}]
    pool.record_role_progress('u', rows)
    pool.record_role_progress('u', [{'job_id': 'j', 'status': 'discovered'}])
    pool.record_role_progress('u', [{'job_id': 'j', 'status': 'not_queued'}])
    with store.engine.connect() as connection:
        statuses = [row.status for row in connection.execute(
            history.select().where(history.c.application_id == digest(['u', 'j'])).order_by(history.c.created))]
    assert statuses == ['discovered', 'not_queued']


def test_employer_sign_in_creates_account_and_waits_for_email(tmp_path, monkeypatch):
    from careerpilot import pool_service

    from careerpilot.employer_credentials import metadata

    store = Store('sqlite:///' + str(tmp_path / 's.db'))
    metadata.create_all(store.engine)
    calls = []

    class Browser:
        state_value = {'origin': ORIGIN, 'page': None, 'job_url_original': ORIGIN + '/job/1'}

        def state(self, run_id, sid):
            return self.state_value

        async def inspect(self, run_id, sid):
            return {'findings': [{'code': 'login_required'}]}

        inspect_and_autofill = inspect

    async def sign_in(store, owner, state, *, create=False):
        calls.append(create)
        return 'verification'

    async def no_mail(store, owner, path, params=None):
        return {'messages': []}

    monkeypatch.setattr('careerpilot.browser.workday_accounts.sign_in', sign_in)
    monkeypatch.setattr(ev, 'email_connected', lambda store, owner: True)
    form, since = asyncio.run(pool_service.employer_sign_in(
        store, Browser(), 'u', 'r', 's', {}, {'auto_submit': True}, {}, gmail=no_mail, wait=0))
    assert calls == [True] and since

    # Without automatic-application consent, no employer account is created.
    calls.clear()
    form, since = asyncio.run(pool_service.employer_sign_in(
        store, Browser(), 'u', 'r', 's', {}, {'auto_submit': False}, {}, gmail=no_mail, wait=0))
    assert calls == [] and since is None
