"""Playwright Workday/mock adapter with read-back and exact-payload approval.

All operations are scoped to an opaque session and run. Login, CAPTCHA, unknown
widgets and missing required values produce handoffs. No generic model clicks.
"""
import asyncio
import os
from pathlib import Path
import re
import time
from urllib.parse import urlsplit
import uuid

from careerpilot.contracts import ArtifactRef
from careerpilot.policy import digest
from careerpilot.store import Conflict
from .ledger import consume_approval

SCAN = r'''() => {
 const visible = e => !!(e.getClientRects().length) && getComputedStyle(e).visibility !== 'hidden';
 return [...document.querySelectorAll('input,textarea,select,button[aria-haspopup="listbox"]')]
 .filter(e => visible(e) && (e.matches('button[aria-haspopup="listbox"]') || !['hidden','submit','button','reset'].includes(e.type))).map((e,i) => {
  const key = 'f'+i; e.setAttribute('data-careerpilot-field',key);
  const label = (e.labels && [...e.labels].map(x=>x.innerText).join(' ')) || e.getAttribute('aria-label') ||
     (e.closest('[data-automation-id^="formField"]')?.querySelector('label')?.innerText) || e.name || e.id || '';
  const type = e.tagName === 'SELECT' ? 'select' : e.tagName === 'TEXTAREA' ? 'textarea' :
     e.tagName === 'BUTTON' ? 'combobox' : e.type;
  return {key,label:label.trim(),type,group:e.name || '', required:!!e.required || e.getAttribute('aria-required') === 'true' || label.includes('*'),
    disabled:!!e.disabled, options:e.tagName==='SELECT' ? [...e.options].map(x=>({label:x.label,value:x.value})) : [],
    value:type==='password' ? '' : ['checkbox','radio'].includes(type) ? e.checked : type==='file' ? [...e.files].map(f=>f.name) :
      type==='combobox' ? e.innerText.trim() : e.value};
 });
}'''


def origin_for(url):
    parsed = urlsplit(url)
    if parsed.username or parsed.password or parsed.fragment or not parsed.hostname:
        raise ValueError('Invalid browser destination')
    if parsed.scheme != 'https' and not (parsed.scheme == 'http' and parsed.hostname in {'127.0.0.1', 'localhost'}):
        raise ValueError('HTTPS is required for employer sites')
    return f'{parsed.scheme}://{parsed.netloc}'


