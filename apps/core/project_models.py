from django.db import models
from .models import Tenant, User, Employee

class Project(models.Model):
    tenant=models.ForeignKey(Tenant,on_delete=models.PROTECT)
    code=models.CharField(max_length=60)
    name=models.CharField(max_length=160)
    deadline=models.DateField()
    maker=models.ForeignKey(User,on_delete=models.PROTECT,related_name='+')
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        app_label='core'
        constraints=[models.UniqueConstraint(fields=['tenant','code'],name='prj_code'),models.UniqueConstraint(fields=['tenant','id'],name='prj_pair')]

class ProjectTask(models.Model):
    tenant=models.ForeignKey(Tenant,on_delete=models.PROTECT)
    project=models.ForeignKey(Project,on_delete=models.PROTECT)
    reference=models.CharField(max_length=60)
    title=models.CharField(max_length=160)
    assignee=models.ForeignKey(Employee,on_delete=models.PROTECT)
    deadline=models.DateField()
    maker=models.ForeignKey(User,on_delete=models.PROTECT,related_name='+')
    status=models.CharField(max_length=16,default='OPEN')
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        app_label='core'
        constraints=[models.UniqueConstraint(fields=['project','reference'],name='prj_task_ref'),models.UniqueConstraint(fields=['tenant','id'],name='prj_task_pair'),models.CheckConstraint(condition=models.Q(status__in=['OPEN','IN_PROGRESS','DONE']),name='prj_task_status')]

class ProjectTaskEvent(models.Model):
    tenant=models.ForeignKey(Tenant,on_delete=models.PROTECT)
    task=models.ForeignKey(ProjectTask,on_delete=models.PROTECT)
    actor=models.ForeignKey(User,on_delete=models.PROTECT)
    action=models.CharField(max_length=16)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        app_label='core'
        constraints=[models.UniqueConstraint(fields=['task','action'],name='prj_event_once'),models.CheckConstraint(condition=models.Q(action__in=['START','COMPLETE']),name='prj_event_action')]
