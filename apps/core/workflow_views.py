from django import forms
from django.db.models import Subquery
from django.contrib.auth.decorators import login_required
from django.http import HttpResponseForbidden, HttpResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.views.decorators.http import require_http_methods, require_POST
from .models import Tenant, WorkflowDefinition, WorkflowInstance, WorkflowEvent
from .services import tenant_context, require_permission

class SubmitForm(forms.Form):
    definition=forms.ModelChoiceField(queryset=WorkflowDefinition.objects.none())
    subject=forms.CharField(max_length=200)
    def __init__(self,*args,tenant_id,**kwargs):
        super().__init__(*args,**kwargs)
        latest=WorkflowDefinition.objects.filter(tenant_id=tenant_id).order_by('code','-version').distinct('code').values('pk')
        self.fields['definition'].queryset=WorkflowDefinition.objects.filter(tenant_id=tenant_id,pk__in=Subquery(latest)).order_by('code')

@login_required
@require_http_methods(['GET','POST'])
def dashboard(request,tenant_id):
    with tenant_context(request.user,tenant_id):
        require_permission(request.user,'workflow.manage')
        form=SubmitForm(request.POST if request.method=='POST' else None,tenant_id=tenant_id)
        if request.method=='POST' and form.is_valid():
            WorkflowInstance.objects.create(tenant_id=tenant_id,definition=form.cleaned_data['definition'],subject=form.cleaned_data['subject'],maker=request.user,last_actor=request.user)
            return redirect('workflow_dashboard',tenant_id=tenant_id)
        return render(request,'workflow_dashboard.html',dict(tenant=Tenant.objects.get(pk=tenant_id),form=form,instances=list(WorkflowInstance.objects.filter(tenant_id=tenant_id).select_related('definition','maker').order_by('-id')[:100]),events=list(WorkflowEvent.objects.filter(tenant_id=tenant_id).select_related('actor').order_by('-id')[:100])))

@login_required
@require_POST
def decide(request,tenant_id,instance_id):
    with tenant_context(request.user,tenant_id):
        require_permission(request.user,'workflow.manage')
        obj=get_object_or_404(WorkflowInstance.objects.select_related('definition').select_for_update(of=('self',)),tenant_id=tenant_id,pk=instance_id)
        if request.POST.get('revision')!=str(obj.revision): return HttpResponse('Stale revision; refresh.',status=409)
        if obj.status!='PENDING': return HttpResponseForbidden('Terminal workflow.')
        action=request.POST.get('action'); reason=request.POST.get('reason','').strip()[:500]
        own=obj.maker_id==request.user.pk
        if action=='WITHDRAW' and own: obj.status='WITHDRAWN'
        elif action=='REJECT' and not own and reason: obj.status='REJECTED'
        elif action=='APPROVE' and not own and not WorkflowEvent.objects.filter(instance=obj,actor=request.user,action='APPROVE').exists():
            obj.approvals+=1
            obj.status='APPROVED' if obj.approvals==obj.definition.approval_steps else 'PENDING'
        else: return HttpResponseForbidden('Invalid action, duplicate approval or maker-checker restriction.')
        obj.revision+=1; obj.last_actor=request.user; obj.reason=reason
        obj.save(update_fields=['status','revision','approvals','last_actor','reason'])
        return redirect('workflow_dashboard',tenant_id=tenant_id)
