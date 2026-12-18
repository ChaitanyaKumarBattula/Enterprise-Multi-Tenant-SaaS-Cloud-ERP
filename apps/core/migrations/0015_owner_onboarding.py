from django.db import migrations

SQL = """
CREATE FUNCTION public.erp_owner_onboard(p_code text,p_name text,p_industry text,p_email text,p_username text,p_hash text,p_city text)
RETURNS bigint LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE uid bigint := NULLIF(current_setting('erp.user_id',true),'')::bigint;
 tid bigint; aid bigint; bid bigint; rid bigint;
BEGIN
 IF uid IS NULL OR NOT EXISTS (SELECT 1 FROM public.erp_platform_owner o JOIN public.core_user u ON u.id=o.user_id WHERE o.user_id=uid AND o.enabled AND u.is_active AND NOT u.is_superuser AND NOT u.is_staff AND NOT EXISTS (SELECT 1 FROM public.core_membership m WHERE m.user_id=uid)) THEN
  RAISE EXCEPTION 'Platform owner access denied' USING ERRCODE='42501';
 END IF;
 IF p_code IS NULL OR p_code !~ '^[A-Z0-9][A-Z0-9_-]{0,31}$' OR p_name IS NULL OR length(trim(p_name)) NOT BETWEEN 1 AND 200 OR p_industry IS NULL OR length(trim(p_industry)) NOT BETWEEN 1 AND 32 OR p_email IS NULL OR length(p_email)>254 OR p_email !~ '^[^@[:space:]]+@[^@[:space:]]+$' OR p_username IS NULL OR p_username !~ '^[a-zA-Z0-9_@.+-]{1,150}$' OR p_hash IS NULL OR length(p_hash)>128 OR p_hash NOT LIKE 'pbkdf2_sha256$%' OR p_city IS NULL OR length(trim(p_city)) NOT BETWEEN 1 AND 100 THEN
  RAISE EXCEPTION 'Invalid onboarding details' USING ERRCODE='23514';
 END IF;
 INSERT INTO public.core_user(password,is_superuser,username,first_name,last_name,email,is_staff,is_active,date_joined,session_epoch) VALUES(p_hash,false,p_username,'','',p_email,false,true,now(),0) RETURNING id INTO aid;
 INSERT INTO public.core_tenant(code,name,industry,status,active,timezone,currency,financial_year_start_month) VALUES(p_code,p_name,p_industry,'CONFIGURING',false,'Asia/Kolkata','INR',4) RETURNING id INTO tid;
 INSERT INTO public.core_tenantregistration(requested_code,company_name,contact_email,industry,status,registration_data,tenant_id,review_reason,submitted_at) VALUES(p_code,p_name,p_email,p_industry,'PROVISIONED','{}',tid,'Platform owner onboarding',now()) RETURNING id INTO rid;
 INSERT INTO public.core_membership(tenant_id,user_id,active,role) VALUES(tid,aid,true,'ADMIN');
 INSERT INTO public.core_branch(tenant_id,code,name,address,active) VALUES(tid,'HQ',p_city||' HQ',jsonb_build_object('city',p_city),true) RETURNING id INTO bid;
 INSERT INTO public.core_department(tenant_id,code,name,active) SELECT tid,'D'||lpad(n::text,2,'0'),v,true FROM unnest(ARRAY['Administration','Finance','Human Resources','Sales','Operations','IT','Procurement','Quality']) WITH ORDINALITY AS d(v,n);
 INSERT INTO public.core_warehouse(tenant_id,branch_id,code,name,active) VALUES(tid,bid,'W01','Warehouse 1',true);
 INSERT INTO public.core_modulesetting(tenant_id,module_code,enabled,config,revision) SELECT tid,'M'||lpad(n::text,2,'0'),n IN (1,10,12),'{}',1 FROM generate_series(1,12) n;
 INSERT INTO public.core_provisionstep(tenant_id,step_code,status,attempt,completed_at) VALUES(tid,'BASE_ORGANISATION','COMPLETED',1,now());
 INSERT INTO public.core_lifecycleevent(tenant_id,registration_id,action,reason,created_at) VALUES(tid,rid,'PROVISIONED','Platform owner onboarding',now());
 INSERT INTO public.erp_platform_owner_event(actor_id,action) VALUES(uid,'CLIENT_ONBOARD');
 RETURN tid;
END $$;
REVOKE ALL ON FUNCTION public.erp_owner_onboard(text,text,text,text,text,text,text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.erp_owner_onboard(text,text,text,text,text,text,text) TO p06_runtime;
"""
class Migration(migrations.Migration):
    dependencies=[('core','0014_saas_owner_portal')]
    operations=[migrations.RunSQL(SQL,'DROP FUNCTION public.erp_owner_onboard(text,text,text,text,text,text,text);')]
