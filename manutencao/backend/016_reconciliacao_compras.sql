-- Executar SOMENTE no pstec_pcm, depois de 014.
BEGIN;
DO $$ BEGIN IF current_database()<>'pstec_pcm' THEN RAISE EXCEPTION 'Banco incorreto'; END IF; END $$;
ALTER TABLE pcm.material_necessidade ADD COLUMN IF NOT EXISTS integracao_tentativa_em timestamptz;
COMMIT;
