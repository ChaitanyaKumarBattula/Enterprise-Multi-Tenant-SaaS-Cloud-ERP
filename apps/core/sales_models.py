from django.db import models
from .models import Tenant, User, StockItem, Warehouse, Customer

class SalesOrder(models.Model):
    tenant=models.ForeignKey(Tenant,on_delete=models.PROTECT)
    reference=models.CharField(max_length=60)
    customer=models.ForeignKey(Customer,on_delete=models.PROTECT)
    item=models.ForeignKey(StockItem,on_delete=models.PROTECT)
    warehouse=models.ForeignKey(Warehouse,on_delete=models.PROTECT)
    quantity=models.DecimalField(max_digits=12,decimal_places=3)
    unit_price=models.DecimalField(max_digits=12,decimal_places=2)
    maker=models.ForeignKey(User,on_delete=models.PROTECT,related_name='+')
    status=models.CharField(max_length=16,default='PENDING')
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        app_label='core'
        constraints=[models.UniqueConstraint(fields=['tenant','reference'],name='sal_order_ref'),models.UniqueConstraint(fields=['tenant','id'],name='sal_order_pair'),models.CheckConstraint(condition=models.Q(quantity__gt=0,unit_price__gt=0,status__in=['PENDING','APPROVED','REJECTED','DISPATCHED']),name='sal_order_valid')]

class SalesEvent(models.Model):
    tenant=models.ForeignKey(Tenant,on_delete=models.PROTECT)
    order=models.ForeignKey(SalesOrder,on_delete=models.PROTECT)
    actor=models.ForeignKey(User,on_delete=models.PROTECT)
    action=models.CharField(max_length=12)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        app_label='core'
        constraints=[models.UniqueConstraint(fields=['order','action'],name='sal_event_once'),models.CheckConstraint(condition=models.Q(action__in=['APPROVE','REJECT','DISPATCH']),name='sal_event_valid')]

