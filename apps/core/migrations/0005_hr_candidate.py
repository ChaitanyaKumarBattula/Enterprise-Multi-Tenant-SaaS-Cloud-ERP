from django.db import migrations, models
import django.db.models.deletion as deletion

def pk(): return models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')
def fk(to,**kw): return models.ForeignKey(to='core.'+to,on_delete=deletion.PROTECT,**kw)
def dec(**kw): return models.DecimalField(max_digits=7,decimal_places=2,**kw)
SCOPE="tenant_id = NULLIF(current_setting('erp.tenant_id',true),'')::bigint AND EXISTS (SELECT 1 FROM core_tenant t WHERE t.id={table}.tenant_id) AND EXISTS (SELECT 1 FROM core_membership m WHERE m.tenant_id={table}.tenant_id AND m.role='ADMIN')"
SQL="""
ALTER TABLE core_leavebalance ADD CONSTRAINT hr_balance_pair UNIQUE (tenant_id,id);
ALTER TABLE core_leaverequest ADD CONSTRAINT hr_request_pair UNIQUE (tenant_id,id,balance_id);
ALTER TABLE core_leavebalance ADD CONSTRAINT hr_employee_scope FOREIGN KEY (tenant_id,employee_id) REFERENCES core_employee(tenant_id,id);
ALTER TABLE core_leaverequest ADD CONSTRAINT hr_request_balance_scope FOREIGN KEY (tenant_id,balance_id) REFERENCES core_leavebalance(tenant_id,id);
ALTER TABLE core_leaveledger ADD CONSTRAINT hr_ledger_balance_scope FOREIGN KEY (tenant_id,balance_id) REFERENCES core_leavebalance(tenant_id,id);
ALTER TABLE core_leaveledger ADD CONSTRAINT hr_ledger_request_scope FOREIGN KEY (tenant_id,request_id,balance_id) REFERENCES core_leaverequest(tenant_id,id,balance_id);
GRANT SELECT ON core_leavebalance,core_leaverequest,core_leaveledger TO p06_runtime;
GRANT INSERT ON core_leaverequest,core_leaveledger TO p06_runtime;
GRANT UPDATE (reserved,used) ON core_leavebalance TO p06_runtime;
GRANT UPDATE (status) ON core_leaverequest TO p06_runtime;
GRANT USAGE ON SEQUENCE core_leaverequest_id_seq,core_leaveledger_id_seq TO p06_runtime;
"""
REVERSE="""
REVOKE ALL ON core_leavebalance,core_leaverequest,core_leaveledger FROM p06_runtime;
REVOKE ALL ON SEQUENCE core_leaverequest_id_seq,core_leaveledger_id_seq FROM p06_runtime;
ALTER TABLE core_leaveledger DROP CONSTRAINT hr_ledger_request_scope;
ALTER TABLE core_leaveledger DROP CONSTRAINT hr_ledger_balance_scope;
ALTER TABLE core_leaverequest DROP CONSTRAINT hr_request_balance_scope;
ALTER TABLE core_leavebalance DROP CONSTRAINT hr_employee_scope;
ALTER TABLE core_leaverequest DROP CONSTRAINT hr_request_pair;
ALTER TABLE core_leavebalance DROP CONSTRAINT hr_balance_pair;
"""
for table in ('core_leavebalance','core_leaverequest','core_leaveledger'):
    scope=SCOPE.format(table=table)
    SQL+=f'ALTER TABLE {table} ENABLE ROW LEVEL SECURITY; CREATE POLICY hr_read ON {table} FOR SELECT TO p06_runtime USING ({scope});\n'
    REVERSE+=f'DROP POLICY hr_read ON {table}; ALTER TABLE {table} DISABLE ROW LEVEL SECURITY;\n'
    if table!='core_leavebalance':
        actor='actor_id' if table.endswith('ledger') else 'requested_by_id'
        extra=" AND status = 'PENDING'" if table.endswith('request') else ''
        SQL+=f"CREATE POLICY hr_insert ON {table} FOR INSERT TO p06_runtime WITH CHECK ({scope} AND {actor}=NULLIF(current_setting('erp.user_id',true),'')::bigint{extra});\n"
        REVERSE+=f'DROP POLICY hr_insert ON {table};\n'
    if table!='core_leaveledger':
        SQL+=f'CREATE POLICY hr_update ON {table} FOR UPDATE TO p06_runtime USING ({scope}) WITH CHECK ({scope});\n'
        REVERSE+=f'DROP POLICY hr_update ON {table};\n'
class Migration(migrations.Migration):
    dependencies=[('core','0004_employee_candidate')]
    operations=[
        migrations.CreateModel(name='LeaveBalance',fields=[('id',pk()),('tenant',fk('tenant')),('employee',fk('employee')),('category',models.CharField(max_length=16,choices=[('ANNUAL','Annual'),('SICK','Sick'),('CASUAL','Casual')])),('year',models.PositiveIntegerField()),('allocation',dec()),('reserved',dec(default=0)),('used',dec(default=0))],options={'constraints':[models.UniqueConstraint(fields=['tenant','employee','category','year'],name='hr_balance_unique'),models.CheckConstraint(condition=models.Q(reserved__gte=0,used__gte=0,allocation__gte=models.F('reserved')+models.F('used')),name='hr_balance_nonnegative')]}),
        migrations.CreateModel(name='LeaveRequest',fields=[('id',pk()),('tenant',fk('tenant')),('balance',fk('leavebalance')),('requested_by',fk('user')),('start',models.DateField()),('end',models.DateField()),('days',dec()),('reason',models.CharField(max_length=500)),('status',models.CharField(max_length=16,default='PENDING',choices=[(x,x.title()) for x in ('PENDING','APPROVED','REJECTED','WITHDRAWN','CANCELLED')]))],options={'constraints':[models.CheckConstraint(condition=models.Q(end__gte=models.F('start'),days__gt=0,status__in=['PENDING','APPROVED','REJECTED','WITHDRAWN','CANCELLED']),name='hr_request_valid')]}),
        migrations.CreateModel(name='LeaveLedger',fields=[('id',pk()),('tenant',fk('tenant')),('balance',fk('leavebalance')),('request',fk('leaverequest',null=True)),('actor',fk('user')),('action',models.CharField(max_length=16)),('allocation_delta',dec(default=0)),('reserved_delta',dec(default=0)),('used_delta',dec(default=0)),('reason',models.CharField(max_length=500,blank=True)),('created_at',models.DateTimeField(auto_now_add=True))]),
        migrations.RunSQL(SQL,REVERSE),
    ]
