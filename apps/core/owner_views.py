from django.contrib.auth.decorators import login_required
from django.db import connection, DatabaseError
from django.http import HttpResponseForbidden
from django.shortcuts import render
from django.views.decorators.http import require_safe
from .services import user_scope

@login_required
@require_safe
def directory(request):
    try:
        with user_scope(request.user):
            with connection.cursor() as cursor:
                cursor.execute('SELECT * FROM public.erp_owner_directory()')
                rows = cursor.fetchall()
    except DatabaseError as exc:
        if getattr(exc.__cause__, 'sqlstate', None) == '42501':
            return HttpResponseForbidden('Platform owner access denied')
        raise
    return render(request, 'owner_directory.html', {'rows': rows})

from django import forms
from django.contrib.auth.hashers import make_password
from django.shortcuts import redirect
from django.views.decorators.http import require_http_methods

class OnboardingForm(forms.Form):
    code = forms.RegexField(r'^[A-Z0-9][A-Z0-9_-]{0,31}$', max_length=32)
    name = forms.CharField(max_length=200)
    industry = forms.CharField(max_length=32)
    email = forms.EmailField(max_length=254, label='Administrator email')
    username = forms.RegexField(r'^[a-zA-Z0-9_@.+-]{1,150}$', max_length=150)
    password = forms.CharField(min_length=8, max_length=128, strip=False, widget=forms.PasswordInput)
    city = forms.CharField(max_length=100)

@login_required
@require_http_methods(['GET','POST'])
def onboard(request):
    form = OnboardingForm(request.POST if request.method == 'POST' else None)
    try:
        with user_scope(request.user):
            with connection.cursor() as cursor:
                cursor.execute('SELECT * FROM public.erp_owner_directory()')
                cursor.fetchall()
                if request.method == 'POST' and form.is_valid():
                    d = form.cleaned_data
                    cursor.execute('SELECT public.erp_owner_onboard(%s,%s,%s,%s,%s,%s,%s)', [d['code'],d['name'],d['industry'],d['email'],d['username'],make_password(d['password'],hasher='pbkdf2_sha256'),d['city']])
                    cursor.fetchone()
                    return redirect('owner_directory')
    except DatabaseError as exc:
        state = getattr(exc.__cause__, 'sqlstate', None)
        if state == '42501':
            return HttpResponseForbidden('Platform owner access denied')
        if state in ('23505','23514'):
            form.add_error(None,'Company code or administrator identity already exists, or details are invalid. No records were created.')
        else:
            raise
    return render(request,'owner_onboard.html',{'form':form})

MODULE_NAMES = dict(zip((f'M{i:02}' for i in range(1,13)), ('Tenant management','Human resources','Employee management','CRM','Procurement','Inventory','Sales','Finance','Projects','Workflow','Reporting','Security and audit')))

class ControlForm(forms.Form):
    action=forms.ChoiceField(choices=[(x,x.title()) for x in ('ACTIVATE','SUSPEND','REACTIVATE','ENABLE','DISABLE')])
    module=forms.ChoiceField(required=False,choices=[('','Not applicable')]+list(MODULE_NAMES.items()))
    revision=forms.IntegerField(required=False,min_value=1,max_value=2147483647)
    reason=forms.CharField(max_length=500)

@login_required
@require_http_methods(['GET','POST'])
def control(request, code):
    from django.http import Http404
    form=ControlForm(request.POST if request.method=='POST' else None)
    try:
        with user_scope(request.user):
            with connection.cursor() as cursor:
                cursor.execute('SELECT * FROM public.erp_owner_directory()')
                company=next((r for r in cursor.fetchall() if r[0]==code),None)
                if company is None: raise Http404
                cursor.execute('SELECT * FROM public.erp_owner_modules(%s)',[code])
                rows=cursor.fetchall()
                if request.method=='POST' and form.is_valid():
                    d=form.cleaned_data
                    cursor.execute('SELECT public.erp_owner_control(%s,%s,%s,%s,%s)',[code,d['action'],d['module'],d['reason'],d['revision']])
                    return redirect('owner_control',code=code)
    except DatabaseError as exc:
        state=getattr(exc.__cause__,'sqlstate',None)
        if state=='42501': return HttpResponseForbidden('Platform owner access denied')
        if state=='P0002': raise Http404
        if state!='23514': raise
        form.add_error(None,'Action rejected: check lifecycle, active administrator, mandatory modules, dependencies or stale revision. No changes saved.')
    modules=[(m,MODULE_NAMES.get(m,m),enabled,revision,m in ('M01','M10','M12')) for m,enabled,revision in rows]
    return render(request,'owner_control.html',{'company':company,'modules':modules,'form':form})


@login_required
@require_safe
def audit(request):
    from django.http import HttpResponseBadRequest
    import re
    code=request.GET.get('code','').strip()
    action=request.GET.get('action','').strip()
    before=request.GET.get('before','9223372036854775807')
    if not re.fullmatch(r'[A-Z0-9_-]{0,32}',code) or not re.fullmatch(r'[A-Z0-9_]{0,40}',action) or not re.fullmatch(r'[0-9]{1,19}',before) or not 1<=int(before)<=9223372036854775807:
        return HttpResponseBadRequest('Invalid audit filter')
    try:
        with user_scope(request.user):
            with connection.cursor() as c:
                c.execute('SELECT * FROM public.erp_owner_audit(%s,%s,%s)',[code,action,int(before)])
                rows=c.fetchall()
    except DatabaseError as exc:
        if getattr(exc.__cause__,'sqlstate',None)=='42501':
            return HttpResponseForbidden('Platform owner access denied')
        raise
    return render(request,'owner_audit.html',{'rows':rows[:50],'code':code,'action':action,'next_before':rows[49][0] if len(rows)>50 else None})


@login_required
@require_safe
def system_health(request):
    # Use the existing DB-enforced platform-owner privilege check.
    try:
        with user_scope(request.user):
            with connection.cursor() as cursor:
                cursor.execute('SELECT * FROM public.erp_owner_directory()')
                cursor.fetchall()
    except DatabaseError as exc:
        if getattr(exc.__cause__, 'sqlstate', None) == '42501':
            return HttpResponseForbidden('Platform owner access denied')
        raise
    from .views import health
    return health(request)
