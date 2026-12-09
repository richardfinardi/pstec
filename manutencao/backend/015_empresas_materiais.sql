-- PCM: empresa CPS por necessidade. Executar no banco pstec_pcm depois de 013 e 014.
BEGIN;
DO $$ BEGIN IF current_database()<>'pstec_pcm' THEN RAISE EXCEPTION 'Banco incorreto'; END IF; END $$;
ALTER TABLE pcm.material_necessidade ADD COLUMN IF NOT EXISTS cod_empresa integer;
-- Registros anteriores pertenciam exclusivamente à empresa 1.
UPDATE pcm.material_necessidade SET cod_empresa=1 WHERE cod_empresa IS NULL;
ALTER TABLE pcm.material_necessidade ALTER COLUMN cod_empresa SET NOT NULL;
CREATE INDEX IF NOT EXISTS pcm_mat_empresa_idx ON pcm.material_necessidade(cod_empresa,status);
COMMIT;
