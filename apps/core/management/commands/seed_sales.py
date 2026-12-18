from django.core.management.base import BaseCommand
from django.db import transaction
from apps.core.models import Tenant, Customer
from apps.core.tenant_operations import operator_only
class Command(BaseCommand):
    @transaction.atomic
    def handle(self,*args,**kwargs):
        operator_only()
        for t in Tenant.objects.filter(code__in=['TEN001','TEN002','TEN003'],active=True):
            customer, created = Customer.objects.get_or_create(tenant=t,code='CUS-SALES-001',defaults={'name':'Synthetic Sales Customer','email':f'sales-{t.code.lower()}@example.invalid','status':'DRAFT'})
            if created:
                customer.status = 'ACTIVE'
                customer.save(update_fields=['status'])
        self.stdout.write('Synthetic active sales customers provisioned; existing customers preserved.')
