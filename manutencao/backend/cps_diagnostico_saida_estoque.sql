-- PCM PSTEC | Diagnostico de SAIDA DE ESTOQUE AVULSA.
-- Executar no banco CPS (PostgreSQL). SOMENTE SELECT.
-- Se houver uma saida avulsa de teste conhecida, inclua o codigo na CTE "amostras".
WITH
alvos AS (
 SELECT c.oid,n.nspname AS esquema,c.relname AS tabela
 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
 WHERE n.nspname='public' AND c.relkind IN ('r','p')
 AND (c.relname LIKE 'tsaida%' OR c.relname LIKE '%cardex%'
      OR c.relname IN ('tproduto','tproduto_deposito','tproduto_dep_loteserie','tcontador','tcontrole_sequencia')
      OR c.relname LIKE '%mov%estoque%' OR c.relname LIKE '%cfg%saida%')
),
amostras AS (
 SELECT codigo FROM public.tsaida_e
 WHERE cod_empresa=1 AND COALESCE(saida_com_os,0)=0
   AND COALESCE(cod_os,0)=0 AND COALESCE(saida_para_terceiros,0)=0
   AND COALESCE(saida_para_sucata,0)=0 AND COALESCE(saida_instr_ferr,0)=0
   AND COALESCE(saida_produto_acabado,0)=0 AND COALESCE(estoque_baixado,0)=1
 ORDER BY codigo DESC LIMIT 5
),
cols AS (
 SELECT a.tabela,jsonb_agg(jsonb_build_object('coluna',c.attname,'tipo',format_type(c.atttypid,c.atttypmod),
   'not_null',c.attnotnull,'default',pg_get_expr(d.adbin,d.adrelid)) ORDER BY c.attnum) AS dados
 FROM alvos a JOIN pg_attribute c ON c.attrelid=a.oid AND c.attnum>0 AND NOT c.attisdropped
 LEFT JOIN pg_attrdef d ON d.adrelid=c.attrelid AND d.adnum=c.attnum GROUP BY a.tabela
),
chaves AS (
 SELECT a.tabela,jsonb_agg(jsonb_build_object('nome',c.conname,'definicao',pg_get_constraintdef(c.oid))) AS dados
 FROM alvos a JOIN pg_constraint c ON c.conrelid=a.oid GROUP BY a.tabela
),
indices AS (
 SELECT a.tabela,jsonb_agg(pg_get_indexdef(i.indexrelid)) AS dados
 FROM alvos a JOIN pg_index i ON i.indrelid=a.oid GROUP BY a.tabela
),
gatilhos AS (
 SELECT a.tabela,jsonb_agg(jsonb_build_object('nome',t.tgname,'habilitado',t.tgenabled,
  'definicao',pg_get_triggerdef(t.oid),'funcao',pg_get_functiondef(t.tgfoid))) AS dados
 FROM alvos a JOIN pg_trigger t ON t.tgrelid=a.oid AND NOT t.tgisinternal GROUP BY a.tabela
),
funcoes AS (
 SELECT n.nspname||'.'||p.proname AS nome,p.oid
 FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
 WHERE n.nspname NOT IN ('pg_catalog','information_schema') AND p.prokind IN ('f','p')
 AND p.prosrc ~* '(tsaida_e|tsaidaax|tsaida_aux|tsaida_deposito|tproduto_cardex)'
),
-- Descobre a chave real das tabelas filhas, sem presumir que TSAIDA_AUX exista.
filhas AS (
 SELECT a.*,CASE WHEN EXISTS(SELECT 1 FROM pg_attribute WHERE attrelid=a.oid AND attname='cod_saida' AND NOT attisdropped) THEN 'cod_saida'
 WHEN a.tabela='tsaidaax' AND EXISTS(SELECT 1 FROM pg_attribute WHERE attrelid=a.oid AND attname='cod_rel' AND NOT attisdropped) THEN 'cod_rel' END AS chave
 FROM alvos a WHERE a.tabela LIKE 'tsaida%' OR a.tabela LIKE '%cardex%'
),
-- A consulta dinamica abaixo executa somente SELECT em tabelas do catalogo.
-- Os dados das filhas saem em XML contendo JSON por linha.
amostras_filhas AS (
 SELECT f.tabela,query_to_xml(format(
   'SELECT to_jsonb(t)::text AS registro FROM %I.%I t WHERE t.cod_empresa=1 AND t.%I IN (%s) LIMIT 300',
   f.esquema,f.tabela,f.chave,(SELECT COALESCE(string_agg(codigo::text,','),'NULL') FROM amostras)
 ),true,false,'')::text AS dados
 FROM filhas f WHERE f.chave IS NOT NULL
 AND EXISTS(SELECT 1 FROM pg_attribute WHERE attrelid=f.oid AND attname='cod_empresa' AND NOT attisdropped)
),
saida AS (
 SELECT '01_AMBIENTE' AS bloco,jsonb_build_object('banco',current_database(),'versao',version())::text AS dados
 UNION ALL SELECT '02_COLUNAS_'||tabela,dados::text FROM cols
 UNION ALL SELECT '03_CHAVES_'||tabela,dados::text FROM chaves
 UNION ALL SELECT '04_INDICES_'||tabela,dados::text FROM indices
 UNION ALL SELECT '05_TRIGGERS_'||tabela,dados::text FROM gatilhos
 UNION ALL SELECT '06_FUNCOES_'||nome,pg_get_functiondef(oid) FROM funcoes
 UNION ALL SELECT '07_SEQUENCIAS',COALESCE(jsonb_agg(to_jsonb(s)),'[]'::jsonb)::text FROM pg_sequences s WHERE schemaname='public' AND sequencename ~* '(saida|estoque|cardex|contador)'
 UNION ALL SELECT '08_SAIDA_AVULSA_'||e.codigo,to_jsonb(e)::text FROM public.tsaida_e e JOIN amostras a ON a.codigo=e.codigo WHERE e.cod_empresa=1
 UNION ALL SELECT '09_FILHOS_'||tabela,dados FROM amostras_filhas
 UNION ALL SELECT '10_CONTADORES',COALESCE(jsonb_agg(to_jsonb(t)),'[]'::jsonb)::text FROM public.tcontador t
 UNION ALL SELECT '11_CONTROLE_SEQUENCIA',COALESCE(jsonb_agg(dados),'[]'::jsonb)::text FROM (
  SELECT to_jsonb(t) AS dados FROM public.tcontrole_sequencia t
  ORDER BY (to_jsonb(t)::text ~* '(saida|estoque|solicit|tsol)') DESC LIMIT 300
 ) q
 UNION ALL SELECT '12_NUMERACAO_SAIDA',jsonb_build_object('empresa',1,'maior_codigo',max(codigo))::text FROM public.tsaida_e WHERE cod_empresa=1
)
SELECT bloco,dados FROM saida ORDER BY bloco;
