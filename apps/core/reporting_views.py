from decimal import Decimal, ROUND_HALF_UP
import csv
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Sum
from django.http import HttpResponse
from django.shortcuts import render
from django.views.decorators.http import require_safe
from django.utils import timezone
from .models import (Tenant, Employee, LeaveRequest, WorkflowInstance, Customer, Lead, Opportunity, StockItem, StockBalance, SalesOrder, PurchaseOrder, Project, ProjectTask, LedgerAccount, JournalPosting, AdvancedJournal)
from .services import tenant_context, require_permission

ZERO = Decimal('0.00')
def build_reports(tid):
    def scope(model): return model.objects.filter(tenant_id=tid)
    def statuses(model):
        return list(scope(model).values_list('status').annotate(n=Count('pk')).order_by('status'))
    def order_value(model,status):
        return sum(((q*p).quantize(Decimal('.01'),rounding=ROUND_HALF_UP) for q,p in scope(model).filter(status=status).values_list('quantity','unit_price').iterator()),ZERO)
    cards=[('Employees',scope(Employee).count()),('Active customers',scope(Customer).filter(status='ACTIVE').count()),('Stock items',scope(StockItem).count()),('Projects',scope(Project).count()),('Overdue unfinished tasks',scope(ProjectTask).exclude(status='DONE').filter(deadline__lt=timezone.localdate()).count()),('Pending approvals',scope(WorkflowInstance).filter(status='PENDING').count())]
    groups=[(label,statuses(model)) for label,model in [('Employees',Employee),('Leave requests',LeaveRequest),('Workflows',WorkflowInstance),('Customers',Customer),('Leads',Lead),('Opportunities',Opportunity),('Sales orders',SalesOrder),('Purchase orders',PurchaseOrder),('Tasks',ProjectTask)]]
    debits=dict(scope(JournalPosting).values_list('debit_id').annotate(total=Sum('amount')))
    credits=dict(scope(JournalPosting).values_list('credit_id').annotate(total=Sum('amount')))
    for lines in scope(AdvancedJournal).values_list('lines',flat=True).iterator():
        for line in lines:
            bucket=debits if line['side']=='D' else credits
            key=line['account']; bucket[key]=bucket.get(key,ZERO)+Decimal(line['amount'])
    trial=[]; income=ZERO; expense=ZERO
    for a in scope(LedgerAccount).order_by('code'):
        net=debits.get(a.pk,ZERO)-credits.get(a.pk,ZERO)
        trial.append((a.code,a.name,a.category,max(net,ZERO),max(-net,ZERO)))
        if a.category=='INCOME': income-=net
        if a.category=='EXPENSE': expense+=net
    total_d=sum((x[3] for x in trial),ZERO); total_c=sum((x[4] for x in trial),ZERO)
    money=[('Dispatched sales order value',order_value(SalesOrder,'DISPATCHED')),('Received purchase order value',order_value(PurchaseOrder,'RECEIVED')),('Posted income',income),('Posted expense',expense),('Posted income less expense',income-expense)]
    stock=list(scope(StockBalance).order_by('item__code','warehouse__code').values_list('item__code','item__unit','warehouse__code','quantity'))
    return dict(cards=cards,groups=groups,money=money,trial=trial,total_d=total_d,total_c=total_c,stock=stock)

def safe_cell(value):
    # Prevent spreadsheet formula execution from user-controlled labels.
    if isinstance(value,str) and (value.lstrip().startswith(('=','+','-','@')) or value.startswith(('\t','\r','\n'))): return "'"+value
    return value

@login_required
@require_safe
def dashboard(request,tenant_id):
    with tenant_context(request.user,tenant_id):
        require_permission(request.user,'reporting.view')
        tenant=Tenant.objects.get(pk=tenant_id)
        data=build_reports(tenant_id)
        if request.GET.get('format')=='csv':
            response=HttpResponse(content_type='text/csv; charset=utf-8')
            response['Content-Disposition']='attachment; filename="erp-management-report.csv"'
            writer=csv.writer(response)
            def row(*values): writer.writerow([safe_cell(x) for x in values])
            row('Tenant',tenant.code,'Currency',tenant.currency)
            row('Metric','Value')
            for x in data['cards']+data['money']: row(*x)
            row('Module','Status','Count')
            for name,items in data['groups']:
                for status,count in items: row(name,status,count)
            row('Account code','Name','Category','Debit balance','Credit balance')
            for x in data['trial']: row(*x)
            row('TOTAL','','',data['total_d'],data['total_c'])
            row('Stock item','Unit','Warehouse','Quantity')
            for x in data['stock']: row(*x)
        else:
            response=render(request,'reporting_dashboard.html',dict(data,tenant=tenant))
        response['Cache-Control']='private, no-store'
        return response
