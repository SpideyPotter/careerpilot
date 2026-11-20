"""Owner-scoped Gmail authorization with encrypted credentials."""
import hashlib
import logging
import os
import secrets
import time
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import Column, Float, MetaData, String, Table, delete, insert, select

from careerpilot.employer_credentials import vault

router = APIRouter(prefix='/api/email/google')
metadata = MetaData()
states = Table('email_oauth_states', metadata,
    Column('digest', String, primary_key=True), Column('owner', String, nullable=False),
    Column('expires', Float, nullable=False))
connections = Table('email_connections', metadata,
    Column('owner', String, primary_key=True), Column('email', String, nullable=False),
    Column('credentials', String, nullable=False))
SCOPE = 'https://www.googleapis.com/auth/gmail.readonly'


def mailbox_error(response):
    try:
        error = response.json().get('error', {})
        reasons = {item.get('reason') for item in error.get('errors', [])}
        reasons.update(item.get('reason') for item in error.get('details', []) if isinstance(item, dict))
    except (ValueError, AttributeError, TypeError):
        reasons = set()
    if reasons & {'accessNotConfigured', 'SERVICE_DISABLED', 'API_DISABLED'}:
        return 'Gmail API is disabled in your OAuth client’s Google Cloud project. Enable Gmail API there, then connect again.'
    if reasons & {'insufficientPermissions', 'ACCESS_TOKEN_SCOPE_INSUFFICIENT'}:
        return 'Google did not grant the Gmail permissions needed to read your mailbox. Connect again and grant Gmail read access.'
    if response.status_code == 401:
        return 'Google rejected the access token. Start a new connection from your CareerPilot profile.'
    if response.status_code == 403:
        return 'Google denied Gmail mailbox access (403). Check that Gmail API is enabled in the OAuth client’s project and your Google administrator allows access.'
    if response.status_code == 429 or response.status_code >= 500:
        return 'Gmail is temporarily unavailable or rate limited. Wait briefly, then connect again.'
    return f'Gmail mailbox verification failed (HTTP {response.status_code}). Check that this Google account has a Gmail mailbox.'


def configuration():
    values = [os.getenv(key) for key in
              ('CP_GOOGLE_CLIENT_ID', 'CP_GOOGLE_CLIENT_SECRET', 'CP_GOOGLE_REDIRECT_URI')]
    if not all(values):
        raise HTTPException(503, 'Gmail connection settings are missing.')
    return values


@router.get('/status')
def status(request: Request):
    engine = request.app.state.store.engine
    metadata.create_all(engine)
    with engine.connect() as connection:
        email = connection.execute(select(connections.c.email).where(
            connections.c.owner == request.state.user_id)).scalar_one_or_none()
    return {'connected': bool(email), 'email': email}


@router.post('/connect')
def connect(request: Request):
    client_id, _, redirect_uri = configuration()
    engine = request.app.state.store.engine
    metadata.create_all(engine)
    state = secrets.token_urlsafe(32)
    with engine.begin() as connection:
        connection.execute(delete(states).where(states.c.expires < time.time()))
        connection.execute(insert(states).values(digest=hashlib.sha256(state.encode()).hexdigest(),
                                                owner=request.state.user_id, expires=time.time()+600))
    return {'url': 'https://accounts.google.com/o/oauth2/v2/auth?' + urlencode({
        'client_id': client_id, 'redirect_uri': redirect_uri, 'response_type': 'code',
        'scope': SCOPE, 'access_type': 'offline', 'prompt': 'consent', 'state': state,
    })}


@router.get('/callback')
async def callback(request: Request):
    import json

    client_id, client_secret, redirect_uri = configuration()
    engine = request.app.state.store.engine
    metadata.create_all(engine)
    state = request.query_params.get('state', '')
    with engine.begin() as connection:
        consumed = connection.execute(delete(states).where(
            states.c.digest == hashlib.sha256(state.encode()).hexdigest(),
            states.c.owner == request.state.user_id, states.c.expires > time.time()))
        if consumed.rowcount != 1:
            raise HTTPException(400, 'This Gmail connection request expired. Connect again from your profile.')
    code = request.query_params.get('code')
    if not code:
        return RedirectResponse('/workspace?email=cancelled', status_code=303)
    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.post('https://oauth2.googleapis.com/token', data={
            'client_id': client_id, 'client_secret': client_secret, 'code': code,
            'grant_type': 'authorization_code', 'redirect_uri': redirect_uri,
        })
        if response.status_code != 200:
            raise HTTPException(502, 'Google could not complete the connection. Start again from your profile.')
        tokens = response.json()
        if SCOPE not in tokens.get('scope', '').split() or not tokens.get('refresh_token'):
            raise HTTPException(400, 'Grant Gmail read access to connect your mailbox.')
        profile = await client.get('https://gmail.googleapis.com/gmail/v1/users/me/profile',
                                   headers={'Authorization': 'Bearer ' + tokens['access_token']})
        if profile.status_code != 200:
            message = mailbox_error(profile)
            logging.warning('Gmail mailbox verification: HTTP %s; %s', profile.status_code, message)
            raise HTTPException(502, message)
    secret = vault().encrypt(json.dumps({'owner': request.state.user_id,
        'refresh_token': tokens['refresh_token']}).encode()).decode()
    with engine.begin() as connection:
        connection.execute(delete(connections).where(connections.c.owner == request.state.user_id))
        connection.execute(insert(connections).values(owner=request.state.user_id,
            email=profile.json()['emailAddress'], credentials=secret))
    return RedirectResponse('/workspace?email=connected', status_code=303)


@router.post('/disconnect')
def disconnect(request: Request):
    engine = request.app.state.store.engine
    metadata.create_all(engine)
    with engine.begin() as connection:
        connection.execute(delete(connections).where(connections.c.owner == request.state.user_id))
    return {'connected': False}


async def gmail_get(store, owner, path, params=None):
    """Read Gmail with an owner-bound refresh token; never expose token responses."""
    import json

    metadata.create_all(store.engine)
    with store.engine.connect() as connection:
        encrypted = connection.execute(select(connections.c.credentials).where(
            connections.c.owner == owner)).scalar_one_or_none()
    if not encrypted:
        raise HTTPException(409, 'Connect Gmail from your profile first.')
    saved = json.loads(vault().decrypt(encrypted.encode()))
    if saved.get('owner') != owner:
        raise HTTPException(403, 'Mailbox connection owner mismatch.')
    client_id, client_secret, _ = configuration()
    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.post('https://oauth2.googleapis.com/token', data={
            'client_id': client_id, 'client_secret': client_secret,
            'grant_type': 'refresh_token', 'refresh_token': saved['refresh_token'],
        })
        if response.status_code != 200:
            raise HTTPException(409, 'Reconnect Gmail from your profile.')
        token = response.json()['access_token']
        result = await client.get('https://gmail.googleapis.com/gmail/v1/users/me/' + path,
                                  params=params, headers={'Authorization': 'Bearer ' + token})
        if result.status_code != 200:
            raise HTTPException(502, mailbox_error(result))
        return result.json()
