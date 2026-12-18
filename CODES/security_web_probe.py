"""Runtime role checks via Django client; never log credentials."""
import django
django.setup()
from django.test import Client
from django.urls import reverse
from django.db import connection, DatabaseError, transaction
from apps.core.models import User,Tenant,SecurityEvent
from apps.core.services import user_scope,tenant_context,has_permission

def identity(code):
    u=User.objects.get(username='demo_'+code.lower())
    with user_scope(u): t=Tenant.objects.get(code=code)
    return u,t.pk

def client_for(user):
    c=Client(); assert c.login(username=user.username,password='abc@123'); return c

admin,a=identity('TEN001'); viewer,b=identity('TEN002')
with connection.cursor() as c:
    c.execute('SELECT current_user'); assert c.fetchone()[0]=='p06_runtime'
ca=client_for(admin); cv=client_for(viewer)
assert ca.get(reverse('security_audit',args=[a])).status_code==200
assert cv.get(reverse('security_audit',args=[b])).status_code==403
assert ca.get(reverse('security_audit',args=[b])).status_code==403
assert cv.get(reverse('company_workspace',args=[b])).status_code==200
with tenant_context(admin,a):
    assert has_permission(admin,'security.audit.view')
    assert SecurityEvent.objects.filter(action='AUDIT_VIEW',outcome='ALLOWED').exists()
    assert not SecurityEvent.objects.exclude(tenant_id=a).exists()
    for sql in ['UPDATE core_securityevent SET outcome=outcome','DELETE FROM core_securityevent']:
        try:
            with transaction.atomic():
                with connection.cursor() as c: c.execute(sql)
        except DatabaseError as e:
            assert getattr(e.__cause__,'sqlstate',None)=='42501'
        else: raise AssertionError('Audit mutation unexpectedly allowed')
with tenant_context(viewer,b):
    assert not has_permission(viewer,'security.audit.view')
    assert not SecurityEvent.objects.exists()
ca.logout(); cv.logout()
print('Tenant role checks, audit access/append, cross-tenant denial and audit mutation denial PASS')
