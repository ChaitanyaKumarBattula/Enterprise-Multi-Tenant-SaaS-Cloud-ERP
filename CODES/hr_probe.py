"""Exercise real HTTP leave submission, approval, cancellation and isolation."""
import django
django.setup()
from CODES.module_probe_fixtures import create_probe_tenant, remove_probe_modules
from apps.core.models import User,Tenant,Membership,Branch,Department,Employee,LeaveBalance,LeaveRequest,LeaveLedger,SecurityEvent
from django.utils import timezone
from datetime import date,timedelta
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
    for suffix in ('a','b','v'):
        users.append(User.objects.create_user(username='hr_probe_'+key+suffix,password=password))
    for suffix in ('a','b'):
        tenants.append(create_probe_tenant(code='HR-'+key+suffix,name='Disposable HR test',active=True,status='ACTIVE'))
    t,other=tenants; a,b,v=users
    for user,role in [(a,'ADMIN'),(b,'ADMIN'),(v,'VIEWER')]: Membership.objects.create(tenant=t,user=user,active=True,role=role)
    Membership.objects.create(tenant=other,user=a,active=True,role='ADMIN')
    branch=Branch.objects.create(tenant=t,code='HQ',name='HQ'); dept=Department.objects.create(tenant=t,code='HR',name='HR')
    year=timezone.localdate().year; day=date(year,1,1)
    while day.weekday()!=0: day+=timedelta(days=1)
    e=Employee.objects.create(tenant=t,code='HR-TEST',first_name='Test',last_name='Employee',email=key+'@example.invalid',employment_type='PERMANENT',start_date=day,branch=branch,department=dept)
    bal=LeaveBalance.objects.create(tenant=t,employee=e,category='ANNUAL',year=year,allocation=24)
    x,y,z=client(a),client(b),client(v); base=f'/companies/{t.pk}/hr/'
    assert x(base)==200 and z(base)==403
    form=dict(balance=bal.pk,start=day.isoformat(),end=(day+timedelta(days=1)).isoformat(),reason='Synthetic test')
    assert x(base,form,csrf=False)==403
    assert x(f'/companies/{other.pk}/hr/',form)==200 and not LeaveRequest.objects.filter(tenant=other).exists()
    assert x(base,form)==302
    lr=LeaveRequest.objects.get(tenant=t); path=base+str(lr.pk)+'/decision/'
    bal.refresh_from_db(); assert bal.reserved==2 and bal.used==0
    assert x(base,form)==200 and LeaveRequest.objects.filter(tenant=t).count()==1
    assert x(path,{'action':'APPROVED'})==403
    assert y(path,{'action':'APPROVED'})==302
    bal.refresh_from_db(); assert bal.reserved==0 and bal.used==2
    assert y(path,{'action':'APPROVED'})==403
    assert y(path,{'action':'CANCELLED','reason':'Test cancellation'})==302
    bal.refresh_from_db(); assert bal.available==24
    assert x(base,dict(form,half_day='on',end=day.isoformat()))==302
    lr=LeaveRequest.objects.filter(tenant=t,status='PENDING').get(); path=base+str(lr.pk)+'/decision/'
    bal.refresh_from_db(); assert bal.reserved==0.5
    assert x(path,{'action':'WITHDRAWN'})==302
    bal.refresh_from_db(); assert bal.available==24
    assert sum(LeaveLedger.objects.filter(balance=bal).values_list('reserved_delta',flat=True))==0
    assert sum(LeaveLedger.objects.filter(balance=bal).values_list('used_delta',flat=True))==0
    print('HR leave reservations, overlap denial, self-approval denial, approval, cancellation, half-day, withdrawal, ledger reconciliation, role and cross-tenant denial PASS')
finally:
    for t in tenants:
        LeaveLedger.objects.filter(tenant=t).delete(); LeaveRequest.objects.filter(tenant=t).delete(); LeaveBalance.objects.filter(tenant=t).delete(); Employee.objects.filter(tenant=t).delete(); SecurityEvent.objects.filter(tenant=t).delete(); Membership.objects.filter(tenant=t).delete(); Department.objects.filter(tenant=t).delete(); Branch.objects.filter(tenant=t).delete(); remove_probe_modules(t); t.delete()
    for u in users: u.delete()