class BrowserExecutor:
    def __init__(self, store, allowed_origins=None, output_dir='data/browser', upload_root='data/documents', mock_origins=()):
        self.store = store
        self.allowed = set(allowed_origins if allowed_origins is not None else
                           filter(None, os.getenv('CP_FORM_ALLOWED_ORIGINS', '').split(',')))
        self.mock_origins = set(mock_origins)
        if not self.mock_origins and os.getenv('CP_FORM_TEST_MODE') == '1':
            self.mock_origins = {os.environ['CP_FORM_MOCK_ORIGIN']}
        if any(urlsplit(origin).hostname not in {'127.0.0.1','localhost'} for origin in self.mock_origins):
            raise ValueError('Mock adapters are restricted to loopback origins')
        self.output = Path(output_dir)
        self.upload_root = Path(upload_root).resolve()
        self.sessions = {}
        self.playwright = None
        self.browser = None
        self.lock = asyncio.Lock()

    async def open(self, run_id, url):
        self.store.run(run_id)
        for expired_sid, expired in list(self.sessions.items()):
            if time.time()-expired['created'] > 1800:
                await expired['context'].close()
                del self.sessions[expired_sid]
        if len(self.sessions) >= 5:
            raise Conflict('Five browser sessions are already active; close one first')
        origin = origin_for(url)
        if origin not in self.allowed:
            raise ValueError('Destination origin is not explicitly allowed')
        hostname = urlsplit(url).hostname
        if origin not in self.mock_origins and not hostname.endswith('.myworkdayjobs.com'):
            raise ValueError('Only Workday and controlled mock adapters are supported')
        from playwright.async_api import async_playwright
        if self.playwright is None:
            self.playwright = await async_playwright().start()
            self.browser = await self.playwright.chromium.launch(headless=os.getenv('CP_BROWSER_HEADED') != '1')
        session_dir = self.output / 'sessions'
        session_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        session_file = session_dir / (digest(origin) + '.json')
        options = {'storage_state': str(session_file)} if session_file.exists() else {}
        context = await self.browser.new_context(service_workers='block', accept_downloads=False, **options)
        # Employer pages cannot navigate to another origin, open popups, or escape the configured destination.
        async def guard(route):
            request = route.request
            if request.is_navigation_request() and origin_for(request.url) != origin:
                await route.abort()
            else:
                await route.continue_()
        await context.route('**/*', guard)
        await context.route_web_socket('**/*', lambda ws: ws.close())
        page = await context.new_page()
        context.on('page', lambda popup: asyncio.create_task(popup.close()) if popup != page else None)
        page.set_default_timeout(7000)
        sid = uuid.uuid4().hex
        folder = self.output / sid
        folder.mkdir(parents=True, mode=0o700)
        state = dict(run_id=run_id, origin=origin, job_url=url.split('?')[0].rstrip('/'), context=context, page=page, created=time.time(),
                     attachments={}, revision=0, snapshot=None, folder=folder, submitted=False, uncertain=False, session_file=session_file)
        self.sessions[sid] = state
        try:
            await page.goto(url, wait_until='domcontentloaded', timeout=30000)
            return {'session_id': sid, **await self.inspect(run_id, sid)}
        except Exception:
            await context.close()
            self.sessions.pop(sid, None)
            raise

    def state(self, run_id, sid):
        state = self.sessions.get(sid)
        if not state or state['run_id'] != run_id or time.time()-state['created'] > 1800:
            raise Conflict('Unknown, expired or out-of-scope browser session')
        if state['submitted'] or state['uncertain']:
            raise Conflict('Submission is terminal or uncertain; reconcile before further action')
        return state

    async def inspect(self, run_id, sid):
        state = self.state(run_id, sid)
        page = state['page']
        if origin_for(page.url) != state['origin']:
            raise Conflict('Browser left the approved origin')
        fields = await page.evaluate(SCAN)
        findings = []
        if any(f['type'] == 'password' for f in fields):
            findings.append({'code': 'login_required', 'message': 'Complete employer authentication manually; credentials are not accepted by agent tools.'})
        if await page.locator('iframe[src*="captcha"], [data-sitekey], input[name*="captcha"]').count():
            findings.append({'code': 'captcha', 'message': 'Human handoff required.'})
        for field in fields:
            if field['type'] in {'password'}:
                continue
            if not field['label']:
                findings.append({'code': 'unlabeled_field', 'field': field['key']})
            if field['type'] not in {'text','email','tel','url','number','date','textarea','select','checkbox','radio','file','combobox','search'}:
                findings.append({'code': 'unsupported_field', 'field': field['key']})
            answered_radio = field['type']=='radio' and field['group'] and any(
                f['type']=='radio' and f['group']==field['group'] and f['value'] for f in fields)
            if field['required'] and not field['disabled'] and not answered_radio and field['value'] in ('', False, []):
                findings.append({'code': 'required_answer_missing', 'field': field['key'], 'label': field['label']})
        return {'url':page.url, 'page_text':(await page.locator('body').inner_text())[:50000], 'fields':fields, 'schema_hash':digest([{k:v for k,v in f.items() if k != 'value'} for f in fields]),
                'findings':findings, 'status':'needs_input' if findings else 'ready'}

    async def fill(self, run_id, sid, schema_hash, answers):
        state = self.state(run_id, sid)
        before = await self.inspect(run_id, sid)
        if before['schema_hash'] != schema_hash:
            raise Conflict('Form changed; inspect and remap fields')
        if any(f['code'] in {'login_required','captcha','unsupported_field','unlabeled_field'} for f in before['findings']):
            return before
        by_key = {f['key']:f for f in before['fields']}
        if not set(answers) <= set(by_key):
            raise ValueError('Unknown field mapping')
        # Invalidate earlier approvals before any mutation.
        state['snapshot'] = None
        for key, value in answers.items():
            field = by_key[key]
            if field['disabled'] or field['type'] in {'file','password'}:
                raise ValueError('Field requires a dedicated operation or manual handoff')
            locator = state['page'].locator(f'[data-careerpilot-field="{key}"]')
            if field['type'] in {'checkbox','radio'}:
                if type(value) is not bool:
                    raise ValueError('Checkbox/radio answer must be boolean')
                await locator.set_checked(value)
            elif field['type'] == 'select':
                if not isinstance(value, str) or value not in {o['value'] for o in field['options']}:
                    raise ValueError('Select an exact inspected option value')
                await locator.select_option(value=value)
            elif field['type'] == 'combobox':
                await locator.click()
                option = state['page'].get_by_role('option', name=value, exact=True)
                if await option.count() != 1:
                    raise Conflict('Dropdown option is ambiguous or unavailable')
                await option.click()
            else:
                if not isinstance(value, str) or len(value) > 10000:
                    raise ValueError('Text answer must be a bounded string')
                await locator.fill(value)
            actual = (await self.inspect(run_id, sid))
            got = next((f for f in actual['fields'] if f['key']==key and f['label']==field['label']), None)
            if got is None or got['value'] != value:
                raise Conflict('Read-back did not match the intended answer')
            if actual['schema_hash'] != schema_hash:
                return {**actual, 'status':'needs_input', 'mapping_invalidated':True}
        self.store.log(run_id,'browser','fill','ok',detail={'session_id':sid,'fields':list(answers)})
        return await self.inspect(run_id, sid)

    async def upload(self, run_id, sid, schema_hash, field_key, artifact_ref):
        state = self.state(run_id, sid)
        snapshot = await self.inspect(run_id, sid)
        if snapshot['schema_hash'] != schema_hash or any(f['code'] in {'login_required','captcha'} for f in snapshot['findings']):
            raise Conflict('Inspect the current authenticated form before upload')
        field = next((f for f in snapshot['fields'] if f['key']==field_key and f['type']=='file'), None)
        if field is None:
            raise ValueError('Not an inspected upload field')
        kind, payload = self.store.resolve(run_id, ArtifactRef.model_validate(artifact_ref))
        if not kind.startswith('browser-document:'):
            raise ValueError('Expected a registered document artifact')
        path = (self.upload_root / payload['relative_path']).resolve()
        if not path.is_relative_to(self.upload_root) or path.suffix.lower() not in {'.pdf','.docx'}:
            raise ValueError('Document is outside the permitted upload root')
        import hashlib
        content = path.read_bytes()
        if len(content) > 5_000_000 or hashlib.sha256(content).hexdigest() != payload['sha256']:
            raise Conflict('Document changed or exceeds size limit')
        state['snapshot'] = None
        await state['page'].locator(f'[data-careerpilot-field="{field_key}"]').set_input_files(path)
        state['attachments'][field_key] = {'name':path.name,'sha256':payload['sha256'],'artifact_ref':artifact_ref}
        return await self.inspect(run_id, sid)

    async def start_application(self, run_id, sid):
        state = self.state(run_id, sid)
        snapshot = await self.inspect(run_id, sid)
        if any(f['code'] in {'login_required','captcha'} for f in snapshot['findings']):
            return snapshot
        page = state['page']
        for selector in ('[data-automation-id="jobPostingApplyButton"]',
                         '[data-automation-id="adventureButton"]', '[data-automation-id="applyManually"]'):
            button = page.locator(selector)
            if await button.count() == 1 and await button.is_visible():
                state['snapshot'] = None
                await button.click()
                await page.wait_for_timeout(250)
                return await self.inspect(run_id, sid)
        return {**snapshot, 'status':'needs_input','handoff':'No supported Apply control; manual inspection required'}

    async def advance(self, run_id, sid):
        state = self.state(run_id, sid)
        snapshot = await self.inspect(run_id, sid)
        if snapshot['findings']:
            return snapshot
        page = state['page']
        button = page.locator('[data-automation-id="bottom-navigation-next-button"]')
        if await button.count() != 1:
            return {**snapshot,'status':'needs_input','handoff':'No unambiguous supported Next control'}
        label = (await button.inner_text()).strip()
        if not re.fullmatch(r'Next|Save and Continue|Continue', label, re.I):
            return {**snapshot,'status':'awaiting_approval','handoff':'Final submission requires a bound user approval'}
        state['snapshot'] = None
        state.setdefault("steps", []).append(snapshot)
        await button.click()
        await page.wait_for_timeout(250)
        return await self.inspect(run_id, sid)

    async def prepare(self, run_id, sid):
        state = self.state(run_id, sid)
        snapshot = await self.inspect(run_id, sid)
        if snapshot['findings']:
            return snapshot
        # Retain every filled step in the approval payload, not only the last page.
        prior = state.get('steps', [])
        payload = {'session_id':sid,'destination':snapshot['url'],'form':snapshot,
            'steps':prior,'attachments':state['attachments'], 'created':time.time(),'status':'awaiting_approval'}
        state['revision'] += 1
        ref = self.store.put(run_id, f'browser-payload:{sid}:{state["revision"]}',payload,'browser')
        state['snapshot'] = (ref, digest(snapshot), dict(state['attachments']))
        screenshot = state['folder'] / f'review-{state["revision"]}.png'
        await state['page'].screenshot(path=str(screenshot),full_page=True)
        screenshot.chmod(0o600)
        return {'status':'awaiting_approval','payload':payload,'snapshot_ref':ref.model_dump(),'screenshot':str(screenshot)}

    async def submit(self, run_id, sid, approval_id):
        state = self.state(run_id, sid)
        if os.getenv('CP_ENABLE_BROWSER_SUBMIT') != '1':
            raise Conflict('Browser submission kill switch is enabled')
        saved = state['snapshot']
        if saved is None:
            raise Conflict('Prepare and approve the current payload first')
        ref, expected, attachments = saved
        current = await self.inspect(run_id, sid)
        if current['findings'] or digest(current) != expected or attachments != state['attachments']:
            raise Conflict('Form changed after review; previous approval is invalid')
        page = state['page']
        button = page.locator('[data-automation-id="submit-button"], [data-automation-id="bottom-navigation-next-button"]').filter(has_text=re.compile(r'^\s*Submit(?: Application)?\s*$',re.I))
        if await button.count() != 1:
            raise Conflict('No unambiguous supported submission control')
        if state['origin'] not in self.mock_origins:
            from careerpilot.pool_service import verify_workday_active
            activity = await verify_workday_active(state['job_url'])
            if activity != 'active':
                raise Conflict('Job is closed or its activity cannot be confirmed; submission blocked')
        consume_approval(self.store,run_id,approval_id,ref)
        attempt_id = uuid.uuid4().hex
        from .ledger import claim_submission
        profile = self.store.get_kind(run_id, 'profile')
        candidate = profile[0].get('email',run_id) if profile else run_id
        claim_submission(self.store,digest([candidate.casefold(),state['job_url']]),attempt_id)
        self.store.put(run_id,'browser-attempt:'+attempt_id,{'snapshot_ref':ref.model_dump(),'session_id':sid,
            'status':'started','created':time.time()},'browser',[ref.id])
        # Any failure after this point is uncertain: never retry an external click.
        state['uncertain'] = True
        try:
            await button.click()
            receipt = page.locator('[data-automation-id="thankYouMessage"]')
            await receipt.wait_for(state='visible',timeout=15000)
            text = (await receipt.inner_text()).strip()
            if not text:
                raise Conflict('Receipt is empty')
            outcome = {'status':'submitted','attempt_id':attempt_id,'receipt_text':text,'url':page.url}
            state['submitted'] = True
            state['uncertain'] = False
        except Exception as exc:
            outcome = {'status':'uncertain','attempt_id':attempt_id,'error_type':type(exc).__name__}
        self.store.put(run_id,'browser-outcome:'+attempt_id,outcome,'browser',[ref.id])
        return outcome

    async def close(self, run_id, sid):
        state = self.sessions.get(sid)
        if not state or state['run_id'] != run_id:
            raise Conflict('Unknown or out-of-scope session')
        await state['context'].storage_state(path=str(state['session_file']))
        state['session_file'].chmod(0o600)
        await state['context'].close()
        del self.sessions[sid]

    async def shutdown(self):
        for state in list(self.sessions.values()):
            await state['context'].storage_state(path=str(state['session_file']))
            state['session_file'].chmod(0o600)
            await state['context'].close()
        self.sessions.clear()
        if self.browser:
            await self.browser.close()
        if self.playwright:
            await self.playwright.stop()
