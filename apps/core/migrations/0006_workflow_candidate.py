from django.db import migrations, models
import django.db.models.deletion as deletion

def pk(): return models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')
def fk(to,**kw): return models.ForeignKey(to='core.'+to,on_delete=deletion.PROTECT,**kw)
SCOPE="tenant_id = NULLIF(current_setting('erp.tenant_id',true),'')::bigint AND EXISTS (SELECT 1 FROM core_tenant t WHERE t.id={table}.tenant_id) AND EXISTS (SELECT 1 FROM core_membership m WHERE m.tenant_id={table}.tenant_id AND m.role='ADMIN')"
UID="NULLIF(current_setting('erp.user_id',true),'')::bigint"
SQL="""
ALTER TABLE core_workflowinstance ADD CONSTRAINT wf_definition_scope FOREIGN KEY (tenant_id,definition_id) REFERENCES core_workflowdefinition(tenant_id,id);
ALTER TABLE core_workflowevent ADD CONSTRAINT wf_event_scope FOREIGN KEY (tenant_id,instance_id) REFERENCES core_workflowinstance(tenant_id,id);
GRANT SELECT ON core_workflowdefinition,core_workflowinstance,core_workflowevent TO p06_runtime;
GRANT INSERT ON core_workflowinstance,core_workflowevent TO p06_runtime;
GRANT UPDATE (status,revision,approvals,last_actor_id,reason) ON core_workflowinstance TO p06_runtime;
GRANT USAGE ON SEQUENCE core_workflowinstance_id_seq,core_workflowevent_id_seq TO p06_runtime;
"""
REVERSE="""
REVOKE ALL ON core_workflowdefinition,core_workflowinstance,core_workflowevent FROM p06_runtime;
REVOKE ALL ON SEQUENCE core_workflowinstance_id_seq,core_workflowevent_id_seq FROM p06_runtime;
ALTER TABLE core_workflowevent DROP CONSTRAINT wf_event_scope;
ALTER TABLE core_workflowinstance DROP CONSTRAINT wf_definition_scope;
"""
for table in ('core_workflowdefinition','core_workflowinstance','core_workflowevent'):
    scope=SCOPE.format(table=table)
    SQL+=f'ALTER TABLE {table} ENABLE ROW LEVEL SECURITY; CREATE POLICY wf_read ON {table} FOR SELECT TO p06_runtime USING ({scope});\n'
    REVERSE+=f'DROP POLICY wf_read ON {table}; ALTER TABLE {table} DISABLE ROW LEVEL SECURITY;\n'
    if table.endswith('instance'):
        SQL+=f"CREATE POLICY wf_insert ON {table} FOR INSERT TO p06_runtime WITH CHECK ({scope} AND maker_id={UID} AND last_actor_id={UID} AND status='PENDING' AND revision=1 AND approvals=0); CREATE POLICY wf_update ON {table} FOR UPDATE TO p06_runtime USING ({scope}) WITH CHECK ({scope} AND last_actor_id={UID});\n"
        REVERSE+=f'DROP POLICY wf_insert ON {table}; DROP POLICY wf_update ON {table};\n'
    if table.endswith('event'):
        SQL+=f'CREATE POLICY wf_insert ON {table} FOR INSERT TO p06_runtime WITH CHECK ({scope} AND actor_id={UID} AND pg_trigger_depth()>0);\n'
        REVERSE+=f'DROP POLICY wf_insert ON {table};\n'
