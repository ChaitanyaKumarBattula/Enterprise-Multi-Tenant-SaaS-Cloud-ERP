"""V18.2 invoice/payment tests; synthetic company and billing changes roll back."""
import django
django.setup()
from uuid import uuid4
from django.contrib.auth.hashers import make_password
from django.test import Client
from django.db import connection, transaction, DatabaseError
from django.urls import reverse
from apps.core.models import User
from apps.core.services import user_scope
def deny(c,sql,args,expected):
    try:
        with transaction.atomic(): c.execute(sql,args)
    except DatabaseError as exc: assert getattr(exc.__cause__,'sqlstate',None)==expected
    else: raise AssertionError('Unexpected permission or validation success')
owner=User.objects.get(username='saas_owner')
ordinary=User.objects.get(username='demo_ten001')
a=Client(enforce_csrf_checks=True); b=Client(enforce_csrf_checks=True)
assert a.login(username=owner.username,password='abc@123')
assert b.login(username=ordinary.username,password='abc@123')
url=reverse('owner_invoices')
assert Client().get(url).status_code==302
assert b.get(url).status_code==403
resp=a.get(url); assert resp.status_code==200 and 'no-store' in resp['Cache-Control']
assert a.post(url,{}).status_code==403
q='SELECT * FROM public.erp_owner_invoices()'
create='SELECT public.erp_owner_invoice_create(%s,%s,%s)'
pay='SELECT public.erp_owner_invoice_pay(%s,%s)'
with user_scope(ordinary):
    with connection.cursor() as c:
        deny(c,q,[],'42501'); deny(c,create,['TEN001','STANDARD',1],'42501'); deny(c,pay,[1,'PROBE'],'42501')
with connection.cursor() as c:
    c.execute("SELECT has_table_privilege(current_user,'public.erp_subscription_invoice','SELECT,INSERT,UPDATE,DELETE,TRUNCATE')")
    assert c.fetchone()==(False,)
suffix=uuid4().hex[:12]; code='B'+suffix.upper(); ref='PROBE_'+suffix.upper()
with user_scope(owner):
    with connection.cursor() as c:
        c.execute('SELECT public.erp_owner_onboard(%s,%s,%s,%s,%s,%s,%s)',[code,'Synthetic billing probe','IT services',suffix+'@example.invalid','bill_'+suffix,make_password('probe-password',hasher='pbkdf2_sha256'),'Mysuru'])
        c.execute('SELECT * FROM public.erp_owner_plans()'); plan,price,limit,rev=c.fetchone()
        deny(c,create,[code,plan,rev+1],'23514')
        c.execute(create,[code,plan,rev]); iid=c.fetchone()[0]
        deny(c,create,[code,plan,rev],'23505')
        c.execute(q); row=next(r for r in c.fetchall() if r[0]==iid)
        assert row[1:6]==(code,plan,price,limit,'PENDING')
        c.execute('SELECT public.erp_owner_plan_update(%s,%s,%s,%s,%s)',[plan,price-1 if price>1 else price+1,limit,rev,'Invoice snapshot probe'])
        deny(c,pay,[iid,'bad reference'],'23514')
        c.execute(pay,[iid,ref]); deny(c,pay,[iid,ref],'23514')
        c.execute(q); row=next(r for r in c.fetchall() if r[0]==iid)
        assert row[3:6]==(price,limit,'PAID') and row[7] is not None and row[8]==ref
        c.execute('SELECT * FROM public.erp_owner_audit(%s,%s,%s)',[code,'PAYMENT_CONFIRM',9223372036854775807]); assert c.fetchone()[1]==owner.pk
        c.execute('SELECT * FROM public.erp_owner_directory()'); assert next(r for r in c.fetchall() if r[0]==code)[3]=='CONFIGURING'
    transaction.set_rollback(True)
with user_scope(owner):
    with connection.cursor() as c:
        c.execute(q); assert all(r[0]!=iid for r in c.fetchall())
a.logout(); b.logout()
print('V18.2 initial invoice, price snapshot, simulated payment, duplicate/stale denial, audit, rollback, privacy, CSRF and owner-only access PASS')
