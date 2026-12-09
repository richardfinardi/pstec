-- PCM | Diagnostico 2: numeracao e parametros da solicitacao CPS.
-- Executar no banco CPS. Somente SELECT.
WITH tabelas AS (
 SELECT c.oid,c.relname AS tabela
 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
 WHERE n.nspname='public' AND c.relname IN ('tcontador','tcontrole_sequencia','tcfg_sol_mat','tsta_sol')
), estruturas AS (
 SELECT '01_ESTRUTURA_'||t.tabela AS bloco,
        jsonb_agg(jsonb_build_object('coluna',a.attname,'tipo',format_type(a.atttypid,a.atttypmod),
         'not_null',a.attnotnull,'default',pg_get_expr(d.adbin,d.adrelid)) ORDER BY a.attnum) AS dados
 FROM tabelas t JOIN pg_attribute a ON a.attrelid=t.oid AND a.attnum>0 AND NOT a.attisdropped
 LEFT JOIN pg_attrdef d ON d.adrelid=a.attrelid AND d.adnum=a.attnum
 GROUP BY t.tabela
), restricoes AS (
 SELECT '02_CHAVES_'||t.tabela AS bloco,jsonb_agg(pg_get_constraintdef(c.oid)) AS dados
 FROM tabelas t JOIN pg_constraint c ON c.conrelid=t.oid GROUP BY t.tabela
), contadores AS (
 SELECT to_jsonb(t) AS dados FROM public.tcontador t
), sequencias AS (
 SELECT to_jsonb(t) AS dados FROM public.tcontrole_sequencia t
), ultimas AS (
 SELECT s.* FROM public.tsol_mat s WHERE s.cod_empresa=1 ORDER BY s.codigo DESC LIMIT 5
), saida AS (
 SELECT * FROM estruturas
 UNION ALL SELECT * FROM restricoes
 UNION ALL SELECT '03_TCONTADOR',COALESCE(jsonb_agg(dados),'[]'::jsonb) FROM contadores
 UNION ALL SELECT '04_TCONTROLE_SEQUENCIA',COALESCE(jsonb_agg(dados),'[]'::jsonb) FROM (
  SELECT dados FROM sequencias ORDER BY (dados::text ~* '(solicit|tsol|sol_mat)') DESC LIMIT 300
 ) x
 UNION ALL SELECT '05_TCFG_SOL_MAT',COALESCE(jsonb_agg(to_jsonb(t)),'[]'::jsonb) FROM public.tcfg_sol_mat t
 UNION ALL SELECT '06_TSTA_SOL',COALESCE(jsonb_agg(to_jsonb(t)),'[]'::jsonb) FROM public.tsta_sol t
 UNION ALL SELECT '07_NUMERACAO_ATUAL',jsonb_build_object('empresa',1,'maior_codigo',max(codigo)) FROM public.tsol_mat WHERE cod_empresa=1
 UNION ALL SELECT '08_SC_'||s.codigo,to_jsonb(s)-'log'-'obs' FROM ultimas s
 UNION ALL SELECT '09_ITENS_SC_'||s.codigo,COALESCE(jsonb_agg(to_jsonb(m)-'log'-'obs_item'),'[]'::jsonb)
 FROM ultimas s JOIN public.tsol_max m ON m.cod_empresa=s.cod_empresa AND m.cod_solicitacao=s.codigo GROUP BY s.codigo
 UNION ALL SELECT '10_SERVICOS_SC_'||s.codigo,COALESCE(jsonb_agg(to_jsonb(a)-'descricao'),'[]'::jsonb)
 FROM ultimas s JOIN public.tsol_aux_serv a ON a.cod_empresa=s.cod_empresa AND a.cod_solicitacao=s.codigo GROUP BY s.codigo
)
SELECT bloco,dados::text AS dados FROM saida ORDER BY bloco;
