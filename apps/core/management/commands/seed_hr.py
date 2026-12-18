from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from apps.core.models import Tenant,Employee,Membership,User,LeaveBalance,LeaveLedger
from apps.core.tenant_operations import operator_only
class Command(BaseCommand):
    @transaction.atomic
    def handle(self,*args,**kwargs):
        operator_only()
        for tenant in Tenant.objects.filter(code__in=['TEN001','TEN002','TEN003'],active=True):
            actor=User.objects.filter(username='demo_'+tenant.code.lower(),email='demo_'+tenant.code.lower()+'@example.invalid').first()
            if not actor: continue
            # Separate synthetic approver, never overwrite an existing account.
            username='hr_approver_'+tenant.code.lower(); email=username+'@example.invalid'
            approver=User.objects.filter(username=username,email=email).first()
            if not approver and not User.objects.filter(username=username).exists(): approver=User.objects.create_user(username=username,email=email,password='abc@123')
            if approver: Membership.objects.get_or_create(tenant=tenant,user=approver,defaults={'active':True,'role':'ADMIN'})
            for employee in Employee.objects.filter(tenant=tenant,code__in=['DEMO-EMP-001','DEMO-EMP-002','DEMO-EMP-003']):
                for category,days in [('ANNUAL',24),('SICK',12),('CASUAL',8)]:
                    balance,created=LeaveBalance.objects.get_or_create(tenant=tenant,employee=employee,category=category,year=timezone.localdate().year,defaults={'allocation':days})
                    if created: LeaveLedger.objects.create(tenant=tenant,balance=balance,actor=actor,action='ALLOCATE',allocation_delta=days)
        self.stdout.write('Synthetic HR allocations and separate approver accounts provisioned; existing records preserved.')
