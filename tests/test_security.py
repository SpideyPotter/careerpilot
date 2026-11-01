import asyncio

import pytest

from careerpilot.security import BodyLimitMiddleware, validate_production


def test_production_requires_distinct_strong_credentials(monkeypatch):
    monkeypatch.setenv('CP_ENV', 'production')
    monkeypatch.delenv('CP_API_TOKEN', raising=False)
    with pytest.raises(RuntimeError, match='CP_API_TOKEN'):
        validate_production('CP_API_TOKEN', 'CP_SERVICE_TOKEN')
    monkeypatch.setenv('CP_API_TOKEN', 'a' * 32)
    monkeypatch.setenv('CP_SERVICE_TOKEN', 'a' * 32)
    with pytest.raises(RuntimeError, match='distinct'):
        validate_production('CP_API_TOKEN', 'CP_SERVICE_TOKEN')
    monkeypatch.setenv('CP_SERVICE_TOKEN', 'b' * 32)
    validate_production('CP_API_TOKEN', 'CP_SERVICE_TOKEN')


@pytest.mark.parametrize('chunks', [[b'123456'], [b'123', b'456']])
def test_body_limit_rejects_actual_bytes_before_handler(chunks):
    # ASGI send is asynchronous.
    class Messages(list):
        async def append_async(self, message):
            self.append(message)
    # Keep the harness independent from an HTTP client's header normalization.
    async def run():
        sent = Messages()
        messages = [dict(type='http.request', body=chunk, more_body=i < len(chunks)-1)
                    for i, chunk in enumerate(chunks)]
        async def receive():
            return messages.pop(0)
        async def handler(*args):
            pytest.fail('Oversized request reached the handler')
        await BodyLimitMiddleware(handler, max_bytes=5)(
            {'type': 'http', 'method': 'POST', 'headers': []}, receive, sent.append_async)
        assert sent[0]['status'] == 413
    asyncio.run(run())
