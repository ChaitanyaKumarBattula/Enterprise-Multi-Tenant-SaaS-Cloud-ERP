from django.db import models
from .models import Tenant, User

class WorkflowDefinition(models.Model):
    tenant=models.ForeignKey(Tenant,on_delete=models.PROTECT)
    code=models.CharField(max_length=32)
    version=models.PositiveIntegerField()
    title=models.CharField(max_length=120)
    approval_steps=models.PositiveSmallIntegerField(default=1)
    class Meta:
        app_label='core'
        constraints=[models.UniqueConstraint(fields=['tenant','code','version'],name='wf_definition_version'),models.UniqueConstraint(fields=['tenant','id'],name='wf_definition_pair'),models.CheckConstraint(condition=models.Q(version__gte=1,approval_steps__in=[1,2]),name='wf_definition_valid')]
    def __str__(self): return f'{self.title} (v{self.version})'

class WorkflowInstance(models.Model):
    tenant=models.ForeignKey(Tenant,on_delete=models.PROTECT)
    definition=models.ForeignKey(WorkflowDefinition,on_delete=models.PROTECT)
    maker=models.ForeignKey(User,on_delete=models.PROTECT,related_name='+')
    subject=models.CharField(max_length=200)
    status=models.CharField(max_length=16,default='PENDING')
    revision=models.PositiveIntegerField(default=1)
    approvals=models.PositiveSmallIntegerField(default=0)
    last_actor=models.ForeignKey(User,on_delete=models.PROTECT,related_name='+')
    reason=models.CharField(max_length=500,blank=True)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        app_label='core'
        constraints=[models.UniqueConstraint(fields=['tenant','id'],name='wf_instance_pair'),models.CheckConstraint(condition=models.Q(status__in=['PENDING','APPROVED','REJECTED','WITHDRAWN'],revision__gte=1,approvals__lte=2),name='wf_instance_valid')]

class WorkflowEvent(models.Model):
    tenant=models.ForeignKey(Tenant,on_delete=models.PROTECT)
    instance=models.ForeignKey(WorkflowInstance,on_delete=models.PROTECT)
    actor=models.ForeignKey(User,on_delete=models.PROTECT)
    revision=models.PositiveIntegerField()
    action=models.CharField(max_length=16)
    reason=models.CharField(max_length=500,blank=True)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        app_label='core'
        constraints=[models.UniqueConstraint(fields=['instance','revision'],name='wf_event_revision')]
