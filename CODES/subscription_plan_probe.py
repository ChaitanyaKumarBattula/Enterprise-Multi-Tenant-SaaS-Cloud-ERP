"""V18.1 runtime checks; plan changes are rolled back."""
import django
django.setup()
from decimal import Decimal
from django.test import Client
from django.db import connection, DatabaseError, transaction
from django.urls import reverse
from apps.core.models import User
from apps.core.services import user_scope
owner=User.objects.get(username='saas_owner')
ordinary=User.objects.get(username='demo_ten001')
a=Client(enforce_csrf_checks=True); b=Client(enforce_csrf_checks=True)
assert a.login(username=owner.username,password='abc@123')
assert b.login(username=ordinary.username,password='abc@123')
url=reverse('owner_plans')
assert Client().get(url).status_code==302
assert b.get(url).status_code==403
resp=a.get(url)
assert resp.status_code==200 and 'no-store' in resp['Cache-Control']
assert a.post(url,{}).status_code==403
q='SELECT * FROM public.erp_owner_plans()'
u='SELECT public.erp_owner_plan_update(%s,%s,%s,%s,%s)'
def deny(c,sql,args,expected):
    try:
        with transaction.atomic(): c.execute(sql,args)
    except DatabaseError as exc: assert getattr(exc.__cause__,'sqlstate',None)==expected
    else: raise AssertionError('Unexpected permission or validation success')
with user_scope(ordinary):
    with connection.cursor() as c:
        deny(c,q,[],'42501')
        deny(c,u,['STANDARD',100,1,1,'probe'],'42501')
with connection.cursor() as c:
    c.execute("SELECT has_table_privilege(current_user,'public.erp_subscription_plan','SELECT,INSERT,UPDATE,DELETE,TRUNCATE')")
    assert c.fetchone()==(False,)
with user_scope(owner):
    with connection.cursor() as c:
        c.execute(q); before=c.fetchall()
        assert [r[0] for r in before]==['STANDARD','PROFESSIONAL','ENTERPRISE']
        code,price,limit,rev=before[0]
        deny(c,u,[code,-1,limit,rev,'probe'],'23514')
        deny(c,u,[code,price,0,rev,'probe'],'23514')
        deny(c,u,[code,price,limit,rev,'   '],'23514')
        new_price=Decimal('51000.50') if price!=Decimal('51000.50') else Decimal('52000.50')
        c.execute(u,[code,new_price,limit,rev,'Rollback probe'])
        c.execute(q); assert c.fetchall()[0]==(code,new_price,limit,rev+1)
        deny(c,u,[code,price,limit,rev,'stale'],'23514')
        c.execute('SELECT * FROM public.erp_owner_audit(%s,%s,%s)',['','PLAN_UPDATE',9223372036854775807]); event=c.fetchone()
        assert event[1]==owner.pk and 'Rollback probe' in event[4]
    transaction.set_rollback(True)
with user_scope(owner):
    with connection.cursor() as c:
        c.execute(q); assert c.fetchall()==before
        c.execute('SELECT * FROM public.erp_owner_audit(%s,%s,%s)',['','PLAN_UPDATE',9223372036854775807]); assert all(row[0]!=event[0] for row in c.fetchall())
a.logout(); b.logout()
print('V18.1 plan catalogue, price/limit validation, revision guard, rollback, audit, CSRF, privacy and owner-only privileges PASS')
