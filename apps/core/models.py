from django.contrib.auth.models import AbstractUser
from django.db import models

class User(AbstractUser):
    session_epoch = models.PositiveIntegerField(default=0)

    def _get_session_auth_hash(self, secret=None):
        from django.utils.crypto import salted_hmac
        return salted_hmac('erp.session.v03', f'{self.password}:{self.session_epoch}', secret=secret, algorithm='sha256').hexdigest()

class Tenant(models.Model):
    code = models.CharField(max_length=32, unique=True)
    name = models.CharField(max_length=200)
    industry = models.CharField(max_length=32, blank=True)
    status = models.CharField(max_length=32, default='CONFIGURING')
    active = models.BooleanField(default=False)
    timezone = models.CharField(max_length=64, default='Asia/Kolkata')
    currency = models.CharField(max_length=3, default='INR')
    financial_year_start_month = models.PositiveSmallIntegerField(default=4)
    activated_at = models.DateTimeField(null=True, blank=True)
    suspended_at = models.DateTimeField(null=True, blank=True)
    class Meta:
        constraints = [models.CheckConstraint(condition=models.Q(financial_year_start_month__gte=1, financial_year_start_month__lte=12), name='tenant_fy_month_valid'), models.CheckConstraint(condition=(models.Q(status='ACTIVE',active=True)|(~models.Q(status='ACTIVE')&models.Q(active=False))),name='tenant_active_status_consistent')]

class Membership(models.Model):
    tenant = models.ForeignKey(Tenant,on_delete=models.PROTECT)
    user = models.ForeignKey(User,on_delete=models.PROTECT)
    active = models.BooleanField(default=False)
    role = models.CharField(max_length=16, choices=[('VIEWER','Viewer'),('ADMIN','Tenant administrator'),('NONE','No access')], default='VIEWER')
    class Meta:
        constraints=[models.UniqueConstraint(fields=['tenant','user'],name='core_unique_membership'),models.CheckConstraint(condition=models.Q(role__in=['VIEWER','ADMIN','NONE']),name='membership_role_valid')]

class TenantRegistration(models.Model):
    requested_code=models.CharField(max_length=32,unique=True)
    company_name=models.CharField(max_length=200)
    contact_email=models.EmailField()
    industry=models.CharField(max_length=32)
    status=models.CharField(max_length=32,default='SUBMITTED')
    registration_data=models.JSONField(default=dict)
    tenant=models.OneToOneField(Tenant,on_delete=models.PROTECT,null=True,blank=True)
    review_reason=models.TextField(blank=True)
    submitted_at=models.DateTimeField(auto_now_add=True)

class Branch(models.Model):
    tenant=models.ForeignKey(Tenant,on_delete=models.PROTECT)
    code=models.CharField(max_length=32)
    name=models.CharField(max_length=120)
    address=models.JSONField(default=dict)
    active=models.BooleanField(default=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['tenant','code'],name='branch_tenant_code'),models.UniqueConstraint(fields=['tenant','id'],name='branch_tenant_id')]

class Department(models.Model):
    tenant=models.ForeignKey(Tenant,on_delete=models.PROTECT)
    code=models.CharField(max_length=32)
    name=models.CharField(max_length=120)
    active=models.BooleanField(default=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['tenant','code'],name='department_tenant_code')]

class Warehouse(models.Model):
    tenant=models.ForeignKey(Tenant,on_delete=models.PROTECT)
    branch=models.ForeignKey(Branch,on_delete=models.PROTECT)
    code=models.CharField(max_length=32)
    name=models.CharField(max_length=120)
    active=models.BooleanField(default=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['tenant','code'],name='warehouse_tenant_code')]

class ModuleSetting(models.Model):
    tenant=models.ForeignKey(Tenant,on_delete=models.PROTECT)
    module_code=models.CharField(max_length=3)
    enabled=models.BooleanField(default=False)
    config=models.JSONField(default=dict)
    revision=models.PositiveIntegerField(default=1)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['tenant','module_code'],name='module_tenant_code')]

class ProvisionStep(models.Model):
    tenant=models.ForeignKey(Tenant,on_delete=models.PROTECT)
    step_code=models.CharField(max_length=40)
    status=models.CharField(max_length=16,default='PENDING')
    attempt=models.PositiveIntegerField(default=0)
    completed_at=models.DateTimeField(null=True,blank=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['tenant','step_code'],name='provision_tenant_step')]

class LifecycleEvent(models.Model):
    tenant=models.ForeignKey(Tenant,on_delete=models.PROTECT,null=True,blank=True)
    registration=models.ForeignKey(TenantRegistration,on_delete=models.PROTECT,null=True,blank=True)
    action=models.CharField(max_length=32)
    reason=models.TextField(blank=True)
    created_at=models.DateTimeField(auto_now_add=True)
    # Operator-only preliminary evidence; authoritative M12 audit remains pending.


class SecurityEvent(models.Model):
    tenant = models.ForeignKey(Tenant, on_delete=models.PROTECT)
    actor = models.ForeignKey(User, on_delete=models.PROTECT)
    action = models.CharField(max_length=40)
    outcome = models.CharField(max_length=16)
    correlation_id = models.UUIDField()
    created_at = models.DateTimeField(auto_now_add=True)


class Employee(models.Model):
    tenant = models.ForeignKey(Tenant, on_delete=models.PROTECT)
    code = models.CharField(max_length=36)
    first_name = models.CharField(max_length=80)
    last_name = models.CharField(max_length=80)
    email = models.EmailField()
    phone = models.CharField(max_length=32, blank=True)
    employment_type = models.CharField(max_length=16, choices=[('PERMANENT','Permanent'),('CONTRACT','Contract'),('INTERN','Intern')])
    start_date = models.DateField()
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT)
    department = models.ForeignKey(Department, on_delete=models.PROTECT)
    status = models.CharField(max_length=16, choices=[('DRAFT','Draft'),('ONBOARDING','Onboarding')], default='DRAFT')
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['tenant','code'],name='employee_tenant_code'), models.UniqueConstraint(fields=['tenant','email'],name='employee_tenant_email'), models.CheckConstraint(condition=models.Q(status__in=['DRAFT','ONBOARDING']),name='employee_status_valid'), models.CheckConstraint(condition=models.Q(employment_type__in=['PERMANENT','CONTRACT','INTERN']),name='employee_type_valid')]

class EmployeeEvent(models.Model):
    tenant = models.ForeignKey(Tenant, on_delete=models.PROTECT)
    employee = models.ForeignKey(Employee, on_delete=models.PROTECT)
    actor = models.ForeignKey(User, on_delete=models.PROTECT)
    action = models.CharField(max_length=20)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering = ['-id']

from .hr_models import LeaveBalance, LeaveRequest, LeaveLedger
from .workflow_models import WorkflowDefinition, WorkflowInstance, WorkflowEvent
from .crm_models import Customer, Lead, Opportunity
from .inventory_models import StockItem, StockBalance, StockMovement
from .finance_models import LedgerAccount, JournalPosting
from .procurement_models import Supplier, PurchaseOrder, PurchaseEvent
from .sales_models import SalesOrder, SalesEvent

from .project_models import Project, ProjectTask, ProjectTaskEvent

from .advanced_finance_models import AccountingPeriod, PeriodClosure, AdvancedJournal
