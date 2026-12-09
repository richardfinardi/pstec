-- Executar no CPS. Somente leitura.
-- Identificar campos de itens e vinculos sem depender de TOS.
SELECT table_name,column_name,data_type
FROM information_schema.columns
WHERE table_schema='public'
  AND lower(table_name) IN (
    'tsol_max','tsol_aux_serv','tord_aux_os','tord_serv',
    'tcot_aux_os','tcot_ser','tcotacao'
  )
ORDER BY table_name,ordinal_position;
