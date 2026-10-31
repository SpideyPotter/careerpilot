"""Start both services in one environment and exercise the real protocol path."""
import json
import io
import base64
import os
from pathlib import Path
import secrets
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


def main():
    with tempfile.TemporaryDirectory(prefix="careerpilot-smoke-") as temp:
        env={**os.environ,"CP_DATABASE_URL":"sqlite:///"+str(Path(temp)/"smoke.db"),"CP_INFERENCE":"fixture",
             "CP_API_TOKEN":secrets.token_hex(20),"CP_SERVICE_TOKEN":secrets.token_hex(20),
             "CP_RESEARCH_URL":"http://127.0.0.1:19001/","OTEL_SDK_DISABLED":"true"}
        logs=[];processes=[]
        try:
            for executable,module,port in [(ROOT/".venv-crew/bin/python","careerpilot.a2a_server:app",19001),(Path(sys.executable),"careerpilot.api:app",18000)]:
                log=open(Path(temp)/f"{port}.log","w+");logs.append(log)
                processes.append(subprocess.Popen([str(executable),"-m","uvicorn",module,"--host","127.0.0.1","--port",str(port)],cwd=ROOT,env=env,stdout=log,stderr=log))
            with httpx.Client(base_url="http://127.0.0.1:18000",trust_env=False,timeout=150,headers={"Authorization":"Bearer "+env["CP_API_TOKEN"]}) as client:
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
                else:raise TimeoutError('Services did not become ready')
                assert client.get('/').status_code==200
                assert client.get('/static/app.js').status_code==200
                assert client.get('/api/runs',headers={'Authorization':'invalid'}).status_code==401
                extracted=client.post('/api/resume/extract',json={'content_base64':base64.b64encode(fixture_pdf()).decode()})
                extracted.raise_for_status()
                assert 'Python and SQL' in extracted.json()['text'] and extracted.json()['verified'] is False
                payload={'profile':{'name':'Alex Morgan','email':'smoke@example.test','role':'Backend intern','skills':['Python','SQL','Git','FastAPI'],'experience_years':0,'locations':['Remote','Bengaluru','Hyderabad'],'verified':True},'architecture':'parallel','source':'fixtures','board':''}
                created=client.post('/api/runs',json=payload);created.raise_for_status();run_id=created.json()['run_id']
                deadline=time.monotonic()+180
                while time.monotonic()<deadline:
                    result=client.get('/api/runs/'+run_id).json()
                    if result['status'] not in {'queued','running'}:break
                    time.sleep(.5)
                assert result['status']=='completed',result
                agents={e['agent'] for e in result['events']}
                assert {'ADK','CrewAI','A2A','mcp.jobs','mcp.documents'}<=agents,agents
                a=result['applications'][0]
                body={'version':a['version'],'payload_hash':a['payload_hash']}
                assert client.post('/api/applications/'+a['id']+'/submit',json=body).status_code==409
                response=client.post('/api/applications/'+a['id']+'/approve',json=body);response.raise_for_status();a=response.json()
                body={'version':a['version'],'payload_hash':a['payload_hash']}
                response=client.post('/api/applications/'+a['id']+'/submit',json=body);response.raise_for_status();a=response.json()
                assert a['status']=='submitted' and a['receipt'].startswith('mock-')
                assert client.post('/api/applications/'+a['id']+'/submit',json=body).json()['receipt']==a['receipt']
                report=client.get('/api/runs/'+run_id+'/report').json()
                assert len(report['matches'])==7
                print(json.dumps({'result':'PASS','frameworks':['Google ADK','CrewAI'],'transport':'A2A 0.3','mcp_servers':2,'jobs_after_deduplication':7,'audit_events':len(result['events']),'mock_submission':'approved, recorded, idempotent','inference':'fixture; no paid model calls'},indent=2))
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


if __name__=='__main__':main()
