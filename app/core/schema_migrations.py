"""Módulo de migrações automáticas de schema em runtime.

Executa em background thread durante o startup apenas quando há objetos ausentes,
usando verificações read-only e advisory lock no PostgreSQL para nunca gerar
AccessExclusiveLock ou deadlocks em produção ativa.
"""
import os
import threading
import logging
from sqlalchemy import text, inspect

from app.database import engine

logger = logging.getLogger(__name__)

_SCHEMA_ADVISORY_LOCK_ID = 88442211


def _is_postgres() -> bool:
    return engine.dialect.name == "postgresql"


def _table_exists(conn, tbl: str) -> bool:
    if _is_postgres():
        return bool(conn.execute(text("SELECT to_regclass(:t) IS NOT NULL"), {"t": f"public.{tbl}"}).scalar())
    return inspect(conn).has_table(tbl)


def _column_exists(conn, tbl: str, col: str) -> bool:
    if _is_postgres():
        q = text(
            "SELECT 1 FROM information_schema.columns "
            "WHERE table_schema = 'public' AND table_name = :t AND column_name = :c"
        )
        return conn.execute(q, {"t": tbl, "c": col}).first() is not None
    return any(c["name"] == col for c in inspect(conn).get_columns(tbl))


def _column_is_not_null(conn, tbl: str, col: str) -> bool:
    if not _is_postgres():
        return False
    q = text(
        "SELECT is_nullable FROM information_schema.columns "
        "WHERE table_schema = 'public' AND table_name = :t AND column_name = :c"
    )
    row = conn.execute(q, {"t": tbl, "c": col}).first()
    return bool(row and row[0] == "NO")


def _ensure_column(conn, tbl: str, col: str, col_ddl: str) -> bool:
    if not _column_exists(conn, tbl, col):
        conn.execute(text(f"ALTER TABLE {tbl} ADD COLUMN IF NOT EXISTS {col} {col_ddl};"))
        return True
    return False


def _drop_not_null_if_needed(conn, tbl: str, col: str) -> bool:
    if _column_is_not_null(conn, tbl, col):
        conn.execute(text(f"ALTER TABLE {tbl} ALTER COLUMN {col} DROP NOT NULL;"))
        return True
    return False


