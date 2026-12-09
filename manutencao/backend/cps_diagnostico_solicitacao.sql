-- PCM PSTEC | Diagnostico de criacao de solicitacoes no CPS.
-- Executar no banco ORIGINAL do CPS (nao no pstec_pcm).
-- Somente SELECT: nao altera dados, sequencias, triggers nem permissoes.
WITH
alvos AS (
    SELECT c.oid,n.nspname AS esquema,c.relname AS tabela
    FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
    WHERE n.nspname='public' AND c.relkind IN ('r','p')
      AND (c.relname IN ('tsol_mat','tsol_max','tsol_aux_serv','tsol_max_os','tproduto','tproduto_deposito')
           OR c.relname LIKE 'tsol%')
),
sc_amostras AS (
    SELECT s.cod_empresa,s.codigo
    FROM public.tsol_mat s
    WHERE s.cod_empresa=1 AND s.codigo IN (6529,6551)
    UNION
    SELECT x.cod_empresa,x.codigo FROM (
        SELECT s.cod_empresa,s.codigo
        FROM public.tsol_mat s
        WHERE s.cod_empresa=1 AND COALESCE(s.cancelado,0)=0
          AND s.u_os_manutencao>0
        ORDER BY s.codigo DESC LIMIT 3
    ) x
    UNION
    SELECT x.cod_empresa,x.codigo FROM (
        SELECT s.cod_empresa,s.codigo
        FROM public.tsol_mat s
        WHERE s.cod_empresa=1 AND COALESCE(s.cancelado,0)=0
          AND EXISTS(SELECT 1 FROM public.tsol_max m WHERE m.cod_empresa=s.cod_empresa AND m.cod_solicitacao=s.codigo)
          AND NOT EXISTS(
              SELECT 1 FROM public.tsol_max m JOIN public.tsol_max_os v
              ON v.cod_empresa=m.cod_empresa AND v.guid_pai=m.guid_linha
              WHERE m.cod_empresa=s.cod_empresa AND m.cod_solicitacao=s.codigo
          )
        ORDER BY s.codigo DESC LIMIT 3
    ) x
    UNION
    SELECT x.cod_empresa,x.codigo FROM (
        SELECT s.cod_empresa,s.codigo
        FROM public.tsol_mat s
        WHERE s.cod_empresa=1 AND COALESCE(s.cancelado,0)=0
          AND EXISTS(SELECT 1 FROM public.tsol_aux_serv a WHERE a.cod_empresa=s.cod_empresa AND a.cod_solicitacao=s.codigo)
        ORDER BY s.codigo DESC LIMIT 2
    ) x
),
colunas AS (
    SELECT a.tabela,jsonb_agg(jsonb_build_object(
        'ordem',c.attnum,'coluna',c.attname,'tipo',format_type(c.atttypid,c.atttypmod),
        'not_null',c.attnotnull,'default',pg_get_expr(d.adbin,d.adrelid)
    ) ORDER BY c.attnum) AS dados
    FROM alvos a JOIN pg_attribute c ON c.attrelid=a.oid AND c.attnum>0 AND NOT c.attisdropped
    LEFT JOIN pg_attrdef d ON d.adrelid=c.attrelid AND d.adnum=c.attnum
    GROUP BY a.tabela
),
restricoes AS (
    SELECT a.tabela,jsonb_agg(jsonb_build_object('nome',c.conname,'tipo',c.contype,'definicao',pg_get_constraintdef(c.oid)) ORDER BY c.conname) AS dados
    FROM alvos a JOIN pg_constraint c ON c.conrelid=a.oid
    GROUP BY a.tabela
),
indices AS (
    SELECT a.tabela,jsonb_agg(pg_get_indexdef(i.indexrelid) ORDER BY i.indexrelid) AS dados
    FROM alvos a JOIN pg_index i ON i.indrelid=a.oid
    GROUP BY a.tabela
),
gatilhos AS (
    SELECT a.tabela,jsonb_agg(jsonb_build_object('nome',t.tgname,'habilitado',t.tgenabled,
           'definicao',pg_get_triggerdef(t.oid),'funcao',pg_get_functiondef(t.tgfoid)) ORDER BY t.tgname) AS dados
    FROM alvos a JOIN pg_trigger t ON t.tgrelid=a.oid AND NOT t.tgisinternal
    GROUP BY a.tabela
),
funcoes AS (
    SELECT n.nspname||'.'||p.proname AS nome,p.oid
    FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
    WHERE n.nspname NOT IN ('pg_catalog','information_schema')
      AND p.prokind IN ('f','p')
      AND p.prosrc ~* '(tsol_mat|tsol_max|tsol_aux_serv)'
),
saida AS (
    SELECT '01_AMBIENTE' AS bloco,jsonb_build_object('banco',current_database(),'versao',version(),'schema',current_schema()) AS dados
    UNION ALL SELECT '02_COLUNAS_'||tabela,dados FROM colunas
    UNION ALL SELECT '03_RESTRICOES_'||tabela,dados FROM restricoes
    UNION ALL SELECT '04_INDICES_'||tabela,dados FROM indices
    UNION ALL SELECT '05_TRIGGERS_'||tabela,dados FROM gatilhos
    UNION ALL SELECT '06_FUNCAO_'||nome,jsonb_build_object('definicao',pg_get_functiondef(oid)) FROM funcoes
    UNION ALL SELECT '07_SEQUENCIAS',COALESCE(jsonb_agg(jsonb_build_object('schema',schemaname,'nome',sequencename,'incremento',increment_by,'ultimo',last_value)), '[]'::jsonb)
        FROM pg_sequences WHERE schemaname='public' AND sequencename ~* '(sol|compra|codigo|contador)'
    UNION ALL SELECT '08_TABELAS_CANDIDATAS_NUMERACAO',COALESCE(jsonb_agg(tablename ORDER BY tablename),'[]'::jsonb)
        FROM pg_tables WHERE schemaname='public' AND tablename ~* '(sol|contador|numer|sequenc|controle|codigo)'
    UNION ALL SELECT '09_CABECALHO_SC_'||s.codigo,to_jsonb(s)
        FROM public.tsol_mat s JOIN sc_amostras k ON k.cod_empresa=s.cod_empresa AND k.codigo=s.codigo
    UNION ALL SELECT '10_MATERIAIS_SC_'||m.cod_solicitacao, jsonb_agg(to_jsonb(m) ORDER BY m.item)
        FROM public.tsol_max m JOIN sc_amostras k ON k.cod_empresa=m.cod_empresa AND k.codigo=m.cod_solicitacao
        GROUP BY m.cod_empresa,m.cod_solicitacao
    UNION ALL SELECT '11_SERVICOS_SC_'||a.cod_solicitacao,jsonb_agg(to_jsonb(a) ORDER BY a.codigo)
        FROM public.tsol_aux_serv a JOIN sc_amostras k ON k.cod_empresa=a.cod_empresa AND k.codigo=a.cod_solicitacao
        GROUP BY a.cod_empresa,a.cod_solicitacao
    UNION ALL SELECT '12_VINCULOS_OS_PRODUCAO_SC_'||m.cod_solicitacao,jsonb_agg(to_jsonb(v))
        FROM public.tsol_max m JOIN sc_amostras k ON k.cod_empresa=m.cod_empresa AND k.codigo=m.cod_solicitacao
        JOIN public.tsol_max_os v ON v.cod_empresa=m.cod_empresa AND v.guid_pai=m.guid_linha
        GROUP BY m.cod_empresa,m.cod_solicitacao
)
SELECT bloco,dados::text AS dados FROM saida ORDER BY bloco;
