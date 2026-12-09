-- Executar no banco CPS. Somente leitura.
-- Confirma versao do PostgreSQL e os campos reais para construir a integracao.
SELECT current_database() AS banco, current_setting('server_version') AS versao;
SELECT table_schema,table_name,ordinal_position,column_name,data_type
FROM information_schema.columns
WHERE lower(table_name) IN ('tmaquina','tsol_mat','tsol_aux','tord_com','tord_aux')
ORDER BY table_schema,table_name,ordinal_position;