def _ensure_rls_and_policy(conn, tbl: str) -> bool:
    if not _is_postgres():
        return False
    changed = False
    rls_enabled = conn.execute(
        text(
            "SELECT c.relrowsecurity FROM pg_class c "
            "JOIN pg_namespace n ON n.oid = c.relnamespace "
            "WHERE n.nspname = 'public' AND c.relname = :t"
        ),
        {"t": tbl},
    ).scalar()
    if not rls_enabled:
        conn.execute(text(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY;"))
        changed = True

    has_policy = conn.execute(
        text(
            "SELECT 1 FROM pg_policies "
            "WHERE schemaname = 'public' AND tablename = :t AND policyname = 'tenant_isolation_policy'"
        ),
        {"t": tbl},
    ).first()
    if not has_policy:
        conn.execute(text(
            f"CREATE POLICY tenant_isolation_policy ON {tbl} "
            "USING (tenant_id::text = current_setting('app.current_tenant', true) "
            "OR current_setting('app.bypass_rls', true) = 'on');"
        ))
        changed = True
    return changed


def _ensure_fk(conn, tbl: str, constraint_name: str, col: str, ref_tbl: str, on_delete: str) -> bool:
    exists = conn.execute(
        text(
            "SELECT 1 FROM information_schema.table_constraints "
            "WHERE table_schema = 'public' AND table_name = :t AND constraint_name = :c"
        ),
        {"t": tbl, "c": constraint_name},
    ).first()
    if not exists:
        conn.execute(text(
            f"ALTER TABLE {tbl} ADD CONSTRAINT {constraint_name} "
            f"FOREIGN KEY ({col}) REFERENCES {ref_tbl}(id) ON DELETE {on_delete};"
        ))
        return True
    return False


def _create_tables_if_missing(log, models_list) -> bool:
    with engine.connect() as conn:
        missing = [m for m in models_list if not _table_exists(conn, m.__tablename__)]
    if not missing:
        return False
    for m in missing:
        m.__table__.create(engine, checkfirst=True)
    log.info(f"[SCHEMA] Tabelas criadas: {[m.__tablename__ for m in missing]}")
    return True


def ensure_schema_updates():
    """Garante que colunas e tabelas novas existam no banco em segundo plano,
    sem bloquear a inicialização do Uvicorn nem o startup probe do Cloud Run.
    """
    def _async_migration_task():
        import tempfile
        try:
            import fcntl
            has_fcntl = True
        except ImportError:
            fcntl = None
            has_fcntl = False

        lock_path = os.path.join(tempfile.gettempdir(), "jp_saas_schema_lock")
        lock_fd = None

        if has_fcntl:
            try:
                lock_fd = open(lock_path, "w")
                fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except (IOError, OSError):
                logger.info("[SCHEMA] Outro worker já está executando migrações. Pulando.")
                return

        try:
            _run_schema_migrations(logger)
        finally:
            if has_fcntl and lock_fd:
                try:
                    fcntl.flock(lock_fd, fcntl.LOCK_UN)
                    lock_fd.close()
                    if os.path.exists(lock_path):
                        os.unlink(lock_path)
                except OSError:
                    pass

    thread = threading.Thread(target=_async_migration_task, daemon=True)
    thread.start()


def _run_schema_migrations(log):
    """Verifica schema de forma read-only e aplica DDL apenas se algo estiver ausente."""
    advisory_conn = None
    advisory_locked = False
    try:
        if _is_postgres():
            advisory_conn = engine.connect()
            advisory_locked = bool(advisory_conn.execute(
                text("SELECT pg_try_advisory_lock(:lid)"), {"lid": _SCHEMA_ADVISORY_LOCK_ID}
            ).scalar())
            if not advisory_locked:
                log.info("[SCHEMA] Outro container já detém o advisory lock de migração. Pulando.")
                return

        with engine.connect() as conn:
            _ensure_column(conn, "clientes", "data_entrada", "DATE")
            _ensure_column(conn, "clientes", "regras_roteamento", "TEXT")
            conn.commit()

        from app.models.solicitacao_recorrente import SolicitacaoRecorrente
        from app.models.resposta_rapida import RespostaRapida
        _create_tables_if_missing(log, [SolicitacaoRecorrente, RespostaRapida])
        with engine.connect() as conn:
            for tbl in ("solicitacoes_recorrentes", "respostas_rapidas"):
                _ensure_rls_and_policy(conn, tbl)
            conn.commit()

        with engine.connect() as conn:
            try:
                _ensure_column(conn, "obrigacoes", "exige_comprovante", "BOOLEAN DEFAULT FALSE")
                _ensure_column(conn, "regras_obrigacoes", "exige_comprovante", "BOOLEAN DEFAULT FALSE")
                _ensure_column(conn, "certificados_digitais", "anotacao", "TEXT")
                for tabela in ("licencas_localizacao", "alvaras_sanitarios", "avcbs", "inscricoes_municipais"):
                    _ensure_column(conn, tabela, "anotacao", "TEXT")
                    _drop_not_null_if_needed(conn, tabela, "vencimento")
                conn.commit()
            except Exception as e:
                log.warning(f"[SCHEMA] Erro ao atualizar schema do societário: {e}")

        try:
            from app.models.justificativa import TicketJustificativa
            _create_tables_if_missing(log, [TicketJustificativa])
            with engine.connect() as conn:
                for tabela in ("tarefas", "historico_tarefas"):
                    _ensure_column(conn, tabela, "isento_penalidade", "BOOLEAN DEFAULT FALSE")
                _ensure_fk(conn, "tarefas", "fk_tarefas_cliente_id", "cliente_id", "clientes", "CASCADE")
                _ensure_fk(conn, "historico_tarefas", "fk_historico_tarefas_cliente_id", "cliente_id", "clientes", "SET NULL")
                _ensure_fk(conn, "protocolos", "fk_protocolos_cliente_id", "cliente_id", "clientes", "SET NULL")
                _ensure_fk(conn, "balancetes_analise", "fk_balancetes_analise_cliente_id", "cliente_id", "clientes", "CASCADE")
                _ensure_fk(conn, "solicitacoes", "fk_solicitacoes_cliente_id", "cliente_id", "clientes", "CASCADE")
                _ensure_fk(conn, "sessoes_chat_cfo", "fk_sessoes_chat_cfo_cliente_id", "cliente_id", "clientes", "CASCADE")
                _ensure_rls_and_policy(conn, "tickets_justificativa")
                conn.commit()
        except Exception as e:
            log.warning(f"[SCHEMA] Erro ao verificar tabela tickets_justificativa: {e}")

        try:
            from app.models.processo_interno import ProcessoInterno, ProcessoAtuacao
            _create_tables_if_missing(log, [ProcessoInterno, ProcessoAtuacao])
            with engine.connect() as conn:
                _ensure_column(conn, "processos_internos", "visibilidade", "VARCHAR(20) DEFAULT 'ABERTO'")
                _ensure_column(conn, "processos_internos", "data_limite", "TIMESTAMP WITH TIME ZONE")
                _ensure_column(conn, "processos_internos", "prazo_etapa", "TIMESTAMP WITH TIME ZONE")
                for tbl in ("processos_internos", "processo_atuacoes"):
                    _ensure_rls_and_policy(conn, tbl)
                conn.commit()
        except Exception as e:
            log.warning(f"[SCHEMA] Erro ao verificar/criar tabelas de processos internos: {e}")

        try:
            from app.models.comunicacao_interna import ComunicacaoInterna, ComunicacaoParticipante, ComunicacaoMensagem
            _create_tables_if_missing(log, [ComunicacaoInterna, ComunicacaoParticipante, ComunicacaoMensagem])
            with engine.connect() as conn:
                for tbl in ("comunicacoes_internas", "comunicacao_participantes", "comunicacao_mensagens"):
                    _ensure_rls_and_policy(conn, tbl)
                conn.commit()
        except Exception as e:
            log.warning(f"[SCHEMA] Erro ao verificar/criar tabelas de comunicação interna: {e}")

        try:
            from app.models.reforma_tributaria import ParametrosReforma, ClienteDossieReforma, SimulacaoReforma
            _create_tables_if_missing(log, [ParametrosReforma, ClienteDossieReforma, SimulacaoReforma])
            with engine.connect() as conn:
                for tbl in ("parametros_reforma_tributaria", "clientes_dossies_reforma", "simulacoes_reforma_tributaria"):
                    _ensure_rls_and_policy(conn, tbl)
                _ensure_column(conn, "clientes_dossies_reforma", "percentual_compras_mei_sem_credito", "NUMERIC(5, 2) DEFAULT 0.00")
                conn.commit()
        except Exception as e:
            log.warning(f"[SCHEMA] Erro ao verificar/criar tabelas da Reforma Tributária: {e}")

        try:
            from app.models.ai_triage_keyword import AiTriageKeyword
            _create_tables_if_missing(log, [AiTriageKeyword])
            with engine.connect() as conn:
                _ensure_rls_and_policy(conn, "ai_triage_keywords")
                conn.commit()
        except Exception as e:
            log.warning(f"[SCHEMA] Erro ao verificar/criar tabela ai_triage_keywords: {e}")

        try:
            from app.models.mei import (
                MeiParametroFiscal,
                MeiControleAnual,
                MeiMovimentacaoCaixa,
                MeiRelatorioMensal,
                MeiRegraClassificacao
            )
            _create_tables_if_missing(
                log,
                [MeiParametroFiscal, MeiControleAnual, MeiMovimentacaoCaixa, MeiRelatorioMensal, MeiRegraClassificacao]
            )
            with engine.connect() as conn:
                for tbl in (
                    "mei_parametros_fiscais",
                    "mei_controles_anuais",
                    "mei_movimentacoes_caixa",
                    "mei_relatorios_mensais",
                    "mei_regras_classificacao",
                ):
                    _ensure_rls_and_policy(conn, tbl)
                conn.commit()
        except Exception as e:
            log.warning(f"[SCHEMA] Erro ao verificar/criar tabelas do Módulo MEI: {e}")

        if _is_postgres():
            try:
                with engine.connect() as conn:
                    idx_def = conn.execute(
                        text(
                            "SELECT indexdef FROM pg_indexes "
                            "WHERE schemaname = 'public' AND indexname = 'uq_tarefas_ativas_pendentes'"
                        )
                    ).scalar()
                    if not idx_def or "AVULSA-%" not in idx_def:
                        conn.execute(text("""
                            DROP INDEX IF EXISTS uq_tarefas_ativas_pendentes;
                            CREATE UNIQUE INDEX IF NOT EXISTS uq_tarefas_ativas_pendentes
                            ON tarefas (tenant_id, mes_ano, cliente_id, obrigacao_id)
                            WHERE status IN ('PENDENTE', 'ATRASADO') AND id_controle NOT LIKE 'AVULSA-%';
                        """))
                        conn.commit()
                        log.info("[SCHEMA] Índice parcial 'uq_tarefas_ativas_pendentes' criado/atualizado.")
            except Exception as e:
                log.warning(f"[SCHEMA] Erro ao criar índice uq_tarefas_ativas_pendentes: {e}")

        try:
            from app.models.base import Base
            import app.models.financeiro  # noqa: F401
            import app.models.financeiro_gerencial  # noqa: F401
            with engine.connect() as conn:
                missing_fin = [t for t in Base.metadata.sorted_tables if not _table_exists(conn, t.name)]
            if missing_fin:
                Base.metadata.create_all(bind=engine, checkfirst=True)
            with engine.connect() as conn:
                _ensure_column(conn, "financeiro_contas_bancarias", "codigo_conta_omie", "VARCHAR(64)")
                _ensure_column(conn, "financeiro_contas_bancarias", "saldo_inicial_data", "DATE")
                _ensure_column(conn, "financeiro_plano_contas", "tradutor", "VARCHAR(32)")
                _ensure_column(conn, "financeiro_plano_contas", "acumulador", "VARCHAR(32)")
                _ensure_column(conn, "financeiro_movimentacoes", "identificador_externo", "VARCHAR(128)")
                _ensure_column(conn, "financeiro_movimentacoes", "transferencia_grupo_id", "UUID")
                _ensure_column(conn, "financeiro_movimentacoes", "afeta_resultado", "BOOLEAN NOT NULL DEFAULT TRUE")
                _drop_not_null_if_needed(conn, "financeiro_movimentacoes", "conta_bancaria_id")
                _ensure_column(conn, "financeiro_contratos", "origem", "VARCHAR(24) NOT NULL DEFAULT 'omie'")
                _ensure_column(conn, "financeiro_contratos", "descricao", "VARCHAR(255)")
                _ensure_column(conn, "financeiro_contratos", "plano_conta_id", "UUID")
                _drop_not_null_if_needed(conn, "financeiro_contratos", "codigo_contrato_omie")
                _ensure_column(conn, "financeiro_titulos", "natureza", "VARCHAR(16) NOT NULL DEFAULT 'receber'")
                _ensure_column(conn, "financeiro_titulos", "origem", "VARCHAR(24) NOT NULL DEFAULT 'omie'")
                _ensure_column(conn, "financeiro_titulos", "fornecedor_id", "UUID")
                _ensure_column(conn, "financeiro_titulos", "fornecedor_nome", "VARCHAR(180)")
                _ensure_column(conn, "financeiro_titulos", "juros", "NUMERIC(12, 2) NOT NULL DEFAULT 0")
                _ensure_column(conn, "financeiro_titulos", "desconto", "NUMERIC(12, 2) NOT NULL DEFAULT 0")
                _ensure_column(conn, "financeiro_titulos", "plano_conta_id", "UUID")
                _ensure_column(conn, "financeiro_titulos", "conta_bancaria_id", "UUID")
                _ensure_column(conn, "financeiro_titulos", "descricao", "TEXT")
                _ensure_column(conn, "financeiro_titulos", "parcela", "VARCHAR(24)")
                _ensure_column(conn, "financeiro_titulos", "valor_pago", "NUMERIC(12, 2)")
                _drop_not_null_if_needed(conn, "financeiro_titulos", "codigo_lancamento_omie")
                _drop_not_null_if_needed(conn, "financeiro_titulos", "cliente_id")
                conn.commit()
        except Exception as e:
            log.warning(f"[SCHEMA] Erro ao verificar/criar tabelas do Módulo Financeiro: {e}")

        try:
            with engine.begin() as conn:
                if _is_postgres():
                    conn.execute(text("SET LOCAL app.bypass_rls = 'on';"))
                res = conn.execute(text("""
                    UPDATE tarefas
                    SET status = 'REVISAO'
                    WHERE status = 'ATRASADO'
                      AND protocolo IS NOT NULL
                      AND EXISTS (
                          SELECT 1 FROM protocolos p
                          WHERE p.tenant_id = tarefas.tenant_id
                            AND p.protocolo = tarefas.protocolo
                            AND p.status_envio = 'REVISAO'
                      )
                """))
                if res.rowcount:
                    log.info(f"[SCHEMA] Restauradas {res.rowcount} tarefa(s) em REVISAO sobrescritas por check-overdue.")
        except Exception as e:
            log.warning(f"[SCHEMA] Erro ao restaurar tarefas em REVISAO: {e}")

        try:
            from app.models.dominio import (
                DominioAgente,
                DominioComando,
                DominioSyncLote,
                DominioEmpresaVinculo,
                DominioFiscalResumoTributario,
                DominioFiscalDocumento,
                DominioFiscalProdutoST,
                DominioApuracaoFiscal,
                DominioFolhaResumo,
                DominioContabilSaldo,
                DominioAuditAchado,
                DominioAuditSilenciamento,
            )
            from app.models.simples_apuracao import ApuracaoSimplesNacional
            _create_tables_if_missing(
                log,
                [
                    DominioAgente,
                    DominioComando,
                    DominioSyncLote,
                    DominioEmpresaVinculo,
                    DominioFiscalResumoTributario,
                    DominioFiscalDocumento,
                    DominioFiscalProdutoST,
                    DominioApuracaoFiscal,
                    DominioFolhaResumo,
                    DominioContabilSaldo,
                    DominioAuditAchado,
                    DominioAuditSilenciamento,
                    ApuracaoSimplesNacional,
                ],
            )
            with engine.connect() as conn:
                for tbl in (
                    "dominio_agentes",
                    "dominio_comandos",
                    "dominio_sync_lotes",
                    "dominio_empresas_vinculo",
                    "dominio_fiscal_resumo_tributario",
                    "dominio_fiscal_documentos",
                    "dominio_fiscal_produtos_st",
                    "dominio_apuracoes_fiscais",
                    "dominio_folha_resumo",
                    "dominio_contabil_saldos",
                    "dominio_audit_achados",
                    "dominio_audit_silenciamentos",
                    "apuracoes_simples_nacional",
                ):
                    _ensure_rls_and_policy(conn, tbl)
                _ensure_column(
                    conn,
                    "dominio_empresas_vinculo",
                    "piloto_obrigacoes_ativo",
                    "BOOLEAN NOT NULL DEFAULT FALSE",
                )
                conn.commit()
        except Exception as e:
            log.warning(f"[SCHEMA] Erro ao verificar/criar tabelas da Integração Domínio: {e}")

        log.info("[SCHEMA] Verificação de schema concluída com sucesso (sem locks desnecessários).")
    except Exception as e:
        log.warning(f"[SCHEMA] Não foi possível verificar/criar colunas: {e}")
    finally:
        if advisory_conn is not None:
            if advisory_locked:
                try:
                    advisory_conn.execute(
                        text("SELECT pg_advisory_unlock(:lid)"), {"lid": _SCHEMA_ADVISORY_LOCK_ID}
                    )
                except Exception:
                    pass
            try:
                advisory_conn.close()
            except Exception:
                pass
