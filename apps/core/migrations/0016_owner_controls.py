from django.db import migrations

SQL = """
-- Legacy provisioned companies had unrestricted module access in V16.
-- Preserve that access; V17.2 owner-created companies retain their selected baseline.
UPDATE public.core_modulesetting m SET enabled=true, revision=revision+1
WHERE NOT m.enabled AND EXISTS (SELECT 1 FROM public.core_tenantregistration r WHERE r.tenant_id=m.tenant_id AND r.review_reason <> 'Platform owner onboarding');

ALTER TABLE public.erp_platform_owner_event ADD COLUMN tenant_code varchar(32), ADD COLUMN reason text;

CREATE FUNCTION public.erp_owner_check() RETURNS bigint
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE uid bigint := NULLIF(current_setting('erp.user_id',true),'')::bigint;
BEGIN
 IF uid IS NULL OR NOT EXISTS (SELECT 1 FROM public.erp_platform_owner o JOIN public.core_user u ON u.id=o.user_id WHERE o.user_id=uid AND o.enabled AND u.is_active AND NOT u.is_superuser AND NOT u.is_staff AND NOT EXISTS (SELECT 1 FROM public.core_membership m WHERE m.user_id=uid)) THEN
  RAISE EXCEPTION 'Platform owner access denied' USING ERRCODE='42501';
 END IF;
 RETURN uid;
END $$;
REVOKE ALL ON FUNCTION public.erp_owner_check() FROM PUBLIC;

CREATE FUNCTION public.erp_owner_modules(p_code text)
RETURNS TABLE(module_code varchar, enabled boolean, revision integer)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
BEGIN
 PERFORM public.erp_owner_check();
 IF NOT EXISTS (SELECT 1 FROM public.core_tenant t WHERE t.code=p_code) THEN RAISE EXCEPTION 'Unknown company' USING ERRCODE='P0002'; END IF;
 RETURN QUERY SELECT m.module_code,m.enabled,m.revision FROM public.core_modulesetting m JOIN public.core_tenant t ON t.id=m.tenant_id WHERE t.code=p_code ORDER BY m.module_code;
END $$;
REVOKE ALL ON FUNCTION public.erp_owner_modules(text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.erp_owner_modules(text) TO p06_runtime;

CREATE FUNCTION public.erp_owner_control(p_code text,p_action text,p_module text,p_reason text,p_revision integer)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE uid bigint := public.erp_owner_check(); tid bigint; old_status text; old_enabled boolean; rev integer; missing text; audit_action text;
BEGIN
 IF p_reason IS NULL OR length(trim(p_reason)) NOT BETWEEN 1 AND 500 OR p_action IS NULL THEN RAISE EXCEPTION 'Invalid request' USING ERRCODE='23514'; END IF;
 SELECT id INTO tid FROM public.core_tenant WHERE code=p_code;
 IF tid IS NULL THEN RAISE EXCEPTION 'Unknown company' USING ERRCODE='P0002'; END IF;
 PERFORM pg_advisory_xact_lock(hashtextextended('erp.entitlement:'||tid::text,0));
 SELECT status INTO old_status FROM public.core_tenant WHERE id=tid FOR UPDATE;
 IF p_action IN ('ACTIVATE','REACTIVATE','SUSPEND') THEN
  IF NOT ((p_action='ACTIVATE' AND old_status='CONFIGURING') OR (p_action='REACTIVATE' AND old_status='SUSPENDED') OR (p_action='SUSPEND' AND old_status='ACTIVE')) THEN RAISE EXCEPTION 'Invalid lifecycle transition' USING ERRCODE='23514'; END IF;
  IF p_action <> 'SUSPEND' THEN
   IF NOT EXISTS (SELECT 1 FROM public.core_provisionstep WHERE tenant_id=tid AND step_code='BASE_ORGANISATION' AND status='COMPLETED') OR NOT EXISTS (SELECT 1 FROM public.core_membership m JOIN public.core_user u ON u.id=m.user_id WHERE m.tenant_id=tid AND m.active AND (m.role='ADMIN' OR (p_action='REACTIVATE' AND m.role='VIEWER')) AND u.is_active) OR (SELECT count(*) FROM public.core_modulesetting WHERE tenant_id=tid AND module_code IN ('M01','M10','M12') AND enabled)<>3 THEN RAISE EXCEPTION 'Provisioning incomplete' USING ERRCODE='23514'; END IF;
  END IF;
  UPDATE public.core_tenant SET status=CASE WHEN p_action='SUSPEND' THEN 'SUSPENDED' ELSE 'ACTIVE' END, active=(p_action<>'SUSPEND'), activated_at=CASE WHEN p_action='ACTIVATE' THEN now() ELSE activated_at END, suspended_at=CASE WHEN p_action='SUSPEND' THEN now() ELSE suspended_at END WHERE id=tid;
  audit_action=p_action;
 ELSIF p_action IN ('ENABLE','DISABLE') THEN
  IF p_module IS NULL OR p_module !~ '^M(0[1-9]|1[0-2])$' OR p_revision IS NULL THEN RAISE EXCEPTION 'Invalid module' USING ERRCODE='23514'; END IF;
  SELECT enabled,revision INTO old_enabled,rev FROM public.core_modulesetting WHERE tenant_id=tid AND module_code=p_module FOR UPDATE;
  IF NOT FOUND OR rev<>p_revision OR old_enabled=(p_action='ENABLE') THEN RAISE EXCEPTION 'Stale or unchanged module request' USING ERRCODE='23514'; END IF;
  IF p_action='DISABLE' AND p_module IN ('M01','M10','M12') THEN RAISE EXCEPTION 'Mandatory module' USING ERRCODE='23514'; END IF;
  -- Explicit dependencies match current cross-module reads and writes.
  WITH deps(child,parent) AS (VALUES ('M02','M03'),('M09','M03'),('M05','M06'),('M07','M06'),('M07','M04'),('M11','M02'),('M11','M03'),('M11','M04'),('M11','M05'),('M11','M06'),('M11','M07'),('M11','M08'),('M11','M09'))
  SELECT string_agg(CASE WHEN p_action='ENABLE' THEN d.parent ELSE d.child END,',') INTO missing FROM deps d
  WHERE (p_action='ENABLE' AND d.child=p_module AND NOT EXISTS (SELECT 1 FROM public.core_modulesetting m WHERE m.tenant_id=tid AND m.module_code=d.parent AND m.enabled)) OR (p_action='DISABLE' AND d.parent=p_module AND EXISTS (SELECT 1 FROM public.core_modulesetting m WHERE m.tenant_id=tid AND m.module_code=d.child AND m.enabled));
  IF missing IS NOT NULL THEN RAISE EXCEPTION 'Module dependency conflict' USING ERRCODE='23514'; END IF;
  UPDATE public.core_modulesetting SET enabled=(p_action='ENABLE'),revision=revision+1 WHERE tenant_id=tid AND module_code=p_module;
  audit_action=p_action||'_'||p_module;
 ELSE RAISE EXCEPTION 'Invalid action' USING ERRCODE='23514'; END IF;
 INSERT INTO public.core_lifecycleevent(tenant_id,action,reason,created_at) VALUES(tid,audit_action,trim(p_reason),now());
 INSERT INTO public.erp_platform_owner_event(actor_id,action,tenant_code,reason) VALUES(uid,audit_action,p_code,trim(p_reason));
END $$;
REVOKE ALL ON FUNCTION public.erp_owner_control(text,text,text,text,integer) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.erp_owner_control(text,text,text,text,integer) TO p06_runtime;
"""
REVERSE = """
DROP FUNCTION public.erp_owner_control(text,text,text,text,integer);
DROP FUNCTION public.erp_owner_modules(text);
DROP FUNCTION public.erp_owner_check();
ALTER TABLE public.erp_platform_owner_event DROP COLUMN tenant_code, DROP COLUMN reason;
"""
class Migration(migrations.Migration):
    dependencies=[('core','0015_owner_onboarding')]
    operations=[migrations.RunSQL(SQL,REVERSE)]
