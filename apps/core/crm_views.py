from uuid import uuid4
from django import forms
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.http import HttpResponseForbidden
from django.shortcuts import render, redirect, get_object_or_404
from django.views.decorators.http import require_http_methods, require_POST
from .models import Tenant, Customer, Lead, Opportunity
from .services import tenant_context, require_permission, audit_security

class CustomerForm(forms.ModelForm):
    class Meta:
        model=Customer
        fields=['name','email','industry','billing_address','shipping_address']
class LeadForm(forms.ModelForm):
    class Meta:
        model=Lead
        fields=['name','email','source','requirements','value']
    def clean_value(self):
        value=self.cleaned_data['value']
        if value<0: raise forms.ValidationError('Value cannot be negative.')
        return value

@login_required
@require_http_methods(['GET','POST'])
def dashboard(request,tenant_id):
    with tenant_context(request.user,tenant_id):
        require_permission(request.user,'crm.manage')
        kind=request.POST.get('kind')
        customer_form=CustomerForm(request.POST if kind=='customer' else None)
        lead_form=LeadForm(request.POST if kind=='lead' else None)
        if request.method=='POST':
            if kind not in ('customer','lead'): return HttpResponseForbidden('Unknown form')
            form=customer_form if kind=='customer' else lead_form
            if form.is_valid():
                obj=form.save(commit=False); obj.tenant_id=tenant_id; obj.email=obj.email.lower(); obj.code=('CUS-' if kind=='customer' else 'LEAD-')+uuid4().hex[:20].upper()
                try:
                    with transaction.atomic(): obj.save()
                except IntegrityError: form.add_error('email','Duplicate record or invalid data.')
                else:
                    audit_security(request.user,tenant_id,'CRM_'+kind.upper()+'_CREATE','ALLOWED')
                    return redirect('crm_dashboard',tenant_id=tenant_id)
        q=request.GET.get('q','').strip()[:100]
        customers=Customer.objects.filter(tenant_id=tenant_id); leads=Lead.objects.filter(tenant_id=tenant_id); opportunities=Opportunity.objects.filter(tenant_id=tenant_id)
        if q:
            from django.db.models import Q
            customers=customers.filter(Q(name__icontains=q)|Q(code__icontains=q)|Q(email__icontains=q)); leads=leads.filter(Q(name__icontains=q)|Q(code__icontains=q)|Q(email__icontains=q)); opportunities=opportunities.filter(Q(subject__icontains=q)|Q(code__icontains=q))
        return render(request,'crm_dashboard.html',dict(tenant=Tenant.objects.get(pk=tenant_id),customer_form=customer_form,lead_form=lead_form,customers=list(customers.order_by('-id')[:100]),leads=list(leads.order_by('-id')[:100]),opportunities=list(opportunities.order_by('-id')[:100]),q=q))

@login_required
@require_POST
def transition(request,tenant_id,kind,object_id):
    with tenant_context(request.user,tenant_id):
        require_permission(request.user,'crm.manage')
        cls={'customer':Customer,'lead':Lead,'opportunity':Opportunity}.get(kind)
        if cls is None: return HttpResponseForbidden('Unknown record type')
        obj=get_object_or_404(cls.objects.select_for_update(),pk=object_id,tenant_id=tenant_id)
        action=request.POST.get('action'); reason=request.POST.get('reason','').strip()[:500]
        allowed={'customer':{'DRAFT':['ACTIVE'],'ACTIVE':['INACTIVE'],'INACTIVE':['ACTIVE']},'lead':{'NEW':['QUALIFIED','DISQUALIFIED'],'QUALIFIED':['CONVERTED']},'opportunity':{'OPEN':['WON','LOST']}}
        if action not in allowed[kind].get(obj.status,[]) or (action in ('LOST','DISQUALIFIED') and not reason): return HttpResponseForbidden('Invalid transition or missing reason')
        if kind=='lead' and action=='CONVERTED':
            Opportunity.objects.create(tenant_id=tenant_id,lead=obj,code='OPP-'+uuid4().hex[:20].upper(),subject=obj.name,value=obj.value)
        obj.status=action
        fields=['status']
        if kind!='customer': obj.reason=reason; fields.append('reason')
        obj.save(update_fields=fields)
        audit_security(request.user,tenant_id,'CRM_'+kind.upper()+'_'+action,'ALLOWED')
        return redirect('crm_dashboard',tenant_id=tenant_id)
