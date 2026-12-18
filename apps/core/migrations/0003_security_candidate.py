from django.db import migrations, models
import django.db.models.deletion as deletion

def initialise_demo(apps, schema_editor):
    apps.get_model('core','Membership').objects.filter(tenant__code='TEN001',user__username='demo_ten001',user__email='demo_ten001@example.invalid').update(role='ADMIN')

SQL = """
DROP POLICY tenant_runtime ON core_tenant;
CREATE POLICY tenant_runtime ON core_tenant FOR SELECT TO p06_runtime USING (active AND EXISTS (SELECT 1 FROM core_membership m WHERE m.tenant_id=core_tenant.id AND m.role IN ('VIEWER','ADMIN')));
ALTER TABLE core_securityevent ENABLE ROW LEVEL SECURITY;
GRANT INSERT, SELECT ON core_securityevent TO p06_runtime;
GRANT USAGE ON SEQUENCE core_securityevent_id_seq TO p06_runtime;
CREATE POLICY event_insert ON core_securityevent FOR INSERT TO p06_runtime WITH CHECK (
 actor_id = NULLIF(current_setting('erp.user_id',true),'')::bigint
 AND tenant_id = NULLIF(current_setting('erp.tenant_id',true),'')::bigint
 AND EXISTS (SELECT 1 FROM core_tenant t WHERE t.id=core_securityevent.tenant_id));
CREATE POLICY event_read ON core_securityevent FOR SELECT TO p06_runtime USING (
 tenant_id = NULLIF(current_setting('erp.tenant_id',true),'')::bigint
 AND EXISTS (SELECT 1 FROM core_tenant t WHERE t.id=core_securityevent.tenant_id)
 AND EXISTS (SELECT 1 FROM core_membership m WHERE m.tenant_id=core_securityevent.tenant_id AND m.role='ADMIN'));
"""
REVERSE = """DROP POLICY tenant_runtime ON core_tenant;
CREATE POLICY tenant_runtime ON core_tenant FOR SELECT TO p06_runtime USING (active AND EXISTS (SELECT 1 FROM core_membership m WHERE m.tenant_id=core_tenant.id));
DROP POLICY event_insert ON core_securityevent; DROP POLICY event_read ON core_securityevent;
REVOKE ALL ON core_securityevent FROM p06_runtime; REVOKE ALL ON SEQUENCE core_securityevent_id_seq FROM p06_runtime;"""
class Migration(migrations.Migration):
    dependencies=[('core','0002_tenant_candidate')]
    operations=[
        migrations.AddField('user','session_epoch',models.PositiveIntegerField(default=0)),
        migrations.AddField('membership','role',models.CharField(max_length=16,choices=[('VIEWER','Viewer'),('ADMIN','Tenant administrator'),('NONE','No access')],default='VIEWER')),
        migrations.CreateModel('SecurityEvent',fields=[('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),('action',models.CharField(max_length=40)),('outcome',models.CharField(max_length=16)),('correlation_id',models.UUIDField()),('created_at',models.DateTimeField(auto_now_add=True)),('actor',models.ForeignKey(to='core.user',on_delete=deletion.PROTECT)),('tenant',models.ForeignKey(to='core.tenant',on_delete=deletion.PROTECT))]),
        migrations.AddConstraint('membership',models.CheckConstraint(condition=models.Q(role__in=['VIEWER','ADMIN','NONE']),name='membership_role_valid')),
        migrations.RunPython(initialise_demo,migrations.RunPython.noop),
        migrations.RunSQL(SQL,REVERSE),
    ]
