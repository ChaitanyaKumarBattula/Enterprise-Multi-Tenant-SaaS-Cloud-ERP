from django.db import migrations, models
import django.db.models.deletion as deletion

def backfill(apps,schema_editor):
    for t in apps.get_model('core','Tenant').objects.all():
        t.code=f'LEGACY-{t.pk}'
        t.status='ACTIVE' if t.active else 'CONFIGURING'
        t.save(update_fields=['code','status'])

def pk(): return models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')
def fk(to,**kwargs): return models.ForeignKey(to=to,on_delete=deletion.PROTECT,**kwargs)
def org_fields(): return [('id',pk()),('code',models.CharField(max_length=32)),('name',models.CharField(max_length=120)),('active',models.BooleanField(default=True)),('tenant',fk('core.tenant'))]

# Runtime is read-only for organisational data. The operator/migrator is trusted
# for provisioning. GUCs are set only by application code, never from raw SQL input.
SCOPED=['core_branch','core_department','core_warehouse','core_modulesetting']
SQL='''
GRANT UPDATE(last_login) ON core_user TO p06_runtime;
ALTER TABLE core_membership ENABLE ROW LEVEL SECURITY;
CREATE POLICY membership_runtime ON core_membership FOR SELECT TO p06_runtime USING (active AND user_id = NULLIF(current_setting('erp.user_id',true),'')::bigint);
ALTER TABLE core_tenant ENABLE ROW LEVEL SECURITY;
CREATE POLICY tenant_runtime ON core_tenant FOR SELECT TO p06_runtime USING (active AND EXISTS (SELECT 1 FROM core_membership m WHERE m.tenant_id=core_tenant.id));
ALTER TABLE core_warehouse ADD CONSTRAINT warehouse_same_tenant_branch FOREIGN KEY (tenant_id,branch_id) REFERENCES core_branch(tenant_id,id);
'''
REVERSE='''
ALTER TABLE core_warehouse DROP CONSTRAINT warehouse_same_tenant_branch;
DROP POLICY tenant_runtime ON core_tenant;
ALTER TABLE core_tenant DISABLE ROW LEVEL SECURITY;
DROP POLICY membership_runtime ON core_membership;
ALTER TABLE core_membership DISABLE ROW LEVEL SECURITY;
REVOKE UPDATE(last_login) ON core_user FROM p06_runtime;
'''
for table in SCOPED:
    SQL+=f'''GRANT SELECT ON {table} TO p06_runtime;
ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;
CREATE POLICY tenant_scoped_runtime ON {table} FOR SELECT TO p06_runtime USING (tenant_id = NULLIF(current_setting('erp.tenant_id',true),'')::bigint AND EXISTS (SELECT 1 FROM core_tenant t WHERE t.id={table}.tenant_id));\n'''
    REVERSE+=f'DROP POLICY tenant_scoped_runtime ON {table}; ALTER TABLE {table} DISABLE ROW LEVEL SECURITY; REVOKE SELECT ON {table} FROM p06_runtime;\n'
class Migration(migrations.Migration):
    dependencies=[('core','0001_initial')]
    operations=[
        migrations.AddField('tenant','code',models.CharField(max_length=32,null=True,unique=True)),
        migrations.AddField('tenant','industry',models.CharField(max_length=32,blank=True)),
        migrations.AddField('tenant','status',models.CharField(max_length=32,default='CONFIGURING')),
        migrations.AddField('tenant','timezone',models.CharField(max_length=64,default='Asia/Kolkata')),
        migrations.AddField('tenant','currency',models.CharField(max_length=3,default='INR')),
        migrations.AddField('tenant','financial_year_start_month',models.PositiveSmallIntegerField(default=4)),
        migrations.AddField('tenant','activated_at',models.DateTimeField(null=True,blank=True)),
        migrations.AddField('tenant','suspended_at',models.DateTimeField(null=True,blank=True)),
        migrations.RunPython(backfill,migrations.RunPython.noop),
        migrations.AlterField('tenant','code',models.CharField(max_length=32,unique=True)),
        migrations.AddConstraint('tenant',models.CheckConstraint(condition=models.Q(financial_year_start_month__gte=1,financial_year_start_month__lte=12),name='tenant_fy_month_valid')),
        migrations.AddConstraint('tenant',models.CheckConstraint(condition=(models.Q(status='ACTIVE',active=True)|(~models.Q(status='ACTIVE')&models.Q(active=False))),name='tenant_active_status_consistent')),
        migrations.CreateModel('TenantRegistration',fields=[('id',pk()),('requested_code',models.CharField(max_length=32,unique=True)),('company_name',models.CharField(max_length=200)),('contact_email',models.EmailField(max_length=254)),('industry',models.CharField(max_length=32)),('status',models.CharField(max_length=32,default='SUBMITTED')),('registration_data',models.JSONField(default=dict)),('tenant',models.OneToOneField(to='core.tenant',on_delete=deletion.PROTECT,null=True,blank=True)),('review_reason',models.TextField(blank=True)),('submitted_at',models.DateTimeField(auto_now_add=True))]),
        migrations.CreateModel('Branch',fields=org_fields()+[('address',models.JSONField(default=dict))],options={'constraints':[models.UniqueConstraint(fields=['tenant','code'],name='branch_tenant_code'),models.UniqueConstraint(fields=['tenant','id'],name='branch_tenant_id')]}),
        migrations.CreateModel('Department',fields=org_fields(),options={'constraints':[models.UniqueConstraint(fields=['tenant','code'],name='department_tenant_code')]}),
        migrations.CreateModel('Warehouse',fields=org_fields()+[('branch',fk('core.branch'))],options={'constraints':[models.UniqueConstraint(fields=['tenant','code'],name='warehouse_tenant_code')]}),
        migrations.CreateModel('ModuleSetting',fields=[('id',pk()),('tenant',fk('core.tenant')),('module_code',models.CharField(max_length=3)),('enabled',models.BooleanField(default=False)),('config',models.JSONField(default=dict)),('revision',models.PositiveIntegerField(default=1))],options={'constraints':[models.UniqueConstraint(fields=['tenant','module_code'],name='module_tenant_code')]}),
        migrations.CreateModel('ProvisionStep',fields=[('id',pk()),('tenant',fk('core.tenant')),('step_code',models.CharField(max_length=40)),('status',models.CharField(max_length=16,default='PENDING')),('attempt',models.PositiveIntegerField(default=0)),('completed_at',models.DateTimeField(null=True,blank=True))],options={'constraints':[models.UniqueConstraint(fields=['tenant','step_code'],name='provision_tenant_step')]}),
        migrations.CreateModel('LifecycleEvent',fields=[('id',pk()),('tenant',fk('core.tenant',null=True,blank=True)),('registration',fk('core.tenantregistration',null=True,blank=True)),('action',models.CharField(max_length=32)),('reason',models.TextField(blank=True)),('created_at',models.DateTimeField(auto_now_add=True))]),
        migrations.RunSQL(SQL,REVERSE),
    ]
