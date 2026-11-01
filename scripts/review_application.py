"""Recorded ADK → A2A → CrewAI → ADK runner. Never approves or submits.

Use a separate CrewAI service with the same CP_DATABASE_URL and CP_INFERENCE.
"""
import argparse
import asyncio
from importlib.metadata import version, PackageNotFoundError
import json
import os
from pathlib import Path
import subprocess
import secrets
import socket
import time

from careerpilot.contracts import Profile, JobBatch
from careerpilot.fixtures import fixture_jobs
from careerpilot.store import Store
from careerpilot.agents.application_reviewer import run_coordinator


def write(path, payload):
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(payload, indent=2))
    temporary.chmod(0o600)
    temporary.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--inference', choices=['fixture', 'model'], default='fixture')
    parser.add_argument('--review-model')
    parser.add_argument('--crew-model')
    parser.add_argument('--scenario', choices=['valid', 'missing-answer'], default='valid')
    parser.add_argument('--timeout', type=float, default=300)
    parser.add_argument('--output', default='data/agent-evaluations')
    parser.add_argument('--input', type=Path, help='JSON with verified profile, jobs, selected job_id and optional questions')
    parser.add_argument("--env-file", default=".env", help="Local model credentials/configuration")
    parser.add_argument("--research-python", type=Path, help="Start and stop the local A2A worker using this Python executable")
    args = parser.parse_args()
    from careerpilot.model_config import load_model_environment
    load_model_environment(args.env_file)
    if args.timeout <= 0:
        parser.error('--timeout must be positive')
    os.environ['CP_INFERENCE'] = args.inference
    if args.review_model:
        os.environ['CP_REVIEW_MODEL'] = args.review_model
    if args.crew_model:
        os.environ['CP_CREW_MODEL'] = args.crew_model
        if not args.review_model and args.crew_model.startswith('gemini/'):
            os.environ['CP_REVIEW_MODEL'] = args.crew_model.removeprefix('gemini/')
    store = Store()
    payload = json.loads(args.input.read_text()) if args.input else {
        'profile': dict(name='Evaluation candidate', email='review@example.test', role='Backend intern',
                        skills=['Python', 'SQL', 'Git'], experience_years=0, locations=['Remote'], verified=True),
        'jobs': JobBatch(jobs=fixture_jobs('board_a')).model_dump(), 'job_id': 'atlas-python'}
    profile = Profile.model_validate(payload['profile'])
    jobs = JobBatch.model_validate(payload['jobs'])
    run_id = store.create_run({'scenario': args.scenario, 'inference': args.inference})
    out = Path(args.output) / run_id
    out.mkdir(parents=True, mode=0o700)
    started = time.time()
    dependencies = {}
    for package in ['google-adk', 'google-genai', 'a2a-sdk', 'crewai', 'pydantic']:
        try:
            dependencies[package] = version(package)
        except PackageNotFoundError:
            dependencies[package] = None
    config = {'run_id': run_id, 'scenario': args.scenario, 'inference': args.inference,
              'review_model': os.getenv('CP_REVIEW_MODEL'), 'crew_model': os.getenv('CP_CREW_MODEL'),
              'timeout_seconds': args.timeout, 'dependencies': dependencies,
              'architecture': 'ADK coordinator / A2A / CrewAI / independent ADK reviewer',
              'max_writer_revisions': 1, 'started': started,
              'model_timeout_seconds': float(os.getenv('CP_MODEL_TIMEOUT', '30')),
              'sdk_attempts': 1, 'agent_error_retries': 0, 'max_remote_attempts': 2,
              'git_revision': subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip(),
              'git_dirty': bool(subprocess.check_output(['git', 'status', '--porcelain'], text=True)),
              'reported_token_usage': None, 'cost_usd': None,
              'credential_presence': {key: bool(os.getenv(key)) for key in
                  ['GOOGLE_API_KEY', 'GOOGLE_APPLICATION_CREDENTIALS', 'OPENAI_API_KEY']}}
    write(out / 'configuration.json', config)
    write(out / 'scenario.json', payload)
    report = None
    service = None
    service_log = None
    try:
        if args.research_python:
            with socket.socket() as listener:
                listener.bind(('127.0.0.1', 0))
                port = listener.getsockname()[1]
            os.environ['CP_RESEARCH_URL'] = f'http://127.0.0.1:{port}/'
            os.environ.setdefault('CP_SERVICE_TOKEN', secrets.token_hex(24))
            service_log = (out / 'research-service.log').open('w')
            (out / 'research-service.log').chmod(0o600)
            service = subprocess.Popen([str(args.research_python.absolute()), '-m', 'uvicorn',
                'careerpilot.a2a_server:app', '--host', '127.0.0.1', '--port', str(port)],
                env=dict(os.environ), stdout=service_log, stderr=subprocess.STDOUT)
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline:
                if service.poll() is not None:
                    raise RuntimeError('Research service failed to start; inspect private service log')
                try:
                    with socket.create_connection(('127.0.0.1', port), timeout=.2):
                        break
                except OSError:
                    time.sleep(.1)
            else:
                raise TimeoutError('Research service startup timed out')
        p = store.put(run_id, 'profile', profile.model_dump(), 'evaluation')
        j = store.put(run_id, 'jobs', jobs.model_dump(), 'evaluation')
        if not args.input and args.scenario == 'valid':
            from careerpilot.agents.application_reviewer import Questions, Question
            store.put(run_id,'application_questions',Questions(questions=[Question(id='answer',text='Why are you interested in this position?')]).model_dump(),'controlled_mock_schema')
        if 'questions' in payload or args.scenario == 'missing-answer':
            from careerpilot.agents.application_reviewer import Questions
            questions = payload.get('questions', {'questions': [{'id': 'work_authorization',
                        'text': 'Are you authorized to work in the job country?', 'required': True}]})
            store.put(run_id, 'application_questions', Questions.model_validate(questions).model_dump(), 'evaluation')
        report = asyncio.run(asyncio.wait_for(run_coordinator(store, run_id, p, j, payload['job_id']), args.timeout))
    except Exception as exc:
        report = {'run_id': run_id, 'status': 'failed', 'errors': [{'type': type(exc).__name__,
                  'message': 'Runner failed; inspect stage telemetry and local service logs.'}],
                  'model_execution': 'unverified', 'reported_token_usage': None, 'cost_usd': None}
    finally:
        if service is not None:
            service.terminate()
            try:
                service.wait(timeout=10)
            except subprocess.TimeoutExpired:
                service.kill()
                service.wait()
        if service_log is not None:
            service_log.close()
        artifacts = store.artifact_list(run_id)
        events = store.event_list(run_id)
        write(out / 'artifacts.json', artifacts)
        write(out / 'events.json', events)
        for artifact in artifacts:
            filename = artifact['kind'].replace(':', '_').replace('/', '_') + '.json'
            write(out / filename, artifact)
        report.update(configuration=config, started=started, ended=time.time(), duration_seconds=time.time()-started)
        # Actual per-stage reported usage is in events; do not invent aggregate usage/cost.
        if args.inference == 'model':
            stages = {
                'analyst': any(a['kind'] == 'matches' for a in artifacts),
                'writer': any(a['kind'].startswith(('draft:', 'writer:')) for a in artifacts),
                'reviewer': any(e['agent'] == 'ADK.reviewer' and e['operation'] == 'review'
                    and e['status'] == 'ok' and e['detail'].get('inference') == 'model' for e in events)}
            report['model_stages'] = stages
            report['model_execution'] = ('verified' if all(stages.values()) else
                                         'partial' if any(stages.values()) else 'unverified')
        else:
            report['model_execution'] = 'fixture_only' 
        write(out / 'report.json', report)
        store.set_status(run_id, report['status'])
        store.engine.dispose()
    print(json.dumps({'report': str(out / 'report.json'), 'status': report['status'],
                      'model_execution': report['model_execution']}))
    return 1 if report['status'] == 'failed' else 0


if __name__ == '__main__':
    raise SystemExit(main())
