-- PCM 0.10.0: cumulativa com 017. Executar exclusivamente no pstec_pcm.
BEGIN;
DO $$ BEGIN IF current_database()<>'pstec_pcm' THEN RAISE EXCEPTION 'Banco incorreto'; END IF; END $$;
ALTER TABLE pcm.ordem_servico ADD COLUMN IF NOT EXISTS horas_previstas numeric(12,2) CHECK(horas_previstas>=0);
ALTER TABLE pcm.ordem_servico ADD COLUMN IF NOT EXISTS custo_previsto numeric(18,2) CHECK(custo_previsto>=0);
ALTER TABLE pcm.checklist_modelo_item ADD COLUMN IF NOT EXISTS horas_previstas numeric(12,2) CHECK(horas_previstas>=0);
ALTER TABLE pcm.os_checklist_item ADD COLUMN IF NOT EXISTS horas_previstas numeric(12,2) CHECK(horas_previstas>=0);
-- Preserva previsoes antigas da OS e respostas. Nao inventa a distribuicao
-- de horas nem modifica itens existentes, inclusive ao reaplicar o script.
COMMIT;
