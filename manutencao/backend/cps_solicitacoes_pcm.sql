-- Solicitacoes CPS vinculadas ao PCM. Somente SELECT.
-- O campo adicional e double precision; nao arredondar valores fracionarios.
-- Retornar canceladas para preservar o acompanhamento e o historico.
SELECT
    s.cod_empresa,
    s.codigo AS cod_solicitacao,
    s.u_os_manutencao::bigint AS os_manutencao,
    s.solicitante,
    s.dt_solicitacao::date AS dt_solicitacao,
    s.dt_necessidade::date AS dt_necessidade,
    s.cod_status,
    s.status,
    COALESCE(s.cancelado,0) <> 0 AS cancelado
FROM public.tsol_mat s
WHERE s.u_os_manutencao > 0
  AND s.u_os_manutencao <= 9007199254740991
  AND s.u_os_manutencao = trunc(s.u_os_manutencao)
ORDER BY s.u_os_manutencao,s.cod_empresa,s.codigo;
