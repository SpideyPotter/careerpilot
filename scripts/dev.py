"""Run API + research service. Bind only to localhost by default."""
import os
from pathlib import Path
import secrets
import subprocess
import sys
import time

root=Path(__file__).resolve().parents[1]
os.chdir(root)
env={**os.environ}
env.setdefault('CP_SERVICE_TOKEN',secrets.token_hex(24))
env.setdefault('CP_INFERENCE','fixture')
processes=[]
try:
    processes.append(subprocess.Popen([str(root/'.venv-crew/bin/python'),'-m','uvicorn','careerpilot.a2a_server:app','--host','127.0.0.1','--port','9001'],env=env))
    processes.append(subprocess.Popen([sys.executable,'-m','uvicorn','careerpilot.api:app','--host','127.0.0.1','--port','8000'],env=env))
    print('CareerPilot will be available at http://localhost:8000 after both services start.',flush=True)
    print('Live Greenhouse search available • deterministic matching • local submissions are mock only. Press Ctrl+C to stop.',flush=True)
    while all(p.poll() is None for p in processes):time.sleep(.5)
finally:
    for p in processes:p.terminate()
    for p in processes:
        try:p.wait(timeout=10)
        except subprocess.TimeoutExpired:p.kill();p.wait()
