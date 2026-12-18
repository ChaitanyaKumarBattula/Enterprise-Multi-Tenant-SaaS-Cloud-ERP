import django
django.setup()
import csv, io
from uuid import uuid4
from secrets import token_urlsafe
from urllib.request import build_opener, HTTPCookieProcessor, HTTPRedirectHandler, Request
from urllib.error import HTTPError
from urllib.parse import urlencode
from http.cookiejar import CookieJar
from CODES.module_probe_fixtures import create_probe_tenant, remove_probe_modules
from apps.core.models import User,Tenant,Membership,LedgerAccount,SecurityEvent
from apps.core.reporting_views import safe_cell
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None
key=uuid4().hex[:12]; password=token_urlsafe(24); users=[]; tenants=[]
def client(user):
    jar=CookieJar(); opener=build_opener(HTTPCookieProcessor(jar),NoRedirect())
    def call(path,data=None):
        if data is not None:
            data=dict(data,csrfmiddlewaretoken=next(c.value for c in jar if c.name=='csrftoken'))
        req=Request('http://web:8000'+path,data=urlencode(data).encode() if data is not None else None,headers={'Host':'localhost:8000'})
        try:
            with opener.open(req,timeout=15) as response: return response.status,response.read().decode(),response.headers
        except HTTPError as e: return e.code,'',e.headers
    assert call('/login/')[0]==200
    assert call('/login/',{'username':user.username,'password':password})[0]==302
    return call
try:
    for s in ('a','v'): users.append(User.objects.create_user(username='rpt_probe_'+key+s,password=password))
    for s in ('a','b'): tenants.append(create_probe_tenant(code='RPT-'+key+s,name='Disposable report test',active=True,status='ACTIVE'))
    t,other=tenants; a,v=users
    Membership.objects.create(tenant=t,user=a,active=True,role='ADMIN')
    Membership.objects.create(tenant=t,user=v,active=True,role='VIEWER')
    LedgerAccount.objects.create(tenant=t,code='RPT-A',name='=1+1',category='ASSET')
    LedgerAccount.objects.create(tenant=other,code='RPT-FOREIGN',name='Foreign secret '+key,category='ASSET')
    x,w=map(client,users); base=f'/companies/{t.pk}/reports/'
    status,body,headers=x(base); assert status==200 and 'RPT-A' in body and 'RPT-FOREIGN' not in body
    assert 'no-store' in headers['Cache-Control']
    status,body,headers=x(base+'?format=csv'); assert status==200 and 'text/csv' in headers['Content-Type']
    rows=list(csv.reader(io.StringIO(body)))
    assert ['RPT-A',"'=1+1",'ASSET','0.00','0.00'] in rows,rows
    assert ['TOTAL','','','0.00','0.00'] in rows
    assert ['Employees','0'] in rows and ['Dispatched sales order value','0.00'] in rows
    assert 'RPT-FOREIGN' not in body and key not in body.replace(t.code,'')
    assert w(base)[0]==403 and w(base+'?format=csv')[0]==403
    assert x(f'/companies/{other.pk}/reports/')[0]==403
    assert x(f'/companies/{other.pk}/reports/?format=csv')[0]==403
    assert x(base,{'test':'write'})[0]==405
    assert safe_cell('  @SUM(1)')=="'  @SUM(1)"
    print('Reporting dashboard, zero totals, CSV export, formula safety, read-only method, role and cross-tenant denial PASS')
finally:
    for t in tenants:
        LedgerAccount.objects.filter(tenant=t).delete(); SecurityEvent.objects.filter(tenant=t).delete(); Membership.objects.filter(tenant=t).delete(); remove_probe_modules(t); t.delete()
    for u in users: u.delete()
