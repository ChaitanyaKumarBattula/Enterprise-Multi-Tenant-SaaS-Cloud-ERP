from django.core.management.base import BaseCommand
from django.db import transaction
from apps.core.models import Tenant, StockItem, StockMovement, Membership, Warehouse
from apps.core.tenant_operations import operator_only
class Command(BaseCommand):
    @transaction.atomic
    def handle(self,*args,**kwargs):
        operator_only()
        for t in Tenant.objects.filter(code__in=['TEN001','TEN002','TEN003'],active=True):
            actor=Membership.objects.filter(tenant=t,active=True,role='ADMIN',user__is_active=True).order_by('id').first()
            wh=Warehouse.objects.filter(tenant=t,active=True).order_by('id').first()
            if not actor or not wh: continue
            for code,name in [('SKU-DEMO-01','Synthetic industrial component'),('SKU-DEMO-02','Synthetic packaging material')]:
                item,_=StockItem.objects.get_or_create(tenant=t,code=code,defaults={'name':name,'unit':'EA'})
                StockMovement.objects.get_or_create(tenant=t,reference='OPEN-'+code,defaults={'item':item,'destination':wh,'kind':'RECEIPT','quantity':100,'actor':actor.user})
        self.stdout.write('Synthetic inventory catalogue and opening receipts provisioned; existing records preserved.')
