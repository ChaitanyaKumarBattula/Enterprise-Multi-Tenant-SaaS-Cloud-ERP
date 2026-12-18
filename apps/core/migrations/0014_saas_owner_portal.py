from django.db import migrations

SQL = """
CREATE TABLE public.erp_platform_owner (
    user_id bigint PRIMARY KEY REFERENCES public.core_user(id) ON DELETE RESTRICT,
    enabled boolean NOT NULL DEFAULT true
);
CREATE TABLE public.erp_platform_owner_event (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    actor_id bigint NOT NULL REFERENCES public.core_user(id) ON DELETE RESTRICT,
    action varchar(40) NOT NULL,
    created_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP
);
REVOKE ALL ON public.erp_platform_owner, public.erp_platform_owner_event FROM PUBLIC, p06_runtime;
CREATE FUNCTION public.erp_owner_directory()
RETURNS TABLE(company_code varchar, company_name varchar, company_industry varchar, company_status varchar, company_active boolean)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
DECLARE uid bigint := NULLIF(current_setting('erp.user_id', true), '')::bigint;
BEGIN
    IF uid IS NULL OR NOT EXISTS (
        SELECT 1 FROM public.erp_platform_owner o JOIN public.core_user u ON u.id=o.user_id
        WHERE o.user_id=uid AND o.enabled AND u.is_active AND NOT u.is_superuser AND NOT u.is_staff
        AND NOT EXISTS (SELECT 1 FROM public.core_membership m WHERE m.user_id=uid)
    ) THEN
        RAISE EXCEPTION 'Platform owner access denied' USING ERRCODE='42501';
    END IF;
    INSERT INTO public.erp_platform_owner_event(actor_id,action) VALUES(uid,'DIRECTORY_VIEW');
    RETURN QUERY SELECT t.code,t.name,t.industry,t.status,t.active FROM public.core_tenant t ORDER BY t.code;
END;
$$;
REVOKE ALL ON FUNCTION public.erp_owner_directory() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.erp_owner_directory() TO p06_runtime;
"""
REVERSE = """
DROP FUNCTION public.erp_owner_directory();
DROP TABLE public.erp_platform_owner_event;
DROP TABLE public.erp_platform_owner;
"""

class Migration(migrations.Migration):
    dependencies = [('core', '0013_advanced_finance_candidate')]
    operations = [migrations.RunSQL(SQL, REVERSE)]
