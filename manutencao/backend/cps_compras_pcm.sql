-- PCM | Compras vinculadas pelo campo TSOL_MAT.U_OS_MANUTENCAO.
-- Somente leitura. Sem depender de TOS ou de uma OS de producao.
-- Uma linha por item de solicitacao; cotacoes e OCs em listas JSON.
-- Para materiais, o rastreio e pelo GUID do item de solicitacao.
-- Para servicos, pelo codigo da solicitacao e codigo do item.
-- Nao atribuir o valor integral de uma OC compartilhada ao PCM.
WITH solicitacoes AS (
    SELECT s.cod_empresa, s.codigo AS cod_solicitacao,
           s.u_os_manutencao::bigint AS os_manutencao,
           s.solicitante, s.dt_solicitacao::date AS dt_solicitacao,
           s.dt_necessidade::date AS dt_necessidade,
           s.status AS status_solicitacao,
           COALESCE(s.cancelado,0) <> 0 AS solicitacao_cancelada
    FROM public.tsol_mat s
    WHERE s.u_os_manutencao > 0
      AND s.u_os_manutencao <= 9007199254740991
      AND s.u_os_manutencao = trunc(s.u_os_manutencao)
), itens AS (
    SELECT s.cod_empresa,s.cod_solicitacao,
           'MATERIAL'::text AS tipo,
           m.item AS item,
           NULLIF(trim(m.guid_linha),'') AS guid_item,
           m.cod_interno::text AS cod_interno,
           m.produto::text AS descricao,
           m.unidade::text AS unidade,
           m.qtde AS qtde_solicitada,
           m.qtde_entregue AS qtde_entregue_solicitacao,
           m.situacao::text AS situacao_item,
           m.dt_necessidade::date AS dt_necessidade_item,
           m.dt_prevista_entrega::date AS dt_prevista_item,
           COALESCE(m.cancelado,0) <> 0 AS item_cancelado
    FROM solicitacoes s
    JOIN public.tsol_max m ON m.cod_empresa=s.cod_empresa AND m.cod_solicitacao=s.cod_solicitacao
    UNION ALL
    SELECT s.cod_empresa,s.cod_solicitacao,
           'SERVICO'::text,
           a.codigo,NULL::text,NULL::text,
           COALESCE(NULLIF(a.titulo_servico,''),NULLIF(a.sub_grupo_serv_ter,''),NULLIF(a.grupo_serv_ter,''),NULLIF(a.obs,''),'Servico')::text,
           a.unidade::text,a.qtde,NULL::double precision,
           a.situacao::text,a.dt_necessidade::date,NULL::date,
           COALESCE(a.cancelado,0) <> 0
    FROM solicitacoes s
    JOIN public.tsol_aux_serv a ON a.cod_empresa=s.cod_empresa AND a.cod_solicitacao=s.cod_solicitacao
)
SELECT s.*,i.tipo,i.item,i.guid_item,i.cod_interno,i.descricao,i.unidade,
       i.qtde_solicitada,i.qtde_entregue_solicitacao,i.situacao_item,
       i.dt_necessidade_item,i.dt_prevista_item,i.item_cancelado,
       COALESCE(c.cotacoes,'[]'::jsonb) AS cotacoes,
       COALESCE(o.ordens_compra,'[]'::jsonb) AS ordens_compra,
       CASE WHEN s.solicitacao_cancelada OR i.item_cancelado THEN 'CANCELADO'
            WHEN i.tipo IS NULL THEN 'SEM ITENS'
            WHEN i.tipo='MATERIAL' AND i.guid_item IS NULL THEN 'SEM CHAVE DE RASTREIO'
            WHEN o.qtd_oc_ativas > 0 THEN 'COM ORDEM DE COMPRA'
            WHEN c.qtd_cotacoes > 0 THEN 'COM COTACAO'
            ELSE 'SOLICITADO - SEM VINCULO DE COMPRA IDENTIFICADO'
       END AS etapa_rastreio
