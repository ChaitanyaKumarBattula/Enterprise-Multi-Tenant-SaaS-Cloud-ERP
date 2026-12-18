from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from apps.core.models import Tenant, Membership, AccountingPeriod
from apps.core.tenant_operations import operator_only
class Command(BaseCommand):
    @transaction.atomic
    def handle(self,*args,**kwargs):
        operator_only()
        for t in Tenant.objects.filter(code__in=['TEN001','TEN002','TEN003'],active=True):
            m=Membership.objects.filter(tenant=t,user__username='demo_'+t.code.lower(),active=True,role='ADMIN',user__is_active=True).first()
            if m: AccountingPeriod.objects.get_or_create(tenant=t,month=timezone.localdate().replace(day=1),defaults={'actor':m.user})
        self.stdout.write('Demo accounting periods provisioned; existing periods and closures preserved.')
