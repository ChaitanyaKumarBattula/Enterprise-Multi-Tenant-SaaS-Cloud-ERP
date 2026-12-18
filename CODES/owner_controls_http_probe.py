"""Exercise real HTTP owner controls and tenant denial on disposable data."""
import django
django.setup()
from django.db import connection
from apps.core.models import User,Tenant,Membership,ModuleSetting,ProvisionStep,LifecycleEvent,SecurityEvent
from CODES.module_probe_fixtures import create_probe_tenant,remove_probe_modules
from django.utils import timezone
from uuid import uuid4
from secrets import token_urlsafe
from urllib.request import build_opener,HTTPCookieProcessor,HTTPRedirectHandler,Request
from urllib.error import HTTPError
from urllib.parse import urlencode
from http.cookiejar import CookieJar

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

def client(username,password):
    jar=CookieJar(); opener=build_opener(HTTPCookieProcessor(jar),NoRedirect())
    def call(path,data=None):
        if data is not None:
            data=dict(data,csrfmiddlewaretoken=next(c.value for c in jar if c.name=='csrftoken'))
        req=Request('http://web:8000'+path,data=urlencode(data).encode() if data is not None else None,headers={'Host':'localhost:8000'})
        try:
            with opener.open(req,timeout=20) as r: return r.status,r.read().decode()
        except HTTPError as e: return e.code,e.read().decode()
    assert call('/login/')[0]==200
    assert call('/login/',{'username':username,'password':password})[0]==302
    return call

key=uuid4().hex[:12]; code='CTRL-'+key.upper(); password=token_urlsafe(24); t=u=None
try:
    u=User.objects.create_user(username='ctrl_'+key,password=password)
    t=create_probe_tenant(code=code,name='Disposable owner controls HTTP test',active=False,status='CONFIGURING')
    Membership.objects.create(tenant=t,user=u,active=True,role='ADMIN')
    ProvisionStep.objects.create(tenant=t,step_code='BASE_ORGANISATION',status='COMPLETED',attempt=1,completed_at=timezone.now())
    ModuleSetting.objects.filter(tenant=t).exclude(module_code__in=['M01','M10','M12']).update(enabled=False)
    owner=client('saas_owner','abc@123'); tenant=client(u.username,password)
    base=f'/companies/{t.pk}/'; url=f'/owner/company/{code}/'
    assert owner(url)[0]==200 and tenant(url)[0]==403
    assert tenant(base)[0]==403
    def change(action,module='',revision=''):
        return owner(url,{'action':action,'module':module,'revision':revision,'reason':'Disposable HTTP probe'})
    assert change('ACTIVATE')[0]==302 and tenant(base)[0]==200
    assert tenant(base+'crm/')[0]==403
    assert tenant(base+'crm/',{'kind':'customer'})[0]==403
    assert change('ENABLE','M04',1)[0]==302
    assert tenant(base+'crm/')[0]==200
    assert tenant(base+'crm/',{'kind':'customer'})[0]==200
    assert change('DISABLE','M04',2)[0]==302
    assert tenant(base+'crm/')[0]==403
    assert change('SUSPEND')[0]==302 and tenant(base)[0]==403
    assert change('REACTIVATE')[0]==302 and tenant(base)[0]==200
    assert tenant(base+'crm/')[0]==403 and owner(base)[0]==403
    assert LifecycleEvent.objects.filter(tenant=t,action='SUSPEND').exists()
    with connection.cursor() as c:
        c.execute('SELECT count(*) FROM public.erp_platform_owner_event WHERE tenant_code=%s',[code]); assert c.fetchone()[0]==5
    print('V17.3 real HTTP owner lifecycle, same-session suspension/reactivation, disabled module GET/POST denial, re-enable, audit and owner data denial PASS')
finally:
    if t:
        # Trusted test cleanup applies solely to generated disposable records.
        with connection.cursor() as c: c.execute('DELETE FROM public.erp_platform_owner_event WHERE tenant_code=%s',[code])
        LifecycleEvent.objects.filter(tenant=t).delete(); SecurityEvent.objects.filter(tenant=t).delete(); ProvisionStep.objects.filter(tenant=t).delete(); Membership.objects.filter(tenant=t).delete(); remove_probe_modules(t); t.delete()
    if u: u.delete()
