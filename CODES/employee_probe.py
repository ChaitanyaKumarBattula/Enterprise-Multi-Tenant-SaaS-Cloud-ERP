"""Real HTTP employee workflow and isolation check with disposable synthetic data."""
import django
django.setup()
from django.db import connection
from CODES.module_probe_fixtures import create_probe_tenant, remove_probe_modules
from apps.core.models import User,Tenant,Membership,Branch,Department,Employee,EmployeeEvent,SecurityEvent
from uuid import uuid4
from secrets import token_urlsafe
from urllib.request import build_opener,HTTPCookieProcessor,HTTPRedirectHandler,Request
from urllib.error import HTTPError
from urllib.parse import urlencode
from http.cookiejar import CookieJar
from django.utils import timezone
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None
with connection.cursor() as c:
    c.execute('SELECT current_user'); assert c.fetchone()[0]=='p06_migrator'
key=uuid4().hex[:12]; password=token_urlsafe(24); u=None; t=None; other=None
try:
    u=User.objects.create_user(username='emp_probe_'+key,password=password)
    t=create_probe_tenant(code='EP-'+key,name='Disposable employee test',active=True,status='ACTIVE')
    other=create_probe_tenant(code='EO-'+key,name='Other employee test',active=True,status='ACTIVE')
    m=Membership.objects.create(user=u,tenant=t,active=True,role='ADMIN')
    Membership.objects.create(user=u,tenant=other,active=True,role='ADMIN')
    b=Branch.objects.create(tenant=t,code='HQ',name='Test HQ')
    d=Department.objects.create(tenant=t,code='HR',name='Test HR')
    ob=Branch.objects.create(tenant=other,code='HQ',name='Other HQ')
    jar=CookieJar(); opener=build_opener(HTTPCookieProcessor(jar),NoRedirect())
    def call(path,data=None,csrf=True):
        if data is not None:
            data=dict(data)
            if csrf: data['csrfmiddlewaretoken']=next(c.value for c in jar if c.name=='csrftoken')
        req=Request('http://web:8000'+path,data=urlencode(data).encode() if data is not None else None,headers={'Host':'localhost:8000'})
        try:
            with opener.open(req,timeout=10) as response: return response.status,response.read().decode()
        except HTTPError as e: return e.code,e.read().decode()
    status,html=call('/login/'); assert status==200 and 'password-toggle' in html and 'type="password"' in html
    assert call('/login/',{'username':u.username,'password':password})[0]==302
    base=f'/companies/{t.pk}/employees/'
    assert call(base)[0]==200
    form=dict(first_name='Synthetic',last_name='Probe',email=key+'@example.invalid',phone='',employment_type='PERMANENT',start_date=timezone.localdate().isoformat(),branch=b.pk,department=d.pk)
    assert call(base+'register/',form,csrf=False)[0]==403
    assert call(base+'register/',dict(form,branch=ob.pk))[0]==200
    assert not Employee.objects.filter(tenant=t).exists()
    assert call(base+'register/',form)[0]==302
    e=Employee.objects.get(tenant=t); assert e.status=='DRAFT'
    assert call(base+'register/',form)[0]==200 and Employee.objects.filter(tenant=t).count()==1
    path=base+str(e.pk)+'/'
    assert call(path)[0]==200
    assert call(base+'?q='+e.code)[0]==200
    assert call(f'/companies/{other.pk}/employees/{e.pk}/')[0]==404
    assert call(path+'edit/',dict(form,first_name='Changed'))[0]==302
    e.refresh_from_db(); assert e.first_name=='Changed'
    assert call(path+'submit/',{})[0]==302
    e.refresh_from_db(); assert e.status=='ONBOARDING'
    status,_=call(path+'submit/',{}); assert status==403, f'Repeated submission expected 403, received {status}'
    status,_=call(path+'edit/',form); assert status==403, f'Non-draft edit expected 403, received {status}'
    e.refresh_from_db(); assert e.status=='ONBOARDING' and e.first_name=='Changed'
    assert set(EmployeeEvent.objects.filter(employee=e).values_list('action',flat=True))=={'REGISTERED','UPDATED','SUBMITTED'}
    Membership.objects.filter(pk=m.pk).update(role='VIEWER')
    assert call(base)[0]==403
    assert call(base+'register/',form)[0]==403
    print('Employee registration, duplicate and cross-tenant denial, draft update, submission, history, CSRF and role denial PASS')
    print('Password eye markup present PASS (visual toggle requires browser check)')
finally:
    for tenant in (t,other):
        if tenant:
            EmployeeEvent.objects.filter(tenant=tenant).delete(); Employee.objects.filter(tenant=tenant).delete(); SecurityEvent.objects.filter(tenant=tenant).delete()
            Membership.objects.filter(tenant=tenant).delete(); Department.objects.filter(tenant=tenant).delete(); Branch.objects.filter(tenant=tenant).delete(); remove_probe_modules(tenant); tenant.delete()
    if u: u.delete()
