-- PCM 0.7.4 | Auditoria de checklist. Executar somente em pstec_pcm.
BEGIN;
DO $$ BEGIN
 IF current_database() <> 'pstec_pcm' THEN
   RAISE EXCEPTION 'Banco incorreto';
 END IF;
END $$;
ALTER TABLE pcm.os_evento DROP CONSTRAINT IF EXISTS os_evento_tipo_check;
ALTER TABLE pcm.os_evento ADD CONSTRAINT os_evento_tipo_check
 CHECK (tipo IN ('OBSERVACAO','EDICAO','PROGRAMACAO','STATUS','VINCULO','CHECKLIST'));
DO $$ BEGIN
 IF NOT EXISTS(SELECT 1 FROM pcm.migracao WHERE nome='010_checklist_historico') THEN
   INSERT INTO pcm.os_evento(os_id,usuario_id,usuario_nome,tipo,texto,compartilhado,criado_em)
   SELECT i.os_id,u.id,u.nome,'CHECKLIST',
          'Atividade: '||i.descricao||E'\nResultado registrado: '||
          CASE i.resultado WHEN 'EXECUTADA' THEN 'Executada' WHEN 'NAO_EXECUTADA' THEN 'Não executada'
               WHEN 'NAO_APLICAVEL' THEN 'Não aplicável' ELSE i.resultado END||
          CASE WHEN nullif(trim(i.observacao),'') IS NOT NULL THEN E'\nJustificativa: '||i.observacao ELSE '' END,
          false,i.respondido_em
   FROM pcm.os_checklist_item i JOIN pcm.usuario u ON u.id=i.respondido_por
   WHERE i.respondido_em IS NOT NULL AND nullif(trim(i.resultado),'') IS NOT NULL;
   INSERT INTO pcm.migracao(nome) VALUES ('010_checklist_historico');
 END IF;
END $$;
COMMIT;
