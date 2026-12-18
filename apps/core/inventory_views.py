from django import forms
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.shortcuts import render, redirect
from django.views.decorators.http import require_http_methods
from .models import Tenant, Warehouse, StockItem, StockBalance, StockMovement
from .services import tenant_context, require_permission, audit_security

class ItemForm(forms.ModelForm):
    class Meta:
        model=StockItem
        fields=['code','name','unit']
    def clean_code(self): return self.cleaned_data['code'].strip().upper()

class MovementForm(forms.ModelForm):
    class Meta:
        model=StockMovement
        fields=['kind','item','source','destination','quantity','reference']
    def __init__(self,tenant_id,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.fields['item'].queryset=StockItem.objects.filter(tenant_id=tenant_id).order_by('code')
        self.fields['item'].label_from_instance=lambda o:f'{o.code} — {o.name}'
        for k in ('source','destination'):
            self.fields[k].queryset=Warehouse.objects.filter(tenant_id=tenant_id,active=True).order_by('code')
            self.fields[k].label_from_instance=lambda o:f'{o.code} — {o.name}'
    def clean(self):
        d=super().clean(); k=d.get('kind'); s=d.get('source'); t=d.get('destination'); q=d.get('quantity')
        if q is not None and q<=0: self.add_error('quantity','Quantity must be positive.')
        if k and not ((k=='RECEIPT' and not s and t) or (k=='ISSUE' and s and not t) or (k=='TRANSFER' and s and t and s!=t)):
            raise forms.ValidationError('Receipt requires destination only; issue source only; transfer two different warehouses.')
        return d

@login_required
@require_http_methods(['GET','POST'])
def dashboard(request,tenant_id):
    with tenant_context(request.user,tenant_id):
        require_permission(request.user,'inventory.manage')
        kind=request.POST.get('form')
        item_form=ItemForm(request.POST if kind=='item' else None)
        movement_form=MovementForm(tenant_id,request.POST if kind=='movement' else None)
        if request.method=='POST':
            from django.http import HttpResponseBadRequest
            if kind not in ('item','movement'): return HttpResponseBadRequest('Unknown form')
            form=item_form if kind=='item' else movement_form
            if form.is_valid():
                obj=form.save(commit=False); obj.tenant_id=tenant_id
                if kind=='movement': obj.actor=request.user
                try:
                    with transaction.atomic(): obj.save(); audit_security(request.user,tenant_id,'INVENTORY_'+('ITEM_CREATE' if kind=='item' else obj.kind),'ALLOWED')
                except IntegrityError: form.add_error(None,'Posting refused: duplicate reference/code, insufficient stock or invalid warehouse/item.')
                else: return redirect('inventory_dashboard',tenant_id=tenant_id)
        q=request.GET.get('q','').strip()[:100]
        from django.db.models import Q
        items=StockItem.objects.filter(tenant_id=tenant_id)
        if q: items=items.filter(Q(code__icontains=q)|Q(name__icontains=q))
        balances=StockBalance.objects.filter(tenant_id=tenant_id,item__in=items).select_related('item','warehouse')
        moves=StockMovement.objects.filter(tenant_id=tenant_id,item__in=items).select_related('item','source','destination','actor')
        return render(request,'inventory_dashboard.html',dict(tenant=Tenant.objects.get(pk=tenant_id),item_form=item_form,movement_form=movement_form,items=list(items.order_by('code')[:100]),balances=list(balances.order_by('item__code','warehouse__code')[:200]),moves=list(moves.order_by('-id')[:100]),q=q))
