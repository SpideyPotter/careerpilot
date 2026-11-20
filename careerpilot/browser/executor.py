"""Playwright Workday/mock adapter with read-back and exact-payload approval.

All operations are scoped to an opaque session and run. Login, CAPTCHA, unknown
widgets and missing required values produce handoffs. No generic model clicks.
"""
import asyncio
import json
import tempfile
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
from careerpilot.notifications import application_feedback

SCAN = r'''(ats) => {
 const ashby = ats === 'ashby' || ats === true;
 const hosted = ats === 'greenhouse' || ats === 'lever';
 const visible = e => !!(e.getClientRects().length) && getComputedStyle(e).visibility !== 'hidden' &&
   !(hosted && e.getAttribute('aria-hidden') === 'true' && e.tabIndex === -1);
 const question = e => {
   const box = e.closest('.application-question, fieldset, [role="group"], .question, .field-wrapper');
   const text = box?.querySelector('.application-label, legend, .question-label, label')?.innerText || '';
   return text.replace(/\s+/g, ' ').trim();
 };
 const selector = 'input,textarea,select,button[aria-haspopup="listbox"]' +
   (ashby ? ',.ashby-application-form-input-yesno' : '');
 return [...document.querySelectorAll(selector)]
 .filter(e => e.dataset.automationId !== 'beecatcher' && !/for robots only/i.test((e.labels && e.labels[0]?.innerText) || e.getAttribute('aria-label') || ''))
 .filter(e => (!ashby || e.closest('.ashby-application-form-field-entry')) && visible(e) && (e.matches('button[aria-haspopup="listbox"]') || !['hidden','submit','button','reset'].includes(e.type))).map((e,i) => {
  const key = 'f'+i; e.setAttribute('data-careerpilot-field',key);
  if (ashby && e.matches('.ashby-application-form-input-yesno')) {
   const label = e.closest('.ashby-application-form-field-entry').querySelector('label');
   const buttons = [...e.querySelectorAll('button[data-option]')];
   return {key,label:label?.innerText.trim() || '',type:'select',widget:'ashby-yesno',
     group:'',required:!!label?.matches('[class*="_required_"],[aria-required="true"]'),
     disabled:buttons.every(button=>button.disabled),
     options:buttons.map(button=>({label:button.innerText.trim(),value:button.dataset.option})),
     value:buttons.find(button=>button.getAttribute('aria-pressed')==='true')?.dataset.option || ''};
  }
  let label = (e.labels && [...e.labels].map(x=>x.innerText).join(' ')) || e.getAttribute('aria-label') ||
     (e.closest('[data-automation-id^="formField"]')?.querySelector('label')?.innerText) || e.name || e.id || '';
  const select = hosted && e.matches('input.select__input, input[role="combobox"]');
  if (select) {
   const control = e.closest('[class*="select__control"], [class*="control"]');
   const chosen = control?.querySelector('[class*="single-value"], [class*="singleValue"]');
   return {key,label:(label || question(e)).trim(),type:'combobox',widget:'select-input',group:e.name || '',
     required:!!e.required || e.getAttribute('aria-required') === 'true' || label.includes('*'),
     disabled:!!e.disabled, options:[], value:chosen?.innerText.trim() || ''};
  }
  if (hosted) {
   const asked = question(e);
   if (!label.trim() || label.trim() === e.name) label = asked;
   if (e.type === 'file') {
    // Greenhouse labels the hidden file input "Attach"; the question ("Resume/CV*") names its group.
    const group = e.closest('[role="group"][aria-labelledby]');
    const heading = group && document.getElementById(group.getAttribute('aria-labelledby'))?.innerText.trim();
    if (heading) label = heading;
   }
   else if (['checkbox','radio'].includes(e.type) && asked && !asked.startsWith(label.trim())) label = asked + ' — ' + label.trim();
   label = label.replace(/✱/g, '*').replace(/\s+/g, ' ').trim();
  }
  const credential = e.matches('input[type=password],input[name*="password" i],input[autocomplete$="password"]');
  const type = credential ? 'password' : e.tagName === 'SELECT' ? 'select' : e.tagName === 'TEXTAREA' ? 'textarea' :
     e.tagName === 'BUTTON' ? 'combobox' : e.type;
  return {key,label:label.trim(),type,group:e.name || '', required:!!e.required || e.getAttribute('aria-required') === 'true' || label.includes('*'),
    disabled:!!e.disabled, options:e.tagName==='SELECT' ? [...e.options].map(x=>({label:x.label,value:x.value})) : [],
    value:type==='password' ? '' : ['checkbox','radio'].includes(type) ? e.checked : type==='file' ? [...e.files].map(f=>f.name) :
      type==='combobox' ? e.innerText.trim() : e.value};
 });
}'''


