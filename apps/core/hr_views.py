from datetime import timedelta
from decimal import Decimal
from django import forms
from django.contrib.auth.decorators import login_required
from django.db import connection
from django.http import HttpResponseForbidden
from django.shortcuts import render, redirect, get_object_or_404
from django.views.decorators.http import require_http_methods, require_POST
from .models import Tenant, LeaveBalance, LeaveRequest, LeaveLedger
from .services import tenant_context, require_permission

class LeaveForm(forms.Form):
    balance=forms.ModelChoiceField(queryset=LeaveBalance.objects.none())
    start=forms.DateField(widget=forms.DateInput(attrs={'type':'date'}))
    end=forms.DateField(widget=forms.DateInput(attrs={'type':'date'}))
    half_day=forms.BooleanField(required=False)
    reason=forms.CharField(max_length=500,widget=forms.Textarea(attrs={'rows':3}))
    def __init__(self,*args,tenant_id,**kwargs):
        super().__init__(*args,**kwargs)
        self.fields['balance'].queryset=LeaveBalance.objects.filter(tenant_id=tenant_id).select_related('employee').order_by('employee__code','category')
    def clean(self):
        data=super().clean(); a=data.get('start'); b=data.get('end'); balance=data.get('balance')
        if not a or not b or not balance: return data
        if b<a or a.year!=balance.year or b.year!=balance.year: raise forms.ValidationError('Dates must be ordered and within the allocation year.')
        if data.get('half_day') and a!=b: raise forms.ValidationError('Half-day leave requires a single date.')
        days=sum((a+timedelta(days=i)).weekday()<5 for i in range((b-a).days+1))
        if not days: raise forms.ValidationError('No working days in the selected period.')
        data['days']=Decimal('0.5') if data.get('half_day') else Decimal(days)
        return data

def employee_lock(employee_id):
    # All leave writes for a single employee serialize across categories.
    with connection.cursor() as c: c.execute('SELECT pg_advisory_xact_lock(%s)',[employee_id])

def ledger(balance,request,actor,action,reserved=0,used=0,reason=''):
    LeaveLedger.objects.create(tenant_id=balance.tenant_id,balance=balance,request=request,actor=actor,action=action,reserved_delta=reserved,used_delta=used,reason=reason)

@login_required
@require_http_methods(['GET','POST'])
def dashboard(request,tenant_id):
    with tenant_context(request.user,tenant_id):
        require_permission(request.user,'hr.manage')
        form=LeaveForm(request.POST if request.method=='POST' else None,tenant_id=tenant_id)
        if request.method=='POST' and form.is_valid():
            data=form.cleaned_data; selected=data['balance']; employee_lock(selected.employee_id)
            balance=LeaveBalance.objects.select_for_update().get(pk=selected.pk,tenant_id=tenant_id)
            overlap=LeaveRequest.objects.filter(tenant_id=tenant_id,balance__employee_id=balance.employee_id,status__in=['PENDING','APPROVED'],start__lte=data['end'],end__gte=data['start']).exists()
            if overlap: form.add_error(None,'Overlapping pending or approved leave exists.')
            elif balance.available<data['days']: form.add_error(None,'Insufficient available entitlement.')
            else:
                obj=LeaveRequest.objects.create(tenant_id=tenant_id,balance=balance,requested_by=request.user,start=data['start'],end=data['end'],days=data['days'],reason=data['reason'])
                balance.reserved+=obj.days; balance.save(update_fields=['reserved']); ledger(balance,obj,request.user,'RESERVE',reserved=obj.days)
                return redirect('hr_dashboard',tenant_id=tenant_id)
        return render(request,'hr_dashboard.html',dict(tenant=Tenant.objects.get(pk=tenant_id),form=form,balances=list(LeaveBalance.objects.filter(tenant_id=tenant_id).select_related('employee').order_by('employee__code','category')),requests=list(LeaveRequest.objects.filter(tenant_id=tenant_id).select_related('balance__employee','requested_by').order_by('-id')[:100]),events=list(LeaveLedger.objects.filter(tenant_id=tenant_id).select_related('balance__employee','actor').order_by('-id')[:100])))

@login_required
@require_POST
def decide(request,tenant_id,request_id):
    with tenant_context(request.user,tenant_id):
        require_permission(request.user,'hr.manage')
        preliminary=get_object_or_404(LeaveRequest.objects.select_related('balance'),tenant_id=tenant_id,pk=request_id)
        employee_lock(preliminary.balance.employee_id)
        obj=get_object_or_404(LeaveRequest.objects.select_for_update(),tenant_id=tenant_id,pk=request_id)
        balance=LeaveBalance.objects.select_for_update().get(tenant_id=tenant_id,pk=obj.balance_id)
        action=request.POST.get('action'); reason=request.POST.get('reason','').strip()[:500]
        own=obj.requested_by_id==request.user.pk
        if action=='APPROVED' and obj.status=='PENDING' and not own: reserved=-obj.days; used=obj.days
        elif action=='REJECTED' and obj.status=='PENDING' and not own and reason: reserved=-obj.days; used=Decimal(0)
        elif action=='WITHDRAWN' and obj.status=='PENDING' and own: reserved=-obj.days; used=Decimal(0)
        elif action=='CANCELLED' and obj.status=='APPROVED' and not own and reason: reserved=Decimal(0); used=-obj.days
        else: return HttpResponseForbidden('Invalid transition, missing reason or self-approval prohibited.')
        balance.reserved+=reserved; balance.used+=used; balance.save(update_fields=['reserved','used'])
        obj.status=action; obj.save(update_fields=['status']); ledger(balance,obj,request.user,action,reserved,used,reason)
        return redirect('hr_dashboard',tenant_id=tenant_id)
