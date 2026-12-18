from django.db import models
from .models import Tenant, Warehouse, User

class StockItem(models.Model):
    tenant=models.ForeignKey(Tenant,on_delete=models.PROTECT)
    code=models.CharField(max_length=32)
    name=models.CharField(max_length=150)
    unit=models.CharField(max_length=16,default='EA')
    class Meta:
        app_label='core'
        constraints=[models.UniqueConstraint(fields=['tenant','code'],name='inv_item_code'),models.UniqueConstraint(fields=['tenant','id'],name='inv_item_pair')]

class StockBalance(models.Model):
    tenant=models.ForeignKey(Tenant,on_delete=models.PROTECT)
    item=models.ForeignKey(StockItem,on_delete=models.PROTECT)
    warehouse=models.ForeignKey(Warehouse,on_delete=models.PROTECT)
    quantity=models.DecimalField(max_digits=18,decimal_places=3,default=0)
    class Meta:
        app_label='core'
        constraints=[models.UniqueConstraint(fields=['tenant','item','warehouse'],name='inv_balance_key'),models.CheckConstraint(condition=models.Q(quantity__gte=0),name='inv_balance_nonnegative')]

class StockMovement(models.Model):
    tenant=models.ForeignKey(Tenant,on_delete=models.PROTECT)
    item=models.ForeignKey(StockItem,on_delete=models.PROTECT)
    source=models.ForeignKey(Warehouse,on_delete=models.PROTECT,null=True,blank=True,related_name='+')
    destination=models.ForeignKey(Warehouse,on_delete=models.PROTECT,null=True,blank=True,related_name='+')
    kind=models.CharField(max_length=12,choices=[('RECEIPT','Receipt'),('ISSUE','Issue'),('TRANSFER','Transfer')])
    quantity=models.DecimalField(max_digits=18,decimal_places=3)
    reference=models.CharField(max_length=80)
    actor=models.ForeignKey(User,on_delete=models.PROTECT)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        app_label='core'
        constraints=[models.UniqueConstraint(fields=['tenant','reference'],name='inv_movement_reference'),models.CheckConstraint(condition=models.Q(quantity__gt=0),name='inv_movement_positive'),models.CheckConstraint(condition=(models.Q(kind='RECEIPT',source__isnull=True,destination__isnull=False)|models.Q(kind='ISSUE',source__isnull=False,destination__isnull=True)|(models.Q(kind='TRANSFER',source__isnull=False,destination__isnull=False)&~models.Q(source=models.F('destination')))),name='inv_movement_shape')]
