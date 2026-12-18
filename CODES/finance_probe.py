import django
django.setup()
from CODES.module_probe_fixtures import create_probe_tenant, remove_probe_modules
from apps.core.models import User,Tenant,Membership,LedgerAccount,JournalPosting,SecurityEvent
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
try:
    for suffix in ('a','v'): users.append(User.objects.create_user(username='fin_probe_'+key+suffix,password=password))
    for suffix in ('a','b'): tenants.append(create_probe_tenant(code='FIN-'+key+suffix,name='Disposable finance test',active=True,status='ACTIVE'))
    t,other=tenants; a,v=users
    Membership.objects.create(tenant=t,user=a,active=True,role='ADMIN')
    Membership.objects.create(tenant=t,user=v,active=True,role='VIEWER')
    x,w=map(client,users); base=f'/companies/{t.pk}/finance/'
    assert x(base)==200 and w(base)==403 and x(f'/companies/{other.pk}/finance/')==403
    data={'form':'account','code':'1000','name':'Cash','category':'ASSET'}
    assert x(base,data,csrf=False)==403 and x(base,data)==302 and x(base,data)==200
    assert x(base,{'form':'account','code':'3000','name':'Capital','category':'EQUITY'})==302
    cash=LedgerAccount.objects.get(tenant=t,code='1000'); capital=LedgerAccount.objects.get(tenant=t,code='3000')
    foreign=LedgerAccount.objects.create(tenant=other,code='1000',name='Other cash',category='ASSET')
    p={'form':'posting','reference':'J1','debit':cash.pk,'credit':capital.pk,'amount':'100.25','description':'Opening capital'}
    assert x(base,p)==302 and x(base,p)==200
    for change in ({'amount':'0'},{'amount':'-1'},{'credit':cash.pk},{'credit':foreign.pk}):
        assert x(base,dict(p,reference='INVALID',**change))==200
    assert JournalPosting.objects.filter(tenant=t).count()==1
    j=JournalPosting.objects.get(tenant=t)
    from decimal import Decimal
    assert j.amount==Decimal('100.25') and j.debit_id==cash.pk and j.credit_id==capital.pk
    assert SecurityEvent.objects.filter(tenant=t,action='FINANCE_POSTING').exists()
    from pathlib import Path
    cfg=deepcopy(connections.databases['default']); cfg['USER']='p06_runtime'; cfg['PASSWORD']=Path('/run/secrets/db_runtime').read_text().strip()
    connections.databases['finance_runtime']=cfg; db=connections['finance_runtime']
    with transaction.atomic(using='finance_runtime'):
        with db.cursor() as c:
            c.execute("SELECT set_config('erp.user_id',%s,true),set_config('erp.tenant_id',%s,true)",[str(a.pk),str(t.pk)])
            c.execute('SELECT count(*) FROM core_ledgeraccount WHERE tenant_id=%s',[other.pk]); assert c.fetchone()[0]==0
            for sql in ['UPDATE core_journalposting SET amount=1 WHERE tenant_id=%s','DELETE FROM core_journalposting WHERE tenant_id=%s']:
                try:
                    with transaction.atomic(using='finance_runtime'): c.execute(sql,[t.pk])
                except DatabaseError: pass
                else: raise AssertionError('Runtime journal mutation permitted')
    db.close()
    print('Finance accounts, balanced posting, duplicate/invalid posting denial, audit, immutable journal, CSRF, role and cross-tenant denial PASS')
finally:
    for t in tenants:
        JournalPosting.objects.filter(tenant=t).delete(); LedgerAccount.objects.filter(tenant=t).delete(); SecurityEvent.objects.filter(tenant=t).delete(); Membership.objects.filter(tenant=t).delete(); remove_probe_modules(t); t.delete()
    for u in users: u.delete()
