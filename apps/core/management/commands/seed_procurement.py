from django.core.management.base import BaseCommand
from django.db import transaction
from apps.core.models import Tenant, Supplier
from apps.core.tenant_operations import operator_only
class Command(BaseCommand):
    @transaction.atomic
    def handle(self,*args,**kwargs):
        operator_only()
        for t in Tenant.objects.filter(code__in=['TEN001','TEN002','TEN003'],active=True):
            for code,name in [('SUP001','Atlas Supply Services'),('SUP002','Orion Industrial Supplies')]:
                Supplier.objects.get_or_create(tenant=t,code=code,defaults={'name':name,'email':code.lower()+'@example.invalid'})
        self.stdout.write('Synthetic supplier records provisioned; existing suppliers preserved.')
