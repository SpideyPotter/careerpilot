"""Run control/GUI and separate CrewAI service; expose GUI with --host 0.0.0.0."""
import argparse
import os
from pathlib import Path
import secrets
import subprocess
import sys
import time
from dotenv import load_dotenv, set_key


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--host',default='127.0.0.1')
    parser.add_argument('--port',type=int,default=8000)
    parser.add_argument('--research-python',help='Python executable in the separate CrewAI environment')
    parser.add_argument('--inference',choices=['fixture','model'],help='Override CP_INFERENCE; defaults to fixture')
    args=parser.parse_args()
    root=Path(__file__).resolve().parents[1];os.chdir(root)
    load_dotenv(root/'.env',override=False)
    research_python = Path(args.research_python) if args.research_python else next(
        (path for path in [root/'.venv-crew/bin/python',root/'.venv-review-crew/bin/python',root/'.venv-research/bin/python']
         if path.is_file()),root/'.venv-crew/bin/python')
    if not research_python.is_file():
        parser.error('Create the CrewAI environment or supply --research-python')
    # The service token is used for local control-to-research calls.
    for key in ['CP_SERVICE_TOKEN']:
        if not os.getenv(key):
            value=secrets.token_hex(32)
            set_key(root/'.env',key,value)
            os.environ[key]=value
    if (root/'.env').exists():
        (root/'.env').chmod(0o600)
    env=dict(os.environ)
    env['CP_INFERENCE']=args.inference or env.get('CP_INFERENCE','fixture')
    if env['CP_INFERENCE']=='model' and not env.get('CP_CREW_MODEL'):
        parser.error('Configure CP_CREW_MODEL in local .env before using model inference')
    env.setdefault('CP_RESEARCH_URL','http://127.0.0.1:9001/')
    env.setdefault('PLAYWRIGHT_BROWSERS_PATH',str(root/'data/playwright'))
    env.setdefault('CP_ENABLE_BROWSER_SUBMIT','0')
    processes=[]
    try:
        processes.append(subprocess.Popen([str(research_python.absolute()),'-m','uvicorn',
            'careerpilot.a2a_server:app','--host','127.0.0.1','--port','9001'],env=env))
        processes.append(subprocess.Popen([sys.executable,'-m','uvicorn','careerpilot.api:app',
            '--host',args.host,'--port',str(args.port)],env=env))
        print(f'GUI listening on {args.host}:{args.port}; sign in to access private records.',flush=True)
        print('Research service is private on 127.0.0.1:9001. Browser submission remains approval-gated.',flush=True)
        print(f'Inference: {env["CP_INFERENCE"]}.',flush=True)
        while all(p.poll() is None for p in processes):time.sleep(.5)
        return 1
    finally:
        for p in processes:
            if p.poll() is None:p.terminate()
        for p in processes:
            try:p.wait(timeout=10)
            except subprocess.TimeoutExpired:p.kill();p.wait()


if __name__=='__main__':raise SystemExit(main())
