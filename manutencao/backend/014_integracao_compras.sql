-- Executar exclusivamente no banco pstec_pcm, depois de 013.
BEGIN;
DO $$ BEGIN IF current_database()<>'pstec_pcm' THEN RAISE EXCEPTION 'Banco incorreto'; END IF; END $$;
ALTER TABLE pcm.material_necessidade ADD COLUMN IF NOT EXISTS integracao_id uuid DEFAULT gen_random_uuid();
UPDATE pcm.material_necessidade SET integracao_id=gen_random_uuid() WHERE integracao_id IS NULL;
ALTER TABLE pcm.material_necessidade ALTER COLUMN integracao_id SET NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS pcm_material_integracao_un ON pcm.material_necessidade(integracao_id);
ALTER TABLE pcm.material_necessidade ADD COLUMN IF NOT EXISTS integracao_erro text;
COMMIT;
