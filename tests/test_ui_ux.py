"""Real dashboard interactions against an isolated, frozen workspace; no model calls."""
import asyncio
import os
from pathlib import Path
import socket
import subprocess
import sys
import time

import pytest

from careerpilot.contracts import Job
from careerpilot.job_pool import JobPool
from careerpilot.notifications import form_feedback
from careerpilot.store import Store


def test_jobs_profile_notifications_and_mobile_navigation(tmp_path, test_account):
    pytest.importorskip('playwright.async_api')
    from playwright.async_api import async_playwright
    database = 'sqlite:///' + str(tmp_path / 'ux.db')
    store = Store(database)
    owner, credentials = test_account(store)
    pool = JobPool(store)
    profile = dict(name='UX Candidate', email='ux@example.test', role='Engineer', skills=['Python'],
                   experience_years=0, locations=['Bengaluru'], verified=True)
    settings = dict(profile=profile, search=dict(search_term='engineer', location='Bengaluru',
        sites=['indeed', 'razorpay']), collection_enabled=True, interval_seconds=1800, prepare_applications=False)
    pool.save_workspace(settings, user_id=owner)
    pool.claim_search('official-careers-v1')
    pool.finish_search('official-careers-v1', 3600)
    pool.finish_collection(3600, user_id=owner)  # No external discovery during this UI test.
    jobs = [Job(id=str(i), title='Engineer ' + str(i), company='Company ' + str(i),
        location='Bengaluru, India', skills=[], min_experience=None, description='A frozen test listing.',
        source='official:razorpay' if i % 2 else 'official:freshworks', url='https://example.test/jobs/' + str(i), synthetic=False)
        for i in range(25)]
    pool.observe(jobs)
    run = store.create_run({'profile': profile, 'source': 'pool', 'architecture': 'sequential'}, user_id=owner)
    store.set_status(run, 'completed')
    pool.enqueue(run, '0', profile['email'])
    queued = pool.applications()[0]
    session = 'parked-fixture'
    form = {
        'url': jobs[0].url, 'schema_hash': 'fixture-schema',
        'fields': [{'key': 'f0', 'label': 'Earliest start date', 'type': 'textarea', 'value': ''}],
        'findings': [{'code': 'required_answer_missing', 'field': 'f0'}],
    }
    pool.outcome(queued['id'], 'needs_input', {'session_id': session, 'parked': True, 'form': form})
    form_feedback(store, run, session, form)
    store.engine.dispose()
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        port = listener.getsockname()[1]
    env = {**os.environ, 'CP_DATABASE_URL': database, 'CP_INFERENCE': 'fixture',
           'CP_ENV': 'development', 'CP_ENABLE_BROWSER_SUBMIT': '0'}
    with (tmp_path / 'api.log').open('w') as log:
        process = subprocess.Popen([sys.executable, '-m', 'uvicorn', 'careerpilot.api:app',
            '--host', '127.0.0.1', '--port', str(port)], cwd=tmp_path, env={**env, 'PYTHONPATH': str(Path(__file__).resolve().parents[1])}, stdout=log, stderr=subprocess.STDOUT)
        try:
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline:
                assert process.poll() is None, 'API startup failed'
                try:
                    with socket.create_connection(('127.0.0.1', port), timeout=.2):
                        break
                except OSError:
                    time.sleep(.1)
            else:
                raise AssertionError('API startup timed out')

            async def check():
                async with async_playwright() as pw:
                    browser = await pw.chromium.launch()
                    page = await browser.new_page(viewport={'width': 1440, 'height': 1000})
                    errors = []
                    page.on('pageerror', lambda error: errors.append(str(error)))
                    try:
                        await page.goto(f'http://127.0.0.1:{port}', wait_until='networkidle')
                        await page.locator('#email').fill(credentials['email'])
                        await page.locator('#password').fill(credentials['password'])
                        await page.locator('#account-submit').click()
                        await page.wait_for_url('**/workspace')
                        await page.wait_for_function("() => document.querySelector('#stat-jobs').textContent === '25'")
                        assert await page.locator('#hero-start').inner_text() == 'Browse jobs →'
                        assert not await page.locator('#attention').is_visible()
                        await page.locator('#hero-start').click()
                        assert await page.locator('.offer-card').count() == 12
                        await page.locator('#offers-more').click()
                        assert await page.locator('.offer-card').count() == 24
                        await page.locator('#offers-source').select_option('official:freshworks')
                        assert await page.locator('.offer-card').count() == 12
                        assert '13 matching jobs' in await page.locator('#offers-count').inner_text()
                        await page.locator('#offers-query').fill('no such job')
                        await page.get_by_role('button', name='Clear filters', exact=True).click()
                        assert '25 matching jobs' in await page.locator('#offers-count').inner_text()
                        await page.reload(wait_until='networkidle')
                        assert await page.locator('h1').inner_text() == 'Find jobs'
                        await page.locator('#collection-toggle').click()
                        await page.wait_for_function('() => workspaceState.payload.collection_enabled === false')
                        assert 'paused' in (await page.locator('#pool-status').inner_text()).lower()
                        await page.set_viewport_size({'width': 390, 'height': 844})
                        assert not await page.evaluate('document.documentElement.scrollWidth > innerWidth')
                        assert await page.locator('.offer-card').first.evaluate('(e)=>e.getBoundingClientRect().top') < 650
                        await page.locator('#filters-toggle').click()
                        assert await page.locator('#offers-source').is_visible()
                        await page.locator('[data-tab="applications"]').click()
                        assert await page.locator('.application-progress').get_by_text('Needs your input', exact=True).count() == 1
                        assert not await page.locator('#legacy-applications').is_visible()
                        await page.locator('#attention-toggle').click()
                        draft = page.locator('#attention-list textarea')
                        await draft.fill('January 2027')
                        await draft.blur()
                        await page.evaluate('refreshNotifications()')
                        assert await page.locator('#attention-list textarea').input_value() == 'January 2027'
                        await page.locator('[data-tab="profile"]').click()
                        await page.locator('[name="name"]').wait_for()
                        assert await page.locator('[name="name"]').input_value() == profile['name']
                        await page.locator('[name="name"]').fill('Updated candidate')
                        await page.evaluate('refreshOfferPool()')
                        assert await page.locator('[name="name"]').input_value() == 'Updated candidate'
                        assert not await page.locator('[name="verified"]').is_checked()
                        assert not await page.evaluate('document.documentElement.scrollWidth > innerWidth')
                        assert errors == []
                    finally:
                        await browser.close()
            asyncio.run(check())
        finally:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
