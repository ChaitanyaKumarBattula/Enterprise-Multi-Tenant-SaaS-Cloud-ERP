import django
django.setup()
from CODES.module_probe_fixtures import create_probe_tenant, remove_probe_modules
from apps.core.models import User,Tenant,Membership,Branch,Department,Employee,Project,ProjectTask,ProjectTaskEvent,SecurityEvent
from django.db import connections, transaction, DatabaseError
from django.conf import settings
from copy import deepcopy
from uuid import uuid4
from secrets import token_urlsafe
from urllib.request import build_opener,HTTPCookieProcessor,HTTPRedirectHandler,Request
from urllib.error import HTTPError
from urllib.parse import urlencode
from http.cookiejar import CookieJar
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None
key=uuid4().hex[:12]; password=token_urlsafe(24); users=[]; tenants=[]
def client(user):
    jar=CookieJar(); opener=build_opener(HTTPCookieProcessor(jar),NoRedirect())
    def call(path,data=None,csrf=True):
        if data is not None:
            data=dict(data)
            if csrf: data['csrfmiddlewaretoken']=next(c.value for c in jar if c.name=='csrftoken')
        req=Request('http://web:8000'+path,data=urlencode(data).encode() if data is not None else None,headers={'Host':'localhost:8000'})
        try:
            with opener.open(req,timeout=10) as response: return response.status
        except HTTPError as e: return e.code
    assert call('/login/')==200
    assert call('/login/',{'username':user.username,'password':password})==302
    return call
from datetime import date
try:
    for suffix in ('a','v'): users.append(User.objects.create_user(username='prj_probe_'+key+suffix,password=password))
    for suffix in ('a','b'): tenants.append(create_probe_tenant(code='PRJ-'+key+suffix,name='Disposable project test',active=True,status='ACTIVE'))
    t,other=tenants; a,v=users
    Membership.objects.create(tenant=t,user=a,active=True,role='ADMIN'); Membership.objects.create(tenant=t,user=v,active=True,role='VIEWER')
    employees=[]
    for tenant in tenants:
        branch=Branch.objects.create(tenant=tenant,code='B',name='Branch')
        dep=Department.objects.create(tenant=tenant,code='D',name='Department')
        employees.append(Employee.objects.create(tenant=tenant,code='E',first_name='Demo',last_name='Employee',email=key+'@example.invalid',employment_type='PERMANENT',start_date=date(2025,1,1),branch=branch,department=dep))
    e,foreign=employees
    x,w=map(client,users); base=f'/companies/{t.pk}/projects/'
    assert x(base)==200 and w(base)==403 and x(f'/companies/{other.pk}/projects/')==403
    p=dict(form='project',code='P1',name='Test project',deadline='2030-01-31')
    assert x(base,p,csrf=False)==403 and x(base,p)==302 and x(base,p)==200
    project=Project.objects.get(tenant=t,code='P1')
    foreign_project=Project.objects.create(tenant=other,code='P1',name='Foreign',deadline=date(2030,1,31),maker=a)
    task=dict(form='task',project=project.pk,reference='T1',title='Test task',assignee=e.pk,deadline='2030-01-15')
    assert x(base,dict(task,assignee=foreign.pk))==200 and x(base,dict(task,project=foreign_project.pk))==200 and x(base,dict(task,deadline='2030-02-01'))==200
    assert x(base,task)==302 and x(base,task)==200
    obj=ProjectTask.objects.get(project=project); url=base+str(obj.pk)+'/decision/'
    assert x(url,{'action':'COMPLETE'})==400 and w(url,{'action':'START'})==403 and x(url,{'action':'START'},csrf=False)==403
    assert x(url,{'action':'START'})==302 and x(url,{'action':'START'})==400
    obj.refresh_from_db(); assert obj.status=='IN_PROGRESS'
    assert x(url,{'action':'COMPLETE'})==302 and x(url,{'action':'COMPLETE'})==400
    obj.refresh_from_db(); assert obj.status=='DONE' and ProjectTaskEvent.objects.filter(task=obj).count()==2
    from pathlib import Path
    cfg=deepcopy(connections.databases['default']); cfg['USER']='p06_runtime'; cfg['PASSWORD']=Path('/run/secrets/db_runtime').read_text().strip()
    connections.databases['project_runtime']=cfg; db=connections['project_runtime']
    with transaction.atomic(using='project_runtime'):
        with db.cursor() as c:
            c.execute("SELECT set_config('erp.user_id',%s,true),set_config('erp.tenant_id',%s,true)",[str(a.pk),str(t.pk)])
            c.execute('SELECT count(*) FROM core_project WHERE tenant_id=%s',[other.pk]); assert c.fetchone()[0]==0
            for sql in ["UPDATE core_projecttask SET status='DONE' WHERE tenant_id=%s",'DELETE FROM core_projecttaskevent WHERE tenant_id=%s']:
                try:
                    with transaction.atomic(using='project_runtime'): c.execute(sql,[t.pk])
                except DatabaseError: pass
                else: raise AssertionError('Runtime project mutation permitted')
    db.close()
    print('Project registration, task assignment, deadline checks, progress lifecycle, duplicate denial, history, CSRF, role and cross-tenant denial PASS')
finally:
    for t in tenants:
        ProjectTaskEvent.objects.filter(tenant=t).delete(); ProjectTask.objects.filter(tenant=t).delete(); Project.objects.filter(tenant=t).delete(); Employee.objects.filter(tenant=t).delete(); Department.objects.filter(tenant=t).delete(); Branch.objects.filter(tenant=t).delete(); SecurityEvent.objects.filter(tenant=t).delete(); Membership.objects.filter(tenant=t).delete(); remove_probe_modules(t); t.delete()
    for u in users: u.delete()