ASHBY_HOST = 'jobs.ashbyhq.com'
ASHBY_POSTING = re.compile(
    r'/([A-Za-z0-9_-]+)/([0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})/?', re.I,
)


def ashby_posting(url):
    parsed = urlsplit(url)
    if parsed.hostname != ASHBY_HOST:
        return None
    return ASHBY_POSTING.fullmatch(parsed.path)


GREENHOUSE_HOSTS = {'job-boards.greenhouse.io', 'boards.greenhouse.io'}
GREENHOUSE_POSTING = re.compile(r'/([A-Za-z0-9_-]+)/jobs/(\d+)/?')
LEVER_HOST = 'jobs.lever.co'
LEVER_POSTING = re.compile(r'/([A-Za-z0-9_.-]+)/([0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})(?:/apply)?/?', re.I)
SMARTRECRUITERS_HOST = 'jobs.smartrecruiters.com'


def greenhouse_posting(url):
    parsed = urlsplit(url)
    return GREENHOUSE_POSTING.fullmatch(parsed.path) if parsed.hostname in GREENHOUSE_HOSTS else None


def greenhouse_form_url(url):
    """Greenhouse's own application form. Boards with a custom careers site redirect the
    posting page to the employer's domain, but the embedded form stays on Greenhouse."""
    board, job_id = greenhouse_posting(url).groups()
    # Same host as the posting, so the session stays on its approved origin.
    return f'https://{urlsplit(url).hostname}/embed/job_app?for={board}&token={job_id}'


def lever_posting(url):
    parsed = urlsplit(url)
    return LEVER_POSTING.fullmatch(parsed.path) if parsed.hostname == LEVER_HOST else None


def ats_for(url):
    """Name the applicant-tracking system whose adapter handles this posting URL."""
    host = urlsplit(url).hostname or ''
    if host.endswith('.myworkdayjobs.com'):
        return 'workday'
    if ashby_posting(url):
        return 'ashby'
    if greenhouse_posting(url):
        return 'greenhouse'
    if lever_posting(url):
        return 'lever'
    if host == SMARTRECRUITERS_HOST:
        return 'smartrecruiters'
    return None


# Hosts that refuse automated browsers before showing a form. CareerPilot does
# not try to evade these checks; the user applies from the job link instead.
BLOCKED_ATS = {'smartrecruiters': 'SmartRecruiters blocks automated browsers before the form loads. Apply from the job link.'}
# Inline client-side validation messages, e.g. "Resume/CV is required." on Greenhouse.
VALIDATION_ERROR = re.compile(r'(?m)^\s*([^\n]{1,80}? is required\.?)\s*$')
# Greenhouse holds the application until an emailed code is entered ("confirm you're a human").
SECURITY_CODE = re.compile(r'verification code was sent to .{3,120}?to submit your application', re.I | re.S)
RECEIPTS = {
    'ashby': r'^Application submitted(?: successfully)?[.!]?$',
    'greenhouse': r'thank you for (?:applying|your application)|application (?:has been )?(?:submitted|received)',
    'lever': r'application submitted|thank you for (?:applying|your application)|application (?:has been )?received',
}


def origin_for(url):
    parsed = urlsplit(url)
    if parsed.username or parsed.password or parsed.fragment or not parsed.hostname:
        raise ValueError('Invalid browser destination')
    if parsed.scheme != 'https' and not (parsed.scheme == 'http' and parsed.hostname in {'127.0.0.1', 'localhost'}):
        raise ValueError('HTTPS is required for employer sites')
    return f'{parsed.scheme}://{parsed.netloc}'


