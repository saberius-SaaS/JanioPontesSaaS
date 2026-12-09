"""Módulo de migrações automáticas de schema em runtime.

Executa em background thread durante o startup para garantir a existência
de novas tabelas, colunas, RLS e índices parciais sem travar a inicialização do SaaS.
"""
import os
import threading
import logging
from app.database import engine
from sqlalchemy import text, inspect

logger = logging.getLogger(__name__)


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

    # Executa a verificação de schema em thread separada para inicialização instantânea
    thread = threading.Thread(target=_async_migration_task, daemon=True)
    thread.start()


def _run_schema_migrations(log):
    """Executa todas as migrações de schema em uma única transação."""
    try:
        insp = inspect(engine)
        colunas = [c["name"] for c in insp.get_columns("clientes")]
        if "data_entrada" not in colunas:
            with engine.connect() as conn:
                conn.execute(text("ALTER TABLE clientes ADD COLUMN data_entrada DATE"))
                conn.commit()
                log.info("[SCHEMA] Coluna 'data_entrada' adicionada à tabela 'clientes'.")

        # Criar tabela de solicitações recorrentes caso não exista
        try:
            from app.models.solicitacao_recorrente import SolicitacaoRecorrente
            SolicitacaoRecorrente.__table__.create(engine, checkfirst=True)
            with engine.connect() as conn:
                conn.execute(text("ALTER TABLE solicitacoes_recorrentes ENABLE ROW LEVEL SECURITY;"))
                conn.execute(text("""
                DO $$
                BEGIN
                    IF NOT EXISTS (
                        SELECT 1 FROM pg_policies WHERE tablename = 'solicitacoes_recorrentes' AND policyname = 'tenant_isolation_policy'
                    ) THEN
                        CREATE POLICY tenant_isolation_policy ON solicitacoes_recorrentes 
                        USING (tenant_id::text = current_setting('app.current_tenant', true) OR current_setting('app.bypass_rls', true) = 'on');
                    END IF;
                END
                $$;
                """))
                conn.commit()
            log.info("[SCHEMA] Tabela 'solicitacoes_recorrentes' e RLS verificados/criados.")
        except Exception as e:
            log.warning(f"[SCHEMA] Erro ao criar tabela solicitacoes_recorrentes: {e}")

        # Criar tabela de respostas rápidas caso não exista
        try:
            from app.models.resposta_rapida import RespostaRapida
            RespostaRapida.__table__.create(engine, checkfirst=True)
            with engine.connect() as conn:
                conn.execute(text("ALTER TABLE respostas_rapidas ENABLE ROW LEVEL SECURITY;"))
                conn.execute(text("""
                DO $$
                BEGIN
                    IF NOT EXISTS (
                        SELECT 1 FROM pg_policies WHERE tablename = 'respostas_rapidas' AND policyname = 'tenant_isolation_policy'
                    ) THEN
                        CREATE POLICY tenant_isolation_policy ON respostas_rapidas 
                        USING (tenant_id::text = current_setting('app.current_tenant', true) OR current_setting('app.bypass_rls', true) = 'on');
                    END IF;
                END
                $$;
                """))
                conn.commit()
            log.info("[SCHEMA] Tabela 'respostas_rapidas' e RLS verificados/criados.")
        except Exception as e:
            log.warning(f"[SCHEMA] Erro ao criar tabela respostas_rapidas: {e}")

        if "regras_roteamento" not in colunas:
            with engine.connect() as conn:
                conn.execute(text("ALTER TABLE clientes ADD COLUMN regras_roteamento TEXT"))
                conn.commit()
                log.info("[SCHEMA] Coluna 'regras_roteamento' adicionada à tabela 'clientes'.")

        # Migrações manuais para Controle Societário e Obrigações
        with engine.connect() as conn:
            try:
                conn.execute(text("ALTER TABLE obrigacoes ADD COLUMN IF NOT EXISTS exige_comprovante BOOLEAN DEFAULT FALSE;"))
                conn.execute(text("ALTER TABLE regras_obrigacoes ADD COLUMN IF NOT EXISTS exige_comprovante BOOLEAN DEFAULT FALSE;"))
                conn.execute(text("ALTER TABLE certificados_digitais ADD COLUMN IF NOT EXISTS anotacao TEXT;"))

                # Para cada tabela nova do societario
                for tabela in ["licencas_localizacao", "alvaras_sanitarios", "avcbs", "inscricoes_municipais"]:
                    conn.execute(text(f"ALTER TABLE {tabela} ADD COLUMN IF NOT EXISTS anotacao TEXT;"))
                    conn.execute(text(f"ALTER TABLE {tabela} ALTER COLUMN vencimento DROP NOT NULL;"))

                conn.commit()
                log.info("[SCHEMA] Atualizações no Controle Societário aplicadas com sucesso.")
            except Exception as e:
                log.warning(f"[SCHEMA] Erro ao atualizar schema do societário: {e}")

        # Migração: Tabela tickets_justificativa e colunas isento_penalidade
        try:
            from app.models.justificativa import TicketJustificativa
            TicketJustificativa.__table__.create(engine, checkfirst=True)
            with engine.connect() as conn:
                # Adicionar colunas isento_penalidade se não existirem
                for tabela in ["tarefas", "historico_tarefas"]:
                    conn.execute(text(f"ALTER TABLE {tabela} ADD COLUMN IF NOT EXISTS isento_penalidade BOOLEAN DEFAULT FALSE;"))

                # Restaurar foreign keys que podem ter sido removidas pela migração defeituosa
                conn.execute(text("""
                DO $$
                BEGIN
                    -- tarefas.cliente_id
                    IF NOT EXISTS (SELECT 1 FROM information_schema.table_constraints WHERE constraint_name = 'fk_tarefas_cliente_id' AND table_name = 'tarefas') THEN
                        ALTER TABLE tarefas ADD CONSTRAINT fk_tarefas_cliente_id FOREIGN KEY (cliente_id) REFERENCES clientes(id) ON DELETE CASCADE;
                    END IF;
                    -- historico_tarefas.cliente_id
                    IF NOT EXISTS (SELECT 1 FROM information_schema.table_constraints WHERE constraint_name = 'fk_historico_tarefas_cliente_id' AND table_name = 'historico_tarefas') THEN
                        ALTER TABLE historico_tarefas ADD CONSTRAINT fk_historico_tarefas_cliente_id FOREIGN KEY (cliente_id) REFERENCES clientes(id) ON DELETE SET NULL;
                    END IF;
                    -- protocolos.cliente_id
                    IF NOT EXISTS (SELECT 1 FROM information_schema.table_constraints WHERE constraint_name = 'fk_protocolos_cliente_id' AND table_name = 'protocolos') THEN
                        ALTER TABLE protocolos ADD CONSTRAINT fk_protocolos_cliente_id FOREIGN KEY (cliente_id) REFERENCES clientes(id) ON DELETE SET NULL;
                    END IF;
                    -- balancetes_analise.cliente_id
                    IF NOT EXISTS (SELECT 1 FROM information_schema.table_constraints WHERE constraint_name = 'fk_balancetes_analise_cliente_id' AND table_name = 'balancetes_analise') THEN
                        ALTER TABLE balancetes_analise ADD CONSTRAINT fk_balancetes_analise_cliente_id FOREIGN KEY (cliente_id) REFERENCES clientes(id) ON DELETE CASCADE;
                    END IF;
                    -- solicitacoes.cliente_id
                    IF NOT EXISTS (SELECT 1 FROM information_schema.table_constraints WHERE constraint_name = 'fk_solicitacoes_cliente_id' AND table_name = 'solicitacoes') THEN
                        ALTER TABLE solicitacoes ADD CONSTRAINT fk_solicitacoes_cliente_id FOREIGN KEY (cliente_id) REFERENCES clientes(id) ON DELETE CASCADE;
                    END IF;
                    -- sessoes_chat_cfo.cliente_id
                    IF NOT EXISTS (SELECT 1 FROM information_schema.table_constraints WHERE constraint_name = 'fk_sessoes_chat_cfo_cliente_id' AND table_name = 'sessoes_chat_cfo') THEN
                        ALTER TABLE sessoes_chat_cfo ADD CONSTRAINT fk_sessoes_chat_cfo_cliente_id FOREIGN KEY (cliente_id) REFERENCES clientes(id) ON DELETE CASCADE;
                    END IF;
                END
                $$;
                """))

                # RLS para tickets_justificativa
                conn.execute(text("ALTER TABLE tickets_justificativa ENABLE ROW LEVEL SECURITY;"))
                conn.execute(text("""
                DO $$
                BEGIN
                    IF NOT EXISTS (
                        SELECT 1 FROM pg_policies WHERE tablename = 'tickets_justificativa' AND policyname = 'tenant_isolation_policy'
                    ) THEN
                        CREATE POLICY tenant_isolation_policy ON tickets_justificativa
                        USING (tenant_id::text = current_setting('app.current_tenant', true) OR current_setting('app.bypass_rls', true) = 'on');
                    END IF;
                END
                $$;
                """))
                conn.commit()
            log.info("[SCHEMA] Tabela 'tickets_justificativa', colunas 'isento_penalidade' e RLS verificados/criados.")
        except Exception as e:
            log.warning(f"[SCHEMA] Erro ao criar tabela tickets_justificativa: {e}")

        # Migração: Tabelas de Processos Internos
        try:
            from app.models.processo_interno import ProcessoInterno, ProcessoAtuacao
            ProcessoInterno.__table__.create(engine, checkfirst=True)
            ProcessoAtuacao.__table__.create(engine, checkfirst=True)
            with engine.connect() as conn:
                # Adicionar colunas se a tabela já existia sem elas
                conn.execute(text("ALTER TABLE processos_internos ADD COLUMN IF NOT EXISTS visibilidade VARCHAR(20) DEFAULT 'ABERTO';"))
                conn.execute(text("ALTER TABLE processos_internos ADD COLUMN IF NOT EXISTS data_limite TIMESTAMP WITH TIME ZONE;"))
                conn.execute(text("ALTER TABLE processos_internos ADD COLUMN IF NOT EXISTS prazo_etapa TIMESTAMP WITH TIME ZONE;"))
                for tbl in ["processos_internos", "processo_atuacoes"]:
                    conn.execute(text(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY;"))
                    conn.execute(text(f"""
                    DO $$
                    BEGIN
                        IF NOT EXISTS (
                            SELECT 1 FROM pg_policies WHERE tablename = '{tbl}' AND policyname = 'tenant_isolation_policy'
                        ) THEN
                            CREATE POLICY tenant_isolation_policy ON {tbl}
                            USING (tenant_id::text = current_setting('app.current_tenant', true) OR current_setting('app.bypass_rls', true) = 'on');
                        END IF;
                    END
                    $$;
                    """))
                conn.commit()
            log.info("[SCHEMA] Tabelas 'processos_internos' e 'processo_atuacoes' com RLS verificados/criados.")
        except Exception as e:
            log.warning(f"[SCHEMA] Erro ao verificar/criar tabelas de processos internos: {e}")

        # Migração: Tabelas de Comunicação Interna (Threads)
        try:
            from app.models.comunicacao_interna import ComunicacaoInterna, ComunicacaoParticipante, ComunicacaoMensagem
            ComunicacaoInterna.__table__.create(engine, checkfirst=True)
            ComunicacaoParticipante.__table__.create(engine, checkfirst=True)
            ComunicacaoMensagem.__table__.create(engine, checkfirst=True)
            with engine.connect() as conn:
                for tbl in ["comunicacoes_internas", "comunicacao_participantes", "comunicacao_mensagens"]:
                    conn.execute(text(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY;"))
                    conn.execute(text(f"""
                    DO $$
                    BEGIN
                        IF NOT EXISTS (
                            SELECT 1 FROM pg_policies WHERE tablename = '{tbl}' AND policyname = 'tenant_isolation_policy'
                        ) THEN
                            CREATE POLICY tenant_isolation_policy ON {tbl}
                            USING (tenant_id::text = current_setting('app.current_tenant', true) OR current_setting('app.bypass_rls', true) = 'on');
                        END IF;
                    END
                    $$;
                    """))
                conn.commit()
            log.info("[SCHEMA] Tabelas de comunicação interna e RLS verificados/criados com sucesso.")
        except Exception as e:
            log.warning(f"[SCHEMA] Erro ao verificar/criar tabelas de comunicação interna: {e}")

        # Migração: Tabelas da Reforma Tributária (Parametros, Dossie, Simulacoes)
        try:
            from app.models.reforma_tributaria import ParametrosReforma, ClienteDossieReforma, SimulacaoReforma
            ParametrosReforma.__table__.create(engine, checkfirst=True)
            ClienteDossieReforma.__table__.create(engine, checkfirst=True)
            SimulacaoReforma.__table__.create(engine, checkfirst=True)
            with engine.connect() as conn:
                for tbl in ["parametros_reforma_tributaria", "clientes_dossies_reforma", "simulacoes_reforma_tributaria"]:
                    conn.execute(text(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY;"))
                    conn.execute(text(f"""
                    DO $$
                    BEGIN
                        IF NOT EXISTS (
                            SELECT 1 FROM pg_policies WHERE tablename = '{tbl}' AND policyname = 'tenant_isolation_policy'
                        ) THEN
                            CREATE POLICY tenant_isolation_policy ON {tbl}
                            USING (tenant_id::text = current_setting('app.current_tenant', true) OR current_setting('app.bypass_rls', true) = 'on');
                        END IF;
                    END
                    $$;
                    """))
                # Coluna de terceiros MEI/sem crédito
                conn.execute(text("ALTER TABLE clientes_dossies_reforma ADD COLUMN IF NOT EXISTS percentual_compras_mei_sem_credito NUMERIC(5, 2) DEFAULT 0.00;"))
                conn.commit()
            log.info("[SCHEMA] Tabelas da Reforma Tributária, colunas e RLS verificados/criados com sucesso.")
        except Exception as e:
            log.warning(f"[SCHEMA] Erro ao verificar/criar tabelas da Reforma Tributária: {e}")

        # Migração: Tabela de Dicionário da Triagem (IA)
        try:
            from app.models.ai_triage_keyword import AiTriageKeyword
            AiTriageKeyword.__table__.create(engine, checkfirst=True)
            with engine.connect() as conn:
                conn.execute(text("ALTER TABLE ai_triage_keywords ENABLE ROW LEVEL SECURITY;"))
                conn.execute(text("""
                DO $$
                BEGIN
                    IF NOT EXISTS (
                        SELECT 1 FROM pg_policies WHERE tablename = 'ai_triage_keywords' AND policyname = 'tenant_isolation_policy'
                    ) THEN
                        CREATE POLICY tenant_isolation_policy ON ai_triage_keywords
                        USING (tenant_id::text = current_setting('app.current_tenant', true) OR current_setting('app.bypass_rls', true) = 'on');
                    END IF;
                END
                $$;
                """))
                conn.commit()
            log.info("[SCHEMA] Tabela 'ai_triage_keywords' e RLS verificados/criados com sucesso.")
        except Exception as e:
            log.warning(f"[SCHEMA] Erro ao verificar/criar tabela ai_triage_keywords: {e}")

        # Migração: Tabelas do Módulo MEI (Parâmetros, Controles, Caixa, Relatórios, Regras)
        try:
            from app.models.mei import (
                MeiParametroFiscal,
                MeiControleAnual,
                MeiMovimentacaoCaixa,
                MeiRelatorioMensal,
                MeiRegraClassificacao
            )
            MeiParametroFiscal.__table__.create(engine, checkfirst=True)
            MeiControleAnual.__table__.create(engine, checkfirst=True)
            MeiMovimentacaoCaixa.__table__.create(engine, checkfirst=True)
            MeiRelatorioMensal.__table__.create(engine, checkfirst=True)
            MeiRegraClassificacao.__table__.create(engine, checkfirst=True)

            with engine.connect() as conn:
                for tbl in [
                    "mei_parametros_fiscais",
                    "mei_controles_anuais",
                    "mei_movimentacoes_caixa",
                    "mei_relatorios_mensais",
                    "mei_regras_classificacao"
                ]:
                    conn.execute(text(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY;"))
                    conn.execute(text(f"""
                    DO $$
                    BEGIN
                        IF NOT EXISTS (
                            SELECT 1 FROM pg_policies WHERE tablename = '{tbl}' AND policyname = 'tenant_isolation_policy'
                        ) THEN
                            CREATE POLICY tenant_isolation_policy ON {tbl}
                            USING (tenant_id::text = current_setting('app.current_tenant', true) OR current_setting('app.bypass_rls', true) = 'on');
                        END IF;
                    END
                    $$;
                    """))
                conn.commit()
            log.info("[SCHEMA] Tabelas do Módulo MEI e políticas RLS verificadas/criadas com sucesso.")
        except Exception as e:
            log.warning(f"[SCHEMA] Erro ao verificar/criar tabelas do Módulo MEI: {e}")

        # Índice único parcial: blindagem contra tarefas duplicadas pendentes/atrasadas (apenas esteira regular, exceto tarefas avulsas)
        try:
            with engine.connect() as conn:
                conn.execute(text("""
                    DROP INDEX IF EXISTS uq_tarefas_ativas_pendentes;
                    CREATE UNIQUE INDEX IF NOT EXISTS uq_tarefas_ativas_pendentes 
                    ON tarefas (tenant_id, mes_ano, cliente_id, obrigacao_id) 
                    WHERE status IN ('PENDENTE', 'ATRASADO') AND id_controle NOT LIKE 'AVULSA-%';
                """))
                conn.commit()
            log.info("[SCHEMA] Índice parcial 'uq_tarefas_ativas_pendentes' verificado/criado com sucesso (excluindo avulsas).")
        except Exception as e:
            log.warning(f"[SCHEMA] Erro ao criar índice uq_tarefas_ativas_pendentes: {e}")

        # Tabelas do Módulo Financeiro (Omie + Gerencial)
        try:
            from app.models.base import Base
            import app.models.financeiro  # noqa: F401
            import app.models.financeiro_gerencial  # noqa: F401
            Base.metadata.create_all(bind=engine, checkfirst=True)
            with engine.connect() as conn:
                conn.execute(text("ALTER TABLE financeiro_contas_bancarias ADD COLUMN IF NOT EXISTS codigo_conta_omie VARCHAR(64);"))
                conn.execute(text("ALTER TABLE financeiro_contas_bancarias ADD COLUMN IF NOT EXISTS saldo_inicial_data DATE;"))
                conn.execute(text("ALTER TABLE financeiro_plano_contas ADD COLUMN IF NOT EXISTS tradutor VARCHAR(32);"))
                conn.execute(text("ALTER TABLE financeiro_plano_contas ADD COLUMN IF NOT EXISTS acumulador VARCHAR(32);"))
                conn.execute(text("ALTER TABLE financeiro_movimentacoes ADD COLUMN IF NOT EXISTS identificador_externo VARCHAR(128);"))
                conn.execute(text("ALTER TABLE financeiro_movimentacoes ADD COLUMN IF NOT EXISTS transferencia_grupo_id UUID;"))
                conn.execute(text("ALTER TABLE financeiro_movimentacoes ADD COLUMN IF NOT EXISTS afeta_resultado BOOLEAN NOT NULL DEFAULT TRUE;"))
                conn.execute(text("ALTER TABLE financeiro_contratos ADD COLUMN IF NOT EXISTS origem VARCHAR(24) NOT NULL DEFAULT 'omie';"))
                conn.execute(text("ALTER TABLE financeiro_contratos ADD COLUMN IF NOT EXISTS descricao VARCHAR(255);"))
                conn.execute(text("ALTER TABLE financeiro_contratos ADD COLUMN IF NOT EXISTS plano_conta_id UUID;"))
                conn.execute(text("ALTER TABLE financeiro_contratos ALTER COLUMN codigo_contrato_omie DROP NOT NULL;"))
                conn.execute(text("ALTER TABLE financeiro_titulos ADD COLUMN IF NOT EXISTS natureza VARCHAR(16) NOT NULL DEFAULT 'receber';"))
                conn.execute(text("ALTER TABLE financeiro_titulos ADD COLUMN IF NOT EXISTS origem VARCHAR(24) NOT NULL DEFAULT 'omie';"))
                conn.execute(text("ALTER TABLE financeiro_titulos ADD COLUMN IF NOT EXISTS fornecedor_id UUID;"))
                conn.execute(text("ALTER TABLE financeiro_titulos ADD COLUMN IF NOT EXISTS fornecedor_nome VARCHAR(180);"))
                conn.execute(text("ALTER TABLE financeiro_titulos ADD COLUMN IF NOT EXISTS juros NUMERIC(12, 2) NOT NULL DEFAULT 0;"))
                conn.execute(text("ALTER TABLE financeiro_titulos ADD COLUMN IF NOT EXISTS desconto NUMERIC(12, 2) NOT NULL DEFAULT 0;"))
                conn.execute(text("ALTER TABLE financeiro_titulos ADD COLUMN IF NOT EXISTS plano_conta_id UUID;"))
                conn.execute(text("ALTER TABLE financeiro_titulos ADD COLUMN IF NOT EXISTS conta_bancaria_id UUID;"))
                conn.execute(text("ALTER TABLE financeiro_titulos ADD COLUMN IF NOT EXISTS descricao TEXT;"))
                conn.execute(text("ALTER TABLE financeiro_titulos ADD COLUMN IF NOT EXISTS parcela VARCHAR(24);"))
                conn.execute(text("ALTER TABLE financeiro_titulos ADD COLUMN IF NOT EXISTS valor_pago NUMERIC(12, 2);"))
                conn.execute(text("ALTER TABLE financeiro_titulos ALTER COLUMN codigo_lancamento_omie DROP NOT NULL;"))
                conn.execute(text("ALTER TABLE financeiro_titulos ALTER COLUMN cliente_id DROP NOT NULL;"))
                conn.commit()
            log.info("[SCHEMA] Tabelas do Módulo Financeiro verificadas/criadas com sucesso.")
        except Exception as e:
            log.warning(f"[SCHEMA] Erro ao verificar/criar tabelas do Módulo Financeiro: {e}")

    except Exception as e:
        log.warning(f"[SCHEMA] Não foi possível verificar/criar colunas: {e}")
