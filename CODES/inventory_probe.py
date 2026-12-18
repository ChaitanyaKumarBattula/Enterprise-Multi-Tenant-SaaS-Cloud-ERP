import django
django.setup()
from CODES.module_probe_fixtures import create_probe_tenant, remove_probe_modules
from apps.core.models import User,Tenant,Membership,Branch,Warehouse,StockItem,StockBalance,StockMovement,SecurityEvent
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
    for suffix in ('a','v'): users.append(User.objects.create_user(username='inv_probe_'+key+suffix,password=password))
    for suffix in ('a','b'): tenants.append(create_probe_tenant(code='INV-'+key+suffix,name='Disposable inventory test',active=True,status='ACTIVE'))
    t,other=tenants; a,v=users
    Membership.objects.create(tenant=t,user=a,active=True,role='ADMIN')
    Membership.objects.create(tenant=other,user=a,active=True,role='ADMIN')
    Membership.objects.create(tenant=t,user=v,active=True,role='VIEWER')
    warehouses=[]
    for tenant in tenants:
        branch=Branch.objects.create(tenant=tenant,code='B1',name='Test branch')
        for code in ('W1','W2'): warehouses.append(Warehouse.objects.create(tenant=tenant,branch=branch,code=code,name=code))
    w1,w2,foreign,_=warehouses
    x,w=map(client,users); base=f'/companies/{t.pk}/inventory/'
    assert x(base)==200 and w(base)==403
    itemdata={'form':'item','code':'TEST-01','name':'Test stock item','unit':'EA'}
    assert x(base,itemdata,csrf=False)==403 and x(base,itemdata)==302
    assert x(base,itemdata)==200 and StockItem.objects.filter(tenant=t).count()==1
    item=StockItem.objects.get(tenant=t)
    def post(kind,qty,ref,source='',destination=''):
        return x(base,{'form':'movement','kind':kind,'quantity':qty,'reference':ref,'source':source,'destination':destination,'item':item.pk})
    assert post('RECEIPT','100','R1',destination=w1.pk)==302
    assert post('RECEIPT','100','R1',destination=w1.pk)==200
    assert post('ISSUE','25','I1',source=w1.pk)==302
    assert post('TRANSFER','30','T1',source=w1.pk,destination=w2.pk)==302
    assert post('ISSUE','46','I2',source=w1.pk)==200
    assert post('TRANSFER','1','T2',source=w1.pk,destination=foreign.pk)==200
    assert post('TRANSFER','1','T3',source=w1.pk,destination=w1.pk)==200
    assert post('RECEIPT','0','R2',destination=w1.pk)==200
    assert StockMovement.objects.filter(tenant=t).count()==3
    assert StockBalance.objects.get(tenant=t,item=item,warehouse=w1).quantity==45
    assert StockBalance.objects.get(tenant=t,item=item,warehouse=w2).quantity==30
    for b in StockBalance.objects.filter(tenant=t):
        from django.db.models import Sum
        incoming=StockMovement.objects.filter(tenant=t,item=b.item,destination=b.warehouse).aggregate(q=Sum('quantity'))['q'] or 0
        outgoing=StockMovement.objects.filter(tenant=t,item=b.item,source=b.warehouse).aggregate(q=Sum('quantity'))['q'] or 0
        assert b.quantity==incoming-outgoing
    assert SecurityEvent.objects.filter(tenant=t,action='INVENTORY_TRANSFER').exists()
    # Verify table permissions and row policies using actual runtime credentials.
    from pathlib import Path
    cfg=deepcopy(connections.databases['default']); cfg['USER']='p06_runtime'; cfg['PASSWORD']=Path('/run/secrets/db_runtime').read_text().strip()
    connections.databases['inventory_runtime']=cfg
    db=connections['inventory_runtime']
    with transaction.atomic(using='inventory_runtime'):
        with db.cursor() as c:
            c.execute("SELECT set_config('erp.user_id',%s,true),set_config('erp.tenant_id',%s,true)",[str(a.pk),str(t.pk)])
            c.execute('SELECT count(*) FROM core_stockmovement WHERE tenant_id=%s',[other.pk]); assert c.fetchone()[0]==0
            for sql in ['UPDATE core_stockbalance SET quantity=999 WHERE tenant_id=%s','DELETE FROM core_stockmovement WHERE tenant_id=%s','UPDATE core_stockmovement SET quantity=1 WHERE tenant_id=%s']:
                try:
                    with transaction.atomic(using='inventory_runtime'): c.execute(sql,[t.pk])
                except DatabaseError: pass
                else: raise AssertionError('Runtime mutation was permitted')
    db.close()
    print('Inventory receipt, issue, transfer, negative/duplicate/invalid posting denial, balance reconciliation, ledger immutability, CSRF, role and cross-tenant denial PASS')
finally:
    for t in tenants:
        StockMovement.objects.filter(tenant=t).delete(); StockBalance.objects.filter(tenant=t).delete(); StockItem.objects.filter(tenant=t).delete(); SecurityEvent.objects.filter(tenant=t).delete(); Warehouse.objects.filter(tenant=t).delete(); Branch.objects.filter(tenant=t).delete(); Membership.objects.filter(tenant=t).delete(); remove_probe_modules(t); t.delete()
    for u in users: u.delete()
