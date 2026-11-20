import time

from careerpilot import ranking_retry
from careerpilot.model_config import retry_after, safe_model_error
from careerpilot.store import Store


class Quota(Exception):
    code = 429


def test_retry_after_parses_provider_hints():
    assert retry_after('Please retry in 15h12m48.59s.') == 15 * 3600 + 12 * 60 + 48.59
    assert retry_after("'retryDelay': '54s'") == 54
    assert retry_after('no hint') is None
    assert safe_model_error(Quota('Please retry in 2h0m1s'))['retry_after'] == 7201


def test_daily_quota_waits_for_reset_without_spending_attempts(tmp_path):
    store = Store('sqlite:///' + str(tmp_path / 'r.db'))
    run_id = store.create({'profile': {}}) if hasattr(store, 'create') else 'r1'
    for _ in range(10):
        assert ranking_retry.schedule(store, run_id, {'retryable': True, 'reason': 'rate_limited', 'retry_after': 7200})
    with store.engine.connect() as connection:
        row = connection.execute(ranking_retry.retries.select()).mappings().one()
    assert row['attempts'] == 0 and row['due'] >= time.time() + 7200


def test_short_rate_limit_waits_do_not_exhaust_retries(tmp_path):
    store = Store('sqlite:///' + str(tmp_path / 'r.db'))
    run_id = store.create({'profile': {}}) if hasattr(store, 'create') else 'r1'
    for _ in range(10):
        assert ranking_retry.schedule(store, run_id, {'retryable': True, 'reason': 'rate_limited', 'retry_after': 1500})
    # Failures without a provider hint still give up after six attempts.
    other = 'r2'
    results = [ranking_retry.schedule(store, other, {'retryable': True, 'reason': 'provider_overloaded'}) for _ in range(7)]
    assert results == [True] * 6 + [False]
