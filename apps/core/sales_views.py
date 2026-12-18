from django import forms
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.http import HttpResponseBadRequest, HttpResponseForbidden
from django.shortcuts import render, redirect, get_object_or_404
from django.views.decorators.http import require_http_methods, require_POST
from .models import Tenant, Customer, SalesOrder, SalesEvent, StockItem, Warehouse
from .services import tenant_context, require_permission, audit_security

class OrderForm(forms.ModelForm):
    class Meta:
        model=SalesOrder
        fields=['reference','customer','item','warehouse','quantity','unit_price']
    def __init__(self,tenant_id,*args,**kwargs):
        super().__init__(*args,**kwargs)
        for key,model in [('customer',Customer),('item',StockItem),('warehouse',Warehouse)]:
            qs=model.objects.filter(tenant_id=tenant_id)
            if key=='warehouse': qs=qs.filter(active=True)
            if key=='customer': qs=qs.filter(status='ACTIVE')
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
        require_permission(request.user,'sales.manage')
        pf=OrderForm(tenant_id,request.POST if request.method=='POST' else None)
        if request.method=='POST':
            if request.POST.get('form')!='order': return HttpResponseBadRequest('Unknown form')
            if pf.is_valid():
                obj=pf.save(commit=False); obj.tenant_id=tenant_id; obj.maker=request.user
                try:
                    with transaction.atomic():
                        obj.save(); audit_security(request.user,tenant_id,'SAL_ORDER','ALLOWED')
                except IntegrityError: pf.add_error(None,'Duplicate or invalid sales order.')
                else: return redirect('sales_dashboard',tenant_id=tenant_id)
        q=request.GET.get('q','').strip()[:100]
        from django.db.models import Q
        orders=SalesOrder.objects.filter(tenant_id=tenant_id).select_related('customer','item','warehouse','maker')
        if q: orders=orders.filter(Q(reference__icontains=q)|Q(customer__name__icontains=q))
        return render(request,'sales_dashboard.html',dict(tenant=Tenant.objects.get(pk=tenant_id),pf=pf,orders=list(orders.order_by('-id')[:100]),events=list(SalesEvent.objects.filter(tenant_id=tenant_id).select_related('order','actor').order_by('-id')[:100]),q=q))

@login_required
@require_POST
def decide(request,tenant_id,order_id):
    with tenant_context(request.user,tenant_id):
        require_permission(request.user,'sales.manage')
        order=get_object_or_404(SalesOrder,tenant_id=tenant_id,pk=order_id)
        action=request.POST.get('action')
        if action not in ('APPROVE','REJECT','DISPATCH'): return HttpResponseBadRequest('Invalid action')
        if action in ('APPROVE','REJECT') and order.maker_id==request.user.pk: return HttpResponseForbidden('Independent approver required')
        try:
            with transaction.atomic():
                SalesEvent.objects.create(tenant_id=tenant_id,order=order,actor=request.user,action=action)
                audit_security(request.user,tenant_id,'SAL_'+action,'ALLOWED')
        except IntegrityError: return HttpResponseBadRequest('Invalid, duplicate or stale sales action, inactive customer or insufficient stock')
        return redirect('sales_dashboard',tenant_id=tenant_id)
