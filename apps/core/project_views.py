from django import forms
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.http import HttpResponseBadRequest
from django.shortcuts import render, redirect, get_object_or_404
from django.views.decorators.http import require_http_methods, require_POST
from django.utils import timezone
from .models import Tenant, Employee, Project, ProjectTask, ProjectTaskEvent
from .services import tenant_context, require_permission, audit_security

class ProjectForm(forms.ModelForm):
    class Meta:
        model=Project
        fields=['code','name','deadline']
        widgets={'deadline':forms.DateInput(attrs={'type':'date'})}

class TaskForm(forms.ModelForm):
    class Meta:
        model=ProjectTask
        fields=['project','reference','title','assignee','deadline']
        widgets={'deadline':forms.DateInput(attrs={'type':'date'})}
    def __init__(self,tenant_id,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.fields['project'].queryset=Project.objects.filter(tenant_id=tenant_id).order_by('code')
        self.fields['project'].label_from_instance=lambda o:f'{o.code} — {o.name}'
        self.fields['assignee'].queryset=Employee.objects.filter(tenant_id=tenant_id).order_by('code')
        self.fields['assignee'].label_from_instance=lambda o:f'{o.code} — {o.first_name} {o.last_name}'
    def clean(self):
        d=super().clean()
        if d.get('project') and d.get('deadline') and d['deadline']>d['project'].deadline:
            self.add_error('deadline','Task deadline cannot exceed the project deadline.')
        return d

@login_required
@require_http_methods(['GET','POST'])
def dashboard(request,tenant_id):
    with tenant_context(request.user,tenant_id):
        require_permission(request.user,'project.manage')
        kind=request.POST.get('form') if request.method=='POST' else None
        pf=ProjectForm(request.POST if kind=='project' else None)
        tf=TaskForm(tenant_id,request.POST if kind=='task' else None)
        if request.method=='POST':
            if kind not in ('project','task'): return HttpResponseBadRequest('Unknown form')
            form=pf if kind=='project' else tf
            if form.is_valid():
                obj=form.save(commit=False); obj.tenant_id=tenant_id; obj.maker=request.user
                try:
                    with transaction.atomic():
                        obj.save(); audit_security(request.user,tenant_id,'PRJ_'+kind.upper(),'ALLOWED')
                except IntegrityError: form.add_error(None,'Duplicate or invalid record.')
                else: return redirect('project_dashboard',tenant_id=tenant_id)
        projects=Project.objects.filter(tenant_id=tenant_id).annotate(total=Count('projecttask'),done=Count('projecttask',filter=Q(projecttask__status='DONE'))).order_by('-id')
        tasks=ProjectTask.objects.filter(tenant_id=tenant_id).select_related('project','assignee').order_by('deadline','id')
        q=request.GET.get('q','').strip()[:100]
        if q: tasks=tasks.filter(Q(reference__icontains=q)|Q(title__icontains=q)|Q(project__code__icontains=q))
        ps=list(projects[:100])
        for p in ps: p.progress=round(100*p.done/p.total) if p.total else 0
        return render(request,'project_dashboard.html',dict(tenant=Tenant.objects.get(pk=tenant_id),pf=pf,tf=tf,projects=ps,tasks=list(tasks[:100]),events=list(ProjectTaskEvent.objects.filter(tenant_id=tenant_id).select_related('task','actor').order_by('-id')[:100]),q=q,today=timezone.localdate()))

@login_required
@require_POST
def decide(request,tenant_id,task_id):
    with tenant_context(request.user,tenant_id):
        require_permission(request.user,'project.manage')
        task=get_object_or_404(ProjectTask,tenant_id=tenant_id,pk=task_id)
        action=request.POST.get('action')
        if action not in ('START','COMPLETE'): return HttpResponseBadRequest('Invalid task action')
        try:
            with transaction.atomic():
                ProjectTaskEvent.objects.create(tenant_id=tenant_id,task=task,actor=request.user,action=action)
                audit_security(request.user,tenant_id,'PRJ_'+action,'ALLOWED')
        except IntegrityError: return HttpResponseBadRequest('Invalid, duplicate or stale task action')
        return redirect('project_dashboard',tenant_id=tenant_id)
