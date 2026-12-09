-- Executar exclusivamente no banco original CPS.
-- Controle de idempotencia em schema separado. Nao modifica tabelas nativas.
BEGIN;
DO $$ BEGIN IF lower(current_database())='pstec_pcm' THEN RAISE EXCEPTION 'Banco incorreto'; END IF; END $$;
CREATE SCHEMA IF NOT EXISTS pcm_integracao;
CREATE TABLE IF NOT EXISTS pcm_integracao.solicitacao (
 chave uuid PRIMARY KEY,
 cod_empresa integer NOT NULL,
 cod_solicitacao integer NOT NULL,
 os_pcm bigint NOT NULL,
 necessidade_pcm bigint NOT NULL,
 guid_item varchar(50) NOT NULL,
 criado_em timestamptz NOT NULL DEFAULT now(),
 UNIQUE(cod_empresa,cod_solicitacao)
);
COMMIT;
