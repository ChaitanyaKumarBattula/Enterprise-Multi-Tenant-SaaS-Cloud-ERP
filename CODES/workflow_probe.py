"""Real HTTP tests for version pinning and independent approvals."""
import django
django.setup()
from CODES.module_probe_fixtures import create_probe_tenant, remove_probe_modules
from apps.core.models import User,Tenant,Membership,WorkflowDefinition,WorkflowInstance,WorkflowEvent,SecurityEvent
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
try:
    for suffix in ('a','b','c','v'):
        users.append(User.objects.create_user(username='wf_probe_'+key+suffix,password=password))
    for suffix in ('a','b'):
        tenants.append(create_probe_tenant(code='WF-'+key+suffix,name='Disposable workflow test',active=True,status='ACTIVE'))
    t,other=tenants; a,b,c,v=users
    for user,role in [(a,'ADMIN'),(b,'ADMIN'),(c,'ADMIN'),(v,'VIEWER')]: Membership.objects.create(tenant=t,user=user,active=True,role=role)
    Membership.objects.create(tenant=other,user=b,active=True,role='ADMIN')
    d=WorkflowDefinition.objects.create(tenant=t,code='TEST',version=1,title='Two step test',approval_steps=2)
    x,y,z,w=map(client,users); base=f'/companies/{t.pk}/workflows/'
    assert x(base)==200 and w(base)==403
    form={'definition':d.pk,'subject':'Synthetic request'}
    assert x(base,form,csrf=False)==403
    assert x(base,form)==302
    obj=WorkflowInstance.objects.get(tenant=t); path=base+str(obj.pk)+'/decision/'
    new=WorkflowDefinition.objects.create(tenant=t,code='TEST',version=2,title='One step test',approval_steps=1)
    assert x(base,form)==200 and WorkflowInstance.objects.filter(tenant=t).count()==1
    assert x(path,{'revision':1,'action':'APPROVE'})==403
    assert y(f'/companies/{other.pk}/workflows/{obj.pk}/decision/',{'revision':1,'action':'APPROVE'})==404
    assert y(path,{'revision':1,'action':'APPROVE'})==302
    obj.refresh_from_db(); assert obj.status=='PENDING' and obj.approvals==1 and obj.definition_id==d.pk
    assert y(path,{'revision':2,'action':'APPROVE'})==403
    assert z(path,{'revision':1,'action':'APPROVE'})==409
    assert z(path,{'revision':2,'action':'APPROVE'})==302
    obj.refresh_from_db(); assert obj.status=='APPROVED' and obj.approvals==2
    assert list(WorkflowEvent.objects.filter(instance=obj).order_by('revision').values_list('action',flat=True))==['SUBMIT','APPROVE','APPROVE']
    assert z(path,{'revision':3,'action':'REJECT','reason':'test'})==403
    assert x(base,{'definition':new.pk,'subject':'Reject me'})==302
    rejected=WorkflowInstance.objects.get(tenant=t,subject='Reject me'); reject_path=base+str(rejected.pk)+'/decision/'
    assert y(reject_path,{'revision':1,'action':'REJECT'})==403
    assert y(reject_path,{'revision':1,'action':'REJECT','reason':'Synthetic rejection'})==302
    rejected.refresh_from_db(); assert rejected.status=='REJECTED'
    assert x(base,{'definition':new.pk,'subject':'Withdraw me'})==302
    withdrawn=WorkflowInstance.objects.get(tenant=t,subject='Withdraw me'); withdraw_path=base+str(withdrawn.pk)+'/decision/'
    assert y(withdraw_path,{'revision':1,'action':'WITHDRAW'})==403
    assert x(withdraw_path,{'revision':1,'action':'WITHDRAW'})==302
    withdrawn.refresh_from_db(); assert withdrawn.status=='WITHDRAWN'
    print('Workflow version pinning, rejection and withdrawal, independent approvals, stale/duplicate/terminal denial, event history, CSRF, role and cross-tenant denial PASS')
finally:
    for t in tenants:
        WorkflowEvent.objects.filter(tenant=t).delete(); WorkflowInstance.objects.filter(tenant=t).delete(); WorkflowDefinition.objects.filter(tenant=t).delete(); SecurityEvent.objects.filter(tenant=t).delete(); Membership.objects.filter(tenant=t).delete(); remove_probe_modules(t); t.delete()
    for u in users: u.delete()
