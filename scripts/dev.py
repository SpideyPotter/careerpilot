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
    parser.add_argument('--research-python',default='.venv-review-crew/bin/python')
    args=parser.parse_args()
    root=Path(__file__).resolve().parents[1];os.chdir(root)
    load_dotenv(root/'.env',override=False)
    for key in ['CP_SERVICE_TOKEN','CP_API_TOKEN']:
        if not os.getenv(key):
            value=secrets.token_hex(32)
            set_key(root/'.env',key,value)
            os.environ[key]=value
    (root/'.env').chmod(0o600)
    env=dict(os.environ)
    env.setdefault('CP_INFERENCE','model' if env.get('GEMINI_API_KEY') or env.get('GOOGLE_API_KEY') else 'fixture')
    env.setdefault('CP_RESEARCH_URL','http://127.0.0.1:9001/')
    env.setdefault('PLAYWRIGHT_BROWSERS_PATH',str(root/'data/playwright'))
    env.setdefault('CP_ENABLE_BROWSER_SUBMIT','0')
    processes=[]
    try:
        processes.append(subprocess.Popen([str((root/args.research_python).absolute()),'-m','uvicorn',
            'careerpilot.a2a_server:app','--host','127.0.0.1','--port','9001'],env=env))
        processes.append(subprocess.Popen([sys.executable,'-m','uvicorn','careerpilot.api:app',
            '--host',args.host,'--port',str(args.port)],env=env))
        print(f'GUI listening on {args.host}:{args.port}; access token stored as CP_API_TOKEN in .env.',flush=True)
        print('Research service is private on 127.0.0.1:9001. Browser submission remains approval-gated.',flush=True)
        while all(p.poll() is None for p in processes):time.sleep(.5)
        return 1
    finally:
        for p in processes:
            if p.poll() is None:p.terminate()
        for p in processes:
            try:p.wait(timeout=10)
            except subprocess.TimeoutExpired:p.kill();p.wait()


if __name__=='__main__':raise SystemExit(main())
