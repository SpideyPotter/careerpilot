"""Exercise separate framework services and a controlled browser application."""
import argparse
from contextlib import contextmanager
import json
import io
import base64
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
import time
import httpx

ROOT=Path(__file__).resolve().parents[1]


def fixture_pdf():
    from pypdf import PdfWriter
    from pypdf.generic import DictionaryObject, NameObject, DecodedStreamObject
    writer=PdfWriter()
    page=writer.add_blank_page(width=612,height=792)
    font=DictionaryObject({NameObject('/Type'):NameObject('/Font'), NameObject('/Subtype'):NameObject('/Type1'), NameObject('/BaseFont'):NameObject('/Helvetica')})
    fonts=DictionaryObject({NameObject('/F1'):font})
    page[NameObject('/Resources')]=DictionaryObject({NameObject('/Font'):fonts})
    stream=DecodedStreamObject()
    stream.set_data(b'BT /F1 12 Tf 50 700 Td (Verified example resume: Python and SQL.) Tj ET')
    page[NameObject('/Contents')]=stream
    pdf=io.BytesIO()
    writer.write(pdf)
    return pdf.getvalue()


def locate_research_python(requested=None):
    research_python = (requested or next((p for p in [ROOT/'.venv-crew/bin/python',
        ROOT/'.venv-review-crew/bin/python',ROOT/'.venv-research/bin/python'] if p.is_file()),
        ROOT/'.venv-crew/bin/python')).absolute()
    if not research_python.is_file():
        raise ValueError('Research Python not found; supply --research-python pointing to your CrewAI environment')
    return research_python


@contextmanager
def local_services(research_python, inference, origin=None, *, personal=False):
    from careerpilot.job_pool import JobPool
    from careerpilot.store import Store

    with socket.socket() as control_socket, socket.socket() as research_socket:
        control_socket.bind(('127.0.0.1',0))
        research_socket.bind(('127.0.0.1',0))
        control_port=control_socket.getsockname()[1]
        research_port=research_socket.getsockname()[1]
    with tempfile.TemporaryDirectory(prefix="careerpilot-check-") as temp:
        env = {
            **os.environ,
            "CP_DATABASE_URL": "sqlite:///" + str(Path(temp) / "careerpilot.db"),
            "CP_INFERENCE": inference,
            "CP_SERVICE_TOKEN": secrets.token_hex(20),
            "CP_RESEARCH_URL": f"http://127.0.0.1:{research_port}/",
            "OTEL_SDK_DISABLED": "true",
            "CP_ENV": "development",
            "CP_PERSONAL_WORKSPACE": "1" if personal else "0",
            "CP_FORM_ALLOWED_ORIGINS": origin or "",
            "CP_FORM_TEST_MODE": "1" if origin else "0",
            "CP_FORM_MOCK_ORIGIN": origin or "",
            "CP_ENABLE_BROWSER_SUBMIT": "1" if origin else "0",
            "PYTHONPATH": str(ROOT),
            "PLAYWRIGHT_BROWSERS_PATH": os.getenv("PLAYWRIGHT_BROWSERS_PATH", str(ROOT / "data/playwright")),
        }
        store = Store(env["CP_DATABASE_URL"])
        logs = []
        processes = []
        try:
            pool = JobPool(store)
            pool.claim_search('official-careers-v1')
            pool.finish_search('official-careers-v1', 86400)
            services = [
                (research_python, "careerpilot.a2a_server:app", research_port),
                (sys.executable, "careerpilot.api:app", control_port),
            ]
            for executable, module, port in services:
                log = (Path(temp) / f"{port}.log").open("w+")
                logs.append(log)
                command = [str(executable), "-m", "uvicorn", module, "--host", "127.0.0.1", "--port", str(port)]
                processes.append(subprocess.Popen(command, cwd=temp, env=env, stdout=log, stderr=log))
            with httpx.Client(base_url=f"http://127.0.0.1:{control_port}",trust_env=False,timeout=150) as client:
                deadline=time.monotonic()+180
                while time.monotonic()<deadline:
                    try:
                        health=client.get('/api/health')
                        with httpx.Client(trust_env=False) as peer:
                            card=peer.get(env['CP_RESEARCH_URL']+'.well-known/agent-card.json',headers={'Authorization':'Bearer '+env['CP_SERVICE_TOKEN']})
                        if health.status_code==card.status_code==200:break
                    except httpx.TransportError:pass
                    if any(p.poll() is not None for p in processes):raise RuntimeError('Service stopped at startup')
                    time.sleep(.5)
                else:
                    raise TimeoutError('Services did not become ready')
                yield client, store
        except Exception:
            for log in logs:
                log.flush();log.seek(0);print(log.read()[-12000:],file=sys.stderr)
            raise
        finally:
            for process in processes:
                process.terminate()
            for process in processes:
                try:process.wait(timeout=10)
                except subprocess.TimeoutExpired:process.kill();process.wait()
            for log in logs:log.close()
            store.engine.dispose()


def sign_in(client, store, email):
    from careerpilot import accounts

    credentials = {'email': email, 'password': secrets.token_urlsafe(24)}
    client.post('/api/accounts', json=credentials).raise_for_status()
    client.post('/api/session', json=credentials).raise_for_status()
    owner = accounts.session_user(store.engine, client.cookies[accounts.SESSION_COOKIE])
    assert owner is not None
    return owner


