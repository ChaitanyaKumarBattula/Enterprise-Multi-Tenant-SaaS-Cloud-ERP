from django.core.management.base import BaseCommand
from django.db import transaction
from datetime import date
from apps.core.models import Tenant,Employee,EmployeeEvent,Membership,Branch,Department
from apps.core.tenant_operations import operator_only
class Command(BaseCommand):
    help='Seed fictional employee drafts for the three synthetic demo tenants only.'
    @transaction.atomic
    def handle(self,*args,**kwargs):
        operator_only()
        for t in Tenant.objects.filter(code__in=['TEN001','TEN002','TEN003'],active=True):
            membership=Membership.objects.filter(tenant=t,user__username='demo_'+t.code.lower(),user__email='demo_'+t.code.lower()+'@example.invalid').select_related('user').first()
            if not membership: continue
            b=Branch.objects.filter(tenant=t,active=True).order_by('id').first(); d=Department.objects.filter(tenant=t,active=True).order_by('id').first()
            if not b or not d: continue
            for i in range(1,4):
                e,created=Employee.objects.get_or_create(tenant=t,code=f'DEMO-EMP-{i:03}',defaults=dict(first_name='Demo',last_name=f'Employee {i}',email=f'{t.code.lower()}-employee-{i}@example.invalid',employment_type='PERMANENT',start_date=date(2025,1,1),branch=b,department=d))
                if created: EmployeeEvent.objects.create(tenant=t,employee=e,actor=membership.user,action='REGISTERED')
        self.stdout.write('Synthetic employee seed completed; existing profiles preserved.')
