-- Executar exclusivamente no banco pstec_pcm.
BEGIN;
DO $$ BEGIN
 IF current_database() <> 'pstec_pcm' THEN
   RAISE EXCEPTION 'Banco incorreto';
 END IF;
END $$;
ALTER TABLE pcm.setor ADD COLUMN IF NOT EXISTS cps_codigo integer;
CREATE UNIQUE INDEX IF NOT EXISTS setor_cps_codigo_un ON pcm.setor(cps_codigo) WHERE cps_codigo IS NOT NULL;
COMMIT;
