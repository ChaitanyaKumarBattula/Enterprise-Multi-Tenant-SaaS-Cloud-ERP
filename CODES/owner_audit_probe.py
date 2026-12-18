"""V17.4 runtime regression; disposable onboarding and control changes rolled back."""
import django
django.setup()
from django.test import Client
from django.db import connection, DatabaseError, transaction
from django.urls import reverse
from django.contrib.auth.hashers import make_password
from apps.core.models import User
from apps.core.services import user_scope
from uuid import uuid4
owner=User.objects.get(username='saas_owner')
ordinary=User.objects.get(username='demo_ten001')
a=Client(enforce_csrf_checks=True); b=Client(enforce_csrf_checks=True)
assert a.login(username=owner.username,password='abc@123')
assert b.login(username=ordinary.username,password='abc@123')
url=reverse('owner_audit')
assert Client().get(url).status_code==302
assert b.get(url).status_code==403
response=a.get(url)
assert response.status_code==200 and 'no-store' in response['Cache-Control']
assert a.get(url,{'before':'0'}).status_code==400
assert a.post(url,{}).status_code==403
q='SELECT * FROM public.erp_owner_audit(%s,%s,%s)'
limit=9223372036854775807
with user_scope(ordinary):
    with connection.cursor() as c:
        try:
            with transaction.atomic(): c.execute(q,['','',limit])
        except DatabaseError as exc: assert getattr(exc.__cause__,'sqlstate',None)=='42501'
        else: raise AssertionError('Non-owner audit read permitted')
with connection.cursor() as c:
    c.execute("SELECT has_table_privilege(current_user,'public.erp_platform_owner_event','SELECT,INSERT,UPDATE,DELETE,TRUNCATE')")
    assert c.fetchone()==(False,)
key=uuid4().hex[:12]; code='AUD-'+key.upper(); username='audit_'+key
with user_scope(owner):
    with connection.cursor() as c:
        c.execute('SELECT public.erp_owner_onboard(%s,%s,%s,%s,%s,%s,%s)',[code,'Disposable owner audit','IT',key+'@example.invalid',username,make_password('probe-password',hasher='pbkdf2_sha256'),'Mysuru'])
        c.fetchone()
        for action,module,rev in [('ACTIVATE','',None),('ENABLE','M04',1),('SUSPEND','',None),('REACTIVATE','',None)]:
            c.execute('SELECT public.erp_owner_control(%s,%s,%s,%s,%s)',[code,action,module,'Audit probe',rev])
        c.execute(q,[code,'',limit]); rows=c.fetchall()
        assert [x[2] for x in rows]==['REACTIVATE','SUSPEND','ENABLE_M04','ACTIVATE','CLIENT_ONBOARD']
        assert all(x[1]==owner.pk and x[3]==code and x[4] for x in rows)
        c.execute(q,[code,'ENABLE_M04',limit]); assert len(c.fetchall())==1
        c.execute(q,[code,'',rows[1][0]]); assert len(c.fetchall())==3
        c.execute(q,['NONEXISTENT-'+key.upper(),'ACTIVATE',limit]); assert not c.fetchall()
    transaction.set_rollback(True)
assert not User.objects.filter(username=username).exists()
assert b'No matching events.' in a.get(url,{'code':code}).content
a.logout(); b.logout()
print('V17.4 owner audit, actor/company/action trace, filtering, cursor, rollback, privacy and privilege separation PASS')
