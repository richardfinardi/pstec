-- PCM 0.8.2: setor obrigatorio, equipamento opcional.
-- Preserva a coluna local_descricao e todos os dados historicos.
BEGIN;
DO $$
DECLARE c record;
BEGIN
 IF current_database() <> 'pstec_pcm' THEN
   RAISE EXCEPTION 'Banco incorreto';
 END IF;
 FOR c IN
   SELECT conrelid::regclass AS tabela, conname
   FROM pg_constraint
   WHERE contype='c'
     AND conrelid IN ('pcm.chamado'::regclass,'pcm.ordem_servico'::regclass)
     AND pg_get_constraintdef(oid) LIKE '%equipamento_id IS NOT NULL%'
     AND pg_get_constraintdef(oid) LIKE '%local_descricao%'
 LOOP
   EXECUTE format('ALTER TABLE %s DROP CONSTRAINT %I',c.tabela,c.conname);
 END LOOP;
END $$;
COMMIT;
