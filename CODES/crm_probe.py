import django
django.setup()
from CODES.module_probe_fixtures import create_probe_tenant, remove_probe_modules
from apps.core.models import User,Tenant,Membership,Customer,Lead,Opportunity,SecurityEvent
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
    for suffix in ('a','v'): users.append(User.objects.create_user(username='crm_probe_'+key+suffix,password=password))
    for suffix in ('a','b'): tenants.append(create_probe_tenant(code='CRM-'+key+suffix,name='Disposable CRM test',active=True,status='ACTIVE'))
    t,other=tenants; a,v=users
    Membership.objects.create(tenant=t,user=a,active=True,role='ADMIN')
    Membership.objects.create(tenant=other,user=a,active=True,role='ADMIN')
    Membership.objects.create(tenant=t,user=v,active=True,role='VIEWER')
    x,w=map(client,users); base=f'/companies/{t.pk}/crm/'
    assert x(base)==200 and w(base)==403
    form={'kind':'customer','name':'Test customer','email':'test@example.invalid'}
    assert x(base,form,csrf=False)==403 and x(base,form)==302
    assert x(base,form)==200 and Customer.objects.filter(tenant=t).count()==1
    customer=Customer.objects.get(tenant=t); path=base+f'customer/{customer.pk}/transition/'
    assert x(path,{'action':'ACTIVE'})==302
    assert x(f'/companies/{other.pk}/crm/customer/{customer.pk}/transition/',{'action':'INACTIVE'})==404
    assert x(path,{'action':'INACTIVE'})==302
    leadform={'kind':'lead','name':'Test prospect','email':'lead@example.invalid','source':'Referral','requirements':'Test','value':'100.00'}
    assert x(base,leadform)==302
    lead=Lead.objects.get(tenant=t); path=base+f'lead/{lead.pk}/transition/'
    assert x(path,{'action':'CONVERTED'})==403
    assert x(path,{'action':'QUALIFIED'})==302
    assert x(path,{'action':'CONVERTED'})==302
    assert x(path,{'action':'CONVERTED'})==403
    opp=Opportunity.objects.get(tenant=t); assert opp.lead_id==lead.pk and opp.value==100
    path=base+f'opportunity/{opp.pk}/transition/'
    assert x(path,{'action':'LOST'})==403 and x(path,{'action':'WON'})==302
    opp.refresh_from_db(); assert opp.status=='WON'
    assert x(path,{'action':'LOST','reason':'test'})==403
    assert SecurityEvent.objects.filter(tenant=t,action='CRM_LEAD_CONVERTED').exists()
    print('CRM registration, duplicate denial, qualification, atomic lead conversion, terminal state, audit, CSRF, role and cross-tenant denial PASS')
finally:
    for t in tenants:
        Opportunity.objects.filter(tenant=t).delete(); Lead.objects.filter(tenant=t).delete(); Customer.objects.filter(tenant=t).delete(); SecurityEvent.objects.filter(tenant=t).delete(); Membership.objects.filter(tenant=t).delete(); remove_probe_modules(t); t.delete()
    for u in users: u.delete()
