from django.db import transaction
from apps.core.models import Tenant, ModuleSetting

@transaction.atomic
def create_probe_tenant(**kwargs):
    tenant=Tenant.objects.create(**kwargs)
    ModuleSetting.objects.bulk_create([ModuleSetting(tenant=tenant,module_code=f'M{i:02}',enabled=True) for i in range(1,13)])
    return tenant

def remove_probe_modules(tenant):
    ModuleSetting.objects.filter(tenant=tenant).delete()
