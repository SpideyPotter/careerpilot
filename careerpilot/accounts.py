"""Local accounts and revocable, server-side sessions."""
import hashlib
import hmac
import secrets
import time
import uuid

from sqlalchemy import Column, Float, MetaData, String, Table, delete, insert, select, update

metadata = MetaData()
users = Table(
    "accounts", metadata,
    Column("id", String, primary_key=True),
    Column("email", String, nullable=False, unique=True),
    Column("password_hash", String, nullable=False),
    Column("failed_attempts", Float, nullable=False, default=0),
    Column("retry_after", Float, nullable=False, default=0),
)
sessions = Table(
    "account_sessions", metadata,
    Column("token_hash", String, primary_key=True),
    Column("user_id", String, nullable=False, index=True),
    Column("expires", Float, nullable=False, index=True),
)
SESSION_COOKIE = "cp_account"
SESSION_SECONDS = 12 * 3600


def normalize_email(email):
    return email.strip().casefold()


def password_hash(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=2**15, r=8, p=1, maxmem=64 * 1024**2).hex()


def create_account(connection, email, password):
    email = normalize_email(email)
    if len(email) > 254 or email.count("@") != 1 or not all(email.split("@")) or any(c.isspace() for c in email):
        raise ValueError("Enter a valid email address")
    if not 12 <= len(password) <= 256:
        raise ValueError("Use a password of 12 to 256 characters")
    user_id = uuid.uuid4().hex
    salt = secrets.token_bytes(16)
    connection.execute(insert(users).values(
        id=user_id, email=email, password_hash=f"{salt.hex()}:{password_hash(password, salt)}",
    ))
    return user_id


def authenticate(engine, email, password, previous_token=None):
    now = time.time()
    with engine.connect() as connection:
        account = connection.execute(select(users).where(users.c.email == normalize_email(email))).mappings().first()
    if account and account["retry_after"] > now:
        return None
    salt, expected = account["password_hash"].split(":") if account else ("00" * 16, "00" * 64)
    matched = hmac.compare_digest(password_hash(password, bytes.fromhex(salt)), expected)
    if not account:
        return None
    with engine.begin() as connection:
        if not matched:
            connection.execute(update(users).where(users.c.id == account["id"]).values(
                failed_attempts=users.c.failed_attempts + 1,
                retry_after=now + min(60, 2 ** min(6, int(account["failed_attempts"]))),
            ))
            return None
        connection.execute(update(users).where(users.c.id == account["id"]).values(failed_attempts=0, retry_after=0))
        connection.execute(delete(sessions).where(sessions.c.expires <= now))
        if previous_token:
            connection.execute(delete(sessions).where(sessions.c.token_hash == token_hash(previous_token)))
        token = secrets.token_urlsafe(32)
        connection.execute(insert(sessions).values(
            token_hash=token_hash(token), user_id=account["id"], expires=now + SESSION_SECONDS,
        ))
        return token


def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def session_user(engine, token):
    if not token:
        return None
    with engine.connect() as connection:
        return connection.execute(select(sessions.c.user_id).where(
            sessions.c.token_hash == token_hash(token), sessions.c.expires > time.time(),
        )).scalar_one_or_none()


def logout(engine, token):
    if token:
        with engine.begin() as connection:
            connection.execute(delete(sessions).where(sessions.c.token_hash == token_hash(token)))
