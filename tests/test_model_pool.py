import pytest

from careerpilot import model_pool
from careerpilot.model_config import safe_model_error
from careerpilot.store import Store


class Limited(Exception):
    code = 429


class Broken(Exception):
    code = 401


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setenv('GROQ_API_KEY', 'test-key')
    store = Store('sqlite:///' + str(tmp_path / 'm.db'))
    model_pool.metadata.create_all(store.engine)
    return store


def no_pace(slot, spacing):
    pass


def test_falls_back_and_remembers_cooldown(store):
    tried = []

    def attempt(model, options):
        tried.append(model)
        if model == 'gemini/a':
            raise Limited('Quota exceeded. Please retry in 15h0m0s.')
        return 'ok'

    models = ['gemini/a', 'groq/b']
    assert model_pool.call_with_fallback(attempt, store=store, pace=no_pace, models=models) == ('groq/b', 'ok')
    assert model_pool.call_with_fallback(attempt, store=store, pace=no_pace, models=models) == ('groq/b', 'ok')
    assert tried == ['gemini/a', 'groq/b', 'groq/b']  # the exhausted model is not called again


def test_all_limited_reports_shortest_wait_to_retry_scheduler(store):
    def attempt(model, options):
        raise Limited('Please retry in 2h0m0s' if model == 'gemini/a' else 'Please retry in 30s')

    with pytest.raises(model_pool.ModelsExhausted) as caught:
        model_pool.call_with_fallback(attempt, store=store, pace=no_pace, models=['gemini/a', 'groq/b'])
    detail = safe_model_error(caught.value)
    assert detail['reason'] == 'rate_limited' and detail['retryable'] and detail['retry_after'] == 60


def test_other_errors_are_not_hidden_by_switching(store):
    tried = []

    def attempt(model, options):
        tried.append(model)
        raise Broken('bad key')

    with pytest.raises(Broken):
        model_pool.call_with_fallback(attempt, store=store, pace=no_pace, models=['gemini/a', 'groq/b'])
    assert tried == ['gemini/a']


def test_chain_skips_unconfigured_providers_and_routes_compatible_ones(monkeypatch):
    monkeypatch.setenv('CP_CREW_MODEL', 'gemini/gemini-3.5-flash-lite')
    monkeypatch.setenv('CP_FALLBACK_MODELS', 'groq/openai/gpt-oss-120b, openrouter/x/y:free, gemini/gemini-3.5-flash-lite')
    monkeypatch.setenv('GROQ_API_KEY', 'test-key')
    monkeypatch.delenv('OPENROUTER_API_KEY', raising=False)
    assert model_pool.chain() == ['gemini/gemini-3.5-flash-lite', 'groq/openai/gpt-oss-120b']
    options = model_pool.llm_options('groq/openai/gpt-oss-120b')
    assert options['model'] == 'openai/openai/gpt-oss-120b' and options['custom_openai']
    assert options['base_url'] == 'https://api.groq.com/openai/v1' and options['api_key'] == 'test-key'


def test_groq_takes_one_role_at_a_time(store):
    tried = []

    def attempt(model, options):
        tried.append(model)
        raise Limited('Please retry in 15h0m0s')

    with pytest.raises(model_pool.BatchTooLarge):
        model_pool.call_with_fallback(attempt, store=store, pace=no_pace, models=['gemini/a', 'groq/b'], size=5)
    assert tried == ['gemini/a']  # Groq is not sent a five-role batch

    def single(model, options):
        return 'ok'

    assert model_pool.call_with_fallback(single, store=store, pace=no_pace, models=['gemini/a', 'groq/b'], size=1) == (
        'groq/b', 'ok')


def test_groq_wait_hint_is_parsed():
    from careerpilot.model_config import retry_after
    assert retry_after('Rate limit reached on tokens per minute. Please try again in 7.5s.') == 7.5


def test_extra_gemini_keys_each_get_their_own_turn(monkeypatch, store):
    monkeypatch.setenv('CP_CREW_MODEL', 'gemini/gemini-3.5-flash-lite')
    monkeypatch.setenv('CP_FALLBACK_MODELS', 'gemini/gemini-3.5-flash,groq/openai/gpt-oss-120b')
    monkeypatch.setenv('GROQ_API_KEY', 'test-key')
    monkeypatch.setenv('GEMINI_API_KEY', 'first-key')
    monkeypatch.setenv('GEMINI_API_KEY_2', 'second-key')
    monkeypatch.setenv('GEMINI_API_KEY_3', 'third-key')
    monkeypatch.setenv('GEMINI_API_KEY_4', ' ')
    assert model_pool.chain() == [
        'gemini/gemini-3.5-flash-lite', 'gemini/gemini-3.5-flash-lite#2', 'gemini/gemini-3.5-flash-lite#3',
        'gemini/gemini-3.5-flash', 'gemini/gemini-3.5-flash#2', 'gemini/gemini-3.5-flash#3',
        'groq/openai/gpt-oss-120b']
    options = model_pool.llm_options('gemini/gemini-3.5-flash-lite#3')
    assert options['model'] == 'gemini/gemini-3.5-flash-lite' and options['api_key'] == 'third-key'
    assert 'api_key' not in model_pool.llm_options('gemini/gemini-3.5-flash-lite')

    paced, tried = [], []

    def attempt(model, options):
        tried.append((model, options.get('api_key')))
        if model.endswith('#2'):
            return 'ok'
        raise Limited('Please retry in 15h0m0s')

    result = model_pool.call_with_fallback(attempt, store=store, pace=lambda slot, spacing: paced.append(slot),
                                           models=model_pool.chain())
    assert result == ('gemini/gemini-3.5-flash-lite#2', 'ok')
    assert tried == [('gemini/gemini-3.5-flash-lite', None), ('gemini/gemini-3.5-flash-lite#2', 'second-key')]
    assert paced == ['gemini', 'gemini#2']  # each key is paced against its own project's limit


def test_zai_is_reached_through_its_openai_compatible_endpoint(monkeypatch):
    from careerpilot import model_pool
    monkeypatch.setenv('ZAI_API_KEY', ' zai-test-key ')
    monkeypatch.delenv('ZAI_BASE_URL', raising=False)
    options = model_pool.llm_options('zai/glm-4.5-flash')
    assert options['model'] == 'openai/glm-4.5-flash' and options['custom_openai'] is True
    assert options['base_url'] == 'https://api.z.ai/api/paas/v4' and options['api_key'] == 'zai-test-key'
    monkeypatch.setenv('ZAI_BASE_URL', 'https://api.z.ai/api/coding/paas/v4')
    assert model_pool.llm_options('zai/glm-4.5-flash')['base_url'].endswith('/coding/paas/v4')
    assert model_pool.configured('zai/glm-4.5-flash')
