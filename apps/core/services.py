from contextlib import contextmanager
from django.core.exceptions import PermissionDenied
from django.db import transaction, connection
from .models import Membership, ModuleSetting

@contextmanager
def user_scope(user):
    if not user.is_authenticated or not user.is_active or not user.pk:
        raise PermissionDenied
    if connection.in_atomic_block:
        raise PermissionDenied('Nested scope prohibited')
    with transaction.atomic():
        with connection.cursor() as c:
            c.execute("SELECT set_config('erp.user_id', %s, true), set_config('erp.tenant_id', '', true)",[str(user.pk)])
        yield

@contextmanager
def tenant_context(user, tenant_id):
    if not tenant_id: raise PermissionDenied
    with user_scope(user):
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_xact_lock_shared(hashtextextended('erp.entitlement:'||%s::text,0))", [tenant_id])
        if not Membership.objects.filter(user_id=user.pk,tenant_id=tenant_id,active=True,tenant__active=True).exists():
            raise PermissionDenied
        with connection.cursor() as cursor:
            cursor.execute("SELECT public.erp_billing_allowed(%s)",[tenant_id])
            if not cursor.fetchone()[0]:
                raise PermissionDenied("Subscription access suspended")
            cursor.execute("SELECT set_config('erp.tenant_id', %s, true)",[str(tenant_id)])
        yield tenant_id

ROLE_PERMISSIONS = {'VIEWER': frozenset({'workspace.view'}), 'ADMIN': frozenset({'workspace.view','security.audit.view','employee.view','employee.manage','hr.manage','workflow.manage','crm.manage','inventory.manage','finance.manage','procurement.manage','sales.manage','project.manage','reporting.view'}), 'NONE': frozenset()}

PERMISSION_MODULE = {'employee.view':'M03','employee.manage':'M03','hr.manage':'M02','workflow.manage':'M10','crm.manage':'M04','inventory.manage':'M06','finance.manage':'M08','procurement.manage':'M05','sales.manage':'M07','project.manage':'M09','reporting.view':'M11'}
MODULE_DEPENDENCIES = {'M02':{'M03'},'M09':{'M03'},'M05':{'M06'},'M07':{'M06','M04'},'M11':{'M02','M03','M04','M05','M06','M07','M08','M09'}}

def has_permission(user, permission):
    if not user.is_authenticated or not user.is_active or not connection.in_atomic_block:
        return False
    with connection.cursor() as cursor:
        cursor.execute("SELECT current_setting('erp.user_id',true), current_setting('erp.tenant_id',true)")
        uid, tid = cursor.fetchone()
    if uid != str(user.pk) or not tid:
        return False
    with connection.cursor() as cursor:
        cursor.execute("SELECT public.erp_billing_allowed(%s)",[int(tid)])
        if not cursor.fetchone()[0]:
            return False
    role = Membership.objects.filter(user_id=user.pk,tenant_id=tid,active=True,tenant__active=True).values_list('role',flat=True).first()
    if permission not in ROLE_PERMISSIONS.get(role, ()):
        return False
    module = PERMISSION_MODULE.get(permission)
    if not module:  # workspace and security are mandatory baseline functions
        return True
    required = {module} | MODULE_DEPENDENCIES.get(module,set())
    if not required <= set(ModuleSetting.objects.filter(tenant_id=tid,enabled=True).values_list('module_code',flat=True)):
        return False
    with connection.cursor() as cursor:
        for code in sorted(required):
            cursor.execute('SELECT public.erp_billing_module_allowed(%s,%s)',[int(tid),code])
            if not cursor.fetchone()[0]:
                return False
    return True

def require_permission(user, permission):
    if not has_permission(user, permission):
        raise PermissionDenied

def audit_security(user, tenant_id, action, outcome):
    from uuid import uuid4
    from django.utils import timezone
    # No RETURNING: viewers may append but cannot read audit records.
    with connection.cursor() as cursor:
        cursor.execute("INSERT INTO core_securityevent (tenant_id,actor_id,action,outcome,correlation_id,created_at) VALUES (%s,%s,%s,%s,%s,%s)", [tenant_id,user.pk,action,outcome,uuid4(),timezone.now()])
