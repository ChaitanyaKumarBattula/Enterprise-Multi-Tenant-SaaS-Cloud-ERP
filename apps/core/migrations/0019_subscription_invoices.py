from django.db import migrations

SQL = """
CREATE TABLE public.erp_subscription_invoice (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 tenant_id bigint NOT NULL REFERENCES public.core_tenant(id) ON DELETE RESTRICT,
 plan_code varchar(20) NOT NULL REFERENCES public.erp_subscription_plan(code),
 annual_price numeric(12,2) NOT NULL CHECK (annual_price > 0),
 user_limit integer NOT NULL CHECK (user_limit > 0),
 plan_revision integer NOT NULL CHECK (plan_revision > 0),
 status varchar(12) NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING','PAID')),
 created_at timestamptz NOT NULL DEFAULT now(),
 paid_at timestamptz,
 payment_ref varchar(100) UNIQUE,
 CHECK ((status='PENDING' AND paid_at IS NULL AND payment_ref IS NULL) OR (status='PAID' AND paid_at IS NOT NULL AND payment_ref IS NOT NULL))
);
-- V18.2 permits one initial invoice per company. V18.3 adds renewals.
CREATE UNIQUE INDEX erp_invoice_initial_unique ON public.erp_subscription_invoice(tenant_id);
REVOKE ALL ON public.erp_subscription_invoice FROM PUBLIC,p06_runtime;
CREATE FUNCTION public.erp_owner_invoices() RETURNS TABLE(invoice_id bigint,tenant_code varchar,plan_code varchar,annual_price numeric,user_limit integer,status varchar,created_at timestamptz,paid_at timestamptz,payment_ref varchar)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
BEGIN
 PERFORM public.erp_owner_check();
 RETURN QUERY SELECT i.id,t.code,i.plan_code,i.annual_price,i.user_limit,i.status,i.created_at,i.paid_at,i.payment_ref FROM public.erp_subscription_invoice i JOIN public.core_tenant t ON t.id=i.tenant_id ORDER BY i.id DESC;
END $$;
CREATE FUNCTION public.erp_owner_invoice_create(p_code text,p_plan text,p_revision integer) RETURNS bigint
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE uid bigint := public.erp_owner_check(); tid bigint; plan public.erp_subscription_plan%ROWTYPE; iid bigint;
BEGIN
 SELECT t.id INTO tid FROM public.core_tenant t WHERE t.code=p_code FOR UPDATE;
 IF NOT FOUND THEN RAISE EXCEPTION 'Unknown company' USING ERRCODE='23514'; END IF;
 SELECT * INTO plan FROM public.erp_subscription_plan p WHERE p.code=p_plan FOR SHARE;
 IF NOT FOUND OR p_revision IS NULL OR plan.revision<>p_revision THEN RAISE EXCEPTION 'Unknown or stale plan' USING ERRCODE='23514'; END IF;
 INSERT INTO public.erp_subscription_invoice(tenant_id,plan_code,annual_price,user_limit,plan_revision) VALUES(tid,plan.code,plan.annual_price,plan.user_limit,plan.revision) RETURNING id INTO iid;
 INSERT INTO public.erp_platform_owner_event(actor_id,action,tenant_code,reason) VALUES(uid,'INVOICE_CREATE',p_code,format('Invoice %s; %s; INR %s',iid,plan.code,plan.annual_price));
 RETURN iid;
END $$;
CREATE FUNCTION public.erp_owner_invoice_pay(p_id bigint,p_ref text) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE uid bigint := public.erp_owner_check(); tcode text;
BEGIN
 IF p_ref IS NULL OR p_ref !~ '^[A-Za-z0-9_-]{1,100}$' THEN RAISE EXCEPTION 'Invalid simulated payment reference' USING ERRCODE='23514'; END IF;
 UPDATE public.erp_subscription_invoice i SET status='PAID',paid_at=now(),payment_ref=upper(p_ref) WHERE i.id=p_id AND i.status='PENDING' RETURNING (SELECT t.code FROM public.core_tenant t WHERE t.id=i.tenant_id) INTO tcode;
 IF NOT FOUND THEN RAISE EXCEPTION 'Unknown or already paid invoice' USING ERRCODE='23514'; END IF;
 INSERT INTO public.erp_platform_owner_event(actor_id,action,tenant_code,reason) VALUES(uid,'PAYMENT_CONFIRM',tcode,format('Invoice %s; simulated payment %s',p_id,upper(p_ref)));
END $$;
REVOKE ALL ON FUNCTION public.erp_owner_invoices(),public.erp_owner_invoice_create(text,text,integer),public.erp_owner_invoice_pay(bigint,text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.erp_owner_invoices(),public.erp_owner_invoice_create(text,text,integer),public.erp_owner_invoice_pay(bigint,text) TO p06_runtime;
"""
REVERSE = """
DROP FUNCTION public.erp_owner_invoice_pay(bigint,text);
DROP FUNCTION public.erp_owner_invoice_create(text,text,integer);
DROP FUNCTION public.erp_owner_invoices();
DROP TABLE public.erp_subscription_invoice;
"""
class Migration(migrations.Migration):
    dependencies=[('core','0018_subscription_plans')]
    operations=[migrations.RunSQL(SQL,REVERSE)]
