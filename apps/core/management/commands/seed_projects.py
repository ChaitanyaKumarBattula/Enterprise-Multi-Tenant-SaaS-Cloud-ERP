from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from datetime import timedelta
from apps.core.models import Tenant, Membership, Employee, Project, ProjectTask
from apps.core.tenant_operations import operator_only
class Command(BaseCommand):
    @transaction.atomic
    def handle(self,*args,**kwargs):
        operator_only()
        for t in Tenant.objects.filter(code__in=['TEN001','TEN002','TEN003'],active=True):
            m=Membership.objects.filter(tenant=t,user__username='demo_'+t.code.lower(),user__email='demo_'+t.code.lower()+'@example.invalid',active=True,role='ADMIN').select_related('user').first()
            e=Employee.objects.filter(tenant=t,code='DEMO-EMP-001').first()
            if not m or not e: continue
            p,_=Project.objects.get_or_create(tenant=t,code='DEMO-PRJ-001',defaults=dict(name='Synthetic rollout project',deadline=timezone.localdate()+timedelta(days=60),maker=m.user))
            ProjectTask.objects.get_or_create(project=p,reference='TASK-001',defaults=dict(tenant=t,title='Prepare rollout checklist',assignee=e,deadline=p.deadline,maker=m.user))
        self.stdout.write('Synthetic projects and tasks provisioned; existing records preserved.')
