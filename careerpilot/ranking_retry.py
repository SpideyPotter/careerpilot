"""Durable retries for read-only ranking runs."""
import random
import time
from sqlalchemy import Column, Float, Integer, MetaData, String, Table, insert, select, update
from careerpilot.store import runs

metadata = MetaData()
retries = Table('ranking_retries', metadata,
    Column('run_id', String, primary_key=True), Column('attempts', Integer, nullable=False),
    Column('due', Float, nullable=False), Column('reason', String, nullable=False))


def schedule(store, run_id, detail):
    if not detail.get('retryable'):
        return False
    metadata.create_all(store.engine)
    with store.engine.begin() as connection:
        old = connection.execute(select(retries).where(retries.c.run_id == run_id)).mappings().first()
        attempts = old['attempts'] + 1 if old else 1
        wait = float(detail.get('retry_after') or 0)
        if wait and detail.get('reason') == 'rate_limited':
            # The provider said when capacity returns (a token or daily quota): wait for it
            # instead of spending the retry budget, which is kept for unexplained failures.
            attempts = old['attempts'] if old else 0
        elif attempts > 6:
            return False
        due = time.time() + max(wait, min(1800, 60 * 2 ** (max(attempts, 1) - 1))) + random.uniform(0, 15)
        values = {'attempts': attempts, 'due': due, 'reason': detail.get('reason', 'provider_unavailable')}
        if old:
            connection.execute(update(retries).where(retries.c.run_id == run_id).values(**values))
        else:
            connection.execute(insert(retries).values(run_id=run_id, **values))
        connection.execute(update(runs).where(runs.c.id == run_id).values(
            status='retry_scheduled', error='Ranking temporarily unavailable. Automatic retry scheduled.'))
    store.log(run_id, 'control', 'rank.retry_scheduled', 'waiting', detail=values)
    return True


def release_due(store):
    metadata.create_all(store.engine)
    with store.engine.begin() as connection:
        due = select(retries.c.run_id).where(retries.c.due <= time.time())
        connection.execute(update(runs).where(runs.c.status == 'retry_scheduled', runs.c.id.in_(due))
                           .values(status='queued', error=None))