def wait_for_run(client, run_id, timeout=180):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        response = client.get('/api/runs/' + run_id)
        response.raise_for_status()
        result = response.json()
        if result['status'] == 'completed':
            return result
        if result['status'] not in {'queued', 'running', 'retry_scheduled'}:
            raise RuntimeError(f"Run ended with status {result['status']}")
        time.sleep(.5)
    raise TimeoutError(f'Run exceeded the {timeout}-second deadline')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--research-python', type=Path)
    parser.add_argument('--inference', choices=['fixture','model'], default='fixture')
    parser.add_argument('--personal', action='store_true', help='Check the local workspace without accounts')
    args = parser.parse_args()
    if args.inference == 'model':
        from careerpilot.model_config import load_model_environment
        load_model_environment(ROOT/'.env')
        if not os.getenv('CP_CREW_MODEL'):
            parser.error('Configure CP_CREW_MODEL locally before model verification')
    try:
        research_python = locate_research_python(args.research_python)
    except ValueError as exc:
        parser.error(str(exc))

    from careerpilot.browser.mock_portal import portal

    with portal() as (origin, handler), local_services(research_python, args.inference, origin, personal=args.personal) as (client, store):
        assert client.get('/', follow_redirects=True).status_code==200
        assert client.get('/static/app.js').status_code==200
        if args.personal:
            assert client.get('/api/session').json()['personal']
            assert client.get('/api/runs').json() == []
            assert client.post('/api/accounts', json={}).status_code == 404
            assert client.get('/api/runs', headers={'Host': 'other.test'}).status_code == 403
            owner = 'local-owner'
        else:
            assert client.get('/api/runs').status_code == 401
            owner = sign_in(client, store, 'smoke@example.test')
        extracted=client.post('/api/resume/extract',json={'content_base64':base64.b64encode(fixture_pdf()).decode()})
        extracted.raise_for_status()
        assert 'Python and SQL' in extracted.json()['text'] and extracted.json()['verified'] is False
        payload={'profile':{'name':'Alex Morgan','email':'smoke@example.test','role':'Backend intern','skills':['Python','SQL','Git','FastAPI'],'experience_years':0,'locations':['Remote','Bengaluru','Hyderabad'],'verified':True},'architecture':'parallel','source':'fixtures','board':''}
        # The public run endpoint assesses shared live listings. Queue a synthetic
        # run in the isolated database to exercise both discovery MCP fixtures.
        run_id = store.create_run(payload, user_id=owner)
        result = wait_for_run(client, run_id)
        agents={e['agent'] for e in result['events']}
        assert {'ADK','CrewAI','A2A','mcp.jobs','mcp.documents'}<=agents,agents
        assert result['applications']==[], 'Search must not create speculative drafts'
        assert any(a['kind']=='shortlist' for a in result['artifacts'])
        def post(tool, body):
            response=client.post('/api/browser/'+tool,json=body)
            response.raise_for_status()
            return response.json()
        form=post('open',{'run_id':run_id,'url':origin+'/application'})
        session={'run_id':run_id,'session_id':form['session_id']}
        filled=post('fill',{**session,'schema_hash':form['schema_hash'],
            'answers':{'f0':'Alex Morgan','f1':'smoke@example.test','f2':'IN'}})
        assert not handler.submissions
        document=post('documents/upload',{'run_id':run_id,'filename':'resume.pdf',
            'content_base64':base64.b64encode(fixture_pdf()).decode()})
        post('upload',{**session,'schema_hash':filled['schema_hash'],'field_key':'f3','artifact_ref':document})
        form=post('advance',session)
        post('fill',{**session,'schema_hash':form['schema_hash'],
            'answers':{'f0':'My verified skills include Python and SQL.'}})
        prepared=post('prepare',session)
        assert prepared['status']=='awaiting_approval'
        assert client.post('/api/browser/submit',json={**session,'approval_id':'not-approved'}).status_code==409
        assert handler.submissions==0
        approval=post('approve',{'run_id':run_id,'snapshot_ref':prepared['snapshot_ref']})
        outcome=post('submit',{**session,'approval_id':approval['approval_id']})
        assert outcome['status']=='submitted' and outcome['receipt_text']=='Controlled mock receipt 001'
        assert client.post('/api/browser/submit',json={**session,'approval_id':approval['approval_id']}).status_code==409
        assert handler.submissions==1
        post('close',session)
        report=client.get('/api/runs/'+run_id+'/report').json()
        assert len(report['matches'])==7
        assert report['inference']==args.inference
        if not args.personal:
            client.post('/api/logout', json={}).raise_for_status()
            sign_in(client, store, 'other-smoke@example.test')
            assert client.get('/api/runs').json() == []
            assert client.get('/api/runs/' + run_id).status_code == 404
        print(json.dumps({'result':'PASS','frameworks':['Google ADK','CrewAI'],'transport':'A2A 0.3','mcp_servers':2,'jobs_after_deduplication':7,'audit_events':len(result['events']),'browser_submission':'controlled portal; approved, receipt observed, duplicate blocked','employer_submissions':0,'inference':args.inference,'crew_model':os.getenv('CP_CREW_MODEL') if args.inference=='model' else None},indent=2))


if __name__=='__main__':main()
