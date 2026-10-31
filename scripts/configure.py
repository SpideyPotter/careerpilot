"""Create local deployment secrets without overwriting an existing .env."""
from pathlib import Path
import os
import secrets

path=Path(__file__).resolve().parents[1]/'.env'
fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
with os.fdopen(fd,'w') as f:
    for name in ['CP_API_TOKEN','CP_SERVICE_TOKEN','CP_DB_PASSWORD']:
        f.write(name+'='+secrets.token_hex(24)+'\n')
print('Created .env with random deployment secrets. Use CP_API_TOKEN to unlock the dashboard.')
