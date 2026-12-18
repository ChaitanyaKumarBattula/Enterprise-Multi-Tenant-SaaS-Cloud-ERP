"""Rollback-only V18.4 owner history and entitlement integration."""
import django
django.setup()
from pathlib import Path
DEMO_PASSWORD=(Path("/run/secrets")/"demo_password").read_text().strip()
from uuid import uuid4
from django.contrib.auth.hashers import make_password
from django.db import connection,transaction,DatabaseError
from django.test import Client
from django.urls import reverse
from apps.core.models import User
from apps.core.services import user_scope,has_permission
owner=User.objects.get(username='saas_owner'); ordinary=User.objects.get(username='demo_ten001')
key=uuid4().hex[:12]; code='H'+key.upper(); username='history_'+key
history='SELECT * FROM public.erp_owner_billing_history(%s)'
with user_scope(ordinary):
    with connection.cursor() as c:
        for query,args in [(history,['']),('SELECT * FROM public.erp_owner_seat_summary()',[])]:
            try:
                with transaction.atomic(): c.execute(query,args)
            except DatabaseError as e: assert getattr(e.__cause__,'sqlstate',None)=='42501',str(e)
            else: raise AssertionError('Ordinary user obtained billing history')
with user_scope(owner):
    with connection.cursor() as c:
        def scope(user,tid=''):
            c.execute("SELECT set_config('erp.user_id',%s,true),set_config('erp.tenant_id',%s,true)",[str(user.pk),str(tid)])
        c.execute('SELECT public.erp_owner_onboard(%s,%s,%s,%s,%s,%s,%s)',[code,'Billing history probe','IT',key+'@example.invalid',username,make_password('probe-password',hasher='pbkdf2_sha256'),'Mysuru']); tid=c.fetchone()[0]
        admin=User.objects.get(username=username)
        c.execute('SELECT * FROM public.erp_owner_plans()'); plans={r[0]:r for r in c.fetchall()}; standard=plans['STANDARD']; enterprise=plans['ENTERPRISE']
        c.execute('SELECT public.erp_owner_plan_update(%s,%s,%s,%s,%s)',['STANDARD',standard[1],1,standard[3],'Seat probe']); rev=standard[3]+1
        c.execute('SELECT public.erp_owner_invoice_create(%s,%s,%s)',[code,'STANDARD',rev]); iid=c.fetchone()[0]
        c.execute('SELECT public.erp_owner_invoice_pay(%s,%s)',[iid,'HIST_'+key]); c.execute('SELECT public.erp_owner_control(%s,%s,%s,%s,%s)',[code,'ACTIVATE','','probe',None])
        for module in ['M03','M08']:
            c.execute('SELECT * FROM public.erp_owner_modules(%s)',[code]); row=next(r for r in c.fetchall() if r[0]==module)
            if not row[1]: c.execute('SELECT public.erp_owner_control(%s,%s,%s,%s,%s)',[code,'ENABLE',module,'probe',row[2]])
        scope(admin,tid); assert has_permission(admin,'workspace.view') and has_permission(admin,'employee.view') and not has_permission(admin,'finance.manage')
        scope(owner); c.execute('SELECT * FROM public.erp_owner_seat_summary()'); assert next(r for r in c.fetchall() if r[0]==code)==(code,'STANDARD',1,1)
        c.execute('SELECT public.erp_owner_invoice_renew(%s,%s,%s)',[code,'ENTERPRISE',enterprise[3]]); rid=c.fetchone()[0]
        c.execute(history,[code]); rows=c.fetchall(); assert len(rows)==2 and rows[0][0]==rid and rows[0][5]=='PENDING' and rows[1][5]=='PAID'
        c.execute('SELECT public.erp_owner_invoice_pay(%s,%s)',[rid,'RENEW_H_'+key]); c.execute(history,[code]); rows=c.fetchall(); assert rows[0][10]==rows[1][11] and rows[0][9] and not rows[1][9]
        scope(admin,tid); assert not has_permission(admin,'finance.manage'), 'Prepaid renewal granted future entitlement early'
    transaction.set_rollback(True)
assert not User.objects.filter(username=username).exists()
a=Client(); b=Client(); assert a.login(username='saas_owner',password=DEMO_PASSWORD); assert b.login(username='demo_ten001',password=DEMO_PASSWORD)
url=reverse('owner_invoices'); response=a.get(url); assert response.status_code==200 and b'Billing history and reconciliation' in response.content and 'no-store' in response['Cache-Control']; assert b.get(url).status_code==403
a.logout(); b.logout()
print('V18.4 billing history, owner-only read, price periods, current plan module denial, one-seat admission, prepaid renewal isolation, rollback and HTTP privacy PASS')
