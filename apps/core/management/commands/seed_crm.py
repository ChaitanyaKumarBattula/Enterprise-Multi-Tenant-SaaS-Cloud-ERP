from django.core.management.base import BaseCommand
from django.db import transaction
from apps.core.models import Tenant,Customer,Lead
from apps.core.tenant_operations import operator_only
class Command(BaseCommand):
    @transaction.atomic
    def handle(self,*args,**kwargs):
        operator_only()
        for t in Tenant.objects.filter(code__in=['TEN001','TEN002','TEN003'],active=True):
            Customer.objects.get_or_create(tenant=t,code='CUS-DEMO-001',defaults=dict(name='Synthetic Business Customer',email=f'customer-{t.code.lower()}@example.invalid',industry='Manufacturing'))
            Lead.objects.get_or_create(tenant=t,code='LEAD-DEMO-001',defaults=dict(name='Synthetic Prospect',email=f'lead-{t.code.lower()}@example.invalid',source='Referral',requirements='Business equipment enquiry',value=25000))
        self.stdout.write('Synthetic CRM customer and lead records provisioned; existing records preserved.')
