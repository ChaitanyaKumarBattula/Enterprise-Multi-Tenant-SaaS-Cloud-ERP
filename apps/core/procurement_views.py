from django import forms
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.http import HttpResponseBadRequest, HttpResponseForbidden
from django.shortcuts import render, redirect, get_object_or_404
from django.views.decorators.http import require_http_methods, require_POST
from .models import Tenant, Supplier, PurchaseOrder, PurchaseEvent, StockItem, Warehouse
from .services import tenant_context, require_permission, audit_security

class SupplierForm(forms.ModelForm):
    class Meta:
        model=Supplier
        fields=['code','name','email']
    def clean_code(self): return self.cleaned_data['code'].strip().upper()

class OrderForm(forms.ModelForm):
    class Meta:
        model=PurchaseOrder
        fields=['reference','supplier','item','warehouse','quantity','unit_price']
    def __init__(self,tenant_id,*args,**kwargs):
        super().__init__(*args,**kwargs)
        for key,model in [('supplier',Supplier),('item',StockItem),('warehouse',Warehouse)]:
            qs=model.objects.filter(tenant_id=tenant_id)
            if key=='warehouse': qs=qs.filter(active=True)
            self.fields[key].queryset=qs.order_by('code')
            self.fields[key].label_from_instance=lambda o:f'{o.code} — {o.name}'
    def clean(self):
        d=super().clean()
        for k in ('quantity','unit_price'):
            if d.get(k) is not None and d[k]<=0: self.add_error(k,'Must be positive.')
        return d

@login_required
@require_http_methods(['GET','POST'])
def dashboard(request,tenant_id):
    with tenant_context(request.user,tenant_id):
        require_permission(request.user,'procurement.manage')
        kind=request.POST.get('form')
        sf=SupplierForm(request.POST if kind=='supplier' else None)
        pf=OrderForm(tenant_id,request.POST if kind=='order' else None)
        if request.method=='POST':
            if kind not in ('supplier','order'): return HttpResponseBadRequest('Unknown form')
            form=sf if kind=='supplier' else pf
            if form.is_valid():
                obj=form.save(commit=False); obj.tenant_id=tenant_id
                if kind=='order': obj.maker=request.user
                try:
                    with transaction.atomic():
                        obj.save(); audit_security(request.user,tenant_id,'PUR_'+kind.upper(),'ALLOWED')
                except IntegrityError: form.add_error(None,'Duplicate or invalid record.')
                else: return redirect('procurement_dashboard',tenant_id=tenant_id)
        q=request.GET.get('q','').strip()[:100]
        from django.db.models import Q
        suppliers=Supplier.objects.filter(tenant_id=tenant_id)
        if q: suppliers=suppliers.filter(Q(code__icontains=q)|Q(name__icontains=q))
        orders=PurchaseOrder.objects.filter(tenant_id=tenant_id).select_related('supplier','item','warehouse','maker')
        return render(request,'procurement_dashboard.html',dict(tenant=Tenant.objects.get(pk=tenant_id),sf=sf,pf=pf,suppliers=list(suppliers.order_by('code')[:100]),orders=list(orders.order_by('-id')[:100]),events=list(PurchaseEvent.objects.filter(tenant_id=tenant_id).select_related('order','actor').order_by('-id')[:100]),q=q))

@login_required
@require_POST
def decide(request,tenant_id,order_id):
    with tenant_context(request.user,tenant_id):
        require_permission(request.user,'procurement.manage')
        order=get_object_or_404(PurchaseOrder,tenant_id=tenant_id,pk=order_id)
        action=request.POST.get('action')
        if action not in ('APPROVE','REJECT','RECEIVE'): return HttpResponseBadRequest('Invalid action')
        if action in ('APPROVE','REJECT') and order.maker_id==request.user.pk: return HttpResponseForbidden('Independent approver required')
        try:
            with transaction.atomic():
                PurchaseEvent.objects.create(tenant_id=tenant_id,order=order,actor=request.user,action=action)
                audit_security(request.user,tenant_id,'PUR_'+action,'ALLOWED')
        except IntegrityError: return HttpResponseBadRequest('Invalid, duplicate or stale purchase action')
        return redirect('procurement_dashboard',tenant_id=tenant_id)
