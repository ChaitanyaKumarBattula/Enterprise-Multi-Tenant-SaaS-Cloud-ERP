import os, uuid
from pathlib import Path
import psycopg, redis
from psycopg.errors import InsufficientPrivilege
from urllib.parse import urlsplit
import django
from config.celery import app as celery_app

django.setup()
def secret(n): return (Path('/run/secrets')/n).read_text().strip()
with psycopg.connect(host='db',dbname='p06_erp',user='p06_runtime',password=secret('db_runtime')) as c:
    assert c.execute('select current_user').fetchone()[0]=='p06_runtime'
    assert c.execute("select not (rolsuper or rolcreatedb or rolcreaterole or rolbypassrls) from pg_roles where rolname=current_user").fetchone()[0]
    try: c.execute('create table public.forbidden_probe(id int)')
    except InsufficientPrivilege: c.rollback()
    else: c.rollback(); raise RuntimeError('Runtime DDL unexpectedly permitted')
print('Runtime login and DDL denial PASS')
r=redis.Redis(host='redis',password=secret('redis_password')); k='erp:smoke:'+uuid.uuid4().hex
assert r.set(k,'ok',ex=30) and r.get(k)==b'ok' and r.ttl(k)>0
r.delete(k); print('Redis PASS')
# Use the configured ERP application, not Celery's implicit default AMQP app.
for url in (celery_app.conf.broker_url, celery_app.conf.result_backend):
    if urlsplit(url).scheme != 'redis' or urlsplit(url).hostname != 'redis':
        raise RuntimeError('Expected the configured ERP Redis broker and backend')
print('Celery Redis transport configuration PASS')
result = celery_app.send_task('apps.core.tasks.add', args=[2, 3], retry=False)
assert result.get(timeout=40) == 5
print('Celery PASS')
