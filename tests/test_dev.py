"""Local launcher configuration must not silently enable provider calls."""
from types import SimpleNamespace

import pytest

from scripts import dev


@pytest.fixture
def launcher(tmp_path, monkeypatch):
    monkeypatch.setattr(dev, '__file__', str(tmp_path / 'scripts' / 'dev.py'))
    monkeypatch.chdir(tmp_path)
    python = tmp_path / '.venv-crew' / 'bin' / 'python'
    python.parent.mkdir(parents=True)
    python.touch()
    monkeypatch.setattr(dev, 'load_dotenv', lambda *a, **kw: None)
    monkeypatch.setenv('CP_SERVICE_TOKEN', 'already-configured-service-token')
    monkeypatch.setenv('GEMINI_API_KEY', 'synthetic-test-value')
    monkeypatch.delenv('CP_INFERENCE', raising=False)
    monkeypatch.delenv('CP_CREW_MODEL', raising=False)
    calls = []

    def start(command, *, env):
        calls.append((command, env))
        return SimpleNamespace(poll=lambda: 0, wait=lambda **kw: 0)

    monkeypatch.setattr(dev.subprocess, 'Popen', start)
    return tmp_path, python, calls


def test_key_presence_does_not_enable_model_or_require_env_file(launcher, monkeypatch):
    root, python, calls = launcher
    monkeypatch.setattr(dev.sys, 'argv', ['dev.py'])
    dev.main()
    assert calls[0][0][0] == str(python)
    assert all(env['CP_INFERENCE'] == 'fixture' for _, env in calls)
    assert not (root / '.env').exists()


def test_explicit_model_mode_requires_configured_model(launcher, monkeypatch):
    monkeypatch.setattr(dev.sys, 'argv', ['dev.py', '--inference', 'model'])
    with pytest.raises(SystemExit) as error:
        dev.main()
    assert error.value.code == 2
    assert launcher[2] == []


def test_explicit_model_mode_reaches_both_services(launcher, monkeypatch):
    monkeypatch.setenv('CP_CREW_MODEL', 'configured/provider-model')
    monkeypatch.setattr(dev.sys, 'argv', ['dev.py', '--inference', 'model'])
    dev.main()
    assert len(launcher[2]) == 2
    assert all(env['CP_INFERENCE'] == 'model' for _, env in launcher[2])
