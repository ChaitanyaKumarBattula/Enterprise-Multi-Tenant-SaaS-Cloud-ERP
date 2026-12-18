from decimal import Decimal
from datetime import datetime
from zoneinfo import ZoneInfo
from django import forms
from django.contrib.auth.decorators import login_required
from django.db import connection, DatabaseError
from django.http import HttpResponseForbidden
from django.shortcuts import render, redirect
from django.views.decorators.http import require_http_methods
from .services import user_scope

class PlanForm(forms.Form):
    code=forms.ChoiceField(choices=[(x,x.title()) for x in ('STANDARD','PROFESSIONAL','ENTERPRISE')])
    annual_price=forms.DecimalField(min_value=Decimal("0.01"),max_digits=12,decimal_places=2)
    user_limit=forms.IntegerField(min_value=1,max_value=100000)
    revision=forms.IntegerField(min_value=1,max_value=2147483647)
    reason=forms.CharField(max_length=300)

@login_required
@require_http_methods(['GET','POST'])
def plans(request):
    form=PlanForm(request.POST if request.method=='POST' else None)
    rows=[]
    try:
        with user_scope(request.user):
            with connection.cursor() as c:
                c.execute('SELECT * FROM public.erp_owner_plans()')
                rows=c.fetchall()
                if request.method=='POST' and form.is_valid():
                    d=form.cleaned_data
                    c.execute('SELECT public.erp_owner_plan_update(%s,%s,%s,%s,%s)',[d['code'],d['annual_price'],d['user_limit'],d['revision'],d['reason']])
                    return redirect('owner_plans')
    except DatabaseError as exc:
        state=getattr(exc.__cause__,'sqlstate',None)
        if state=='42501': return HttpResponseForbidden('Platform owner access denied')
        if state!='23514': raise
        form.add_error(None,'Invalid or stale plan revision. No changes saved; reload the page before retrying.')
    return render(request,'owner_plans.html',{'rows':rows,'form':form})

class InvoiceForm(forms.Form):
    company=forms.RegexField(r'^[A-Z0-9][A-Z0-9_-]{0,31}$',max_length=32)
    plan=forms.ChoiceField(choices=PlanForm.base_fields['code'].choices)
    revision=forms.IntegerField(min_value=1,max_value=2147483647)

class PaymentForm(forms.Form):
    invoice=forms.IntegerField(min_value=1,max_value=9223372036854775807)
    reference=forms.RegexField(r'^[A-Za-z0-9_-]{1,100}$',max_length=100)

@login_required
@require_http_methods(['GET','POST'])
def invoices(request):
    action=request.POST.get('action') if request.method=='POST' else None
    create=InvoiceForm(request.POST if action in ('create','renew') else None)
    pay=PaymentForm(request.POST if action=='pay' else None)
    rows=[]; catalogue=[]; companies=[]; subscriptions=[]; error=''
    today=datetime.now(ZoneInfo('Asia/Kolkata')).date()
    company_filter=request.GET.get('company','')
    if len(company_filter)>32: company_filter=''
    history=[]; seats=[]; total_paid=Decimal('0'); total_pending=Decimal('0')
    try:
        with user_scope(request.user):
            with connection.cursor() as c:
                c.execute('SELECT * FROM public.erp_owner_invoices()'); rows=c.fetchall()
                c.execute('SELECT * FROM public.erp_owner_plans()'); catalogue=c.fetchall()
                c.execute('SELECT * FROM public.erp_owner_directory()'); companies=c.fetchall()
                c.execute('SELECT * FROM public.erp_owner_subscription_status(%s)',[today]); subscriptions=c.fetchall()
                c.execute('SELECT * FROM public.erp_owner_billing_history(%s)',[company_filter]); history=c.fetchall()
                c.execute('SELECT * FROM public.erp_owner_seat_summary()'); seats=c.fetchall()
                total_paid=sum((r[3] for r in history if r[5]=='PAID'),Decimal('0'))
                total_pending=sum((r[3] for r in history if r[5]=='PENDING'),Decimal('0'))
                if action in ('create','renew') and create.is_valid():
                    d=create.cleaned_data
                    query='SELECT public.erp_owner_invoice_create(%s,%s,%s)' if action=='create' else 'SELECT public.erp_owner_invoice_renew(%s,%s,%s)'
                    c.execute(query,[d['company'],d['plan'],d['revision']])
                    return redirect('owner_invoices')
                if action=='pay' and pay.is_valid():
                    d=pay.cleaned_data
                    c.execute('SELECT public.erp_owner_invoice_pay(%s,%s)',[d['invoice'],d['reference']])
                    return redirect('owner_invoices')
                if request.method=='POST' and action not in ('create','renew','pay'):
                    error='Unknown action.'
    except DatabaseError as exc:
        state=getattr(exc.__cause__,'sqlstate',None)
        if state=='42501': return HttpResponseForbidden('Platform owner access denied')
        if state not in ('23514','23505'): raise
        error='Action rejected: duplicate invoice/reference, stale plan or invalid company/payment. No changes saved.'
    return render(request,'owner_invoices.html',{'rows':rows,'catalogue':catalogue,'companies':companies,'create':create,'pay':pay,'error':error,'subscriptions':subscriptions,'today':today,'history':history,'seats':seats,'company_filter':company_filter,'total_paid':total_paid,'total_pending':total_pending})
