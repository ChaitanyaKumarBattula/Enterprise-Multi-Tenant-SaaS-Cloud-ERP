from pathlib import Path
import secrets
root=Path(__file__).resolve().parents[1]
p=root/'.env'
if not p.exists():
    p.write_text((root/'.env.example').read_text()+ 'POSTGRES_PASSWORD=admin@123\nDB_MIGRATOR_PASSWORD=abc@123\nDB_RUNTIME_PASSWORD=abc@123\nREDIS_PASSWORD='+secrets.token_urlsafe(32)+'\nDJANGO_SECRET_KEY='+secrets.token_urlsafe(48)+'\n',encoding='utf-8')
values=dict(line.split('=',1) for line in p.read_text().splitlines() if '=' in line and not line.startswith('#'))
s=root/'.secrets'; s.mkdir(exist_ok=True)
for name,key in {'postgres_admin':'POSTGRES_PASSWORD','db_migrator':'DB_MIGRATOR_PASSWORD','db_runtime':'DB_RUNTIME_PASSWORD','redis_password':'REDIS_PASSWORD','django_key':'DJANGO_SECRET_KEY'}.items():
    f=s/name
    if f.exists() and f.read_text()!=values[key]: raise SystemExit('Secret mismatch: '+name+'; review existing volume before rotating credentials')
    if not f.exists(): f.write_text(values[key],encoding='ascii')
print('Local configuration prepared (values hidden).')
