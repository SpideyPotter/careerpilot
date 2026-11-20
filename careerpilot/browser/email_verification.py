"""Find employer verification links/codes in the owner's Gmail and apply them.

Only messages received after the sign-in attempt, from the employer's Workday
tenant, are considered. Links are accepted only on the browser session's own
origin, so a mailbox message can never redirect the agent elsewhere.
"""
import asyncio
import base64
import html
import re
import time
from urllib.parse import urlsplit

from sqlalchemy import select

LINK = re.compile(r'https://[^\s"\'<>()]+', re.I)
CODE = re.compile(r'(?:code|passcode|one[- ]time|otp|pin)\D{0,40}?\b(\d{6,8})\b|\b(\d{6,8})\b\D{0,40}?(?:is your|verification|code)', re.I)
VERIFY_PATH = re.compile(r'/(?:activate|verify|verification|confirm|passwordreset)[^?#]*', re.I)


def tenant(origin):
    return urlsplit(origin).hostname.split('.')[0].casefold()


def _decode(data):
    return base64.urlsafe_b64decode(data + '=' * (-len(data) % 4)).decode('utf-8', 'replace')


def message_text(message):
    parts, texts = [message.get('payload', {})], []
    while parts:
        part = parts.pop()
        parts.extend(part.get('parts', []))
        data = part.get('body', {}).get('data')
        if data and part.get('mimeType', '').startswith('text/'):
            texts.append(_decode(data))
    return html.unescape('\n'.join(texts))


def headers(message):
    return {item['name'].casefold(): item['value'] for item in message.get('payload', {}).get('headers', [])}


def extract_verification(message, origin, since):
    """Return ('link', url) or ('code', digits) for a matching employer message, else None."""
    if int(message.get('internalDate', 0)) / 1000 < since - 60:
        return None
    sender = headers(message).get('from', '').casefold()
    text = message_text(message)
    name = tenant(origin)
    if name not in sender and name not in text.casefold() and urlsplit(origin).hostname not in text:
        return None
    if 'workday' not in sender and 'workday' not in text.casefold():
        return None
    for raw in LINK.findall(text):
        url = raw.rstrip('.,;')
        parsed = urlsplit(url)
        if f'{parsed.scheme}://{parsed.netloc}'.casefold() == origin.casefold() and VERIFY_PATH.search(parsed.path):
            return 'link', url
    plain = re.sub(r'<[^>]+>', ' ', text)
    match = CODE.search(plain)
    if match:
        return 'code', match.group(1) or match.group(2)
    return None


def email_connected(store, owner):
    from careerpilot.email_connection import connections, metadata

    metadata.create_all(store.engine)
    with store.engine.connect() as connection:
        return connection.execute(select(connections.c.owner).where(
            connections.c.owner == owner)).scalar_one_or_none() is not None


async def find_verification(store, owner, origin, since, *, gmail=None):
    if gmail is None:
        from careerpilot.email_connection import gmail_get as gmail
    after = int(since) - 120
    listing = await gmail(store, owner, 'messages', {
        'q': f'after:{after} (workday OR verify OR verification OR code)', 'maxResults': 10,
    })
    for item in listing.get('messages', []):
        message = await gmail(store, owner, f'messages/{item["id"]}', {'format': 'full'})
        found = extract_verification(message, origin, since)
        if found:
            return found
    return None


async def wait_for_verification(store, owner, origin, since, *, timeout=45, interval=8, gmail=None):
    deadline = time.time() + timeout
    while True:
        found = await find_verification(store, owner, origin, since, gmail=gmail)
        if found or time.time() >= deadline:
            return found
        await asyncio.sleep(interval)


async def apply_verification(state, found):
    """Open a same-origin verification link or enter a code on the current page."""
    page = state['page']
    kind, value = found
    if kind == 'link':
        parsed = urlsplit(value)
        if f'{parsed.scheme}://{parsed.netloc}'.casefold() != state['origin'].casefold():
            return 'rejected_link'
        await page.goto(value, wait_until='domcontentloaded', timeout=30000)
        await page.wait_for_timeout(1500)
        return 'verified'
    field = page.locator('input[autocomplete="one-time-code"]:visible, '
                         'input[data-automation-id*="erification" i]:visible, '
                         'input[name*="code" i]:visible, input[id*="code" i]:visible')
    if await field.count() != 1:
        return 'code_field_missing'
    await field.fill(value)
    button = page.get_by_role('button', name=re.compile(r'^\s*(Verify|Submit|Continue|Sign In)\s*$', re.I))
    if await button.count() == 1:
        await button.click()
    else:
        await field.press('Enter')
    await page.wait_for_timeout(2500)
    return 'code_entered'


# Greenhouse: "Copy and paste this code into the security code field on your application: Ab3dEf9h"
GREENHOUSE_CODE = re.compile(r'security code[^:\n]{0,120}:\s*([A-Za-z0-9]{8})\b|\b([A-Za-z0-9]{8})\b\s*\n?[^\n]{0,40}security code', re.I)


def extract_greenhouse_code(message, since, company):
    """The 8-character code from a Greenhouse security-code email for this company, else None."""
    if int(message.get('internalDate', 0)) / 1000 < since - 30:
        return None
    head = headers(message)
    sender = head.get('from', '').casefold()
    text = re.sub(r'<[^>]+>', ' ', message_text(message))
    if 'greenhouse' not in sender:
        return None
    if company and company.casefold() not in (head.get('subject', '') + ' ' + text).casefold():
        return None
    for match in GREENHOUSE_CODE.finditer(text):
        code = match.group(1) or match.group(2)
        # A real code mixes in digits or capitals; this skips ordinary 8-letter words like "security".
        if code and (any(ch.isdigit() for ch in code) or any(ch.isupper() for ch in code)):
            return code
    return None


async def wait_for_greenhouse_code(store, owner, since, company, *, timeout=120, interval=8, gmail=None):
    if gmail is None:
        from careerpilot.email_connection import gmail_get as gmail
    deadline = time.time() + timeout
    while time.time() < deadline:
        listing = await gmail(store, owner, 'messages', {
            'q': f'after:{int(since) - 120} greenhouse "security code"', 'maxResults': 10})
        for item in listing.get('messages', []):
            message = await gmail(store, owner, f'messages/{item["id"]}', {'format': 'full'})
            code = extract_greenhouse_code(message, since, company)
            if code:
                return code
        await asyncio.sleep(interval)
    return None
