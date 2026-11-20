"""Actual browser UI → authenticated API → executor → controlled portal."""
import asyncio
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import pytest
from careerpilot.browser.mock_portal import portal
from careerpilot.contracts import Job, JobBatch, Match, MatchBatch
from careerpilot.store import Store
from careerpilot.job_pool import JobPool


def test_owner_can_review_and_submit_controlled_application_in_ui(tmp_path, test_account):
    pytest.importorskip('playwright.async_api')
    from playwright.async_api import async_playwright
    database='sqlite:///'+str(tmp_path/'ui.db')
    store = Store(database)
    owner, credentials = test_account(store)
    run_id = store.create_run({}, user_id=owner)
    store.set_status(run_id, 'completed')
    pool = JobPool(store)
    pool.claim_search('official-careers-v1')
    pool.finish_search('official-careers-v1', 3600)
    with socket.socket() as listener:
        listener.bind(('127.0.0.1',0));port=listener.getsockname()[1]
    api_origin=f'http://127.0.0.1:{port}'
    with portal() as (origin,handler):
        url = origin + '/application'
        job = Job(id='fixture-job', title='Engineer', company='Test Portal', location='Remote',
                  skills=[], description='Controlled browser test', source='fixture', url=url)
        match = Match(job_id=job.id, score=90, eligibility='eligible', matched_skills=[],
                      missing_skills=[], reasons=[], evidence_refs=[])
        store.put(run_id, 'jobs', JobBatch(jobs=[job]).model_dump(), 'test')
        store.put(run_id, 'matches', MatchBatch(matches=[match]).model_dump(), 'test')
        store.put(run_id, 'official-postings', {
            'fixture-job': {'status': 'official_posting_found', 'url': url},
        }, 'test')
        store.engine.dispose()
        env={**os.environ,'CP_DATABASE_URL':database,'CP_FORM_ALLOWED_ORIGINS':origin,
             'CP_FORM_TEST_MODE':'1','CP_FORM_MOCK_ORIGIN':origin,'CP_ENABLE_BROWSER_SUBMIT':'1',
             'CP_ENV':'development'}
        log=(tmp_path/'api.log').open('w')
        process=subprocess.Popen([sys.executable,'-m','uvicorn','careerpilot.api:app','--host','127.0.0.1','--port',str(port)],
                                 cwd=tmp_path,env={**env, 'PYTHONPATH': str(Path(__file__).resolve().parents[1])},stdout=log,stderr=subprocess.STDOUT)
        try:
            deadline=time.monotonic()+30
            while time.monotonic()<deadline:
                if process.poll() is not None:raise AssertionError('API startup failed')
                try:
                    with socket.create_connection(('127.0.0.1',port),timeout=.2):break
                except OSError:time.sleep(.1)
            else:raise AssertionError('API startup timed out')
            async def run():
                async with async_playwright() as pw:
                    browser=await pw.chromium.launch()
                    page=await browser.new_page()
                    try:
                        await page.goto(api_origin)
                        await page.locator('#email').fill(credentials['email'])
                        await page.locator('#password').fill(credentials['password'])
                        await page.locator('#account-submit').click()
                        await page.wait_for_url('**/workspace')
                        await page.wait_for_function('() => document.querySelector("#run-select").value !== "" && document.querySelector("#run-select").value !== "No searches yet"')
                        await page.locator('[data-tab="browser"]').click()
                        await page.locator('#browser-url').fill(origin+'/application')
                        await page.locator('#browser-open').click()
                        await page.locator('#attention').wait_for(state='visible')
                        answers = page.locator('.attention-answer-group')
                        await answers.get_by_label('Name', exact=False).fill('Alex')
                        await answers.get_by_label('Email', exact=False).fill('alex@example.test')
                        await answers.get_by_label('Country', exact=False).select_option('IN')
                        await answers.get_by_role('button', name='Submit all answers').click()
                        await page.wait_for_function('() => browserSnapshot.fields[0].value === "Alex"')
                        # Force a real rejected upload operation; the handoff must survive reload.
                        sid=await page.evaluate('browserSession')
                        rejected=await page.request.post(api_origin+'/api/browser/upload',data={
                            'run_id':run_id,'session_id':sid,'schema_hash':'stale','field_key':'f3',
                            'artifact_ref':{'id':'not-used-before-schema-check','version':1,'sha256':'0'*64}})
                        assert rejected.status==409
                        await page.reload(wait_until='networkidle')
                        failed_upload=page.locator('.attention-item').filter(has_text='Your resume upload failed')
                        await failed_upload.wait_for(state='visible')
                        await failed_upload.get_by_role('button',name='Review application').click()
                        await page.locator('[data-field="f0"]').wait_for(state='visible')
                        await page.locator('[data-field="f0"]').fill('Alex')
                        await page.locator('[data-field="f1"]').fill('alex@example.test')
                        await page.locator('[data-field="f2"]').select_option('IN')
                        from pypdf import PdfWriter
                        pdf=tmp_path/'resume.pdf';writer=PdfWriter();writer.add_blank_page(width=612,height=792);writer.write(pdf)
                        await page.locator('[data-field="f3"]').set_input_files(pdf)
                        # Upload rerenders the inspected server values; wait for its tool operation.
                        await page.wait_for_function('() => browserSnapshot && browserSnapshot.fields.some(f=>f.type==="file" && f.value.length===1)')
                        # Upload must save typed answers rather than erase them.
                        assert await page.locator('[data-field="f0"]').input_value()=='Alex'
                        assert await page.locator('[data-field="f1"]').input_value()=='alex@example.test'
                        assert await page.locator('[data-field="f2"]').input_value()=='IN'
                        await page.evaluate('refreshNotifications()')
                        assert await page.locator('.attention-item').filter(has_text='Your resume upload failed').count()==0
                        await page.wait_for_function('() => browserSnapshot.status === "ready"')
                        await page.locator('#browser-next').click()
                        await page.locator('textarea[data-field="f0"]').fill('My verified skills include Python.')
                        await page.locator('#browser-prepare').click()
                        await page.locator('#browser-review .review-summary').wait_for()
                        assert 'alex@example.test' in await page.locator('#browser-review').inner_text()
                        assert not await page.locator('#browser-review pre').is_visible()
                        await page.locator('#browser-approve').click()
                        await page.wait_for_function('() => !document.querySelector("#browser-submit").disabled')
                        await page.locator('#browser-submit').click()
                        await page.wait_for_function('() => document.querySelector("#browser-status").textContent.startsWith("Application submitted.")')
                        assert handler.submissions==1
                        await page.locator('#browser-close').click()
                    finally:await browser.close()
            asyncio.run(run())
        finally:
            process.terminate()
            try:process.wait(timeout=10)
            except subprocess.TimeoutExpired:process.kill();process.wait()
            log.close()