FROM solicitacoes s
LEFT JOIN itens i ON i.cod_empresa=s.cod_empresa AND i.cod_solicitacao=s.cod_solicitacao
LEFT JOIN LATERAL (
    SELECT count(*) AS qtd_cotacoes,
           jsonb_agg(to_jsonb(x) ORDER BY x.cod_cotacao) AS cotacoes
    FROM (
        SELECT DISTINCT h.codigo AS cod_cotacao,h.data::date AS dt_cotacao,
               h.status,h.fornecedor
        FROM public.tcot_aux_os v
        JOIN public.tcot_aux a ON a.cod_empresa=v.cod_empresa AND a.guid_linha=v.guid_pai
        JOIN public.tcotacao h ON h.cod_empresa=a.cod_empresa AND h.codigo=a.cod_cotacao
        WHERE i.tipo='MATERIAL' AND v.cod_empresa=i.cod_empresa
          AND v.guid_solicitacao=i.guid_item AND COALESCE(v.cancelado,0)=0
        UNION
        SELECT DISTINCT h.codigo,h.data::date,h.status,h.fornecedor
        FROM public.tcot_ser a
        JOIN public.tcotacao h ON h.cod_empresa=a.cod_empresa AND h.codigo=a.cod_cotacao
        WHERE i.tipo='SERVICO' AND a.cod_empresa=i.cod_empresa
          AND a.cod_solicitacao=i.cod_solicitacao AND a.cod_sol_serv_codigo=i.item
          AND COALESCE(a.cancelado,0)=0
    ) x
) c ON true
LEFT JOIN LATERAL (
    SELECT count(*) FILTER (WHERE NOT x.cancelado) AS qtd_oc_ativas,
           jsonb_agg(to_jsonb(x) ORDER BY x.cod_oc,x.chave_item_oc) AS ordens_compra
    FROM (
        SELECT h.codigo AS cod_oc,a.guid_linha::text AS chave_item_oc,
               h.data::date AS dt_oc,h.fornecedor,h.status AS status_oc,
               COALESCE(a.dt_prevista_entrega,h.dt_prevista_entrega)::date AS dt_prevista,
               sum(v.qtde) AS qtde_vinculada,
               sum(v.qtde_entregue) AS qtde_entregue_vinculada,
               a.qtde AS qtde_total_item_oc,a.total AS valor_total_item_oc,
               COALESCE(h.cancelado,0) <> 0 AS cancelado
        FROM public.tord_aux_os v
        JOIN public.tord_aux a ON a.cod_empresa=v.cod_empresa AND a.guid_linha=v.guid_pai
        JOIN public.tord_com h ON h.cod_empresa=a.cod_empresa AND h.codigo=a.cod_ord_compra
        WHERE i.tipo='MATERIAL' AND v.cod_empresa=i.cod_empresa
          AND v.guid_solicitacao=i.guid_item AND COALESCE(v.cancelado,0)=0
        GROUP BY h.codigo,a.guid_linha,h.data,h.fornecedor,h.status,
                 a.dt_prevista_entrega,h.dt_prevista_entrega,a.qtde,a.total,h.cancelado
        UNION ALL
        SELECT h.codigo,a.aut_::text,h.data::date,h.fornecedor,h.status,
               COALESCE(a.dt_prevista_entrega,h.dt_prevista_entrega)::date,
               a.qtde,a.qtde_entregue,a.qtde,a.vl_total,
               COALESCE(h.cancelado,0) <> 0 OR COALESCE(a.cancelado,0) <> 0
        FROM public.tord_serv a
        JOIN public.tord_com h ON h.cod_empresa=a.cod_empresa AND h.codigo=a.cod_ordem_compra
        WHERE i.tipo='SERVICO' AND a.cod_empresa=i.cod_empresa
          AND a.cod_solicitacao=i.cod_solicitacao AND a.cod_sol_serv_codigo=i.item
    ) x
) o ON true
ORDER BY s.os_manutencao,s.cod_empresa,s.cod_solicitacao,i.tipo,i.item;
