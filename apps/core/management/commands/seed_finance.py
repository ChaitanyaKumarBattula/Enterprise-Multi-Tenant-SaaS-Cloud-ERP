from django.core.management.base import BaseCommand
from django.db import transaction
from apps.core.models import Tenant, LedgerAccount, JournalPosting, Membership
from apps.core.tenant_operations import operator_only
class Command(BaseCommand):
    @transaction.atomic
    def handle(self,*args,**kwargs):
        operator_only()
        for t in Tenant.objects.filter(code__in=['TEN001','TEN002','TEN003'],active=True):
            for code,name,cat in [('1000','Cash','ASSET'),('1100','Receivables','ASSET'),('1200','Inventory assets','ASSET'),('2000','Payables','LIABILITY'),('3000','Capital','EQUITY'),('4000','Sales income','INCOME'),('5000','Operating expense','EXPENSE')]:
                LedgerAccount.objects.get_or_create(tenant=t,code=code,defaults={'name':name,'category':cat})
        self.stdout.write('Synthetic chart of accounts provisioned; existing accounts preserved.')
