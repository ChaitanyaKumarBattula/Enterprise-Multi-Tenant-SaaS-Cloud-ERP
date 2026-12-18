from django.db import models
from .models import Tenant, User, StockItem, Warehouse

class Supplier(models.Model):
    tenant=models.ForeignKey(Tenant,on_delete=models.PROTECT)
    code=models.CharField(max_length=32)
    name=models.CharField(max_length=150)
    email=models.EmailField(blank=True)
    class Meta:
        app_label='core'
        constraints=[models.UniqueConstraint(fields=['tenant','code'],name='pur_supplier_code'),models.UniqueConstraint(fields=['tenant','id'],name='pur_supplier_pair')]

class PurchaseOrder(models.Model):
    tenant=models.ForeignKey(Tenant,on_delete=models.PROTECT)
    reference=models.CharField(max_length=60)
    supplier=models.ForeignKey(Supplier,on_delete=models.PROTECT)
    item=models.ForeignKey(StockItem,on_delete=models.PROTECT)
    warehouse=models.ForeignKey(Warehouse,on_delete=models.PROTECT)
    quantity=models.DecimalField(max_digits=12,decimal_places=3)
    unit_price=models.DecimalField(max_digits=12,decimal_places=2)
    maker=models.ForeignKey(User,on_delete=models.PROTECT,related_name='+')
    status=models.CharField(max_length=16,default='PENDING')
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        app_label='core'
        constraints=[models.UniqueConstraint(fields=['tenant','reference'],name='pur_order_ref'),models.UniqueConstraint(fields=['tenant','id'],name='pur_order_pair'),models.CheckConstraint(condition=models.Q(quantity__gt=0,unit_price__gt=0,status__in=['PENDING','APPROVED','REJECTED','RECEIVED']),name='pur_order_valid')]

class PurchaseEvent(models.Model):
    tenant=models.ForeignKey(Tenant,on_delete=models.PROTECT)
    order=models.ForeignKey(PurchaseOrder,on_delete=models.PROTECT)
    actor=models.ForeignKey(User,on_delete=models.PROTECT)
    action=models.CharField(max_length=12)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        app_label='core'
        constraints=[models.UniqueConstraint(fields=['order','action'],name='pur_event_once'),models.CheckConstraint(condition=models.Q(action__in=['APPROVE','REJECT','RECEIVE']),name='pur_event_valid')]

