from django import forms
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.db.models import Sum
from django.http import HttpResponseBadRequest
from django.shortcuts import render, redirect
from django.views.decorators.http import require_http_methods
from .models import Tenant, LedgerAccount, JournalPosting, AdvancedJournal
from .services import tenant_context, require_permission, audit_security
from decimal import Decimal

class AccountForm(forms.ModelForm):
    class Meta:
        model=LedgerAccount
        fields=['code','name','category']
    def clean_code(self): return self.cleaned_data['code'].strip().upper()

class PostingForm(forms.ModelForm):
    class Meta:
        model=JournalPosting
        fields=['reference','debit','credit','amount','description']
    def __init__(self,tenant_id,*args,**kwargs):
        super().__init__(*args,**kwargs)
        for k in ('debit','credit'):
            self.fields[k].queryset=LedgerAccount.objects.filter(tenant_id=tenant_id).order_by('code')
            self.fields[k].label_from_instance=lambda o:f'{o.code} — {o.name}'
    def clean(self):
        d=super().clean()
        if d.get('amount') is not None and d['amount']<=0: self.add_error('amount','Amount must be positive.')
        if d.get('debit') and d.get('debit')==d.get('credit'): self.add_error('credit','Choose a different account.')
        return d

@login_required
@require_http_methods(['GET','POST'])
def dashboard(request,tenant_id):
    with tenant_context(request.user,tenant_id):
        require_permission(request.user,'finance.manage')
        kind=request.POST.get('form')
        account_form=AccountForm(request.POST if kind=='account' else None)
        posting_form=PostingForm(tenant_id,request.POST if kind=='posting' else None)
        if request.method=='POST':
            if kind not in ('account','posting'): return HttpResponseBadRequest('Unknown form')
            form=account_form if kind=='account' else posting_form
            if form.is_valid():
                obj=form.save(commit=False); obj.tenant_id=tenant_id
                if kind=='posting': obj.actor=request.user
                try:
                    with transaction.atomic():
                        obj.save(); audit_security(request.user,tenant_id,'FINANCE_'+kind.upper(),'ALLOWED')
                except IntegrityError: form.add_error(None,'Duplicate reference/code or invalid posting.')
                else: return redirect('finance_dashboard',tenant_id=tenant_id)
        accounts=list(LedgerAccount.objects.filter(tenant_id=tenant_id).order_by('code'))
        posts=JournalPosting.objects.filter(tenant_id=tenant_id)
        debits=dict(posts.values_list('debit_id').annotate(total=Sum('amount')))
        credits=dict(posts.values_list('credit_id').annotate(total=Sum('amount')))
        zero=Decimal('0.00'); rows=[]
        for lines in AdvancedJournal.objects.filter(tenant_id=tenant_id).values_list('lines',flat=True).iterator():
            for line in lines:
                bucket=debits if line['side']=='D' else credits
                key=line['account']; bucket[key]=bucket.get(key,zero)+Decimal(line['amount'])
        for a in accounts:
            net=debits.get(a.pk,zero)-credits.get(a.pk,zero)
            rows.append((a,max(net,zero),max(-net,zero)))
        return render(request,'finance_dashboard.html',dict(tenant=Tenant.objects.get(pk=tenant_id),account_form=account_form,posting_form=posting_form,rows=rows,total_debit=sum((x[1] for x in rows),zero),total_credit=sum((x[2] for x in rows),zero),posts=list(posts.select_related('debit','credit','actor').order_by('-id')[:100])))
