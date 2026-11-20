import asyncio
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import threading
import pytest
from careerpilot.store import Store, Conflict
from careerpilot.browser.executor import BrowserExecutor
from careerpilot.browser.ledger import approve_snapshot
from careerpilot.browser.documents import register_document


@pytest.fixture
def portal():
    html=(Path(__file__).parent/'fixtures/workday_mock.html').read_bytes()
    class Handler(BaseHTTPRequestHandler):
        submissions=0
        def log_message(self,*args):pass
        def do_GET(self):
            self.send_response(200);self.send_header('Content-Type','text/html');self.end_headers();self.wfile.write(html)
        def do_POST(self):
            Handler.submissions+=1
            self.send_response(200);self.send_header('Content-Type','application/json');self.end_headers()
            self.wfile.write(b'{"receipt":"Controlled mock receipt 001"}')
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    yield f'http://127.0.0.1:{server.server_port}',Handler
    server.shutdown();server.server_close();thread.join()


def test_browser_form_approval_upload_and_submission(portal,tmp_path,monkeypatch):
    pytest.importorskip('playwright.async_api')
    origin,handler=portal
    monkeypatch.setenv('CP_ENABLE_BROWSER_SUBMIT','1')
    async def run():
        store=Store('sqlite:///'+str(tmp_path/'test.db'));rid=store.create_run({})
        docs=tmp_path/'documents';docs.mkdir();(docs/'resume.pdf').write_bytes(b'%PDF-1.4 mock resume')
        document=register_document(store,rid,'resume.pdf',root=docs)
        executor=BrowserExecutor(store,[origin],tmp_path/'browser',docs,mock_origins=[origin])
        try:
            first=await executor.open(rid,origin+'/application');sid=first['session_id']
            for script in ['app.js','browser.js','pool.js']:
                source=(Path(__file__).parents[1]/'careerpilot/static'/script).read_text()
                await executor.sessions[sid]['page'].evaluate('(source) => {new Function(source);}', source)
            assert first['status']=='needs_input'
            assert (await executor.advance(rid,sid))['status']=='needs_input'
            answers={f['key']:('Alex' if f['label'].startswith('Name') else 'alex@example.test' if f['type']=='email' else 'IN')
                     for f in first['fields'] if f['type']!='file'}
            await executor.fill(rid,sid,first['schema_hash'],answers)
            await executor.upload(rid,sid,first['schema_hash'],'f3',document.model_dump())
            second=await executor.advance(rid,sid)
            assert second['fields'][0]['label']=='Why this role? *'
            await executor.fill(rid,sid,second['schema_hash'],{'f0':'My verified skills include Python.'})
            reviewed=await executor.prepare(rid,sid)
            assert reviewed['payload']['steps'][0]['fields'][0]['value']=='Alex'
            assert reviewed['payload']['attachments']['f3']['sha256']
            with pytest.raises(Conflict):await executor.submit(rid,sid,'invented')
            from careerpilot.contracts import ArtifactRef
            approved=approve_snapshot(store,rid,ArtifactRef.model_validate(reviewed['snapshot_ref']))
            result=await executor.submit(rid,sid,approved['approval_id'])
            assert result['status']=='submitted' and handler.submissions==1
            with pytest.raises(Conflict):await executor.submit(rid,sid,approved['approval_id'])
            assert handler.submissions==1
        finally:await executor.shutdown();store.engine.dispose()
    asyncio.run(run())


def test_stale_payload_origin_scope_and_login_handoff(portal,tmp_path,monkeypatch):
    pytest.importorskip('playwright.async_api')
    origin,handler=portal
    monkeypatch.setenv('CP_ENABLE_BROWSER_SUBMIT','1')
    async def run():
        store=Store('sqlite:///'+str(tmp_path/'test.db'));rid=store.create_run({});other=store.create_run({})
        executor=BrowserExecutor(store,[origin],tmp_path/'browser',mock_origins=[origin])
        try:
            with pytest.raises(ValueError):await executor.open(rid,'https://not-allowed.test/')
            first=await executor.open(rid,origin);sid=first['session_id'];page=executor.sessions[sid]['page']
            with pytest.raises(Conflict):await executor.inspect(other,sid)
            await page.set_content('<label>Answer<input required value="truth"></label><button data-automation-id="submit-button">Submit</button>')
            prepared=await executor.prepare(rid,sid)
            from careerpilot.contracts import ArtifactRef
            approval=approve_snapshot(store,rid,ArtifactRef.model_validate(prepared['snapshot_ref']))
            await page.locator('input').fill('changed')
            with pytest.raises(Conflict):await executor.submit(rid,sid,approval['approval_id'])
            assert handler.submissions==0
            await page.set_content('<label>Password<input type="password"></label>')
            assert any(f['code']=='login_required' for f in (await executor.inspect(rid,sid))['findings'])
            assert (await executor.fill(rid,sid,(await executor.inspect(rid,sid))['schema_hash'],{}))['status']=='needs_input'
        finally:await executor.shutdown();store.engine.dispose()
    asyncio.run(run())


