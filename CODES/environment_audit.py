"""Read-only host audit; package audit uses the existing tools image and network."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
failures = []

def run(label, args, timeout=120, required=True, allowed=(0,)):
    print('\n=== ' + label + ' ===', flush=True)
    try:
        p = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           text=True, errors='replace', timeout=timeout)
        print(p.stdout.rstrip(), flush=True)
        if p.returncode not in allowed:
            if required: failures.append(label)
            print('CHECK REQUIRED (exit %d)' % p.returncode)
        else: print('Command completed')
        return p
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(type(exc).__name__ + ': command unavailable or timed out')
        if required: failures.append(label)
        return None

def check(label, condition):
    print(label + ': ' + ('PASS' if condition else 'FAIL'), flush=True)
    if not condition: failures.append(label)

print('ERP V01 - environment and security evidence (batch 1)', flush=True)
print('E03: Owner declares personal, non-commercial project use. Eligibility recorded as owner declaration, not independently certified.')
run('Host Python', ['py','-3.12','--version'])
venv = ROOT / '.venv' / 'Scripts' / 'python.exe'
check('Host venv exists', venv.is_file())
if venv.is_file():
    run('Host venv Python', [str(venv),'-c','import sys; assert sys.version_info[:2]==(3,12) and sys.prefix!=sys.base_prefix; print(sys.version)'])
    run('Host venv pip', [str(venv),'-m','pip','--version'])
run('Compose version', ['docker','compose','version'])
run('Linux engine identity', ['docker','info','--format','OS={{.OSType}} CPU={{.NCPU}} RAM={{.MemTotal}}'])
for name in ('base.txt','dev.txt'):
    path=ROOT/'locks'/name
    if not path.is_file():
        check('Lock present '+name,False); continue
    raw=path.read_bytes()
    print(name+' SHA256 '+hashlib.sha256(raw).hexdigest())
    logical=raw.decode('utf-8-sig').replace('\\\r\n',' ').replace('\\\n',' ')
    rows=[s.strip() for s in logical.splitlines() if s.strip() and not s.lstrip().startswith(('#','--'))]
    check('Pinned hashed requirements '+name, bool(rows) and all(re.match(r'^[\w.\-]+(?:\[[^]]+\])?==[^\s;]+',s) and re.search(r'--hash=sha256:[0-9a-f]{64}\b',s) for s in rows))
run('Installed dependency consistency', ['docker','compose','exec','-T','web','python','-m','pip','check'])
run('Service image IDs', ['docker','compose','images'])
for name in ('postgres:18-bookworm','redis:8-alpine','python:3.12-slim-bookworm','erp-web','erp-worker','erp-tools'):
    run('Image identity '+name,['docker','image','inspect','--format','ID={{.Id}} RepoDigests={{json .RepoDigests}}',name])
print('Image identity captured; independent repeat-build comparison remains pending.')
run('Git version',['git','--version'])
for name in ('.env','.secrets/postgres_admin','.secrets/db_runtime','.secrets/db_migrator','.secrets/redis_password','.secrets/django_key'):
    p=run('Git ignore '+name,['git','check-ignore','--no-index','--',name],required=False)
    check('Ignored '+name,p is not None and p.returncode==0)
    p=run('Git tracked check '+name,['git','ls-files','--',name],required=False)
    check('Not tracked '+name,p is not None and p.returncode==0 and not p.stdout.strip())
# Do not print full docker inspect/config or credentials.
for name in ('.env','.secrets'):
    check('Docker context exclusion '+name, name in (ROOT/'.dockerignore').read_text().splitlines())
run('Kubernetes client',['kubectl','version','--client'],required=False)
p=run('Kubernetes contexts',['kubectl','config','get-contexts','-o','name'],required=False)
if p and p.returncode==0 and 'docker-desktop' in p.stdout.splitlines():
    run('Local Kubernetes cluster status',['kubectl','--context=docker-desktop','--request-timeout=5s','get','nodes'],timeout=15,required=False)
else: print('Local Docker Desktop Kubernetes context absent or unavailable; recorded, no cluster started.')
# Audit installed packages, not the host Python. Nonzero findings or failed retrieval are not passes.
run('Package vulnerability audit (installed tools environment)', ['docker','compose','run','--rm','--no-deps','tools','python','-m','pip_audit','--progress-spinner','off','--timeout','30'],timeout=300)
print('\nBatch 1 result: '+('REVIEW REQUIRED: '+', '.join(failures) if failures else 'PASS - executed checks only'))
print('Full S01 acceptance, audit dispositions if needed, and repeat-build comparison remain separate.')
sys.exit(1 if failures else 0)
