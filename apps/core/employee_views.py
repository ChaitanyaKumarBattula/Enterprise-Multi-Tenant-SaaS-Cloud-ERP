"""M03 initial employee registration and directory candidate. No account creation."""
from uuid import uuid4
from django import forms
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.http import Http404, HttpResponseForbidden
from django.shortcuts import render, redirect
from django.views.decorators.http import require_http_methods, require_safe, require_POST
from .models import Employee, EmployeeEvent, Tenant, Branch, Department
from .services import tenant_context, require_permission

class EmployeeForm(forms.ModelForm):
    class Meta:
        model=Employee
        fields=['first_name','last_name','email','phone','employment_type','start_date','branch','department']
        widgets={'start_date':forms.DateInput(attrs={'type':'date'},format='%Y-%m-%d')}
    def __init__(self,*args,tenant_id,**kwargs):
        super().__init__(*args,**kwargs)
        self.tenant_id=tenant_id
        self.fields['branch'].queryset=Branch.objects.filter(tenant_id=tenant_id,active=True)
        self.fields['department'].queryset=Department.objects.filter(tenant_id=tenant_id,active=True)
        for name in ('branch','department'):
            self.fields[name].label_from_instance=lambda obj:f'{obj.code} — {obj.name}'
    def clean_email(self):
        value=self.cleaned_data['email'].strip().lower()
        if Employee.objects.filter(tenant_id=self.tenant_id,email__iexact=value).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError('Email already registered for this company.')
        return value

def get_employee(tenant_id,employee_id,lock=False):
    qs=Employee.objects.filter(tenant_id=tenant_id)
    # PostgreSQL applies UPDATE RLS to SELECT FOR UPDATE. Non-drafts are
    # readable but not lockable; inspect their status before taking a lock.
    try: employee=qs.get(pk=employee_id)
    except Employee.DoesNotExist: raise Http404
    if not lock or employee.status!='DRAFT': return employee
    try: return qs.select_for_update().get(pk=employee_id)
    except Employee.DoesNotExist:
        # A concurrent submission may have changed the row while we waited.
        # Re-read under SELECT RLS; never permit a write without a draft lock.
        try: employee=qs.get(pk=employee_id)
        except Employee.DoesNotExist: raise Http404
        if employee.status=='DRAFT':
            raise Http404
        return employee

@login_required
@require_safe
def directory(request,tenant_id):
    with tenant_context(request.user,tenant_id):
        require_permission(request.user,'employee.view')
        qs=Employee.objects.filter(tenant_id=tenant_id).select_related('branch','department').order_by('code')
        query=request.GET.get('q','').strip()[:100]; status=request.GET.get('status','')
        branch=request.GET.get('branch',''); department=request.GET.get('department','')
        if query: qs=qs.filter(Q(code__icontains=query)|Q(first_name__icontains=query)|Q(last_name__icontains=query))
        if status in ('DRAFT','ONBOARDING'): qs=qs.filter(status=status)
        if branch.isascii() and branch.isdigit() and len(branch)<=18: qs=qs.filter(branch_id=int(branch))
        if department.isascii() and department.isdigit() and len(department)<=18: qs=qs.filter(department_id=int(department))
        from django.core.paginator import Paginator
        page=Paginator(qs,25).get_page(request.GET.get('page',1))
        params=request.GET.copy(); params.pop('page',None)
        return render(request,'employee_directory.html',dict(tenant=Tenant.objects.get(pk=tenant_id),page=page,q=query,status=status,branch=branch,department=department,branches=list(Branch.objects.filter(tenant_id=tenant_id)),departments=list(Department.objects.filter(tenant_id=tenant_id)),filters=params.urlencode()))

@login_required
@require_safe
def detail(request,tenant_id,employee_id):
    with tenant_context(request.user,tenant_id):
        require_permission(request.user,'employee.view')
        employee=get_employee(tenant_id,employee_id)
        return render(request,'employee_detail.html',dict(employee=employee,events=list(EmployeeEvent.objects.filter(tenant_id=tenant_id,employee=employee)),tenant=Tenant.objects.get(pk=tenant_id)))

@login_required
@require_http_methods(['GET','POST'])
def register(request,tenant_id,employee_id=None):
    with tenant_context(request.user,tenant_id):
        require_permission(request.user,'employee.manage')
        employee=get_employee(tenant_id,employee_id,lock=request.method=='POST') if employee_id else None
        if employee and employee.status!='DRAFT': return HttpResponseForbidden('Only draft profiles can be edited.')
        form=EmployeeForm(request.POST if request.method=='POST' else None,instance=employee,tenant_id=tenant_id)
        if request.method=='POST' and form.is_valid():
            try:
                with transaction.atomic():
                    obj=form.save(commit=False)
                    if not employee_id:
                        obj.tenant_id=tenant_id; obj.code='EMP-'+uuid4().hex.upper()
                    if employee_id: obj.save(update_fields=EmployeeForm.Meta.fields)
                    else: obj.save()
                    EmployeeEvent.objects.create(tenant_id=tenant_id,employee=obj,actor=request.user,action='UPDATED' if employee_id else 'REGISTERED')
            except IntegrityError:
                form.add_error(None,'Employee data conflicts with an existing record or organisation.')
            else: return redirect('employee_detail',tenant_id=tenant_id,employee_id=obj.pk)
        return render(request,'employee_form.html',dict(form=form,tenant=Tenant.objects.get(pk=tenant_id),employee=employee))

@login_required
@require_POST
def submit(request,tenant_id,employee_id):
    with tenant_context(request.user,tenant_id):
        require_permission(request.user,'employee.manage')
        employee=get_employee(tenant_id,employee_id,lock=True)
        if employee.status!='DRAFT': return HttpResponseForbidden('Only drafts can be submitted.')
        if not employee.branch.active or not employee.department.active: return HttpResponseForbidden('Organisation is inactive.')
        employee.status='ONBOARDING'; employee.save(update_fields=['status'])
        EmployeeEvent.objects.create(tenant_id=tenant_id,employee=employee,actor=request.user,action='SUBMITTED')
        return redirect('employee_detail',tenant_id=tenant_id,employee_id=employee.pk)
