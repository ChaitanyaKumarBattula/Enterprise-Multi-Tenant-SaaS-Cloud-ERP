from django.http import JsonResponse, HttpResponseForbidden
from django.shortcuts import render, redirect
from django.db import connection, DatabaseError
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_safe, require_POST
from .models import Tenant, Branch, Department, Warehouse, ModuleSetting, SecurityEvent
from .services import user_scope, tenant_context, has_permission, audit_security

@require_safe
def home(request):
    return render(request,'index.html')

@require_safe
def company_signup(request):
    # Public information only: provisioning remains owner-authorised.
    return render(request, 'company_signup.html')

@require_safe
def health(request):
    try:
        with connection.cursor() as cursor: cursor.execute('SELECT 1')
    except DatabaseError:
        return JsonResponse({'status':'unavailable'},status=503)
    return JsonResponse({'status':'ok','scope':'database connectivity only'})

@login_required
@require_safe
def companies(request):
    with user_scope(request.user):
        tenants=list(Tenant.objects.filter(active=True,membership__user=request.user,membership__active=True).order_by('code'))
        with connection.cursor() as cursor:
            allowed=[]
            for tenant in tenants:
                cursor.execute('SELECT public.erp_billing_allowed(%s)',[tenant.pk])
                if cursor.fetchone()[0]: allowed.append(tenant)
            tenants=allowed
    return render(request,'companies.html',{'tenants':tenants})

@login_required
@require_POST
def switch_company(request,tenant_id):
    with tenant_context(request.user,tenant_id):
        if not has_permission(request.user,'workspace.view'):
            audit_security(request.user,tenant_id,'WORKSPACE_SWITCH','DENIED')
            return HttpResponseForbidden('Access denied')
        request.session['selected_tenant']=tenant_id
    return redirect('company_workspace',tenant_id=tenant_id)

@login_required
@require_safe
def company_workspace(request,tenant_id):
    with tenant_context(request.user,tenant_id):
        if not has_permission(request.user,'workspace.view'):
            audit_security(request.user,tenant_id,'WORKSPACE_VIEW','DENIED')
            return HttpResponseForbidden('Access denied')
        tenant=Tenant.objects.get(pk=tenant_id)
        data={'tenant':tenant,'branches':list(Branch.objects.filter(tenant=tenant).order_by('code')),'departments':list(Department.objects.filter(tenant=tenant).order_by('code')),'warehouses':list(Warehouse.objects.filter(tenant=tenant).order_by('code')),'modules':list(ModuleSetting.objects.filter(tenant=tenant).order_by('module_code'))}
        data['can_manage_procurement']=has_permission(request.user,'procurement.manage')
        data['can_manage_sales']=has_permission(request.user,'sales.manage')
        data['can_view_reporting']=has_permission(request.user,'reporting.view')
        data['can_manage_project']=has_permission(request.user,'project.manage')
        data['can_manage_finance']=has_permission(request.user,'finance.manage')
        data['can_manage_inventory']=has_permission(request.user,'inventory.manage')
        data['can_manage_crm']=has_permission(request.user,'crm.manage')
        data['can_manage_workflow']=has_permission(request.user,'workflow.manage')
        data['can_manage_hr']=has_permission(request.user,'hr.manage')
        data['can_view_employees']=has_permission(request.user,'employee.view')
        data['can_view_audit']=has_permission(request.user,'security.audit.view')
        return render(request,'company_workspace.html',data)


@login_required
@require_safe
def security_audit(request, tenant_id):
    import csv
    from django.http import HttpResponse, HttpResponseBadRequest
    from django.core.paginator import Paginator
    from .reporting_views import safe_cell
    with tenant_context(request.user,tenant_id):
        if not has_permission(request.user,'security.audit.view'):
            audit_security(request.user,tenant_id,'AUDIT_VIEW','DENIED')
            return HttpResponseForbidden('Access denied')
        action=request.GET.get('action','').strip()
        outcome=request.GET.get('outcome','').strip()
        export=request.GET.get('format','')
        if len(action)>40 or outcome not in ('','ALLOWED','DENIED') or export not in ('','csv'):
            return HttpResponseBadRequest('Invalid audit filter')
        audit_security(request.user,tenant_id,'AUDIT_EXPORT' if export else 'AUDIT_VIEW','ALLOWED')
        events=SecurityEvent.objects.filter(tenant_id=tenant_id).order_by('-id')
        if action: events=events.filter(action__icontains=action)
        if outcome: events=events.filter(outcome=outcome)
        if export:
            response=HttpResponse(content_type='text/csv; charset=utf-8')
            response['Content-Disposition']='attachment; filename="security-audit.csv"'
            writer=csv.writer(response)
            writer.writerow(['Time','Actor ID','Action','Outcome','Correlation'])
            for e in events[:5000]:
                writer.writerow([safe_cell(v) for v in (e.created_at.isoformat(),e.actor_id,e.action,e.outcome,str(e.correlation_id))])
            response['X-ERP-Export-Limit']='5000'
            return response
        page=Paginator(events,50).get_page(request.GET.get('page',1))
        return render(request,'security_audit.html',{'events':page,'page':page,'tenant_id':tenant_id,'action':action,'outcome':outcome})
