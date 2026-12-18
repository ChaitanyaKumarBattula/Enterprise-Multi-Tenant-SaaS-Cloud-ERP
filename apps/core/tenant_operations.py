"""Trusted local operator workflow only; no HTTP mutation endpoints in this candidate."""
import re
from django.core.exceptions import ValidationError, PermissionDenied
from django.core.validators import validate_email
from django.db import transaction, connection
from django.utils import timezone
from .models import Tenant, TenantRegistration, Membership, Branch, Department, Warehouse, ModuleSetting, ProvisionStep, LifecycleEvent, User

MANDATORY=('M01','M10','M12')
def operator_only():
    with connection.cursor() as c:
        c.execute('SELECT current_user')
        if c.fetchone()[0]!='p06_migrator': raise PermissionDenied('Trusted local migrator only')

def record(action,registration=None,tenant=None,reason=''):
    LifecycleEvent.objects.create(action=action,registration=registration,tenant=tenant,reason=reason)

@transaction.atomic
def register(code,name,industry,email):
    operator_only(); code=code.strip().upper(); name=name.strip(); industry=industry.strip()
    if not re.fullmatch(r'[A-Z0-9][A-Z0-9_-]{0,31}',code) or not name or len(name)>200 or not industry or len(industry)>32 or len(email)>254: raise ValidationError('Invalid company details')
    validate_email(email)
    r,created=TenantRegistration.objects.get_or_create(requested_code=code,defaults=dict(company_name=name,industry=industry,contact_email=email))
    if (r.company_name,r.industry,r.contact_email)!=(name,industry,email): raise ValidationError('Registration code already used with different details')
    if created: record('REGISTERED',registration=r)
    return r

@transaction.atomic
def review(code,decision,reason):
    operator_only(); r=TenantRegistration.objects.select_for_update().get(requested_code=code)
    if not reason.strip(): raise ValidationError('Review reason required')
    transitions={'UNDER_REVIEW':('SUBMITTED','RETURNED'),'APPROVED':('UNDER_REVIEW',),'REJECTED':('UNDER_REVIEW',),'RETURNED':('UNDER_REVIEW',)}
    if decision not in transitions or r.status not in transitions[decision]: raise ValidationError('Invalid review transition')
    r.status=decision; r.review_reason=reason; r.save(update_fields=['status','review_reason']); record(decision,registration=r,reason=reason)
    return r

@transaction.atomic
def provision(code,username,city,departments,warehouse_count):
    operator_only(); r=TenantRegistration.objects.select_for_update().get(requested_code=code)
    if r.status=='PROVISIONED':
        if not Membership.objects.filter(tenant=r.tenant,user__username=username).exists(): raise ValidationError('Provisioned registration belongs to another administrator')
        return r.tenant
    if r.status!='APPROVED': raise ValidationError('Registration must be approved')
    user=User.objects.get(username=username,is_active=True)
    if not departments or warehouse_count<1: raise ValidationError('Organisation configuration required')
    t=Tenant.objects.create(code=code,name=r.company_name,industry=r.industry)
    Membership.objects.create(tenant=t,user=user,active=True)
    b=Branch.objects.create(tenant=t,code='HQ',name=f'{city} HQ',address={'city':city})
    for i,name in enumerate(departments,1): Department.objects.create(tenant=t,code=f'D{i:02}',name=name)
    for i in range(1,warehouse_count+1): Warehouse.objects.create(tenant=t,branch=b,code=f'W{i:02}',name=f'Warehouse {i}')
    for i in range(1,13):
        m=f'M{i:02}'; ModuleSetting.objects.create(tenant=t,module_code=m,enabled=m in MANDATORY)
    ProvisionStep.objects.create(tenant=t,step_code='BASE_ORGANISATION',status='COMPLETED',attempt=1,completed_at=timezone.now())
    r.tenant=t; r.status='PROVISIONED'; r.save(update_fields=['tenant','status']); record('PROVISIONED',r,t)
    return t

@transaction.atomic
def set_lifecycle(code,action,reason):
    operator_only(); t=Tenant.objects.select_for_update().get(code=code)
    if not reason.strip(): raise ValidationError('Lifecycle reason required')
    if action=='ACTIVATE' and t.status=='CONFIGURING':
        if not ProvisionStep.objects.filter(tenant=t,step_code='BASE_ORGANISATION',status='COMPLETED').exists() or not Membership.objects.filter(tenant=t,active=True,user__is_active=True).exists() or ModuleSetting.objects.filter(tenant=t,module_code__in=MANDATORY,enabled=True).count()!=3: raise ValidationError('Provisioning incomplete')
        t.status='ACTIVE'; t.active=True; t.activated_at=timezone.now()
    elif action=='SUSPEND' and t.status=='ACTIVE': t.status='SUSPENDED'; t.active=False; t.suspended_at=timezone.now()
    elif action=='REACTIVATE' and t.status=='SUSPENDED':
        if not Membership.objects.filter(tenant=t,active=True,user__is_active=True).exists(): raise ValidationError('No active membership')
        t.status='ACTIVE'; t.active=True
    else: raise ValidationError('Invalid lifecycle transition')
    t.save(update_fields=['status','active','activated_at','suspended_at']); record(action,tenant=t,reason=reason)
    return t
