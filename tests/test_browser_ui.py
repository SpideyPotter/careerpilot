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
from careerpilot.store import Store


def test_owner_can_review_and_submit_controlled_application_in_ui(tmp_path):
    pytest.importorskip('playwright.async_api')
    from playwright.async_api import async_playwright
    database='sqlite:///'+str(tmp_path/'ui.db')
    store=Store(database);run_id=store.create_run({});store.set_status(run_id,'completed');store.engine.dispose()
    with socket.socket() as listener:
        listener.bind(('127.0.0.1',0));port=listener.getsockname()[1]
    api_origin=f'http://127.0.0.1:{port}'
    with portal() as (origin,handler):
        env={**os.environ,'CP_DATABASE_URL':database,'CP_FORM_ALLOWED_ORIGINS':origin,
             'CP_FORM_TEST_MODE':'1','CP_FORM_MOCK_ORIGIN':origin,'CP_ENABLE_BROWSER_SUBMIT':'1',
             'CP_API_TOKEN':'browser-ui-test-token','CP_ENV':'development'}
        log=(tmp_path/'api.log').open('w')
        process=subprocess.Popen([sys.executable,'-m','uvicorn','careerpilot.api:app','--host','127.0.0.1','--port',str(port)],
                                 env=env,stdout=log,stderr=subprocess.STDOUT)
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
                        await page.locator('#login-dialog').wait_for(state='visible')
                        await page.locator('#access-token').fill('browser-ui-test-token')
                        await page.locator('#login-form button').click()
                        await page.locator('#login-dialog').wait_for(state='hidden')
                        await page.wait_for_function('() => document.querySelector("#stat-runs").textContent === "1"')
                        await page.locator('[data-tab="browser"]').click()
                        await page.locator('#browser-url').fill(origin+'/application')
                        await page.locator('#browser-open').click()
                        await page.locator('[data-field="f0"]').fill('Alex')
                        await page.locator('[data-field="f1"]').fill('alex@example.test')
                        await page.locator('[data-field="f2"]').select_option('IN')
                        from pypdf import PdfWriter
                        pdf=tmp_path/'resume.pdf';writer=PdfWriter();writer.add_blank_page(width=612,height=792);writer.write(pdf)
                        await page.locator('[data-field="f3"]').set_input_files(pdf)
                        # Upload rerenders the inspected server values; wait for its tool operation.
                        await page.wait_for_function('() => browserSnapshot && browserSnapshot.fields.some(f=>f.type==="file" && f.value.length===1)')
                        # The upload redraws other controls from their actual employer-page values.
                        await page.locator('[data-field="f0"]').fill('Alex')
                        await page.locator('[data-field="f1"]').fill('alex@example.test')
                        await page.locator('[data-field="f2"]').select_option('IN')
                        await page.locator('#browser-fill').click()
                        await page.wait_for_function('() => document.querySelector("#browser-status").textContent.startsWith("ready")')
                        await page.locator('#browser-next').click()
                        await page.locator('textarea[data-field="f0"]').fill('My verified skills include Python.')
                        await page.locator('#browser-fill').click()
                        await page.wait_for_function('() => browserSnapshot.fields[0].value === "My verified skills include Python."')
                        await page.locator('#browser-prepare').click()
                        await page.locator('#browser-review pre').wait_for()
                        await page.locator('#browser-approve').click()
                        await page.wait_for_function('() => !document.querySelector("#browser-submit").disabled')
                        await page.locator('#browser-submit').click()
                        await page.wait_for_function('() => document.querySelector("#browser-status").textContent === "submitted"')
                        assert handler.submissions==1
                        await page.locator('#browser-close').click()
                    finally:await browser.close()
            asyncio.run(run())
        finally:
            process.terminate()
            try:process.wait(timeout=10)
            except subprocess.TimeoutExpired:process.kill();process.wait()
            log.close()
