"""V17.1 runtime authorization and read-only directory regression."""
import django
django.setup()
from django.test import Client
from django.db import connection, DatabaseError
from apps.core.models import User, Tenant
from apps.core.services import user_scope
from django.urls import reverse

owner = Client(enforce_csrf_checks=True)
ordinary = Client(enforce_csrf_checks=True)
assert owner.login(username='saas_owner', password='abc@123')
assert ordinary.login(username='demo_ten001', password='abc@123')
url = reverse('owner_directory')
assert Client().get(url).status_code == 302
assert ordinary.get(url).status_code == 403
r = owner.get(url)
assert r.status_code == 200 and all(code in r.content.decode() for code in ('TEN001','TEN002','TEN003'))
assert 'no-store' in r['Cache-Control']
assert owner.post(url, {}).status_code == 403
u = User.objects.get(username='demo_ten001')
with user_scope(u):
    tid = Tenant.objects.get(code='TEN001').pk
assert owner.get(reverse('company_workspace', args=[tid])).status_code == 403
with connection.cursor() as cursor:
    cursor.execute('SELECT current_user')
    assert cursor.fetchone()[0] == 'p06_runtime'
    cursor.execute("SELECT has_table_privilege(current_user,'public.erp_platform_owner','SELECT,INSERT,UPDATE,DELETE'), has_table_privilege(current_user,'public.erp_platform_owner_event','SELECT,INSERT,UPDATE,DELETE'), has_table_privilege(current_user,'public.core_tenant','INSERT,UPDATE,DELETE')")
    assert cursor.fetchone() == (False, False, False)
try:
    with user_scope(u):
        with connection.cursor() as cursor:
            cursor.execute('SELECT * FROM public.erp_owner_directory()')
except DatabaseError as exc:
    assert getattr(exc.__cause__, 'sqlstate', None) == '42501'
else:
    raise AssertionError('Non-owner database directory access permitted')
owner.logout(); ordinary.logout()
print('V17.1 owner directory, non-owner denial, tenant workspace denial, CSRF, privacy and privilege separation PASS')
