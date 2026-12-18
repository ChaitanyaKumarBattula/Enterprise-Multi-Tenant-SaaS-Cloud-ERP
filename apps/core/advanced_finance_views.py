from decimal import Decimal, ROUND_HALF_UP
from django import forms
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.http import HttpResponseBadRequest
from django.shortcuts import render, redirect
from django.utils import timezone
from django.views.decorators.http import require_http_methods
from .models import Tenant, LedgerAccount, AccountingPeriod, PeriodClosure, AdvancedJournal, SalesOrder, PurchaseOrder
from .services import tenant_context, require_permission, audit_security, has_permission

class PeriodForm(forms.Form):
    month=forms.DateField(widget=forms.DateInput(attrs={'type':'date'}),help_text='Choose the first day of a month.')
    def clean_month(self):
        d=self.cleaned_data['month']
        if d.day!=1: raise forms.ValidationError('Choose the first day of a month.')
        return d

class CloseForm(forms.Form):
    period=forms.ModelChoiceField(queryset=AccountingPeriod.objects.none())
    confirm=forms.BooleanField(label='Confirm irreversible period close')
    def __init__(self,tid,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.fields['period'].queryset=AccountingPeriod.objects.filter(tenant_id=tid,periodclosure__isnull=True,month__lte=timezone.localdate()).order_by('month')
        self.fields['period'].label_from_instance=lambda p:p.month.strftime('%B %Y')

class JournalForm(forms.Form):
    reference=forms.CharField(max_length=80)
    posting_date=forms.DateField(widget=forms.DateInput(attrs={'type':'date'}),initial=timezone.localdate)
    description=forms.CharField(max_length=250)

class LineForm(forms.Form):
    account=forms.ModelChoiceField(queryset=LedgerAccount.objects.none())
    side=forms.ChoiceField(choices=[('','Select side'),('D','Debit'),('C','Credit')])
    amount=forms.DecimalField(max_digits=18,decimal_places=2,min_value=Decimal('0.01'))
    def __init__(self,tid,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.fields['account'].queryset=LedgerAccount.objects.filter(tenant_id=tid).order_by('code')
        self.fields['account'].label_from_instance=lambda a:f'{a.code} — {a.name}'

LineSet=forms.formset_factory(LineForm,extra=6,max_num=20,validate_max=True,absolute_max=20)

class ReversalForm(JournalForm):
    original=forms.ModelChoiceField(queryset=AdvancedJournal.objects.none())
    def __init__(self,tid,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.fields['original'].queryset=AdvancedJournal.objects.filter(tenant_id=tid,reversal_of__isnull=True,reversal__isnull=True,sale__isnull=True,purchase__isnull=True).order_by('-id')
        self.fields['original'].label_from_instance=lambda j:f'{j.reference} — {j.posting_date}'

class InvoiceForm(JournalForm):
    sale=forms.ModelChoiceField(queryset=SalesOrder.objects.none(),required=False,label='Dispatched sales order')
    purchase=forms.ModelChoiceField(queryset=PurchaseOrder.objects.none(),required=False,label='Received purchase order')
    def __init__(self,tid,*args,user,**kwargs):
        super().__init__(*args,**kwargs)
        self.fields['sale'].queryset=SalesOrder.objects.filter(tenant_id=tid,status='DISPATCHED',advancedjournal__isnull=True).order_by('-id')
        self.fields['purchase'].queryset=PurchaseOrder.objects.filter(tenant_id=tid,status='RECEIVED',advancedjournal__isnull=True).order_by('-id')
        if not has_permission(user,'sales.manage'): self.fields['sale'].queryset=SalesOrder.objects.none()
        if not has_permission(user,'procurement.manage'): self.fields['purchase'].queryset=PurchaseOrder.objects.none()
        for k in ('sale','purchase'): self.fields[k].label_from_instance=lambda o:o.reference
    def clean(self):
        d=super().clean()
        if bool(d.get('sale'))==bool(d.get('purchase')): raise forms.ValidationError('Select exactly one source order.')
        return d

def line(account,side,amount):
    return {'account':account.pk,'side':side,'amount':format(amount,'.2f')}

def post_journal(tid,actor,data,lines,**source):
    date=data['posting_date']
    period=AccountingPeriod.objects.filter(tenant_id=tid,month=date.replace(day=1),periodclosure__isnull=True).first()
    if not period or date>timezone.localdate(): raise ValueError('Choose a posting date in an open period, no later than today.')
    return AdvancedJournal.objects.create(tenant_id=tid,actor=actor,period=period,reference=data['reference'],posting_date=date,description=data['description'],lines=lines,**source)

@login_required
@require_http_methods(['GET','POST'])
def dashboard(request,tenant_id):
    with tenant_context(request.user,tenant_id):
        require_permission(request.user,'finance.manage')
        kind=request.POST.get('form')
        if request.method=='POST' and kind not in ('period','close','journal','reverse','invoice'): return HttpResponseBadRequest('Unknown form')
        bound=lambda k:request.POST if request.method=='POST' and kind==k else None
        pf=PeriodForm(bound('period'),prefix='period')
        cf=CloseForm(tenant_id,bound('close'),prefix='close')
        jf=JournalForm(bound('journal'),prefix='journal')
        lf=LineSet(bound('journal'),prefix='lines',form_kwargs={'tid':tenant_id})
        rf=ReversalForm(tenant_id,bound('reverse'),prefix='reverse')
        inf=InvoiceForm(tenant_id,bound('invoice'),prefix='invoice',user=request.user)
        forms_by_kind={'period':pf,'close':cf,'journal':jf,'reverse':rf,'invoice':inf}
        if request.method=='POST':
            f=forms_by_kind[kind]
            valid=f.is_valid()
            if kind=='journal': valid=lf.is_valid() and valid
            if valid:
                data=f.cleaned_data
                try:
                    with transaction.atomic():
                        if kind=='period': AccountingPeriod.objects.create(tenant_id=tenant_id,actor=request.user,month=data['month'])
                        elif kind=='close': PeriodClosure.objects.create(tenant_id=tenant_id,actor=request.user,period=data['period'])
                        elif kind=='journal':
                            lines=[line(x['account'],x['side'],x['amount']) for x in lf.cleaned_data if x]
                            if len(lines)<2: raise ValueError('Enter at least two journal lines.')
                            totals={s:sum((Decimal(x['amount']) for x in lines if x['side']==s),Decimal('0')) for s in ('D','C')}
                            if totals['D']!=totals['C'] or totals['D']<=0: raise ValueError('Debit and credit totals must be equal and positive.')
                            post_journal(tenant_id,request.user,data,lines)
                        elif kind=='reverse':
                            orig=data['original']; lines=[dict(x,side='C' if x['side']=='D' else 'D') for x in orig.lines]
                            post_journal(tenant_id,request.user,data,lines,reversal_of=orig)
                        else:
                            order=data['sale'] or data['purchase']; amount=(order.quantity*order.unit_price).quantize(Decimal('.01'),rounding=ROUND_HALF_UP)
                            codes=('1100','4000') if data['sale'] else ('1200','2000')
                            accounts={a.code:a for a in LedgerAccount.objects.filter(tenant_id=tenant_id,code__in=codes)}
                            if len(accounts)!=2: raise ValueError('Required ledger accounts are missing.')
                            post_journal(tenant_id,request.user,data,[line(accounts[codes[0]],'D',amount),line(accounts[codes[1]],'C',amount)],sale=data['sale'],purchase=data['purchase'])
                        audit_security(request.user,tenant_id,'AF_'+kind.upper(),'ALLOWED')
                except ValueError as e: f.add_error(None,str(e))
                except IntegrityError: f.add_error(None,'Duplicate or invalid transaction, closed period, or invalid source/account.')
                else: return redirect('advanced_finance_dashboard',tenant_id=tenant_id)
        periods=list(AccountingPeriod.objects.filter(tenant_id=tenant_id).select_related('periodclosure').order_by('-month'))
        journals=list(AdvancedJournal.objects.filter(tenant_id=tenant_id).select_related('actor','reversal_of','sale','purchase').order_by('-id')[:100])
        names={a.pk:f'{a.code} — {a.name}' for a in LedgerAccount.objects.filter(tenant_id=tenant_id)}
        for j in journals:
            j.display_lines=[dict(x,label=names.get(x['account'],'Unavailable')) for x in j.lines]
            j.total=sum((Decimal(x['amount']) for x in j.lines if x['side']=='D'),Decimal('0'))
        return render(request,'advanced_finance_dashboard.html',dict(tenant=Tenant.objects.get(pk=tenant_id),pf=pf,cf=cf,jf=jf,lf=lf,rf=rf,inf=inf,periods=periods,journals=journals))
