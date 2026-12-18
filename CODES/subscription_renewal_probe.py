"""Runtime role, rollback-only renewal and boundary checks."""
import django
django.setup()
from datetime import datetime,timedelta
from zoneinfo import ZoneInfo
from uuid import uuid4
from django.contrib.auth.hashers import make_password
from django.db import connection,transaction,DatabaseError
from apps.core.models import User
from apps.core.services import user_scope,has_permission
owner=User.objects.get(username='saas_owner')
ordinary=User.objects.get(username='demo_ten001')
key=uuid4().hex[:12]; code='R'+key.upper(); username='renew_'+key
now=datetime.now(ZoneInfo('Asia/Kolkata')).date()
create='SELECT public.erp_owner_invoice_create(%s,%s,%s)'
renew='SELECT public.erp_owner_invoice_renew(%s,%s,%s)'
pay='SELECT public.erp_owner_invoice_pay(%s,%s)'
status='SELECT * FROM public.erp_owner_subscription_status(%s)'
def deny(c,q,args,state):
    try:
        with transaction.atomic(): c.execute(q,args)
    except DatabaseError as e: assert getattr(e.__cause__,'sqlstate',None)==state,str(e)
    else: raise AssertionError('Unexpected success')
with user_scope(ordinary):
    with connection.cursor() as c:
        deny(c,status,[now],'42501'); deny(c,renew,['TEN001','STANDARD',1],'42501')
with user_scope(owner):
    with connection.cursor() as c:
        def scope(user,tenant=''):
            c.execute("SELECT set_config('erp.user_id',%s,true),set_config('erp.tenant_id',%s,true)",[str(user.pk),str(tenant)])
        def state(day):
            c.execute(status,[day]); return next(r for r in c.fetchall() if r[0]==code)
        c.execute('SELECT public.erp_owner_onboard(%s,%s,%s,%s,%s,%s,%s)',[code,'Renewal probe','IT',key+'@example.invalid',username,make_password('probe-password',hasher='pbkdf2_sha256'),'Mysuru']); tid=c.fetchone()[0]
        admin=User.objects.get(username=username)
        c.execute('SELECT * FROM public.erp_owner_plans()'); plan,price,limit,rev=c.fetchone()
        deny(c,renew,[code,plan,rev],'23514')
        c.execute(create,[code,plan,rev]); iid=c.fetchone()[0]
        assert state(now)[2]=='AWAITING_PAYMENT'
        c.execute('SELECT public.erp_owner_control(%s,%s,%s,%s,%s)',[code,'ACTIVATE','','probe',None])
        scope(admin,tid); assert not has_permission(admin,'workspace.view')
        scope(owner); c.execute(pay,[iid,'INIT_'+key]); expiry=state(now)[3]
        assert state(expiry-timedelta(days=30))[5]=='30-day reminder'
        assert state(expiry-timedelta(days=15))[5]=='15-day reminder'
        assert state(expiry-timedelta(days=7))[5]=='7-day reminder'
        assert state(expiry-timedelta(days=1))[2]=='ACTIVE'
        assert state(expiry)[2]=='GRACE' and state(expiry+timedelta(days=6))[2]=='GRACE'
        assert state(expiry+timedelta(days=7))[2]=='BILLING_SUSPENDED'
        scope(admin,tid); assert has_permission(admin,'workspace.view')
        scope(owner); c.execute(renew,[code,plan,rev]); rid=c.fetchone()[0]
        deny(c,renew,[code,plan,rev],'23505'); deny(c,pay,[rid,'INIT_'+key],'23505')
        c.execute(pay,[rid,'RENEW_'+key]); new_expiry=state(now)[3]
        c.execute("SELECT (%s::date+interval '1 year')::date",[expiry]); assert new_expiry==c.fetchone()[0]
        c.execute('SELECT public.erp_owner_control(%s,%s,%s,%s,%s)',[code,'SUSPEND','','probe',None])
        c.execute(renew,[code,plan,rev]); rid=c.fetchone()[0]; c.execute(pay,[rid,'THIRD_'+key])
        assert state(now)[1]=='SUSPENDED'
        scope(admin,tid); assert not has_permission(admin,'workspace.view')
    transaction.set_rollback(True)
assert not User.objects.filter(username=username).exists()
print('V18.3 annual renewal, early extension, reminder and grace boundaries, unpaid access denial, manual suspension preservation, duplicates, owner privileges and rollback PASS')
