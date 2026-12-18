"""Actual cloud runtime smoke: restricted RDS login, TLS, Redis, Celery and
multi-tenant Django behaviour. Fails on mismatch, no known default passwords."""
import os
from pathlib import Path
from uuid import uuid4
import django
import redis
import psycopg
from psycopg.errors import InsufficientPrivilege
from django.db import connection
from django.conf import settings
from django.test import Client
from django.urls import reverse
from config.celery import app

def main():
    django.setup()
    from apps.core.models import Tenant, User
    from apps.core.services import user_scope
    with connection.cursor() as c:
        c.execute('select current_user, ssl from pg_stat_ssl where pid=pg_backend_pid()')
        assert c.fetchone() == ('p06_runtime', True), 'Expected restricted TLS PostgreSQL connection'
        c.execute('select not (rolsuper or rolcreatedb or rolcreaterole or rolbypassrls) from pg_roles where rolname=current_user')
        assert c.fetchone()[0], 'Unexpected DB authority'
    try:
        with connection.cursor() as c:
            c.execute('CREATE TABLE public.forbidden_cloud_probe(id int)')
    except django.db.DatabaseError as e:
        assert isinstance(e.__cause__, InsufficientPrivilege), str(e)
    else:
        with connection.cursor() as c:
            c.execute('DROP TABLE public.forbidden_cloud_probe')
        raise RuntimeError('Runtime DDL allowed')
    print('PASS: RDS TLS, runtime identity and DDL denial')
    r=redis.Redis.from_url(settings.CELERY_BROKER_URL)
    k='erp:cloud:'+uuid4().hex
    assert r.set(k,'ok',ex=30) and r.get(k)==b'ok'; r.delete(k)
    print('PASS: ElastiCache authenticated TLS read/write')
    result=app.send_task('apps.core.tasks.add', args=[17,25],retry=False)
    assert result.get(timeout=90)==42
    print('PASS: actual Celery worker executed Redis task (42)')
    pw=(Path('/run/secrets')/'demo_password').read_text().strip()
    ids={}
    for code in ('TEN001','TEN002','TEN003'):
        u=User.objects.get(username='demo_'+code.lower())
        with user_scope(u):
            assert list(Tenant.objects.values_list('code',flat=True))==[code]
            ids[code]=Tenant.objects.get(code=code).pk
    c=Client(enforce_csrf_checks=True,HTTP_HOST='localhost')
    assert c.get(reverse('login')).status_code==200
    csrf=c.cookies['csrftoken'].value
    assert c.post(reverse('login'),{'username':'demo_ten001','password':pw,'csrfmiddlewaretoken':csrf}).status_code==302
    res=c.get(reverse('companies'))
    assert res.status_code==200 and b'Aster Industrial Systems' in res.content and b'Meridian Digital Solutions' not in res.content
    assert c.get(reverse('company_workspace',args=[ids['TEN002']])).status_code==403
    assert c.get(reverse('owner_directory')).status_code==403
    assert c.get(reverse('company_workspace',args=[ids['TEN001']])).status_code==200
    owner=Client(HTTP_HOST='localhost'); assert owner.login(username='saas_owner',password=pw)
    assert owner.get(reverse('owner_invoices')).status_code==200
    assert owner.get(reverse('company_workspace',args=[ids['TEN001']])).status_code==403
    print('PASS: tenant data isolation, cross-tenant HTTP denial, owner separation and billing UI')
    # The V18.4 rollback-only commercial integration test is copied verbatim
    # except for its local demo password; it exercises real RDS functions.
    import cloud_app.billing_probe
    print('PASS: V19 cloud application smoke completed')
if __name__=='__main__': main()
