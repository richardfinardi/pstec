-- PCM: cadastro de maquinas replicado entre empresas.
-- Empresa 1 como origem unica. Somente maquinas ativas.
SELECT
    cod_empresa::text AS cps_empresa,
    codigo::text AS cps_codigo,
    nome,
    ano_fabricacao,
    tipo_maquina,
    dt_compra::date AS dt_compra,
    true AS ativo
FROM public.tmaquina
WHERE cod_empresa = 1
  AND COALESCE(inativo,0) = 0
ORDER BY nome,codigo;
