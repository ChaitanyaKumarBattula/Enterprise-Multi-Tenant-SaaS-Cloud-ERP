from django.core.management.base import BaseCommand
from django.db import transaction
from apps.core.models import Tenant, WorkflowDefinition, User, Membership
from apps.core.tenant_operations import operator_only
class Command(BaseCommand):
    help='Seed local synthetic workflow definitions without overwriting existing versions.'
    @transaction.atomic
    def handle(self,*args,**options):
        operator_only()
        for t in Tenant.objects.filter(code__in=['TEN001','TEN002','TEN003'],active=True):
            for code,title,steps in [('GENERAL','General request',1),('PURCHASE','Purchase approval demonstration',2)]:
                WorkflowDefinition.objects.get_or_create(tenant=t,code=code,version=1,defaults={'title':title,'approval_steps':steps})
            username='wf_checker_'+t.code.lower(); email=username+'@example.invalid'
            checker=User.objects.filter(username=username,email=email).first()
            if not checker and not User.objects.filter(username=username).exists(): checker=User.objects.create_user(username=username,email=email,password='abc@123')
            if checker: Membership.objects.get_or_create(tenant=t,user=checker,defaults={'active':True,'role':'ADMIN'})
        self.stdout.write('Synthetic workflow definitions and second checker provisioned; existing versions preserved.')
