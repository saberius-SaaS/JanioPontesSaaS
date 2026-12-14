-- ============================================================================
-- Hardening Read-Only para o usuário INTEGRA_SAAS no Sybase SQL Anywhere 17
-- Banco: contabil | Servidor: dmcontabil (192.168.0.3:2638)
-- Objetivo: Garantir que o usuário possua APENAS SELECT nas tabelas/views
--           estritamente usadas pelo catálogo Q01-Q08, sem herdar permissões
--           de INSERT/UPDATE/DELETE da role _somenteconsulta.
-- ============================================================================

-- 1) AUDITORIA PREVIA: Listar permissões de escrita atuais (diretas ou herdadas)
SELECT u.user_name,
       t.table_name,
       p.insertauth,
       p.updateauth,
       p.deleteauth,
       p.alterauth
FROM SYS.SYSTABLEPERM p
JOIN SYS.SYSUSER u ON u.user_id = p.grantee
JOIN SYS.SYSTAB t ON t.table_id = p.stable_id
WHERE u.user_name IN ('INTEGRA_SAAS', '_somenteconsulta')
  AND (p.insertauth <> 'N' OR p.updateauth <> 'N' OR p.deleteauth <> 'N' OR p.alterauth <> 'N')
ORDER BY u.user_name, t.table_name;

-- 2) BLINDAGEM RECOMENDADA (Executar como DBA no Sybase Central / dbisql):
--    Remove a role _somenteconsulta de INTEGRA_SAAS e concede SELECT explícito
--    somente nos objetos necessários ao JP Domínio Sync Agent.
--    (Descomente o bloco abaixo após validar a lista acima.)

/*
REVOKE ROLE _somenteconsulta FROM INTEGRA_SAAS;

GRANT SELECT ON bethadba.audados TO INTEGRA_SAAS;
GRANT SELECT ON bethadba.geempre TO INTEGRA_SAAS;
GRANT SELECT ON bethadba.EFPARAMETRO_VIGENCIA TO INTEGRA_SAAS;
GRANT SELECT ON bethadba.FOVIGENCIA_REGIME TO INTEGRA_SAAS;
GRANT SELECT ON bethadba.efentradas TO INTEGRA_SAAS;
GRANT SELECT ON bethadba.efsaidas TO INTEGRA_SAAS;
GRANT SELECT ON bethadba.efservicos TO INTEGRA_SAAS;
GRANT SELECT ON bethadba.efmvspro TO INTEGRA_SAAS;
GRANT SELECT ON bethadba.efprodutos TO INTEGRA_SAAS;
GRANT SELECT ON bethadba.EFVIMPOSTOS_A_PAGAR TO INTEGRA_SAAS;
GRANT SELECT ON bethadba.ctcontas TO INTEGRA_SAAS;
GRANT SELECT ON bethadba.ctlancto TO INTEGRA_SAAS;
GRANT SELECT ON bethadba.fomovtoserv TO INTEGRA_SAAS;
*/
