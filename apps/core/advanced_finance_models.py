from django.db import models
from .models import Tenant, User, SalesOrder, PurchaseOrder

class AccountingPeriod(models.Model):
    tenant=models.ForeignKey(Tenant,on_delete=models.PROTECT)
    month=models.DateField()
    actor=models.ForeignKey(User,on_delete=models.PROTECT)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        app_label='core'
        constraints=[models.UniqueConstraint(fields=['tenant','month'],name='af_period_month'),models.UniqueConstraint(fields=['tenant','id'],name='af_period_pair')]

class PeriodClosure(models.Model):
    tenant=models.ForeignKey(Tenant,on_delete=models.PROTECT)
    period=models.OneToOneField(AccountingPeriod,on_delete=models.PROTECT)
    actor=models.ForeignKey(User,on_delete=models.PROTECT)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        app_label='core'

class AdvancedJournal(models.Model):
    tenant=models.ForeignKey(Tenant,on_delete=models.PROTECT)
    period=models.ForeignKey(AccountingPeriod,on_delete=models.PROTECT)
    reference=models.CharField(max_length=80)
    posting_date=models.DateField()
    description=models.CharField(max_length=250)
    lines=models.JSONField()
    actor=models.ForeignKey(User,on_delete=models.PROTECT)
    reversal_of=models.OneToOneField('self',null=True,blank=True,on_delete=models.PROTECT,related_name='reversal')
    sale=models.OneToOneField(SalesOrder,null=True,blank=True,on_delete=models.PROTECT)
    purchase=models.OneToOneField(PurchaseOrder,null=True,blank=True,on_delete=models.PROTECT)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        app_label='core'
        constraints=[models.UniqueConstraint(fields=['tenant','reference'],name='af_journal_reference'),models.UniqueConstraint(fields=['tenant','id'],name='af_journal_pair'),models.CheckConstraint(condition=(models.Q(sale__isnull=True,purchase__isnull=True)|models.Q(reversal_of__isnull=True,sale__isnull=False,purchase__isnull=True)|models.Q(reversal_of__isnull=True,sale__isnull=True,purchase__isnull=False)),name='af_journal_source')]
