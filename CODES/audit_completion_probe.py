"""Runtime-role audit export and browser privacy regression."""
import django
django.setup()
import csv, io
from django.test import Client
from django.urls import reverse
from django.db import connection
from apps.core.models import User,Tenant
from apps.core.services import user_scope,tenant_context,audit_security
from uuid import uuid4

def identity(code):
    u=User.objects.get(username='demo_'+code.lower())
    with user_scope(u): t=Tenant.objects.get(code=code)
    c=Client(enforce_csrf_checks=True)
    assert c.login(username=u.username,password='abc@123')
    return u,t.pk,c
with connection.cursor() as c:
    c.execute('SELECT current_user'); assert c.fetchone()[0]=='p06_runtime'
a,tid,admin=identity('TEN001'); v,other,viewer=identity('TEN002')
key='=V15_'+uuid4().hex[:12]
with tenant_context(a,tid): audit_security(a,tid,key,'ALLOWED')
url=reverse('security_audit',args=[tid]); foreign=reverse('security_audit',args=[other])
r=admin.get(url,{'action':key,'outcome':'ALLOWED'}); assert r.status_code==200 and key in r.content.decode()
assert 'no-store' in r['Cache-Control'] and r['Referrer-Policy']=='same-origin'
r=admin.get(url,{'action':key,'outcome':'ALLOWED','format':'csv'}); assert r.status_code==200 and 'no-store' in r['Cache-Control']
rows=list(csv.reader(io.StringIO(r.content.decode()))); assert len(rows)==2 and rows[1][2]=="'"+key
assert admin.get(url,{'action':key,'outcome':'DENIED','format':'csv'}).content.decode().count(key)==0
assert viewer.get(foreign,{'format':'csv'}).status_code==403
assert admin.get(foreign,{'format':'csv'}).status_code==403
assert admin.get(url,{'outcome':'INVALID'}).status_code==400
assert admin.post(url,{}).status_code==403
assert 'no-store' in Client().get('/login/')['Cache-Control']
assert 'no-store' in admin.get(reverse('company_workspace',args=[tid]))['Cache-Control']
admin.logout(); viewer.logout()
print('V15 audit filtering, CSV formula safety, role and cross-tenant denial, invalid filter, CSRF and browser privacy PASS')
