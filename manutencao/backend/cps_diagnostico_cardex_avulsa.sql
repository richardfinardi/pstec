-- PCM PSTEC - diagnostico focado no Cardex moderno e numeracao.
-- Executar no CPS; somente leitura. A amostra inclui a saida 569 e outras 4.
WITH amostras AS (
 SELECT e.codigo,e.data,e.dt_efetiva,e.cod_empresa
 FROM public.tsaida_e e
 WHERE e.cod_empresa=1 AND e.codigo IN (552,557,560,561,569)
), itens AS (
 SELECT a.codigo,a.data,a.dt_efetiva,i.*
 FROM amostras a JOIN public.tsaidaax i ON i.cod_empresa=a.cod_empresa AND i.cod_rel=a.codigo
), cardex AS (
 SELECT DISTINCT ON (c.cod_empresa,c.cod_produto,c.cod_deposito,c.id)
   c.*
 FROM itens i JOIN public.tproduto_cardex c ON c.cod_empresa=i.cod_empresa
  AND c.cod_produto=i.cod_produto
  AND (
   (upper(trim(c.tabela_link))='TSAIDA_E' AND c.chave_primaria_link=i.cod_empresa::text||';'||i.codigo::text)
   OR (c.dt_hora_movimentacao>=COALESCE(i.dt_efetiva,i.data)::date
       AND c.dt_hora_movimentacao<COALESCE(i.dt_efetiva,i.data)::date+interval '1 day')
  )
 ORDER BY c.cod_empresa,c.cod_produto,c.cod_deposito,c.id
), produtos AS (
 SELECT DISTINCT cod_empresa,cod_produto FROM itens WHERE cod_produto IS NOT NULL
), saida AS (
 SELECT '01_ITEM_SAIDA_'||i.codigo||'_'||i.guid_linha AS bloco,to_jsonb(i) AS dados FROM itens i
 UNION ALL
 SELECT '02_CARDEX_'||c.id,to_jsonb(c) FROM cardex c
 UNION ALL
 SELECT '03_CARDEX_LOTE_'||c.id,COALESCE(jsonb_agg(to_jsonb(l)) FILTER(WHERE l.id IS NOT NULL),'[]'::jsonb)
 FROM cardex c LEFT JOIN public.tproduto_cardex_loteserie l ON l.cod_empresa=c.cod_empresa AND l.guid_pai=c.id GROUP BY c.id
 UNION ALL
 SELECT '04_PRODUTO_'||p.codigo,jsonb_build_object(
 'cod_empresa',p.cod_empresa,'codigo',p.codigo,'codigo_interno',p.codigo_interno,'nome',p.nome,
 'tipo_controle',p.tipo_controle,'controle_lote_serie',p.controle_lote_serie,
 'estoque',p.estoque,'estoque_geral',p.estoque_geral,'estoque_reservado',p.estoque_reservado,
 'estoque_disponivel_uso',p.estoque_disponivel_uso,'estoque_solicitado',p.estoque_solicitado,
 'estoque_solicitado_reserv',p.estoque_solicitado_reserv,'preco_custo',p.preco_custo,
 'custo_medio',p.custo_medio,'preco_custo_fiscal',p.preco_custo_fiscal)
 FROM produtos i JOIN public.tproduto p ON p.cod_empresa=i.cod_empresa AND p.codigo=i.cod_produto
 UNION ALL
 SELECT '05_DEPOSITO_'||d.cod_produto||'_'||d.cod_deposito,to_jsonb(d)
 FROM produtos i JOIN public.tproduto_deposito d ON d.cod_empresa=i.cod_empresa AND d.cod_produto=i.cod_produto
 UNION ALL
 SELECT '06_LOTES_'||d.cod_produto||'_'||d.cod_deposito,jsonb_agg(to_jsonb(d))
 FROM produtos i JOIN public.tproduto_dep_loteserie d ON d.cod_empresa=i.cod_empresa AND d.cod_produto=i.cod_produto
 GROUP BY d.cod_produto,d.cod_deposito
 UNION ALL
 SELECT '07_CFG_SAIDA',COALESCE(jsonb_agg(to_jsonb(t)),'[]'::jsonb) FROM public.tcfg_saida t
 UNION ALL
 SELECT '08_SEQUENCIAS_TODAS',COALESCE(jsonb_agg(jsonb_build_object('schema',schemaname,'nome',sequencename,'ultimo',last_value)),'[]'::jsonb)
 FROM pg_sequences WHERE schemaname NOT IN ('pg_catalog','information_schema')
 UNION ALL
 SELECT '09_CAMPOS_NUMERACAO_CANDIDATOS',COALESCE(jsonb_agg(jsonb_build_object('tabela',table_name,'campo',column_name,'default',column_default)),'[]'::jsonb)
 FROM information_schema.columns WHERE table_schema='public'
 AND ((column_name ~* '(solicit|saida)' AND column_name ~* '(ultim|proxim|sequenc|numer|contador)')
 OR (table_name ~* '(sequenc|numerac|autoinc|gerador)' AND column_name ~* '(codigo|valor|numero|chave|tabela)'))
 UNION ALL
 SELECT '10_TIPO_MOVIMENTO',jsonb_agg(to_jsonb(t)) FROM (
 SELECT DISTINCT cod_tp_mov_estoque,tipo_movimento_estoque,saida_com_os,estoque_baixado
 FROM public.tsaida_e WHERE cod_empresa=1
 ) t
)
SELECT bloco,dados::text AS dados FROM saida ORDER BY bloco;
