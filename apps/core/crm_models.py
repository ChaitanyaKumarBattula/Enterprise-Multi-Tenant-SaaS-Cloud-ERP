from django.db import models
from .models import Tenant, User

class Customer(models.Model):
    tenant=models.ForeignKey(Tenant,on_delete=models.PROTECT)
    code=models.CharField(max_length=36)
    name=models.CharField(max_length=180)
    email=models.EmailField()
    industry=models.CharField(max_length=100,blank=True)
    billing_address=models.TextField(blank=True)
    shipping_address=models.TextField(blank=True)
    status=models.CharField(max_length=16,default='DRAFT')
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        app_label="core"
        constraints=[models.UniqueConstraint(fields=['tenant','code'],name='crm_customer_code'),models.UniqueConstraint(fields=['tenant','id'],name='crm_customer_pair'),models.UniqueConstraint(fields=['tenant','email'],name='crm_customer_email'),models.CheckConstraint(condition=models.Q(status__in=['DRAFT','ACTIVE','INACTIVE']),name='crm_customer_state')]

class Lead(models.Model):
    tenant=models.ForeignKey(Tenant,on_delete=models.PROTECT)
    code=models.CharField(max_length=36)
    name=models.CharField(max_length=180)
    email=models.EmailField()
    source=models.CharField(max_length=80)
    requirements=models.TextField()
    value=models.DecimalField(max_digits=14,decimal_places=2)
    status=models.CharField(max_length=16,default='NEW')
    reason=models.CharField(max_length=500,blank=True)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        app_label="core"
        constraints=[models.UniqueConstraint(fields=['tenant','code'],name='crm_lead_code'),models.UniqueConstraint(fields=['tenant','id'],name='crm_lead_pair'),models.UniqueConstraint(fields=['tenant','email'],name='crm_lead_email'),models.CheckConstraint(condition=models.Q(status__in=['NEW','QUALIFIED','DISQUALIFIED','CONVERTED'],value__gte=0),name='crm_lead_state')]

class Opportunity(models.Model):
    tenant=models.ForeignKey(Tenant,on_delete=models.PROTECT)
    code=models.CharField(max_length=36)
    lead=models.ForeignKey('Lead',on_delete=models.PROTECT)
    subject=models.CharField(max_length=200)
    value=models.DecimalField(max_digits=14,decimal_places=2)
    status=models.CharField(max_length=16,default='OPEN')
    reason=models.CharField(max_length=500,blank=True)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        app_label="core"
        constraints=[models.UniqueConstraint(fields=['tenant','code'],name='crm_opportunity_code'),models.UniqueConstraint(fields=['tenant','id'],name='crm_opportunity_pair'),models.UniqueConstraint(fields=['tenant','lead'],name='crm_lead_conversion'),models.CheckConstraint(condition=models.Q(status__in=['OPEN','WON','LOST'],value__gte=0),name='crm_opp_state')]

