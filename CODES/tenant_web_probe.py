"""Exercise Django views inside web container using restricted runtime DB role."""
import django
django.setup()
from django.test import Client
from django.urls import reverse
from apps.core.models import Tenant, User
from apps.core.services import user_scope
from django.db import connection

with connection.cursor() as c:
    c.execute('SELECT current_user'); assert c.fetchone()[0]=='p06_runtime'
ids={}
for code in ('TEN001','TEN002','TEN003'):
    user=User.objects.get(username='demo_'+code.lower())
    with user_scope(user):
        assert list(Tenant.objects.values_list('code',flat=True))==[code]
        ids[code]=Tenant.objects.get(code=code).pk
client=Client(enforce_csrf_checks=True)
assert client.get(reverse('company_workspace',args=[ids['TEN001']])).status_code==302
assert client.get(reverse('login')).status_code==200
csrf=client.cookies['csrftoken'].value
response=client.post(reverse('login'),{'username':'demo_ten001','password':'abc@123','csrfmiddlewaretoken':csrf})
assert response.status_code==302, 'Login failed'
response=client.get(reverse('companies'))
assert response.status_code==200 and b'Aster Industrial Systems' in response.content and b'Meridian Digital Solutions' not in response.content
url=reverse('switch_company',args=[ids['TEN001']])
assert client.post(url).status_code==403
csrf=client.cookies['csrftoken'].value
assert client.post(url,{'csrfmiddlewaretoken':csrf}).status_code==302
assert client.get(reverse('company_workspace',args=[ids['TEN001']])).status_code==200
assert client.get(reverse('company_workspace',args=[ids['TEN002']])).status_code==403
assert client.post(reverse('switch_company',args=[ids['TEN002']]),{'csrfmiddlewaretoken':csrf}).status_code==403
assert client.post(reverse('logout'),{'csrfmiddlewaretoken':csrf}).status_code==302
assert client.get(reverse('company_workspace',args=[ids['TEN001']])).status_code==302
print('Runtime web login, scoped directory, switch, CSRF, cross-tenant denial and logout PASS')
