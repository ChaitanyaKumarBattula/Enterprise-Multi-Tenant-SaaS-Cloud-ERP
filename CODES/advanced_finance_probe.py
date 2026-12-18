import django
django.setup()
from CODES.module_probe_fixtures import create_probe_tenant, remove_probe_modules
from apps.core.models import User,Tenant,Membership,Customer,SalesOrder,SalesEvent,Supplier,PurchaseOrder,PurchaseEvent,Branch,Warehouse,StockItem,StockBalance,StockMovement,SecurityEvent,LedgerAccount,JournalPosting,AccountingPeriod,PeriodClosure,AdvancedJournal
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
            with opener.open(req,timeout=10) as response:
                call.body=response.read().decode("utf-8")
                return response.status
        except HTTPError as e: return e.code
    assert call('/login/')==200
    assert call('/login/',{'username':user.username,'password':password})==302
    return call
from django.utils import timezone
from decimal import Decimal
import csv, io
from pathlib import Path
try:
    for suffix in ('a','b','v'): users.append(User.objects.create_user(username='af_probe_'+key+suffix,password=password))
    for suffix in ('a','b'): tenants.append(create_probe_tenant(code='AF-'+key+suffix,name='Disposable advanced finance test',active=True,status='ACTIVE'))
    t,other=tenants; a,b,v=users
    for u,role in [(a,'ADMIN'),(b,'ADMIN'),(v,'VIEWER')]: Membership.objects.create(tenant=t,user=u,active=True,role=role)
    today=timezone.localdate(); month=today.replace(day=1); day=today.isoformat()
    acc={code:LedgerAccount.objects.create(tenant=t,code=code,name=code,category=cat) for code,cat in [('1000','ASSET'),('1100','ASSET'),('1200','ASSET'),('2000','LIABILITY'),('3000','EQUITY'),('4000','INCOME')]}
    foreign=LedgerAccount.objects.create(tenant=other,code='1000',name='Foreign cash',category='ASSET')
    other_period=AccountingPeriod.objects.create(tenant=other,month=month,actor=a)
    x,y,w=map(client,users); base=f'/companies/{t.pk}/finance/advanced/'
    assert x(base)==200 and w(base)==403 and x(f'/companies/{other.pk}/finance/advanced/')==403
    period_data={'form':'period','period-month':month.isoformat()}
    assert x(base,period_data,csrf=False)==403 and x(base,period_data)==302 and x(base,period_data)==200
    period=AccountingPeriod.objects.get(tenant=t)
    data={'form':'journal','journal-reference':'J1','journal-posting_date':day,'journal-description':'Test three-line capital entry','lines-TOTAL_FORMS':'3','lines-INITIAL_FORMS':'0'}
    for i,(code,side,amount) in enumerate([('1000','D','100.25'),('1200','D','49.75'),('3000','C','150.00')]):
        data.update({f'lines-{i}-account':acc[code].pk,f'lines-{i}-side':side,f'lines-{i}-amount':amount})
    assert x(base,dict(data,**{'lines-2-amount':'149.99'}))==200
    assert x(base,dict(data,**{'lines-0-account':foreign.pk}))==200
    assert x(base,data)==302 and x(base,data)==200
    journal=AdvancedJournal.objects.get(tenant=t,reference='J1'); assert len(journal.lines)==3
    assert x(f'/companies/{t.pk}/finance/')==200
    reversal={'form':'reverse','reverse-reference':'R1','reverse-posting_date':day,'reverse-description':'Reverse test','reverse-original':journal.pk}
    assert x(base,reversal)==302 and x(base,dict(reversal,**{'reverse-reference':'R2'}))==200
    assert AdvancedJournal.objects.get(tenant=t,reference='R1').reversal_of_id==journal.pk
    # Real inventory and order flows before creating financial invoices.
    branch=Branch.objects.create(tenant=t,code='B',name='Branch')
    wh=Warehouse.objects.create(tenant=t,branch=branch,code='W',name='Warehouse',active=True)
    item=StockItem.objects.create(tenant=t,code='I',name='Item')
    customer=Customer.objects.create(tenant=t,code='C',name='Customer',email='local@example.invalid',status='DRAFT')
    customer.status='ACTIVE'; customer.save(update_fields=['status'])
    supplier=Supplier.objects.create(tenant=t,code='S',name='Supplier')
    pb=f'/companies/{t.pk}/procurement/'; sb=f'/companies/{t.pk}/sales/'
    assert x(pb,{'form':'order','reference':'P1','supplier':supplier.pk,'item':item.pk,'warehouse':wh.pk,'quantity':'5','unit_price':'10.25'})==302
    po=PurchaseOrder.objects.get(tenant=t,reference='P1'); pu=pb+str(po.pk)+'/decision/'
    assert y(pu,{'action':'APPROVE'})==302 and x(pu,{'action':'RECEIVE'})==302
    assert x(sb,{'form':'order','reference':'S1','customer':customer.pk,'item':item.pk,'warehouse':wh.pk,'quantity':'2','unit_price':'20.50'})==302
    so=SalesOrder.objects.get(tenant=t,reference='S1'); su=sb+str(so.pk)+'/decision/'
    assert y(su,{'action':'APPROVE'})==302 and x(su,{'action':'DISPATCH'})==302
    # V16: check the same purchase/sale chain before and after invoicing.
    report=f'/companies/{t.pk}/reports/?format=csv'
    def report_rows():
        assert x(report)==200
        return list(csv.reader(io.StringIO(x.body)))
    def metric(rows,label,expected):
        matches=[row for row in rows if len(row)==2 and row[0]==label]
        assert len(matches)==1 and Decimal(matches[0][1])==Decimal(expected), (label,matches)
    assert StockBalance.objects.get(tenant=t,item=item,warehouse=wh).quantity==Decimal('3')
    assert StockMovement.objects.filter(tenant=t,item=item,kind='RECEIPT').count()==1
    assert StockMovement.objects.filter(tenant=t,item=item,kind='ISSUE').count()==1
    rows=report_rows()
    metric(rows,'Received purchase order value','51.25')
    metric(rows,'Dispatched sales order value','41.00')
    metric(rows,'Posted income','0.00')
    totals=[row for row in rows if len(row)==5 and row[0]=='TOTAL']
    assert len(totals)==1 and Decimal(totals[0][3])==Decimal('0') and Decimal(totals[0][4])==Decimal('0'), totals
    for field,order,ref,total in [('purchase',po,'PI1','51.25'),('sale',so,'SI1','41.00')]:
        invoice={'form':'invoice','invoice-reference':ref,'invoice-posting_date':day,'invoice-description':'Source invoice','invoice-'+field:order.pk}
        assert x(base,invoice)==302 and x(base,dict(invoice,**{'invoice-reference':ref+'DUP'}))==200
        j=AdvancedJournal.objects.get(tenant=t,reference=ref); assert j.lines[0]['amount']==total and j.lines[1]['amount']==total
    assert x(f'/companies/{t.pk}/finance/')==200
    # Match the source invoice links, account balances and report totals.
    assert AdvancedJournal.objects.get(tenant=t,reference='PI1').purchase_id==po.pk
    assert AdvancedJournal.objects.get(tenant=t,reference='SI1').sale_id==so.pk
    rows=report_rows()
    metric(rows,'Received purchase order value','51.25')
    metric(rows,'Dispatched sales order value','41.00')
    metric(rows,'Posted income','41.00')
    metric(rows,'Posted expense','0.00')
    metric(rows,'Posted income less expense','41.00')
    # No cost-of-goods-sold posting yet: these are accounting subset totals.
    for code,dr,cr in [('1100','41.00','0.00'),('1200','51.25','0.00'),('2000','0.00','51.25'),('4000','0.00','41.00')]:
        matches=[row for row in rows if len(row)==5 and row[0]==code]
        assert len(matches)==1 and Decimal(matches[0][3])==Decimal(dr) and Decimal(matches[0][4])==Decimal(cr), matches
    totals=[row for row in rows if len(row)==5 and row[0]=='TOTAL']
    assert len(totals)==1 and Decimal(totals[0][3])==Decimal('92.25') and Decimal(totals[0][4])==Decimal('92.25'), totals
    stock=[row for row in rows if len(row)==4 and row[0]=='I' and row[2]=='W']
    assert len(stock)==1 and Decimal(stock[0][3])==Decimal('3'), stock
    assert w(report)==403 and x(f'/companies/{other.pk}/reports/?format=csv')==403
    assert SecurityEvent.objects.filter(tenant=t,action='AF_INVOICE',outcome='ALLOWED').count()==2
    cfg=deepcopy(connections.databases['default']); cfg['USER']='p06_runtime'; cfg['PASSWORD']=Path('/run/secrets/db_runtime').read_text().strip()
    connections.databases['af_runtime']=cfg; db=connections['af_runtime']
    def deny(fn):
        try:
            with transaction.atomic(using='af_runtime'): fn()
        except DatabaseError: return
        raise AssertionError('Database permitted invalid advanced finance operation')
    with transaction.atomic(using='af_runtime'):
        with db.cursor() as c:
            c.execute("SELECT set_config('erp.user_id',%s,true),set_config('erp.tenant_id',%s,true)",[str(a.pk),str(t.pk)])
            assert not AccountingPeriod.objects.using('af_runtime').filter(tenant=other).exists()
            assert AdvancedJournal.objects.using('af_runtime').filter(tenant=t).count()==4
            deny(lambda: AdvancedJournal.objects.using('af_runtime').filter(pk=journal.pk).update(description='Tampered'))
            deny(lambda: PeriodClosure.objects.using('af_runtime').create(tenant=t,period=other_period,actor=a))
            def direct(lines,period_id=period.pk):
                AdvancedJournal.objects.using('af_runtime').create(tenant=t,period_id=period_id,actor=a,reference='BAD',description='Direct invalid',posting_date=today,lines=lines)
            deny(lambda:direct([{'account':acc['1000'].pk,'side':'D','amount':'1.00'},{'account':acc['3000'].pk,'side':'C','amount':'2.00'}]))
            deny(lambda:direct([{'account':foreign.pk,'side':'D','amount':'1.00'},{'account':acc['3000'].pk,'side':'C','amount':'1.00'}]))
    db.close()
    close={'form':'close','close-period':period.pk,'close-confirm':'on'}
    assert x(base,close)==302 and x(base,close)==200 and x(base,dict(data,**{'journal-reference':'CLOSED'}))==200
    legacy={'form':'posting','reference':'CLOSED-LEGACY','debit':acc['1000'].pk,'credit':acc['3000'].pk,'amount':'1.00','description':'Closed period'}
    assert x(f'/companies/{t.pk}/finance/',legacy)==200
    assert not JournalPosting.objects.filter(tenant=t).exists() and AdvancedJournal.objects.filter(tenant=t).count()==4
    assert SecurityEvent.objects.filter(tenant=t,action='AF_CLOSE').exists()
    print('V16 integrated purchase-receive-sell-dispatch-invoice-report reconciliation PASS (stock 3; debits and credits 92.25; posted income 41.00)')
    print('Advanced finance: monthly periods, balanced multi-line journals, reversal, source-order AR/AP posting, duplicate/closed-period denial, immutable journal, CSRF, role and cross-tenant denial PASS')
finally:
    for t in tenants:
        AdvancedJournal.objects.filter(tenant=t,reversal_of__isnull=False).delete()
        AdvancedJournal.objects.filter(tenant=t).delete(); PeriodClosure.objects.filter(tenant=t).delete(); AccountingPeriod.objects.filter(tenant=t).delete()
        JournalPosting.objects.filter(tenant=t).delete(); LedgerAccount.objects.filter(tenant=t).delete()
        SalesEvent.objects.filter(tenant=t).delete(); SalesOrder.objects.filter(tenant=t).delete(); PurchaseEvent.objects.filter(tenant=t).delete(); PurchaseOrder.objects.filter(tenant=t).delete()
        StockMovement.objects.filter(tenant=t).delete(); StockBalance.objects.filter(tenant=t).delete(); StockItem.objects.filter(tenant=t).delete(); Customer.objects.filter(tenant=t).delete(); Supplier.objects.filter(tenant=t).delete(); Warehouse.objects.filter(tenant=t).delete(); Branch.objects.filter(tenant=t).delete(); SecurityEvent.objects.filter(tenant=t).delete(); Membership.objects.filter(tenant=t).delete(); remove_probe_modules(t); t.delete()
    for u in users: u.delete()
