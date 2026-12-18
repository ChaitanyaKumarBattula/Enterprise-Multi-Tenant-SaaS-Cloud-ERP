from django.db import migrations

SQL = """
CREATE TABLE public.erp_subscription_plan (
 code varchar(20) PRIMARY KEY CHECK (code IN ('STANDARD','PROFESSIONAL','ENTERPRISE')),
 annual_price numeric(12,2) NOT NULL CHECK (annual_price > 0 AND annual_price <= 9999999999.99),
 user_limit integer NOT NULL CHECK (user_limit BETWEEN 1 AND 100000),
 revision integer NOT NULL DEFAULT 1 CHECK (revision > 0)
);
INSERT INTO public.erp_subscription_plan(code,annual_price,user_limit) VALUES
 ('STANDARD',50000,25),('PROFESSIONAL',100000,100),('ENTERPRISE',200000,500);
REVOKE ALL ON public.erp_subscription_plan FROM PUBLIC,p06_runtime;
CREATE FUNCTION public.erp_owner_plans() RETURNS TABLE(code varchar,annual_price numeric,user_limit integer,revision integer)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
BEGIN
 PERFORM public.erp_owner_check();
 RETURN QUERY SELECT p.code,p.annual_price,p.user_limit,p.revision FROM public.erp_subscription_plan p ORDER BY CASE p.code WHEN 'STANDARD' THEN 1 WHEN 'PROFESSIONAL' THEN 2 ELSE 3 END;
END $$;
CREATE FUNCTION public.erp_owner_plan_update(p_code text,p_price numeric,p_limit integer,p_revision integer,p_reason text) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE uid bigint := public.erp_owner_check(); old_plan public.erp_subscription_plan%ROWTYPE;
BEGIN
 IF p_code IS NULL OR p_price IS NULL OR p_price NOT BETWEEN 0.01 AND 9999999999.99 OR p_price<>round(p_price,2) OR p_limit IS NULL OR p_limit NOT BETWEEN 1 AND 100000 OR p_revision IS NULL OR p_reason IS NULL OR length(trim(p_reason)) NOT BETWEEN 1 AND 300 THEN
  RAISE EXCEPTION 'Invalid plan details' USING ERRCODE='23514';
 END IF;
 SELECT * INTO old_plan FROM public.erp_subscription_plan p WHERE p.code=p_code FOR UPDATE;
 IF NOT FOUND OR old_plan.revision<>p_revision THEN RAISE EXCEPTION 'Unknown or stale plan' USING ERRCODE='23514'; END IF;
 UPDATE public.erp_subscription_plan p SET annual_price=p_price,user_limit=p_limit,revision=p.revision+1 WHERE p.code=p_code;
 INSERT INTO public.erp_platform_owner_event(actor_id,action,reason) VALUES(uid,'PLAN_UPDATE',format('%s: INR %s -> %s; users %s -> %s; %s',p_code,old_plan.annual_price,p_price,old_plan.user_limit,p_limit,p_reason));
END $$;
REVOKE ALL ON FUNCTION public.erp_owner_plans(),public.erp_owner_plan_update(text,numeric,integer,integer,text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.erp_owner_plans(),public.erp_owner_plan_update(text,numeric,integer,integer,text) TO p06_runtime;
"""
REVERSE = """
DROP FUNCTION public.erp_owner_plan_update(text,numeric,integer,integer,text);
DROP FUNCTION public.erp_owner_plans();
DROP TABLE public.erp_subscription_plan;
"""
class Migration(migrations.Migration):
    dependencies=[('core','0017_owner_audit')]
    operations=[migrations.RunSQL(SQL,REVERSE)]
