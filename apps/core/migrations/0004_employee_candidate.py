from django.db import migrations, models
import django.db.models.deletion as deletion

def pk(): return models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')
def fk(to): return models.ForeignKey(to=to,on_delete=deletion.PROTECT)
# The same transaction-local tenant and current membership constraints as V03.
# No employee deletion or event mutation grant to runtime.
SCOPE = "tenant_id = NULLIF(current_setting('erp.tenant_id',true),'')::bigint AND EXISTS (SELECT 1 FROM core_tenant t WHERE t.id={table}.tenant_id) AND EXISTS (SELECT 1 FROM core_membership m WHERE m.tenant_id={table}.tenant_id AND m.role='ADMIN')"
SQL = """
ALTER TABLE core_department ADD CONSTRAINT employee_department_pair UNIQUE (tenant_id,id);
ALTER TABLE core_employee ADD CONSTRAINT employee_pair UNIQUE (tenant_id,id);
ALTER TABLE core_employee ADD CONSTRAINT employee_branch_scope FOREIGN KEY (tenant_id,branch_id) REFERENCES core_branch(tenant_id,id);
ALTER TABLE core_employee ADD CONSTRAINT employee_department_scope FOREIGN KEY (tenant_id,department_id) REFERENCES core_department(tenant_id,id);
ALTER TABLE core_employeeevent ADD CONSTRAINT employee_event_scope FOREIGN KEY (tenant_id,employee_id) REFERENCES core_employee(tenant_id,id);
ALTER TABLE core_employee ENABLE ROW LEVEL SECURITY;
ALTER TABLE core_employeeevent ENABLE ROW LEVEL SECURITY;
GRANT SELECT, INSERT ON core_employee,core_employeeevent TO p06_runtime;
GRANT UPDATE (first_name,last_name,email,phone,employment_type,start_date,branch_id,department_id,status) ON core_employee TO p06_runtime;
GRANT USAGE ON SEQUENCE core_employee_id_seq,core_employeeevent_id_seq TO p06_runtime;
"""
for table in ['core_employee','core_employeeevent']:
    scope=SCOPE.format(table=table)
    SQL+=f'CREATE POLICY employee_read ON {table} FOR SELECT TO p06_runtime USING ({scope});\n'
    extra=" AND actor_id = NULLIF(current_setting('erp.user_id',true),'')::bigint" if table.endswith('event') else " AND status = 'DRAFT'"
    SQL+=f'CREATE POLICY employee_insert ON {table} FOR INSERT TO p06_runtime WITH CHECK ({scope}{extra});\n'
SQL+=f"CREATE POLICY employee_update ON core_employee FOR UPDATE TO p06_runtime USING ({SCOPE.format(table='core_employee')} AND status='DRAFT') WITH CHECK ({SCOPE.format(table='core_employee')});"
REVERSE="""
DROP POLICY employee_update ON core_employee;
DROP POLICY employee_read ON core_employee; DROP POLICY employee_insert ON core_employee;
DROP POLICY employee_read ON core_employeeevent; DROP POLICY employee_insert ON core_employeeevent;
REVOKE ALL ON core_employee,core_employeeevent FROM p06_runtime;
REVOKE ALL ON SEQUENCE core_employee_id_seq,core_employeeevent_id_seq FROM p06_runtime;
ALTER TABLE core_employeeevent DROP CONSTRAINT employee_event_scope;
ALTER TABLE core_employee DROP CONSTRAINT employee_department_scope;
ALTER TABLE core_employee DROP CONSTRAINT employee_branch_scope;
ALTER TABLE core_employee DROP CONSTRAINT employee_pair;
ALTER TABLE core_department DROP CONSTRAINT employee_department_pair;
"""
class Migration(migrations.Migration):
    dependencies=[('core','0003_security_candidate')]
    operations=[
        migrations.CreateModel(name='Employee',fields=[('id',pk()),('code',models.CharField(max_length=36)),('first_name',models.CharField(max_length=80)),('last_name',models.CharField(max_length=80)),('email',models.EmailField(max_length=254)),('phone',models.CharField(max_length=32,blank=True)),('employment_type',models.CharField(max_length=16,choices=[('PERMANENT','Permanent'),('CONTRACT','Contract'),('INTERN','Intern')])),('start_date',models.DateField()),('status',models.CharField(max_length=16,choices=[('DRAFT','Draft'),('ONBOARDING','Onboarding')],default='DRAFT')),('created_at',models.DateTimeField(auto_now_add=True)),('tenant',fk('core.tenant')),('branch',fk('core.branch')),('department',fk('core.department'))],options={'constraints':[models.UniqueConstraint(fields=['tenant','code'],name='employee_tenant_code'),models.UniqueConstraint(fields=['tenant','email'],name='employee_tenant_email'),models.CheckConstraint(condition=models.Q(status__in=['DRAFT','ONBOARDING']),name='employee_status_valid'),models.CheckConstraint(condition=models.Q(employment_type__in=['PERMANENT','CONTRACT','INTERN']),name='employee_type_valid')]}),
        migrations.CreateModel(name='EmployeeEvent',fields=[('id',pk()),('tenant',fk('core.tenant')),('employee',fk('core.employee')),('actor',fk('core.user')),('action',models.CharField(max_length=20)),('created_at',models.DateTimeField(auto_now_add=True))],options={'ordering':['-id']}),
        migrations.RunSQL(SQL,REVERSE),
    ]
