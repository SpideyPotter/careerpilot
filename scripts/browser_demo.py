"""Run an actual Forms MCP / Chromium application on a controlled local portal."""
import asyncio
from importlib.metadata import version
import json
import os
from pathlib import Path
import time
import uuid
from careerpilot.browser.mock_portal import portal
from careerpilot.browser.documents import register_document
from careerpilot.browser.ledger import approve_snapshot
from careerpilot.contracts import ArtifactRef
from careerpilot.mcp_client import FormsClient
from careerpilot.store import Store


async def demonstrate(store, run_id, origin, folder):
    transcript=[]
    async with FormsClient() as forms:
        async def call(name, **kwargs):
            started=time.time()
            value=await forms.call(name,{'run_id':run_id,**kwargs})
            transcript.append({'tool':name,'output':value,'duration_seconds':time.time()-started})
            (folder/'steps.json').write_text(json.dumps(transcript,indent=2))
            return value
        first=await call('open_session',url=origin+'/application')
        sid=first['session_id']
        answers={f['key']:('Alex' if f['label'].startswith('Name') else 'alex@example.test' if f['type']=='email' else 'IN')
                 for f in first['fields'] if f['type']!='file'}
        await call('fill_fields',session_id=sid,schema_hash=first['schema_hash'],answers=answers)
        from pypdf import PdfWriter
        document_folder=Path('data/documents');document_folder.mkdir(parents=True,exist_ok=True,mode=0o700)
        document_path=document_folder/(run_id+'.pdf')
        writer=PdfWriter();writer.add_blank_page(width=612,height=792);writer.write(document_path)
        document_path.chmod(0o600)
        document=register_document(store,run_id,document_path.name)
        await call('upload_resume',session_id=sid,schema_hash=first['schema_hash'],field_key='f3',artifact_ref=document.model_dump())
        second=await call('advance_form',session_id=sid)
        await call('fill_fields',session_id=sid,schema_hash=second['schema_hash'],answers={'f0':'My verified skills include Python.'})
        reviewed=await call('prepare_application',session_id=sid)
        approval=approve_snapshot(store,run_id,ArtifactRef.model_validate(reviewed['snapshot_ref']))
        outcome=await call('submit_application',session_id=sid,approval_id=approval['approval_id'])
        await call('close_session',session_id=sid)
        return outcome


def main():
    experiment=uuid.uuid4().hex;folder=Path('data/agent-evaluations/browser')/experiment
    folder.mkdir(parents=True,mode=0o700)
    os.environ['CP_DATABASE_URL']='sqlite:///'+str((folder/'blackboard.db').absolute())
    store=Store();run_id=store.create_run({'source':'controlled_mock','experiment':experiment})
    started=time.time();record={'run_id':run_id,'inference':'none','reported_token_usage':None,'cost_usd':None,
        'playwright_version':version('playwright'),'started':started}
    try:
        with portal() as (origin,handler):
            os.environ.update(CP_FORM_ALLOWED_ORIGINS=origin,CP_FORM_TEST_MODE='1',CP_FORM_MOCK_ORIGIN=origin,
                              CP_ENABLE_BROWSER_SUBMIT='1')
            outcome=asyncio.run(demonstrate(store,run_id,origin,folder))
            record.update(status=outcome['status'],outcome=outcome,mock_submissions=handler.submissions,
                          employer_submissions=0)
    except Exception as exc:
        record.update(status='failed',error_type=type(exc).__name__)
        raise
    finally:
        record.update(ended=time.time(),duration_seconds=time.time()-started)
        for name,value in [('report.json',record),('artifacts.json',store.artifact_list(run_id)),('events.json',store.event_list(run_id))]:
            path=folder/name;path.write_text(json.dumps(value,indent=2));path.chmod(0o600)
        store.engine.dispose()
    print(json.dumps({'report':str(folder/'report.json'),'status':record['status'],'mock_submissions':record['mock_submissions']}))


if __name__=='__main__':main()
