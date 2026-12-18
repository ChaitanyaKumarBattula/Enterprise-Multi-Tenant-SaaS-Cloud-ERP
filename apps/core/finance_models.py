from django.db import models
from .models import Tenant, User

class LedgerAccount(models.Model):
    tenant=models.ForeignKey(Tenant,on_delete=models.PROTECT)
    code=models.CharField(max_length=32)
    name=models.CharField(max_length=150)
    category=models.CharField(max_length=12,choices=[(x,x.title()) for x in ('ASSET','LIABILITY','EQUITY','INCOME','EXPENSE')])
    class Meta:
        app_label='core'
        constraints=[models.UniqueConstraint(fields=['tenant','code'],name='fin_account_code'),models.UniqueConstraint(fields=['tenant','id'],name='fin_account_pair'),models.CheckConstraint(condition=models.Q(category__in=['ASSET','LIABILITY','EQUITY','INCOME','EXPENSE']),name='fin_category_valid')]

class JournalPosting(models.Model):
    tenant=models.ForeignKey(Tenant,on_delete=models.PROTECT)
    reference=models.CharField(max_length=80)
    debit=models.ForeignKey(LedgerAccount,on_delete=models.PROTECT,related_name='+')
    credit=models.ForeignKey(LedgerAccount,on_delete=models.PROTECT,related_name='+')
    amount=models.DecimalField(max_digits=18,decimal_places=2)
    description=models.CharField(max_length=250)
    actor=models.ForeignKey(User,on_delete=models.PROTECT)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        app_label='core'
        constraints=[models.UniqueConstraint(fields=['tenant','reference'],name='fin_post_ref'),models.CheckConstraint(condition=models.Q(amount__gt=0),name='fin_positive'),models.CheckConstraint(condition=~models.Q(debit=models.F('credit')),name='fin_distinct_accounts')]
