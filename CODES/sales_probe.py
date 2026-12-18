import django
django.setup()
from CODES.module_probe_fixtures import create_probe_tenant, remove_probe_modules
from apps.core.models import User,Tenant,Membership,Customer,SalesOrder,SalesEvent,Branch,Warehouse,StockItem,StockBalance,StockMovement,SecurityEvent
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
    for suffix in ('a','b','v'): users.append(User.objects.create_user(username='sal_probe_'+key+suffix,password=password))
    for suffix in ('a','b'): tenants.append(create_probe_tenant(code='SAL-'+key+suffix,name='Disposable sales test',active=True,status='ACTIVE'))
    t,other=tenants; a,b,v=users
    for u,role in [(a,'ADMIN'),(b,'ADMIN'),(v,'VIEWER')]: Membership.objects.create(tenant=t,user=u,active=True,role=role)
    branch=Branch.objects.create(tenant=t,code='B',name='Branch')
    wh=Warehouse.objects.create(tenant=t,branch=branch,code='W',name='Warehouse',active=True)
    item=StockItem.objects.create(tenant=t,code='I',name='Item')
    foreign=Customer.objects.create(tenant=other,code='S',name='Foreign customer',email='foreign@example.invalid',status='DRAFT')
    foreign.status='ACTIVE'; foreign.save(update_fields=['status'])
    customer=Customer.objects.create(tenant=t,code='S',name='Local customer',email='local@example.invalid',status='DRAFT')
    customer.status='ACTIVE'; customer.save(update_fields=['status'])
    inactive=Customer.objects.create(tenant=t,code='D',name='Draft customer',email='draft@example.invalid')
    StockMovement.objects.create(tenant=t,item=item,destination=wh,kind='RECEIPT',quantity=10,reference='OPEN',actor=a)
    x,y,w=map(client,users); base=f'/companies/{t.pk}/sales/'
    assert x(base)==200 and w(base)==403 and x(f'/companies/{other.pk}/sales/')==403
    p={'form':'order','reference':'SO1','customer':customer.pk,'item':item.pk,'warehouse':wh.pk,'quantity':'5','unit_price':'10.25'}
    assert x(base,p,csrf=False)==403 and x(base,dict(p,customer=foreign.pk))==200 and x(base,dict(p,customer=inactive.pk))==200 and x(base,dict(p,quantity='0'))==200
    assert x(base,p)==302 and x(base,p)==200
    order=SalesOrder.objects.get(tenant=t,reference='SO1'); url=base+str(order.pk)+'/decision/'
    assert x(url,{'action':'DISPATCH'})==400 and x(url,{'action':'APPROVE'})==403 and w(url,{'action':'APPROVE'})==403
    assert y(url,{'action':'APPROVE'},csrf=False)==403 and y(url,{'action':'APPROVE'})==302
    assert y(url,{'action':'APPROVE'})==400
    assert x(url,{'action':'DISPATCH'})==302 and x(url,{'action':'DISPATCH'})==400
    order.refresh_from_db(); assert order.status=='DISPATCHED'
    assert StockBalance.objects.get(tenant=t,item=item,warehouse=wh).quantity==5
    assert StockMovement.objects.filter(tenant=t,reference='SAL-SO-'+str(order.pk)).count()==1
    assert SalesEvent.objects.filter(order=order).count()==2
    assert x(base,dict(p,reference='SO2'))==302
    order2=SalesOrder.objects.get(tenant=t,reference='SO2'); url2=base+str(order2.pk)+'/decision/'
    assert y(url2,{'action':'REJECT'})==302 and x(url2,{'action':'DISPATCH'})==400
    assert x(base,dict(p,reference='SO3',quantity='6'))==302
    order3=SalesOrder.objects.get(tenant=t,reference='SO3'); url3=base+str(order3.pk)+'/decision/'
    assert y(url3,{'action':'APPROVE'})==302 and x(url3,{'action':'DISPATCH'})==400
    order3.refresh_from_db(); assert order3.status=='APPROVED' and SalesEvent.objects.filter(order=order3).count()==1
    assert StockBalance.objects.get(tenant=t,item=item,warehouse=wh).quantity==5
    assert x(base,dict(p,reference='SO4',quantity='1'))==302
    order4=SalesOrder.objects.get(tenant=t,reference='SO4'); url4=base+str(order4.pk)+'/decision/'
    assert y(url4,{'action':'APPROVE'})==302
    Customer.objects.filter(pk=customer.pk).update(status='INACTIVE')
    assert x(url4,{'action':'DISPATCH'})==400
    assert StockBalance.objects.get(tenant=t,item=item,warehouse=wh).quantity==5
    foreign_branch=Branch.objects.create(tenant=other,code='B',name='Foreign branch')
    foreign_wh=Warehouse.objects.create(tenant=other,branch=foreign_branch,code='W',name='Foreign warehouse',active=True)
    foreign_item=StockItem.objects.create(tenant=other,code='I',name='Foreign item')
    foreign_order=SalesOrder.objects.create(tenant=other,reference='FOREIGN',customer=foreign,item=foreign_item,warehouse=foreign_wh,quantity=1,unit_price=1,maker=a)
    from pathlib import Path
    cfg=deepcopy(connections.databases['default']); cfg['USER']='p06_runtime'; cfg['PASSWORD']=Path('/run/secrets/db_runtime').read_text().strip()
    connections.databases['sales_runtime']=cfg; db=connections['sales_runtime']
    with transaction.atomic(using='sales_runtime'):
        with db.cursor() as c:
            c.execute("SELECT set_config('erp.user_id',%s,true),set_config('erp.tenant_id',%s,true)",[str(a.pk),str(t.pk)])
            c.execute('SELECT count(*) FROM core_salesorder WHERE tenant_id=%s',[other.pk]); assert c.fetchone()[0]==0
            for sql in ["UPDATE core_salesorder SET status='DISPATCHED' WHERE tenant_id=%s",'DELETE FROM core_salesevent WHERE tenant_id=%s']:
                try:
                    with transaction.atomic(using='sales_runtime'): c.execute(sql,[t.pk])
                except DatabaseError: pass
                else: raise AssertionError('Runtime sales mutation permitted')
    db.close()
    print('Sales order, active customer restriction, independent approval/rejection, atomic dispatch, insufficient stock rollback, duplicate denial, history, CSRF, role and cross-tenant denial PASS')
finally:
    for t in tenants:
        SalesEvent.objects.filter(tenant=t).delete(); SalesOrder.objects.filter(tenant=t).delete(); StockMovement.objects.filter(tenant=t).delete(); StockBalance.objects.filter(tenant=t).delete(); StockItem.objects.filter(tenant=t).delete(); Customer.objects.filter(tenant=t).delete(); Warehouse.objects.filter(tenant=t).delete(); Branch.objects.filter(tenant=t).delete(); SecurityEvent.objects.filter(tenant=t).delete(); Membership.objects.filter(tenant=t).delete(); remove_probe_modules(t); t.delete()
    for u in users: u.delete()
