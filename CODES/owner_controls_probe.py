"""Runtime-role checks, synthetic onboarding and lifecycle rollback only."""
import django
django.setup()
from django.test import Client
from django.urls import reverse
from django.db import connection, DatabaseError, transaction
from django.contrib.auth.hashers import make_password
from apps.core.models import User, Tenant
from apps.core.services import user_scope, has_permission
from uuid import uuid4

owner=User.objects.get(username='saas_owner')
ordinary=User.objects.get(username='demo_ten001')
client=Client(enforce_csrf_checks=True); other=Client(enforce_csrf_checks=True)
assert client.login(username=owner.username,password='abc@123')
assert other.login(username=ordinary.username,password='abc@123')
url=reverse('owner_control',args=['TEN001'])
assert Client().get(url).status_code==302
assert other.get(url).status_code==403
assert client.get(url).status_code==200
assert client.post(url,{'action':'SUSPEND','reason':'probe'}).status_code==403
assert client.get(reverse('owner_control',args=['DOES-NOT-EXIST'])).status_code==404

def denied(c,sql,args,state='23514'):
    try:
        with transaction.atomic(): c.execute(sql,args)
    except DatabaseError as exc:
        assert getattr(exc.__cause__,'sqlstate',None)==state, str(exc)
    else: raise AssertionError('Invalid control allowed')

control='SELECT public.erp_owner_control(%s,%s,%s,%s,%s)'
with user_scope(ordinary):
    with connection.cursor() as c:
        denied(c,control,['TEN001','SUSPEND','','probe',None],'42501')
        denied(c,'SELECT * FROM public.erp_owner_modules(%s)',['TEN001'],'42501')
        denied(c,'UPDATE public.core_modulesetting SET enabled=true',[],'42501')

key=uuid4().hex[:12]; code='V173-'+key.upper(); username='v173_'+key
with user_scope(owner):
    with connection.cursor() as c:
        c.execute('SELECT public.erp_owner_onboard(%s,%s,%s,%s,%s,%s,%s)',[code,'Disposable controls probe','IT',key+'@example.invalid',username,make_password('probe-password',hasher='pbkdf2_sha256'),'Mysuru']); tid=c.fetchone()[0]
        def change(action,module='',revision=None): c.execute(control,[code,action,module,'Rollback-only probe',revision])
        def invalid(action,module='',revision=None): denied(c,control,[code,action,module,'Rollback-only probe',revision])
        def modules():
            c.execute('SELECT * FROM public.erp_owner_modules(%s)',[code]); return {m:(enabled,rev) for m,enabled,rev in c.fetchall()}
        def status():
            c.execute('SELECT * FROM public.erp_owner_directory()'); return next(r[3] for r in c.fetchall() if r[0]==code)
        def scope(user_id,tenant_id=''):
            c.execute("SELECT set_config('erp.user_id',%s,true),set_config('erp.tenant_id',%s,true)",[str(user_id),str(tenant_id)])
        assert status()=='CONFIGURING'
        assert {m for m,(enabled,rev) in modules().items() if enabled}=={'M01','M10','M12'}
        invalid('SUSPEND'); invalid('DISABLE','M01',1); invalid('ENABLE','M07',1); invalid('ENABLE','M02',1); invalid('ENABLE','M11',1)
        change('ENABLE','M03',1); change('ENABLE','M02',1); invalid('DISABLE','M03',2)
        change('ENABLE','M04',1); change('ENABLE','M06',1); change('ENABLE','M07',1); invalid('DISABLE','M06',2)
        invalid('ENABLE','M03',1); change('ACTIVATE'); assert status()=='ACTIVE'; invalid('ACTIVATE')
        admin=User.objects.get(username=username); scope(admin.pk,tid)
        assert has_permission(admin,'employee.manage') and has_permission(admin,'hr.manage') and has_permission(admin,'sales.manage')
        assert not has_permission(admin,'finance.manage') and not has_permission(admin,'reporting.view')
        scope(owner.pk); change('DISABLE','M07',2); scope(admin.pk,tid)
        assert not has_permission(admin,'sales.manage')
        scope(owner.pk); change('SUSPEND'); assert status()=='SUSPENDED'; scope(admin.pk,tid)
        assert not has_permission(admin,'workspace.view') and not Tenant.objects.filter(pk=tid).exists()
        scope(owner.pk); change('REACTIVATE'); assert status()=='ACTIVE'
        assert modules()['M07']==(False,3)
        scope(admin.pk,tid); assert has_permission(admin,'workspace.view') and not has_permission(admin,'sales.manage')
    transaction.set_rollback(True)
assert not User.objects.filter(username=username).exists()
client.logout(); other.logout()
print('V17.3 runtime owner lifecycle, mandatory modules, dependency and stale revision denial, entitlement permission, suspension, rollback, CSRF and privilege separation PASS')