# Enforce transition invariants even for direct SQL by the runtime role.
SQL+="""
CREATE FUNCTION erp_workflow_transition() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE required integer;
BEGIN
  SELECT approval_steps INTO STRICT required FROM core_workflowdefinition WHERE id=OLD.definition_id;
  IF OLD.status <> 'PENDING' OR NEW.revision <> OLD.revision+1 THEN RAISE EXCEPTION 'Invalid workflow revision or terminal state'; END IF;
  IF NEW.last_actor_id IS DISTINCT FROM NULLIF(current_setting('erp.user_id',true),'')::bigint THEN RAISE EXCEPTION 'Actor mismatch'; END IF;
  IF NEW.status='WITHDRAWN' THEN
    IF NEW.last_actor_id<>OLD.maker_id OR NEW.approvals<>OLD.approvals THEN RAISE EXCEPTION 'Invalid withdrawal'; END IF;
  ELSIF NEW.status='REJECTED' THEN
    IF NEW.last_actor_id=OLD.maker_id OR NEW.approvals<>OLD.approvals OR btrim(NEW.reason)='' THEN RAISE EXCEPTION 'Invalid rejection'; END IF;
  ELSIF NEW.status IN ('PENDING','APPROVED') THEN
    IF NEW.last_actor_id=OLD.maker_id OR NEW.approvals<>OLD.approvals+1 OR NEW.approvals>required OR (NEW.status='APPROVED')<>(NEW.approvals=required) OR EXISTS (SELECT 1 FROM core_workflowevent WHERE instance_id=OLD.id AND actor_id=NEW.last_actor_id AND action='APPROVE') THEN RAISE EXCEPTION 'Invalid approval'; END IF;
  ELSE RAISE EXCEPTION 'Invalid workflow transition'; END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER wf_transition BEFORE UPDATE ON core_workflowinstance FOR EACH ROW EXECUTE FUNCTION erp_workflow_transition();
CREATE FUNCTION erp_workflow_event() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  INSERT INTO core_workflowevent (tenant_id,instance_id,actor_id,revision,action,reason,created_at) VALUES (NEW.tenant_id,NEW.id,NEW.last_actor_id,NEW.revision,CASE WHEN TG_OP='INSERT' THEN 'SUBMIT' WHEN NEW.status='REJECTED' THEN 'REJECT' WHEN NEW.status='WITHDRAWN' THEN 'WITHDRAW' ELSE 'APPROVE' END,NEW.reason,now());
  RETURN NEW;
END $$;
CREATE TRIGGER wf_record AFTER INSERT OR UPDATE ON core_workflowinstance FOR EACH ROW EXECUTE FUNCTION erp_workflow_event();
"""
REVERSE='DROP TRIGGER wf_record ON core_workflowinstance; DROP FUNCTION erp_workflow_event(); DROP TRIGGER wf_transition ON core_workflowinstance; DROP FUNCTION erp_workflow_transition();'+REVERSE
class Migration(migrations.Migration):
    dependencies=[('core','0005_hr_candidate')]
    operations=[
        migrations.CreateModel(name='WorkflowDefinition',fields=[('id',pk()),('tenant',fk('tenant')),('code',models.CharField(max_length=32)),('version',models.PositiveIntegerField()),('title',models.CharField(max_length=120)),('approval_steps',models.PositiveSmallIntegerField(default=1))],options={'constraints':[models.UniqueConstraint(fields=['tenant','code','version'],name='wf_definition_version'),models.UniqueConstraint(fields=['tenant','id'],name='wf_definition_pair'),models.CheckConstraint(condition=models.Q(version__gte=1,approval_steps__in=[1,2]),name='wf_definition_valid')]}),
        migrations.CreateModel(name='WorkflowInstance',fields=[('id',pk()),('tenant',fk('tenant')),('definition',fk('workflowdefinition')),('maker',fk('user',related_name='+')),('subject',models.CharField(max_length=200)),('status',models.CharField(max_length=16,default='PENDING')),('revision',models.PositiveIntegerField(default=1)),('approvals',models.PositiveSmallIntegerField(default=0)),('last_actor',fk('user',related_name='+')),('reason',models.CharField(max_length=500,blank=True)),('created_at',models.DateTimeField(auto_now_add=True))],options={'constraints':[models.UniqueConstraint(fields=['tenant','id'],name='wf_instance_pair'),models.CheckConstraint(condition=models.Q(status__in=['PENDING','APPROVED','REJECTED','WITHDRAWN'],revision__gte=1,approvals__lte=2),name='wf_instance_valid')]}),
        migrations.CreateModel(name='WorkflowEvent',fields=[('id',pk()),('tenant',fk('tenant')),('instance',fk('workflowinstance')),('actor',fk('user')),('revision',models.PositiveIntegerField()),('action',models.CharField(max_length=16)),('reason',models.CharField(max_length=500,blank=True)),('created_at',models.DateTimeField(auto_now_add=True))],options={'constraints':[models.UniqueConstraint(fields=['instance','revision'],name='wf_event_revision')]}),
        migrations.RunSQL(SQL,REVERSE),
    ]
