"""Disposable synthetic identity and tenant; exercise real HTTP session invalidation."""
import django
django.setup()
from django.db import connection
from apps.core.models import User,Tenant,Membership
from django.db.models import F
from uuid import uuid4
from secrets import token_urlsafe
from urllib.request import build_opener, HTTPCookieProcessor, HTTPRedirectHandler, Request
from urllib.error import HTTPError
from urllib.parse import urlencode
from http.cookiejar import CookieJar

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

with connection.cursor() as c:
    c.execute('SELECT current_user'); assert c.fetchone()[0]=='p06_migrator'
key=uuid4().hex[:16]; password=token_urlsafe(24)
u=None; t=None
try:
    u=User.objects.create_user(username='probe_'+key,password=password)
    t=Tenant.objects.create(code='PROBE-'+key,name='Disposable security test',active=True,status='ACTIVE')
    m=Membership.objects.create(user=u,tenant=t,active=True,role='VIEWER')
    jar=CookieJar(); opener=build_opener(HTTPCookieProcessor(jar),NoRedirect())
    def call(path,data=None):
        req=Request('http://web:8000'+path,data=urlencode(data).encode() if data is not None else None,headers={'Host':'localhost:8000'})
        try:
            with opener.open(req,timeout=10) as r: return r.status
        except HTTPError as e: return e.code
    assert call('/login/')==200
    csrf=next(c.value for c in jar if c.name=='csrftoken')
    assert call('/login/',{'username':u.username,'password':password,'csrfmiddlewaretoken':csrf})==302
    path=f'/companies/{t.pk}/'
    assert call(path)==200
    Tenant.objects.filter(pk=t.pk).update(active=False,status='SUSPENDED')
    assert call(path)==403
    Tenant.objects.filter(pk=t.pk).update(active=True,status='ACTIVE')
    assert call(path)==200
    Membership.objects.filter(pk=m.pk).update(active=False)
    assert call(path)==403
    Membership.objects.filter(pk=m.pk).update(active=True)
    assert call(path)==200
    Membership.objects.filter(pk=m.pk).update(role='NONE')
    assert call(path)==403
    Membership.objects.filter(pk=m.pk).update(role='VIEWER')
    assert call(path)==200
    User.objects.filter(pk=u.pk).update(session_epoch=F('session_epoch')+1)
    assert call(path)==302
    print('Real HTTP tenant suspension, membership/role revocation and account session invalidation PASS')
finally:
    if t: Membership.objects.filter(tenant=t).delete(); t.delete()
    if u: u.delete()
