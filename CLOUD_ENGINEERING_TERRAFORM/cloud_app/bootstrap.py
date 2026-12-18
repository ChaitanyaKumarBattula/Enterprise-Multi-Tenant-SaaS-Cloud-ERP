"""Run as a one-shot Kubernetes Job before making any web pods available.
RDS master is used solely for role/schema bootstrap. Migrations and seeds run
as the existing restricted migrator; web/worker never mount the master secret.
"""
import os
from pathlib import Path
import psycopg
from psycopg import sql

def secret(n):
    return (Path('/run/secrets') / n).read_text().strip()

def main():
    # PostgreSQL database is a fresh, separately provisioned demonstration DB.
    with psycopg.connect(host=os.environ['DB_HOST'], dbname='p06_erp',
                         user=secret('master_username'), password=secret('master_password'),
                         sslmode='verify-full', sslrootcert='/etc/ssl/certs/rds-global.pem',
                         connect_timeout=20) as c:
        for role, password in [('p06_migrator', secret('db_migrator')), ('p06_runtime', secret('db_runtime'))]:
            exists = c.execute('SELECT 1 FROM pg_roles WHERE rolname=%s', (role,)).fetchone()
            if not exists:
                c.execute(sql.SQL('CREATE ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD {}').format(sql.Identifier(role), sql.Literal(password)))
            else:
                c.execute(sql.SQL('ALTER ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD {}').format(sql.Identifier(role), sql.Literal(password)))
        # Role membership permits ALTER SCHEMA OWNER TO on RDS, where the
        # master account is not a true PostgreSQL superuser.
        c.execute(sql.SQL('GRANT p06_migrator TO {}').format(sql.Identifier(secret('master_username'))))
        c.execute('REVOKE ALL ON DATABASE p06_erp FROM PUBLIC')
        c.execute('GRANT CONNECT ON DATABASE p06_erp TO p06_migrator,p06_runtime')
        c.execute('GRANT CREATE ON DATABASE p06_erp TO p06_migrator')
        schema_owner=c.execute("SELECT pg_get_userbyid(nspowner) FROM pg_namespace WHERE nspname='public'").fetchone()[0]
        if schema_owner != 'p06_migrator':
            c.execute('REVOKE ALL ON SCHEMA public FROM PUBLIC')
            c.execute('ALTER SCHEMA public OWNER TO p06_migrator')
        c.execute('SET LOCAL ROLE p06_migrator')
        c.execute('REVOKE ALL ON SCHEMA public FROM PUBLIC')
        c.execute('GRANT USAGE ON SCHEMA public TO p06_runtime')
        c.execute('RESET ROLE')
        c.execute('REVOKE CREATE ON DATABASE p06_erp FROM p06_migrator')
    print('RDS roles and schema provisioned; no secret values displayed.')
    import django
    django.setup()
    from django.core.management import call_command
    from django.db import connection, transaction
    from apps.core.models import User
    call_command('migrate', interactive=False)
    with connection.cursor() as c:
        c.execute('GRANT SELECT ON TABLE public.django_migrations TO p06_runtime')
    call_command('tenant_operator', 'seed-demo')
    for cmd in ('seed_employees','seed_hr','seed_workflows','seed_crm','seed_inventory','seed_finance',
                'seed_procurement','seed_sales','seed_projects','seed_advanced_finance','seed_platform_owner'):
        call_command(cmd)
    # Existing local seed commands create known demo passwords. Before any
    # network-facing pods exist, replace those known passwords with generated
    # cloud-only random credentials. Only the exact seeded identities qualify.
    names = ['saas_owner'] + [f'{prefix}_ten{i:03}' for i in (1,2,3) for prefix in ('demo','hr_approver','wf_checker')]
    with transaction.atomic():
        for u in User.objects.filter(username__in=names):
            if u.username != 'saas_owner' and u.email != u.username+'@example.invalid':
                raise RuntimeError('Unexpected demo identity collision')
            if u.check_password('abc@123'):
                u.set_password(secret('demo_password'))
                u.save(update_fields=['password'])
            elif not u.check_password(secret('demo_password')):
                raise RuntimeError('Demo password drift: investigate before deployment')
    print('Synthetic demo accounts secured; database migrations and seed complete.')
if __name__ == '__main__':
    main()
