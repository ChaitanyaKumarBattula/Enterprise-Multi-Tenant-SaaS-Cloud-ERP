from django.db import models
from .models import Tenant, Employee, User

class LeaveBalance(models.Model):
    tenant=models.ForeignKey(Tenant,on_delete=models.PROTECT)
    employee=models.ForeignKey(Employee,on_delete=models.PROTECT)
    category=models.CharField(max_length=16,choices=[('ANNUAL','Annual'),('SICK','Sick'),('CASUAL','Casual')])
    year=models.PositiveIntegerField()
    allocation=models.DecimalField(max_digits=7,decimal_places=2)
    reserved=models.DecimalField(max_digits=7,decimal_places=2,default=0)
    used=models.DecimalField(max_digits=7,decimal_places=2,default=0)
    @property
    def available(self): return self.allocation-self.reserved-self.used
    def __str__(self): return f'{self.employee.code} | {self.category} | {self.year} | available {self.available}'
    class Meta:
        app_label='core'
        constraints=[models.UniqueConstraint(fields=['tenant','employee','category','year'],name='hr_balance_unique'),models.CheckConstraint(condition=models.Q(reserved__gte=0,used__gte=0,allocation__gte=models.F('reserved')+models.F('used')),name='hr_balance_nonnegative')]

class LeaveRequest(models.Model):
    tenant=models.ForeignKey(Tenant,on_delete=models.PROTECT)
    balance=models.ForeignKey(LeaveBalance,on_delete=models.PROTECT)
    requested_by=models.ForeignKey(User,on_delete=models.PROTECT)
    start=models.DateField()
    end=models.DateField()
    days=models.DecimalField(max_digits=7,decimal_places=2)
    reason=models.CharField(max_length=500)
    status=models.CharField(max_length=16,default='PENDING',choices=[(x,x.title()) for x in ('PENDING','APPROVED','REJECTED','WITHDRAWN','CANCELLED')])
    class Meta:
        app_label='core'
        constraints=[models.CheckConstraint(condition=models.Q(end__gte=models.F('start'),days__gt=0,status__in=['PENDING','APPROVED','REJECTED','WITHDRAWN','CANCELLED']),name='hr_request_valid')]

class LeaveLedger(models.Model):
    tenant=models.ForeignKey(Tenant,on_delete=models.PROTECT)
    balance=models.ForeignKey(LeaveBalance,on_delete=models.PROTECT)
    request=models.ForeignKey(LeaveRequest,on_delete=models.PROTECT,null=True)
    actor=models.ForeignKey(User,on_delete=models.PROTECT)
    action=models.CharField(max_length=16)
    allocation_delta=models.DecimalField(max_digits=7,decimal_places=2,default=0)
    reserved_delta=models.DecimalField(max_digits=7,decimal_places=2,default=0)
    used_delta=models.DecimalField(max_digits=7,decimal_places=2,default=0)
    reason=models.CharField(max_length=500,blank=True)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        app_label='core'
