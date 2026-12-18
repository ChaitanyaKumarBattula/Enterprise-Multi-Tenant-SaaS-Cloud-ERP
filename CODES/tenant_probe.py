import os
import django
from pathlib import Path
import psycopg
from psycopg.errors import InsufficientPrivilege, ForeignKeyViolation
from django.test import Client
from django.db import connection, IntegrityError
django.setup()
from apps.core.management.commands.tenant_operator import DEMO
from apps.core.models import Tenant, User, Branch, Warehouse
from apps.core.tenant_operations import provision, set_lifecycle
from django.db import transaction
from django.core.exceptions import ValidationError

# Run from tools (migrator); probe actual runtime role in independent connections.
# No persisted mutations except synthetic fixtures seeded separately.
def secret(n): return (Path('/run/secrets')/n).read_text().strip()
rows=[]
for code,name,industry,city,nd,nw in DEMO:
    t=Tenant.objects.get(code=code); u=User.objects.get(username='demo_'+code.lower())
    assert t.active, f'{code} is not active; probe requires active synthetic fixtures'
    rows.append((t.pk,u.pk,nd,nw))
a,b,c=rows
with transaction.atomic():
    t=provision('TEN001','demo_ten001','Bengaluru',['unused on replay'],1)
    assert t.pk==a[0]
    transaction.set_rollback(True)
print('Idempotent provisioning PASS')
with psycopg.connect(host='db',dbname='p06_erp',user='p06_runtime',password=secret('db_runtime')) as db:
    assert db.execute('SELECT count(*) FROM core_tenant').fetchone()[0]==0
    assert db.execute('SELECT count(*) FROM core_branch').fetchone()[0]==0
    db.execute("SELECT set_config('erp.user_id',%s,true),set_config('erp.tenant_id',%s,true)",(str(a[1]),str(a[0])))
    assert db.execute('SELECT id FROM core_tenant').fetchall()==[(a[0],)]
    assert db.execute('SELECT count(*) FROM core_department').fetchone()[0]==a[2]
    assert db.execute('SELECT count(*) FROM core_warehouse').fetchone()[0]==a[3]
    db.execute("SELECT set_config('erp.tenant_id',%s,true)",(str(b[0]),))
    assert db.execute('SELECT count(*) FROM core_department').fetchone()[0]==0
    db.rollback()
    assert db.execute('SELECT count(*) FROM core_tenant').fetchone()[0]==0
    try: db.execute('UPDATE core_tenant SET name=name')
    except InsufficientPrivilege: db.rollback()
    else: raise AssertionError('Runtime write unexpectedly allowed')
print('Database tenant isolation, transaction reset and runtime write denial PASS')
try:
    with transaction.atomic():
        Warehouse.objects.create(tenant_id=a[0],branch=Branch.objects.get(tenant_id=b[0],code='HQ'),code='INVALID-PROBE',name='Invalid probe')
        # The composite constraint is immediate; rollback even if the constraint is absent.
        transaction.set_rollback(True)
except IntegrityError:
    print('Cross-tenant warehouse foreign key denial PASS')
else:
    raise AssertionError('Cross-tenant warehouse foreign key not enforced')
# Avoid committing lifecycle changes to the existing fixtures. Runtime suspension
# revocation is a separate acceptance test still pending.
with transaction.atomic():
    t=set_lifecycle('TEN001','SUSPEND','Rollback-only lifecycle probe'); assert not t.active
    t=set_lifecycle('TEN001','REACTIVATE','Rollback-only lifecycle probe'); assert t.active
    transaction.set_rollback(True)
print('Lifecycle transition logic PASS (rolled back; runtime suspension test pending)')
