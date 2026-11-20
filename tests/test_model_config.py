import asyncio
import json
from types import SimpleNamespace

import pytest

from careerpilot.model_config import load_model_environment, crew_model_options, safe_model_error


def test_dotenv_gemini_key_and_model_work_for_both_frameworks(tmp_path, monkeypatch):
    for key in ['GOOGLE_API_KEY', 'GEMINI_API_KEY', 'CP_CREW_MODEL', 'CP_REVIEW_MODEL']:
        monkeypatch.delenv(key, raising=False)
    path = tmp_path / '.env'
    path.write_text('GEMINI_API_KEY=local-test-key\nCP_CREW_MODEL=gemini/gemini-3.8-flash\n')
    load_model_environment(path)
    import os
    assert os.environ['GOOGLE_API_KEY'] == 'local-test-key'
    assert os.environ['CP_REVIEW_MODEL'] == 'gemini-3.8-flash'


def test_exported_credentials_and_model_are_not_overwritten(tmp_path, monkeypatch):
    monkeypatch.setenv('GOOGLE_API_KEY', 'exported-key')
    monkeypatch.setenv('CP_REVIEW_MODEL', 'explicit-model')
    path = tmp_path / '.env'
    path.write_text('GOOGLE_API_KEY=file-key\nCP_REVIEW_MODEL=file-model\n')
    load_model_environment(path)
    import os
    assert os.environ['GOOGLE_API_KEY'] == 'exported-key'
    assert os.environ['CP_REVIEW_MODEL'] == 'explicit-model'


def test_gemini_timeout_reaches_native_http_client(monkeypatch):
    monkeypatch.setenv('CP_MODEL_TIMEOUT', '7')
    options = crew_model_options('gemini/gemini-3.8-flash')
    assert options['client_params']['http_options'] == {'timeout': 7000, 'retry_options': {'attempts': 1}}
    assert options['thinking_config']['include_thoughts'] is False
    assert crew_model_options('gemini/gemini-2.5-flash')['thinking_config']['thinking_budget'] == 0


@pytest.mark.parametrize('value', ['0', 'nan', '91'])
def test_invalid_model_timeout_is_rejected(monkeypatch, value):
    monkeypatch.setenv('CP_MODEL_TIMEOUT', value)
    with pytest.raises(ValueError):
        crew_model_options('gemini/gemini-3.8-flash')


def test_provider_failure_classification_never_contains_raw_message():
    class Overloaded(Exception):
        code = 503
    detail = safe_model_error(Overloaded('private-key-do-not-echo'))
    assert detail['reason'] == 'provider_overloaded' and detail['retryable'] is True
    assert 'private-key' not in json.dumps(detail)


def test_a2a_provider_failure_reaches_coordinator_without_secret_text(monkeypatch):
    pytest.importorskip('a2a')
    import httpx
    from careerpilot.a2a_client import delegate, RemoteAgentError
    from careerpilot.contracts import AgentRequest
    original_client = httpx.AsyncClient
    def response(request):
        return httpx.Response(200, json={'result': {'id': 'task-1', 'status': {'state': 'failed'},
            'artifacts': [{'parts': [{'kind': 'data', 'data': {'careerpilot_error': {
                'provider_error_code': 503, 'message': 'never expose this remote text'}}}]}]}})
    monkeypatch.setattr(httpx, 'AsyncClient', lambda **kw: original_client(
        transport=httpx.MockTransport(response), **kw))
    records = []
    store = SimpleNamespace(log=lambda *args: records.append(args))
    with pytest.raises(RemoteAgentError) as raised:
        asyncio.run(delegate(AgentRequest(run_id='test', operation='rank', inputs=[]), store))
    assert raised.value.detail['reason'] == 'provider_overloaded'
    assert raised.value.detail['provider_error_code'] == 503
    assert records and 'never expose' not in str(records)


def test_a2a_relays_provider_wait_for_retry_scheduling(monkeypatch):
    pytest.importorskip('a2a')
    import httpx
    from careerpilot.a2a_client import delegate, RemoteAgentError
    from careerpilot.contracts import AgentRequest
    original_client = httpx.AsyncClient

    def response(request):
        return httpx.Response(200, json={'result': {'id': 'task-1', 'status': {'state': 'failed'},
            'artifacts': [{'parts': [{'kind': 'data', 'data': {'careerpilot_error': {
                'provider_error_code': 429, 'retry_after': 54000.0}}}]}]}})
    monkeypatch.setattr(httpx, 'AsyncClient', lambda **kw: original_client(
        transport=httpx.MockTransport(response), **kw))
    store = SimpleNamespace(log=lambda *args: None)
    with pytest.raises(RemoteAgentError) as raised:
        asyncio.run(delegate(AgentRequest(run_id='test', operation='rank', inputs=[]), store))
    assert raised.value.detail['reason'] == 'rate_limited' and raised.value.detail['retry_after'] == 54000.0
