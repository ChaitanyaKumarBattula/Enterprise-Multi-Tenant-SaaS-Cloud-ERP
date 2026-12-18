import django
django.setup()
from django.test import Client
from django.urls import reverse
from django.db import connection, DatabaseError, transaction
from django.contrib.auth.hashers import make_password
from apps.core.models import User, Tenant
from apps.core.services import user_scope
from uuid import uuid4
owner=Client(enforce_csrf_checks=True); ordinary=Client(enforce_csrf_checks=True)
assert owner.login(username='saas_owner',password='abc@123')
assert ordinary.login(username='demo_ten001',password='abc@123')
url=reverse('owner_onboard')
assert Client().get(url).status_code==302
assert ordinary.get(url).status_code==403
assert owner.get(url).status_code==200
assert owner.post(url,{}).status_code==403
csrf=owner.cookies['csrftoken'].value
assert owner.post(url,{'csrfmiddlewaretoken':csrf}).status_code==200
suffix=uuid4().hex[:12]
args=['T'+suffix.upper(),'Synthetic onboarding probe','IT services',suffix+'@example.invalid','probe_'+suffix,make_password('probe-password',hasher='pbkdf2_sha256'),'Mysuru']
query='SELECT public.erp_owner_onboard(%s,%s,%s,%s,%s,%s,%s)'
try:
    with user_scope(User.objects.get(username='demo_ten001')):
        with connection.cursor() as c: c.execute(query,args)
except DatabaseError as exc:
    assert getattr(exc.__cause__,'sqlstate',None)=='42501'
else: raise AssertionError('Non-owner provisioning permitted')
with user_scope(User.objects.get(username='saas_owner')):
    with connection.cursor() as c:
        c.execute(query,args); tid=c.fetchone()[0]
        c.execute('SELECT * FROM public.erp_owner_directory()'); assert any(r[0]==args[0] and r[3]=='CONFIGURING' and not r[4] for r in c.fetchall())
        try:
            with transaction.atomic(): c.execute(query,args)
        except DatabaseError as exc: assert getattr(exc.__cause__,'sqlstate',None)=='23505'
        else: raise AssertionError('Duplicate accepted')
    transaction.set_rollback(True)
assert not User.objects.filter(username=args[4]).exists()
owner.logout(); ordinary.logout()
print('V17.2 owner onboarding, configuring status, duplicate rollback, CSRF and non-owner denial PASS')