def test_document_paths_and_hashes_are_bound(tmp_path):
    store=Store('sqlite:///'+str(tmp_path/'test.db'));rid=store.create_run({})
    with pytest.raises(ValueError):register_document(store,rid,'../outside.pdf',tmp_path/'documents')
    store.engine.dispose()


def test_uncertain_receipt_is_not_retried(portal,tmp_path,monkeypatch):
    pytest.importorskip('playwright.async_api')
    origin,handler=portal
    monkeypatch.setenv('CP_ENABLE_BROWSER_SUBMIT','1')
    async def run():
        store=Store('sqlite:///'+str(tmp_path/'test.db'));rid=store.create_run({})
        executor=BrowserExecutor(store,[origin],tmp_path/'browser',mock_origins=[origin])
        try:
            first=await executor.open(rid,origin);sid=first['session_id'];page=executor.sessions[sid]['page']
            await page.set_content('''<button data-automation-id="submit-button" onclick="fetch('/submit',{method:'POST'}).then(()=>{document.querySelector('#receipt').style.display='block'})">Submit</button><div id="receipt" data-automation-id="thankYouMessage" style="display:none;width:10px;height:10px"></div>''')
            prepared=await executor.prepare(rid,sid)
            from careerpilot.contracts import ArtifactRef
            approval=approve_snapshot(store,rid,ArtifactRef.model_validate(prepared['snapshot_ref']))
            outcome=await executor.submit(rid,sid,approval['approval_id'])
            assert outcome['status']=='uncertain' and handler.submissions==1
            with pytest.raises(Conflict):await executor.submit(rid,sid,approval['approval_id'])
            assert handler.submissions==1
        finally:await executor.shutdown();store.engine.dispose()
    asyncio.run(run())


def test_duplicate_submission_intent_is_durable(tmp_path):
    from careerpilot.browser.ledger import claim_submission
    database='sqlite:///'+str(tmp_path/'test.db')
    first=Store(database);claim_submission(first,'same-candidate-and-job','attempt-one');first.engine.dispose()
    second=Store(database)
    with pytest.raises(Conflict):claim_submission(second,'same-candidate-and-job','attempt-two')
    second.engine.dispose()


def test_employer_validation_error_is_not_a_submission(portal,tmp_path,monkeypatch):
    pytest.importorskip('playwright.async_api')
    origin,handler=portal
    monkeypatch.setenv('CP_ENABLE_BROWSER_SUBMIT','1')
    async def run():
        from careerpilot.browser.ledger import claim_submission, intents
        store=Store('sqlite:///'+str(tmp_path/'test.db'));rid=store.create_run({})
        executor=BrowserExecutor(store,[origin],tmp_path/'browser',mock_origins=[origin])
        try:
            first=await executor.open(rid,origin);sid=first['session_id'];page=executor.sessions[sid]['page']
            await page.set_content('''<p>* indicates a required field</p><button data-automation-id="submit-button" onclick="document.querySelector('#err').style.display='block'">Submit</button><p id="err" style="display:none">Resume/CV is required.</p>''')
            prepared=await executor.prepare(rid,sid)
            from careerpilot.contracts import ArtifactRef
            approval=approve_snapshot(store,rid,ArtifactRef.model_validate(prepared['snapshot_ref']))
            outcome=await executor.submit(rid,sid,approval['approval_id'])
            assert outcome['status']=='not_submitted' and outcome['errors']==['Resume/CV is required.']
            assert handler.submissions==0
            with store.engine.connect() as connection:
                assert connection.execute(intents.select()).first() is None  # the job can be applied to again
        finally:await executor.shutdown();store.engine.dispose()
    asyncio.run(run())


def test_emailed_security_code_step_is_not_a_submission(portal,tmp_path,monkeypatch):
    pytest.importorskip('playwright.async_api')
    origin,handler=portal
    monkeypatch.setenv('CP_ENABLE_BROWSER_SUBMIT','1')
    async def run():
        store=Store('sqlite:///'+str(tmp_path/'test.db'));rid=store.create_run({})
        executor=BrowserExecutor(store,[origin],tmp_path/'browser',mock_origins=[origin])
        try:
            first=await executor.open(rid,origin);sid=first['session_id'];page=executor.sessions[sid]['page']
            await page.set_content('''<button data-automation-id="submit-button" onclick="document.querySelector('#code').style.display='block'">Submit</button><p id="code" style="display:none">A verification code was sent to person@example.test. To submit your application, enter the 8-character code to confirm you're a human.</p>''')
            prepared=await executor.prepare(rid,sid)
            from careerpilot.contracts import ArtifactRef
            approval=approve_snapshot(store,rid,ArtifactRef.model_validate(prepared['snapshot_ref']))
            outcome=await executor.submit(rid,sid,approval['approval_id'])
            assert outcome['status']=='not_submitted' and 'security code' in outcome['errors'][0]
        finally:await executor.shutdown();store.engine.dispose()
    asyncio.run(run())
