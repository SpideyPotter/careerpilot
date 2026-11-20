"""Encrypted, owner- and employer-scoped credential storage."""
import json
import os
from pathlib import Path
import secrets
import stat
import tempfile
import time
from urllib.parse import urlsplit

from cryptography.fernet import Fernet
from sqlalchemy import Column, Float, MetaData, String, Table, delete, select, update

from .store import Conflict

metadata = MetaData()
credentials = Table(
    'employer_credentials', metadata,
    Column('owner', String, primary_key=True),
    Column('origin', String, primary_key=True),
    Column('secret', String, nullable=False),
    Column('last_attempt', Float, nullable=False),
)


def workday_origin(value):
    parsed = urlsplit(value)
    if (parsed.scheme != 'https' or not parsed.hostname
            or not parsed.hostname.endswith('.myworkdayjobs.com')
            or parsed.port not in {None, 443} or parsed.username or parsed.password):
        raise ValueError('Enter an HTTPS Workday employer URL')
    return 'https://' + parsed.hostname


def vault():
    configured = os.getenv('CP_EMPLOYER_VAULT_KEY')
    if configured:
        return Fernet(configured.encode())
    target = Path('data/runtime/employer-vault.key')
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as key_file:
            key_file.write(Fernet.generate_key())
            temporary = Path(key_file.name)
        try:
            os.link(temporary, target)
        except FileExistsError:
            pass
        finally:
            temporary.unlink()
    info = target.stat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise Conflict('Employer credential vault key permissions are too broad')
    return Fernet(target.read_bytes().strip())


def save(store, owner, origin, email, password):
    origin = workday_origin(origin)
    if not owner or '@' not in email or len(email) > 254 or not 8 <= len(password) <= 256:
        raise ValueError('Enter a valid employer email and password')
    if store.engine.dialect.name == 'sqlite':
        from sqlalchemy.dialects.sqlite import insert
    else:
        from sqlalchemy.dialects.postgresql import insert
    encrypted = vault().encrypt(json.dumps([owner, origin, email, password]).encode()).decode()
    with store.engine.begin() as c:
        c.execute(insert(credentials).values(owner=owner, origin=origin, secret=encrypted, last_attempt=0)
                  .on_conflict_do_update(index_elements=['owner', 'origin'],
                                         set_={'secret': encrypted, 'last_attempt': 0}))


def has_credentials(store, owner, origin):
    origin = workday_origin(origin)
    with store.engine.connect() as c:
        return c.execute(select(credentials.c.owner).where(
            credentials.c.owner == owner, credentials.c.origin == origin,
        )).scalar_one_or_none() is not None


def claim_credentials(store, owner, origin):
    origin = workday_origin(origin)
    now = time.time()
    with store.engine.begin() as c:
        row = c.execute(select(credentials.c.secret, credentials.c.last_attempt).where(
            credentials.c.owner == owner, credentials.c.origin == origin,
        )).first()
        if not row or now - row.last_attempt < 600:
            return None
        result = c.execute(update(credentials).where(
            credentials.c.owner == owner, credentials.c.origin == origin,
            credentials.c.last_attempt == row.last_attempt,
        ).values(last_attempt=now))
        if result.rowcount != 1:
            return None
        saved_owner, saved_origin, email, password = json.loads(vault().decrypt(row.secret.encode()))
        if (saved_owner, saved_origin) != (owner, origin):
            raise Conflict('Employer credential scope does not match this browser session')
        return email, password


def release_attempt(store, owner, origin):
    """Allow one immediate sign-in after the employer verified the account by email."""
    with store.engine.begin() as c:
        c.execute(update(credentials).where(
            credentials.c.owner == owner, credentials.c.origin == workday_origin(origin),
        ).values(last_attempt=0))


def remove(store, owner, origin):
    with store.engine.begin() as c:
        return bool(c.execute(delete(credentials).where(
            credentials.c.owner == owner, credentials.c.origin == workday_origin(origin),
        )).rowcount)


def generated_password():
    return 'A!9a' + secrets.token_urlsafe(20)
