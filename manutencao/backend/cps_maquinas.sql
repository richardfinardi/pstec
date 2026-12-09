-- Fonte somente leitura para sincronizacao no PCM.
-- Manter a chave composta mesmo sem exibir empresa na interface.
-- Incluir inativas para atualizar o status sem perder historico.
SELECT
    cod_empresa::text AS cps_empresa,
    codigo::text AS cps_codigo,
    nome,
    ano_fabricacao,
    tipo_maquina,
    dt_compra::date AS dt_compra,
    COALESCE(inativo,0) = 0 AS ativo
FROM public.tmaquina
ORDER BY nome,cod_empresa,codigo;
