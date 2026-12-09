-- PCM 0.9.9 - Previsao de horas e custo da OS. Somente pstec_pcm.
BEGIN;
DO $$ BEGIN IF current_database()<>'pstec_pcm' THEN RAISE EXCEPTION 'Banco incorreto'; END IF; END $$;
ALTER TABLE pcm.ordem_servico ADD COLUMN IF NOT EXISTS horas_previstas numeric(12,2) CHECK (horas_previstas>=0);
ALTER TABLE pcm.ordem_servico ADD COLUMN IF NOT EXISTS custo_previsto numeric(18,2) CHECK (custo_previsto>=0);
-- Preencher a duração das preventivas anteriores quando a programação
-- ainda corresponde à ocorrência original. Não estimar horas das demais OS.
UPDATE pcm.ordem_servico o SET horas_previstas=round((extract(epoch FROM (o.previsto_fim-o.previsto_inicio))/3600)::numeric,2)
FROM pcm.preventiva_ocorrencia x
WHERE x.os_id=o.id AND o.horas_previstas IS NULL
  AND o.previsto_inicio IS NOT NULL AND o.previsto_fim=x.previsto_fim_original
  AND (o.previsto_inicio AT TIME ZONE 'America/Sao_Paulo')::date=x.data_prevista
  AND o.previsto_fim>=o.previsto_inicio;
COMMIT;
