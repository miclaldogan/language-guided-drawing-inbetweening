-- Cue 0006_credits_and_styles (UP): üretim stili, kredi defteri ve aylık üyelik.
-- Bakiye saklanmaz; defterdeki hareketlerin toplamıdır. Böylece her kuruşun nedeni izlenir.

-- Eski işler stilsiz üretildi; 'real' onları değiştirmeden tanımlar.
ALTER TABLE animation_job
    ADD COLUMN style text NOT NULL DEFAULT 'real',
    ADD CONSTRAINT animation_job_style_valid
        CHECK (style IN ('real', 'sketch', 'ink', 'watercolour', 'gouache', 'cartoon'));

CREATE TABLE credit_entry (
    id         uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id    uuid        NOT NULL REFERENCES app_user (id) ON DELETE CASCADE,
    delta      integer     NOT NULL,
    reason     text        NOT NULL,
    job_id     uuid        REFERENCES animation_job (id) ON DELETE SET NULL,
    reference  text,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT credit_entry_reason_valid
        CHECK (reason IN ('welcome', 'subscription', 'top_up', 'picture', 'generation', 'refund', 'adjustment')),
    -- Harcama eksi, yükleme artı; düzeltme iki yönde olabilir.
    CONSTRAINT credit_entry_sign CHECK (
        delta <> 0
        AND (reason NOT IN ('picture', 'generation') OR delta < 0)
        AND (reason NOT IN ('welcome', 'subscription', 'top_up', 'refund') OR delta > 0)),
    CONSTRAINT credit_entry_reference_len CHECK (char_length(reference) BETWEEN 1 AND 200)
);
CREATE INDEX credit_entry_user_idx ON credit_entry (user_id, created_at DESC);
CREATE INDEX credit_entry_job_idx  ON credit_entry (job_id);
-- Bir iş en çok bir kez iade edilir.
CREATE UNIQUE INDEX credit_entry_one_refund_idx ON credit_entry (job_id) WHERE reason = 'refund';

CREATE TABLE subscription (
    user_id            uuid        PRIMARY KEY REFERENCES app_user (id) ON DELETE CASCADE,
    plan               text        NOT NULL,
    status             text        NOT NULL,
    provider           text        NOT NULL,
    provider_ref       text,
    started_at         timestamptz NOT NULL DEFAULT clock_timestamp(),
    current_period_end timestamptz NOT NULL,
    cancelled_at       timestamptz,
    CONSTRAINT subscription_plan_valid     CHECK (plan IN ('monthly')),
    CONSTRAINT subscription_status_valid   CHECK (status IN ('active', 'cancelled')),
    -- 'test': gerçek ödeme alınmayan deneme kipi. Gerçek sağlayıcı eklendiğinde listeye girer.
    CONSTRAINT subscription_provider_valid CHECK (provider IN ('test')),
    CONSTRAINT subscription_period CHECK (current_period_end > started_at),
    CONSTRAINT subscription_cancel_group CHECK ((status = 'cancelled') = (cancelled_at IS NOT NULL))
);

-- Yeni hesaba bir kez hoş geldin kredisi.
CREATE FUNCTION grant_welcome_credits() RETURNS trigger
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
BEGIN
    INSERT INTO public.credit_entry (user_id, delta, reason) VALUES (NEW.id, 20, 'welcome');
    RETURN NULL;
END $$;
REVOKE ALL ON FUNCTION grant_welcome_credits() FROM PUBLIC;
CREATE TRIGGER app_user_welcome_credits AFTER INSERT ON app_user
    FOR EACH ROW EXECUTE FUNCTION grant_welcome_credits();

-- Başarısız ya da iptal edilen işin bedeli geri yüklenir; işçi, API ve bakım ayrıca yazmaz.
CREATE FUNCTION refund_unfinished_job() RETURNS trigger
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
BEGIN
    INSERT INTO public.credit_entry (user_id, delta, reason, job_id)
    SELECT c.user_id, -sum(c.delta), 'refund', NEW.id
    FROM   public.credit_entry c
    WHERE  c.job_id = NEW.id AND c.reason = 'generation'
    GROUP  BY c.user_id
    ON CONFLICT (job_id) WHERE reason = 'refund' DO NOTHING;
    RETURN NULL;
END $$;
REVOKE ALL ON FUNCTION refund_unfinished_job() FROM PUBLIC;
CREATE TRIGGER animation_job_refund AFTER UPDATE OF status ON animation_job
    FOR EACH ROW WHEN (OLD.status IS DISTINCT FROM NEW.status AND NEW.status IN ('failed', 'cancelled'))
    EXECUTE FUNCTION refund_unfinished_job();

REVOKE ALL ON credit_entry, subscription FROM PUBLIC;
GRANT SELECT, INSERT ON credit_entry TO cue_api;
GRANT SELECT, INSERT ON subscription TO cue_api;
GRANT UPDATE (status, current_period_end, cancelled_at) ON subscription TO cue_api;
GRANT SELECT ON credit_entry, subscription TO cue_maintenance;

COMMENT ON COLUMN animation_job.style IS 'Kullanıcının seçtiği çizim stili; işçi kareleri bu stilde verir.';
COMMENT ON TABLE credit_entry IS 'Kredi defteri: her yükleme, harcama ve iade bir satırdır; bakiye toplamdır.';
COMMENT ON TABLE subscription IS 'Aylık üyelik; şimdilik yalnız deneme kipi (provider = test).';