WORKDAY_NEXT = re.compile(r'^(?:Next|Continue|Save\s*(?:and|&)\s*Continue)\b[\s›»→]*$', re.I)
WORKDAY_APPLICATION_FIELDS = {
    'legalName--firstName', 'legalName--lastName', 'phoneNumber', 'addressLine1',
}


class PhoneCountryMismatch(Conflict):
    """The employer did not offer the saved dialing code for the selected country."""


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

    def supports(self, url):
        try:
            origin = origin_for(url)
            parsed = urlsplit(url)
            if origin in self.mock_origins:
                return origin in self.allowed
            return (
                parsed.scheme == 'https' and parsed.port in {None, 443}
                and ats_for(url) in {'workday', 'ashby', 'greenhouse', 'lever'}
                and (not self.allowed or origin in self.allowed)
            )
        except ValueError:
            return False

    @application_feedback
    async def open(self, run_id, url):
        self.store.run(run_id)
        for expired_sid, expired in list(self.sessions.items()):
            if expired['page'].is_closed() or time.time() - expired.get('last_activity', expired['created']) > 1800:
                await self.close(expired['run_id'], expired_sid)
        if len(self.sessions) >= 5:
            waiting = [(key, value) for key, value in self.sessions.items() if value.get('parked')]
            if waiting:
                old_sid, old = min(waiting, key=lambda item: item[1].get('last_activity', item[1]['created']))
                await self.close(old['run_id'], old_sid)
            else:
                raise Conflict('Five browser sessions are already active; close one first')
        origin = origin_for(url)
        if not self.supports(url):
            raise ValueError('This employer form is outside the supported browser scope')
        if origin not in self.mock_origins:
            from careerpilot.application_workflow import get_application_job, require_application_eligibility
            job = get_application_job(self.store, run_id, url=url)
            require_application_eligibility(self.store, run_id, job)
        from playwright.async_api import async_playwright
        if self.playwright is None:
            self.playwright = await async_playwright().start()
            self.browser = await self.playwright.chromium.launch(headless=os.getenv('CP_BROWSER_HEADED') != '1')
        session_dir = self.output / 'sessions'
        session_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        session_file = session_dir / (digest([self.store.owner_of(run_id) or run_id, origin]) + '.json')
        options = {'storage_state': str(session_file)} if session_file.exists() else {}
        context = await self.browser.new_context(service_workers='block', accept_downloads=False, **options)
        # Employer pages cannot navigate to another origin, open popups, or escape the configured destination.
        async def guard(route):
            request = route.request
            # Only top-level navigation is confined; embedded frames (e.g. an
            # employer's CAPTCHA widget) cannot move the application page.
            if (request.is_navigation_request() and request.frame.parent_frame is None
                    and origin_for(request.url) != origin):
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
        ats = ats_for(url) or 'workday'
        state = dict(run_id=run_id, origin=origin, ats=ats, ashby=ats == 'ashby', job_url=url.split('?')[0].rstrip('/'), job_url_original=url, context=context, page=page, created=time.time(),
                     attachments={}, revision=0, snapshot=None, folder=folder, submitted=False, uncertain=False, session_file=session_file)
        self.sessions[sid] = state
        try:
            path = urlsplit(url).path.rstrip('/')
            destination = (urlsplit(url)._replace(path=path + '/application', query='').geturl() if ats == 'ashby' else
                           urlsplit(url)._replace(path=path + '/apply').geturl() if ats == 'lever' and not path.endswith('/apply') else
                           greenhouse_form_url(url) if ats == 'greenhouse' else url)
            await page.goto(destination, wait_until='domcontentloaded', timeout=30000)
            ready = {'ashby': '.ashby-application-form-field-entry',
                     'greenhouse': '#application-form input, form#application_form input, #first_name',
                     'lever': '.application-form input, form input[name="name"]'}.get(ats)
            if ready:
                from playwright.async_api import TimeoutError as BrowserTimeout
                try:
                    await page.locator(ready).first.wait_for(timeout=12000)
                except BrowserTimeout:
                    pass
            return {'session_id': sid, **await self.inspect_and_autofill(run_id, sid)}
        except Exception:
            await context.close()
            self.sessions.pop(sid, None)
            raise

    def has_active_session(self, run_id, sid):
        state = self.sessions.get(sid)
        return bool(state and state['run_id'] == run_id and not state['page'].is_closed()
                    and time.time() - state.get('last_activity', state['created']) <= 1800)

    def state(self, run_id, sid):
        if not self.has_active_session(run_id, sid):
            raise Conflict('Unknown, expired or out-of-scope browser session')
        state = self.sessions[sid]
        if state['submitted'] or state['uncertain']:
            raise Conflict('Submission is terminal or uncertain; reconcile before further action')
        state['last_activity'] = time.time()
        return state

    def submit_control(self, state):
        selector = {
            'ashby': 'button.ashby-application-form-submit-button:visible',
            'greenhouse': 'button[type="submit"]:visible',
            'lever': 'button#btn-submit:visible, button[data-qa="btn-submit"]:visible, button[type="submit"]:visible',
        }.get(state.get('ats'), '[data-automation-id="submit-button"], [data-automation-id="bottom-navigation-next-button"]')
        return state['page'].locator(selector).filter(has_text=re.compile(r'^\s*Submit(?: (?:your )?Application)?\s*$', re.I))

    @application_feedback
    async def inspect(self, run_id, sid):
        state = self.state(run_id, sid)
        page = state['page']
        if origin_for(page.url) != state['origin']:
            raise Conflict('Browser left the approved origin')
        fields = await page.evaluate(SCAN, state.get('ats', 'ashby' if state['ashby'] else 'workday'))
        findings = []
        workday_path = not state['ashby'] and '/apply/' in urlsplit(page.url).path
        workday_application = workday_path and any(
            field['group'] in WORKDAY_APPLICATION_FIELDS for field in fields)
        workday_login = (workday_path and not workday_application
                         and await page.get_by_role('heading', name=re.compile(r'^(Sign In|Create Account|Verify (?:your )?Email(?: Address)?|Check your email|Enter (?:the |your )?(?:verification |security )?code|Multi-Factor Authentication)$', re.I)).count() > 0)
        if workday_login or any(f['type'] == 'password' for f in fields):
            findings.append({'code': 'login_required', 'message': 'Complete employer authentication manually; credentials are not accepted by agent tools.'})
        captcha = 'iframe[title*="challenge" i]:visible, [data-sitekey]:visible, input[name*="captcha"]:visible'
        if await page.locator(captcha).count():
            findings.append({'code': 'captcha', 'message': 'Human handoff required.'})
        for field in fields:
            if field['type'] in {'password'}:
                continue
            if not field['label']:
                findings.append({'code': 'unlabeled_field', 'field': field['key']})
            if field['type'] not in {'text','email','tel','url','number','date','textarea','select','checkbox','radio','file','combobox','search'}:
                findings.append({'code': 'unsupported_field', 'field': field['key']})
            siblings = [f for f in fields if f['type'] == field['type'] and field['group'] and f['group'] == field['group']]
            answered_radio = field['type'] in {'radio', 'checkbox'} and len(siblings) > (field['type'] == 'checkbox') and (
                any(f['value'] for f in siblings) or siblings[0]['key'] != field['key'])
            if field['required'] and not field['disabled'] and not answered_radio and field['value'] in ('', False, []):
                findings.append({'code': 'required_answer_missing', 'field': field['key'], 'label': field['label']})
        next_buttons = page.locator('[data-automation-id="bottom-navigation-next-button"]:visible')
        next_label = (await next_buttons.inner_text()).strip() if await next_buttons.count() == 1 else ''
        submit_buttons = self.submit_control(state)
        result = {'url':page.url, 'page_text':(await page.locator('body').inner_text())[:50000], 'fields':fields,
                'can_advance':bool(WORKDAY_NEXT.fullmatch(next_label)),
                'application_open':bool(workday_application),
                'can_submit':bool(fields) and await submit_buttons.count()==1, 'schema_hash':digest([{k:v for k,v in f.items() if k != 'value'} for f in fields]),
                'findings':findings, 'status':'needs_input' if findings else 'ready'}
        if state['origin'].endswith('.myworkdayjobs.com'):
            if any(finding['code'] in {'login_required', 'captcha'} for finding in findings):
                state['authenticated'] = False
            elif workday_path and (workday_application or result['can_advance'] or result['can_submit']):
                state['authenticated'] = True
        return result

    @application_feedback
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
            phone_code = (not state['ashby'] and field['label'].rstrip('*').strip().casefold() == 'country phone code'
                          and await locator.get_attribute('data-uxi-widget-type') == 'selectinput')
            if phone_code:
                if not isinstance(value, str) or not re.fullmatch(r'\+?\d{1,4}', value.strip()):
                    raise ValueError('Use the dialing code with an optional plus sign')
                code = value.strip().lstrip('+')
                control_id = await locator.get_attribute('data-uxi-multiselect-id')
                if not control_id or not re.fullmatch(r'[0-9a-f-]+', control_id, re.I):
                    raise PhoneCountryMismatch('Workday phone-code choices are unavailable')
                await locator.focus()
                await locator.fill(code)
                option = state['page'].locator(
                    f'[data-uxi-widget-type="selectinputlistitem"][data-uxi-multiselect-id="{control_id}"]:visible'
                ).filter(has_text=re.compile(r'\(\+' + re.escape(code) + r'\)\s*$'))
                from playwright.async_api import TimeoutError as BrowserTimeout
                try:
                    await option.wait_for(timeout=3500)
                except BrowserTimeout:
                    raise PhoneCountryMismatch('Workday does not offer the saved dialing code for this country') from None
                await option.click()
            elif field['type'] in {'checkbox','radio'}:
                if type(value) is not bool:
                    raise ValueError('Checkbox/radio answer must be boolean')
                await locator.set_checked(value)
            elif field['type'] == 'select':
                if not isinstance(value, str) or value not in {o['value'] for o in field['options']}:
                    raise ValueError('Select an exact inspected option value')
                if field.get('widget') == 'ashby-yesno':
                    await locator.locator(f'button[data-option="{value}"]').click()
                else:
                    await locator.select_option(value=value)
            elif field.get('widget') == 'select-input':
                if not isinstance(value, str) or not value.strip() or len(value) > 200:
                    raise ValueError('Dropdown answer must be a short string')
                await locator.click()
                await locator.fill('')
                # Type like a person: searchable dropdowns (school, city) query a server per keystroke.
                await locator.press_sequentially(value, delay=40)
                options = state['page'].get_by_role('option')
                texts = []
                for _ in range(10):  # remote option lists can take a few seconds to load
                    await state['page'].wait_for_timeout(400)
                    texts = [text.strip() for text in await options.all_inner_texts()]
                    if texts and not any(text.casefold() in {'loading...', 'searching...'} for text in texts):
                        break
                wanted = value.strip().casefold()
                exact = [i for i, text in enumerate(texts) if text.casefold() == wanted]
                prefix = [i for i, text in enumerate(texts) if text.casefold().startswith(wanted)]
                choice = exact or (prefix if len(prefix) == 1 else [])
                if len(choice) != 1:
                    await locator.press('Escape')
                    raise Conflict('Dropdown option is ambiguous or unavailable')
                await options.nth(choice[0]).click()
                value = texts[choice[0]]
            elif field['type'] == 'combobox':
                await locator.click()
                option = state['page'].get_by_role('option', name=value, exact=True)
                if await option.count() == 0 and not state['ashby']:
                    option = state['page'].locator('[data-automation-id="promptOption"]:visible, [data-automation-id="menuItem"]:visible').filter(
                        has_text=re.compile(r'^\s*' + re.escape(value) + r'\s*$'))
                if await option.count() != 1:
                    raise Conflict('Dropdown option is ambiguous or unavailable')
                await option.click()
            else:
                if not isinstance(value, str) or len(value) > 10000:
                    raise ValueError('Text answer must be a bounded string')
                await locator.fill(value)
            actual = (await self.inspect(run_id, sid))
            got = next((f for f in actual['fields'] if f['key']==key and f['label']==field['label']), None)
            if phone_code:
                selected = state['page'].locator('[data-automation-id="formField-countryPhoneCode"]')
                readback = (await selected.inner_text()).strip()
                if not re.search(r'\(\+' + re.escape(code) + r'\)', readback) and not (
                        got and re.search(r'(?<!\d)\+?' + re.escape(code) + r'(?!\d)', str(got['value']))):
                    raise PhoneCountryMismatch('Workday did not keep the dialing code selection')
            elif field.get('widget') == 'select-input':
                if got is None or not got['value'] or got['value'].casefold() not in value.casefold():
                    raise Conflict('Read-back did not match the intended answer')
            elif got is None or got['value'] != value:
                raise Conflict('Read-back did not match the intended answer')
            if actual['schema_hash'] != schema_hash:
                return {**actual, 'status':'needs_input', 'mapping_invalidated':True}
        self.store.log(run_id,'browser','fill','ok',detail={'session_id':sid,'fields':list(answers)})
        return await self.inspect(run_id, sid)

    @application_feedback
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

    async def inspect_and_autofill(self, run_id, sid):
        from careerpilot.application_workflow import autofill_application_fields

        form = await self.inspect(run_id, sid)
        return await autofill_application_fields(self.store, self, run_id, sid, form)

    @application_feedback
    async def start_application(self, run_id, sid):
        from playwright.async_api import TimeoutError as BrowserTimeout

        state = self.state(run_id, sid)
        page = state['page']
        snapshot = await self.inspect(run_id, sid)
        if state.get('ats', 'ashby' if state['ashby'] else 'workday') != 'workday':
            if snapshot['fields'] and snapshot['can_submit']:
                return await self.inspect_and_autofill(run_id, sid)
            name = state.get('ats', 'ashby').capitalize()
            return {**snapshot, 'status': 'needs_input', 'handoff': f'{name} application form could not be verified'}

        apply = page.locator('[data-automation-id="jobPostingApplyButton"], [data-automation-id="adventureButton"]')
        manual = page.get_by_role('button', name='Apply Manually', exact=True)
        application_screen = page.locator(
            '[data-automation-id="bottom-navigation-next-button"]:visible, input[type=password]:visible',
        ).or_(page.get_by_role('heading', name=re.compile(r'^(Sign In|Create Account|Verify (?:your )?Email(?: Address)?|Check your email|Enter (?:the |your )?(?:verification |security )?code|Multi-Factor Authentication)$', re.I)))
        try:
            await apply.or_(manual).or_(application_screen).first.wait_for(timeout=12000)
            snapshot = await self.inspect(run_id, sid)
            if any(f['code'] in {'login_required', 'captcha'} for f in snapshot['findings']):
                return snapshot
            if await apply.count() == 1 and await apply.is_visible() and not await manual.count():
                state['snapshot'] = None
                await apply.click()
                await manual.or_(application_screen).first.wait_for(timeout=12000)
            if await manual.count() == 1 and await manual.is_visible():
                state['snapshot'] = None
                await manual.click()
                await application_screen.first.wait_for(timeout=18000)
        except BrowserTimeout:
            pass
        snapshot = await self.inspect_and_autofill(run_id, sid)
        if snapshot.get('application_open') or snapshot['can_advance'] or snapshot['can_submit'] or any(
                f['code'] in {'login_required', 'captcha'} for f in snapshot['findings']):
            return snapshot
        return {**snapshot, 'status': 'needs_input', 'handoff': 'The employer application needs manual inspection'}

    @application_feedback
    async def advance(self, run_id, sid):
        state = self.state(run_id, sid)
        snapshot = await self.inspect(run_id, sid)
        if snapshot['findings']:
            return snapshot
        page = state['page']
        button = page.locator('[data-automation-id="bottom-navigation-next-button"]:visible')
        if await button.count() != 1:
            return {**snapshot,'status':'needs_input','handoff':'No unambiguous supported Next control'}
        label = (await button.inner_text()).strip()
        if not WORKDAY_NEXT.fullmatch(label):
            return {**snapshot,'status':'awaiting_approval','handoff':'Final submission requires a bound user approval'}
        state['snapshot'] = None
        state.setdefault("steps", []).append(snapshot)
        await button.click()
        await page.wait_for_timeout(250)
        return await self.inspect_and_autofill(run_id, sid)

    @application_feedback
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

    @application_feedback
    async def submit(self, run_id, sid, approval_id, *, automatic=False):
        state = self.state(run_id, sid)
        if not automatic and os.getenv('CP_ENABLE_BROWSER_SUBMIT') != '1':
            raise Conflict('Browser submission kill switch is enabled')
        saved = state['snapshot']
        if saved is None:
            raise Conflict('Prepare and approve the current payload first')
        ref, expected, attachments = saved
        current = await self.inspect(run_id, sid)
        if current['findings'] or digest(current) != expected or attachments != state['attachments']:
            raise Conflict('Form changed after review; previous approval is invalid')
        page = state['page']
        button = self.submit_control(state)
        if await button.count() != 1:
            raise Conflict('No unambiguous supported submission control')
        job = None
        if state['origin'] not in self.mock_origins:
            from careerpilot.application_workflow import get_application_job
            from careerpilot.pool_service import verify_posting_active

            job = get_application_job(self.store, run_id, url=state['job_url_original'])
            activity = await verify_posting_active(state['job_url'])
            if activity == 'unknown' and state.get('ats') == 'workday':
                activity = await self.workday_activity(state['job_url'])
            if activity != 'active':
                raise Conflict('Job is closed or its activity cannot be confirmed; submission blocked')
        if automatic:
            from careerpilot.application_workflow import application_eligibility, automatically_selected, get_application_job
            from careerpilot.contracts import Profile
            from careerpilot.job_pool import JobPool

            owner = self.store.owner_of(run_id)
            current_settings = JobPool(self.store).settings(owner) if owner else None
            settings = current_settings['payload'] if current_settings else {}
            assessed_profile = self.store.get_kind(run_id, 'profile')[0]
            job = get_application_job(self.store, run_id, url=state['job_url_original'])
            match, _, _ = application_eligibility(self.store, run_id, job)
            if (not settings.get('auto_submit') or not settings.get('collection_enabled')
                    or settings.get('profile') != assessed_profile
                    or not automatically_selected(self.store, run_id, job, match, Profile.model_validate(assessed_profile))):
                raise Conflict('Automatic application authorization or fit has changed')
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
            clicked_at = time.time()
            await button.click()
            if state.get('ats') == 'greenhouse' and job is not None:
                await self.enter_security_code(state, run_id, job, clicked_at)
            pattern = RECEIPTS.get(state.get('ats', 'ashby' if state['ashby'] else 'workday'))
            receipt = (page.get_by_text(re.compile(pattern, re.I)).first
                       if pattern else page.locator('[data-automation-id="thankYouMessage"]'))
            await receipt.wait_for(state='visible',timeout=15000)
            text = (await receipt.inner_text()).strip()
            if not text:
                raise Conflict('Receipt is empty')
            outcome = {'status':'submitted','attempt_id':attempt_id,'receipt_text':text,'url':page.url,
                       'submitted_at':time.time()}
            state['submitted'] = True
            state['uncertain'] = False
        except Exception as exc:
            outcome = {'status':'uncertain','attempt_id':attempt_id,'error_type':type(exc).__name__}
            try:
                # Keep what the employer page showed after the click, so a missing receipt can be
                # told apart from a validation error, spam check or a different confirmation wording.
                outcome['url'] = page.url
                body = (await page.locator('body').inner_text(timeout=3000)).strip()
                outcome['page_text'] = body[:2000]
                errors = sorted(set(VALIDATION_ERROR.findall(body)))
                if SECURITY_CODE.search(body) and await button.is_visible():
                    errors = ['The employer emailed a security code that must be entered to submit']
                if errors and await button.is_visible():
                    # The employer's own form validation stopped the submission before anything was
                    # sent: the form is still on screen and names the missing answers.
                    from .ledger import release_submission
                    release_submission(self.store, attempt_id)
                    outcome.update(status='not_submitted', reason='employer_validation', errors=errors[:10])
                    state['uncertain'] = False
            except Exception:
                pass
        self.store.put(run_id,'browser-outcome:'+attempt_id,outcome,'browser',[ref.id])
        if job and not automatic:
            from careerpilot.job_pool import JobPool

            JobPool(self.store).record_manual_submission(run_id, job.id, outcome)
        return outcome

    async def enter_security_code(self, state, run_id, job, since):
        """Finish Greenhouse's emailed-code step for the same, already approved submission.

        The code is read only from the owner's connected mailbox, only from Greenhouse,
        only for this employer and only if it arrived after this click.
        """
        page = state['page']
        prompt = page.get_by_text(re.compile(r'verification code was sent to', re.I)).first
        try:
            await prompt.wait_for(state='visible', timeout=8000)
        except Exception:
            return False  # no code step: the receipt check decides the outcome
        from .email_verification import email_connected, wait_for_greenhouse_code

        owner = self.store.owner_of(run_id)
        if not owner or not email_connected(self.store, owner):
            return False
        code = await wait_for_greenhouse_code(self.store, owner, since, job.company)
        self.store.log(run_id, 'browser', 'security_code', 'found' if code else 'missing',
                       detail={'company': job.company})
        if not code:
            return False
        boxes = page.locator('input[id^="security-input"]:visible')
        count = await boxes.count()
        if count == len(code):
            for index, char in enumerate(code):
                await boxes.nth(index).fill(char)
        elif count == 1:
            await boxes.first.fill(code)
        else:
            field = page.get_by_label(re.compile(r'security code', re.I))
            if await field.count() < 1:
                return False
            await field.first.click()
            await page.keyboard.type(code, delay=40)
        await self.submit_control(state).click()
        return True

    async def workday_activity(self, url):
        """Check a Workday posting's status in the same Chromium browser that applies.

        Workday rate-limits Python HTTP clients (HTTP 429) but serves this
        read-only endpoint to the browser. The request runs in a fresh,
        cookie-less context confined to the posting's origin.
        """
        from careerpilot.pool_service import workday_activity, workday_status_endpoint

        endpoint = workday_status_endpoint(url)
        if not endpoint:
            return 'unknown'
        from playwright.async_api import async_playwright
        if self.playwright is None:
            self.playwright = await async_playwright().start()
            self.browser = await self.playwright.chromium.launch(headless=os.getenv('CP_BROWSER_HEADED') != '1')
        context = await self.browser.new_context(service_workers='block', accept_downloads=False)
        try:
            page = await context.new_page()
            response = await page.goto(endpoint, wait_until='domcontentloaded', timeout=20000)
            if response is None or origin_for(page.url) != origin_for(url):
                return 'unknown'
            try:
                info = json.loads(await page.locator('body').inner_text()).get('jobPostingInfo', {})
            except (ValueError, AttributeError):
                info = {}
            return workday_activity(response.status, info)
        except Exception:
            return 'unknown'
        finally:
            await context.close()

    async def save_session(self, run_id, sid):
        state = self.sessions.get(sid)
        if not state or state['run_id'] != run_id:
            raise Conflict('Unknown or out-of-scope session')
        if state['origin'].endswith('.myworkdayjobs.com') and not state.get('authenticated'):
            return
        if state['page'].is_closed():
            return
        target = state['session_file']
        contents = await state['context'].storage_state(indexed_db=True)
        with tempfile.NamedTemporaryFile(dir=target.parent, mode='w', delete=False) as file:
            json.dump(contents, file)
        Path(file.name).replace(target)

    async def close(self, run_id, sid):
        state = self.sessions.get(sid)
        if not state or state['run_id'] != run_id:
            raise Conflict('Unknown or out-of-scope session')
        try:
            await self.save_session(run_id, sid)
        finally:
            await state['context'].close()
            self.sessions.pop(sid, None)

    async def shutdown(self):
        for sid, state in list(self.sessions.items()):
            await self.close(state['run_id'], sid)
        if self.browser:
            await self.browser.close()
        if self.playwright:
            await self.playwright.stop()
