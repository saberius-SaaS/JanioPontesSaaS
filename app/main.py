from app.core.timezone import agora_br
from fastapi import FastAPI
from sqlalchemy import extract as sa_extract
from fastapi.middleware.cors import CORSMiddleware
import os

ENVIRONMENT = os.getenv("ENVIRONMENT", "development")

app = FastAPI(
    title="Janio Pontes SaaS", 
    description="API para a plataforma Janio Pontes SaaS",
    docs_url="/docs" if ENVIRONMENT != "production" else None,
    redoc_url="/redoc" if ENVIRONMENT != "production" else None,
    openapi_url="/openapi.json" if ENVIRONMENT != "production" else None
)

from slowapi.errors import RateLimitExceeded
from slowapi import _rate_limit_exceeded_handler
from app.core.limiter import limiter

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)


# Configuração de CORS (necessário para o frontend interagir com a API)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Em produção, especificar as origens permitidas
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

from fastapi.staticfiles import StaticFiles

# Montar diretório de arquivos estáticos (CSS Tailwind, JS, Imagens)
app.mount("/static", StaticFiles(directory="app/static"), name="static")

from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from fastapi import Request, Depends

# Modo de Manutenção (Bloqueio de acessos)
MAINTENANCE_MODE = os.getenv("MAINTENANCE_MODE", "False").lower() in ("true", "1", "yes")

@app.middleware("http")
async def maintenance_middleware(request: Request, call_next):
    if MAINTENANCE_MODE:
        path = request.url.path
        if not path.startswith("/static") and path not in ("/health", "/docs", "/openapi.json"):
            return HTMLResponse(
                content="""
                <!DOCTYPE html>
                <html lang="pt-BR">
                <head>
                    <meta charset="UTF-8">
                    <title>Manutenção - Janio Pontes SaaS</title>
                    <style>
                        body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; text-align: center; padding: 100px 20px; background: #0f172a; color: #cbd5e1; }
                        .card { max-width: 500px; margin: 0 auto; background: #1e293b; padding: 40px; border-radius: 12px; box-shadow: 0 4px 6px -1px rgb(0 0 0 / 0.1), 0 2px 4px -2px rgb(0 0 0 / 0.1); border: 1px solid #334155; }
                        h1 { color: #f8fafc; font-size: 24px; margin-bottom: 16px; }
                        p { font-size: 16px; line-height: 1.6; color: #94a3b8; }
                        .badge { display: inline-block; background: #b91c1c; color: #fef2f2; padding: 4px 8px; border-radius: 9999px; font-size: 12px; font-weight: bold; margin-bottom: 20px; text-transform: uppercase; }
                    </style>
                </head>
                <body>
                    <div class="card">
                        <div class="badge">Manutenção</div>
                        <h1>Atualização do Sistema</h1>
                        <p>Estamos realizando melhorias e saneamento de banco de dados com segurança. Voltamos em instantes!</p>
                    </div>
                </body>
                </html>
                """,
                status_code=503
            )
    return await call_next(request)


from app.api.deps import require_login
from app import models
from app.database import get_db
from sqlalchemy.orm import Session
from sqlalchemy import func, case, or_

from app.core.timezone import formatar_brasilia

templates = Jinja2Templates(directory="app/templates")
templates.env.filters["brasilia"] = formatar_brasilia

# Health check endpoint (leve, sem DB — usado pelo Cloud Run startup probe)
@app.get("/health")
async def health_check():
    return {"status": "ok"}


# Evento de startup para migrações incrementais de schema em segundo plano
@app.on_event("startup")
def ensure_schema_updates():
    """Garante que colunas novas existam no banco em segundo plano,
    sem bloquear a inicialização do Uvicorn nem o startup probe do Cloud Run.
    """
    import threading
    import logging

    logger = logging.getLogger(__name__)

    def _async_migration_task():
        import tempfile
        import fcntl

        lock_path = os.path.join(tempfile.gettempdir(), "jp_saas_schema_lock")
        try:
            lock_fd = open(lock_path, "w")
            fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except (IOError, OSError):
            logger.info("[SCHEMA] Outro worker já está executando migrações. Pulando.")
            return

        try:
            _run_schema_migrations(logger)
        finally:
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


def _run_schema_migrations(logger):
    """Executa todas as migrações de schema em uma única transação."""
    from app.database import engine
    from sqlalchemy import text, inspect

    try:
        insp = inspect(engine)
        colunas = [c["name"] for c in insp.get_columns("clientes")]
        if "data_entrada" not in colunas:
            with engine.connect() as conn:
                conn.execute(text("ALTER TABLE clientes ADD COLUMN data_entrada DATE"))
                conn.commit()
                logger.info("[SCHEMA] Coluna 'data_entrada' adicionada à tabela 'clientes'.")
                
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
            logger.info("[SCHEMA] Tabela 'solicitacoes_recorrentes' e RLS verificados/criados.")
        except Exception as e:
            logger.warning(f"[SCHEMA] Erro ao criar tabela solicitacoes_recorrentes: {e}")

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
            logger.info("[SCHEMA] Tabela 'respostas_rapidas' e RLS verificados/criados.")
        except Exception as e:
            logger.warning(f"[SCHEMA] Erro ao criar tabela respostas_rapidas: {e}")
        
        if "regras_roteamento" not in colunas:
            with engine.connect() as conn:
                conn.execute(text("ALTER TABLE clientes ADD COLUMN regras_roteamento TEXT"))
                conn.commit()
                logger.info("[SCHEMA] Coluna 'regras_roteamento' adicionada à tabela 'clientes'.")
                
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
                logger.info("[SCHEMA] Atualizações no Controle Societário aplicadas com sucesso.")
            except Exception as e:
                logger.warning(f"[SCHEMA] Erro ao atualizar schema do societário: {e}")
        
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
            logger.info("[SCHEMA] Tabela 'tickets_justificativa', colunas 'isento_penalidade' e RLS verificados/criados.")
        except Exception as e:
            logger.warning(f"[SCHEMA] Erro ao criar tabela tickets_justificativa: {e}")
            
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
            logger.info("[SCHEMA] Tabelas 'processos_internos' e 'processo_atuacoes' com RLS verificados/criados.")
        except Exception as e:
            logger.warning(f"[SCHEMA] Erro ao verificar/criar tabelas de processos internos: {e}")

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
            logger.info("[SCHEMA] Tabelas de comunicação interna e RLS verificados/criados com sucesso.")
        except Exception as e:
            logger.warning(f"[SCHEMA] Erro ao verificar/criar tabelas de comunicação interna: {e}")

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
            logger.info("[SCHEMA] Tabelas da Reforma Tributária, colunas e RLS verificados/criados com sucesso.")
        except Exception as e:
            logger.warning(f"[SCHEMA] Erro ao verificar/criar tabelas da Reforma Tributária: {e}")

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
            logger.info("[SCHEMA] Tabela 'ai_triage_keywords' e RLS verificados/criados com sucesso.")
        except Exception as e:
            logger.warning(f"[SCHEMA] Erro ao verificar/criar tabela ai_triage_keywords: {e}")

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
            logger.info("[SCHEMA] Tabelas do Módulo MEI e políticas RLS verificadas/criadas com sucesso.")
        except Exception as e:
            logger.warning(f"[SCHEMA] Erro ao verificar/criar tabelas do Módulo MEI: {e}")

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
            logger.info("[SCHEMA] Índice parcial 'uq_tarefas_ativas_pendentes' verificado/criado com sucesso (excluindo avulsas).")
        except Exception as e:
            logger.warning(f"[SCHEMA] Erro ao criar índice uq_tarefas_ativas_pendentes: {e}")
                
    except Exception as e:
        logger.warning(f"[SCHEMA] Não foi possível verificar/criar colunas: {e}")

# Middleware para injetar variáveis globais nos templates e Headers de Segurança
@app.middleware("http")
async def add_global_template_context_and_security(request: Request, call_next):
    from app.core.config import settings
    # Contexto para o template
    request.state.chatwoot_token = settings.CHATWOOT_WEB_TOKEN
    request.state.chatwoot_base_url = settings.CHATWOOT_BASE_URL
    
    response = await call_next(request)
    
    # Headers de Segurança (9.5.4)
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    
    return response

# Inclusão de Rotas
from app.routers import auth, cliente, regra, protocolo, webhook, scheduler, usuario, equipe, perfil, tarefa, historico, solicitacao, tipo_tarefa, workflow, compliance, portal, ferramentas, certificados, sobre, institucional, relatorio, processos_internos, comunicacoes
app.include_router(comunicacoes.router, tags=["Comunicações Internas"])
app.include_router(processos_internos.router, tags=["Processos Internos"])
app.include_router(auth.router, tags=["Autenticação"])
app.include_router(institucional.router, tags=["Institucional"])
app.include_router(ferramentas.router, tags=["Ferramentas"])
app.include_router(relatorio.router, tags=["Relatórios"])
app.include_router(sobre.router, tags=["Sobre"])
app.include_router(portal.router, tags=["Portal do Cliente"])
app.include_router(workflow.router, tags=["Workflows"])
app.include_router(tarefa.router, tags=["Tarefas"])
app.include_router(historico.router, tags=["Histórico"])
app.include_router(solicitacao.router, tags=["Solicitações"])
app.include_router(compliance.router, tags=["Compliance"])
app.include_router(cliente.router, tags=["Clientes"])
app.include_router(certificados.router, tags=["Certificados"])
from app.routers import controle_societario
app.include_router(controle_societario.router, tags=["Controle Societário"])
from app.routers import balancete, chat
app.include_router(balancete.router, tags=["Balancetes Analise"])
app.include_router(chat.router, tags=["CFO Virtual"])

app.include_router(regra.router, tags=["Regras e Obrigações"])
app.include_router(usuario.router, tags=["Usuários"])
app.include_router(equipe.router, tags=["Equipes"])

app.include_router(perfil.router, tags=["Perfis"])
app.include_router(tipo_tarefa.router, tags=["Tipos de Tarefa"])
app.include_router(protocolo.router, tags=["Protocolos"])
app.include_router(webhook.router, prefix="/webhook", tags=["Webhooks"])
app.include_router(scheduler.router, prefix="/scheduler", tags=["Rotinas Agendadas"])

from app.routers import solicitacao_recorrente, chatwoot_router, central_atendimento
app.include_router(solicitacao_recorrente.router, tags=["Solicitações Recorrentes"])
app.include_router(chatwoot_router.router)
app.include_router(central_atendimento.router)


from app.routers import painel_gestao
app.include_router(painel_gestao.router, tags=["Painel de Gestão"])

from app.routers import justificativa
app.include_router(justificativa.router, tags=["Justificativas"])

from app.routers import reforma_tributaria
app.include_router(reforma_tributaria.router, tags=["Reforma Tributária"])

from app.routers import gestao_mei
app.include_router(gestao_mei.router, tags=["Gestão MEI"])


@app.get("/", response_class=HTMLResponse)
async def root(
    request: Request, 
    departamento: str = None,
    periodo: str = None,
    tipo_pesquisa: str = "vencimento",
    db: Session = Depends(get_db)
):
    from app.api.deps import get_user_from_cookie
    current_user = get_user_from_cookie(request, db)
    if not current_user or not current_user.ativo:
        return templates.TemplateResponse(request, "institucional/home.html", {"request": request})

    from datetime import date
    hoje = date.today()
    
    # Buscar meses que possuem tarefas pendentes
    periodos_db = db.query(models.Tarefa.mes_ano).filter(
        models.Tarefa.tenant_id == current_user.tenant_id,
        models.Tarefa.status.notin_(['ENTREGUE'])
    ).distinct().all()
    
    periodos_lista = [p[0] for p in periodos_db if p[0]]
    
    # Garantir que o mês atual sempre esteja na lista para não ficar vazia
    mes_atual_str = f"{hoje.month:02d}/{hoje.year}"
    if mes_atual_str not in periodos_lista:
        periodos_lista.append(mes_atual_str)
        
    # Ordenar cronologicamente (Ano, depois Mês)
    def parse_mes_ano(ma):
        try:
            m, y = map(int, ma.split('/'))
            return (y, m)
        except:
            return (0, 0)
            
    periodos_lista.sort(key=parse_mes_ano)
    periodos = periodos_lista
        
    periodo_selecionado = periodo if periodo else f"{hoje.month:02d}/{hoje.year}"
    
    filtro_periodo = []
    filtro_periodo_hist = []
    
    if periodo_selecionado != 'todos':
        if tipo_pesquisa == 'vencimento':
            try:
                mes, ano = periodo_selecionado.split('/')
                filtro_periodo = [
                    sa_extract('month', models.Tarefa.vencimento) == int(mes),
                    sa_extract('year', models.Tarefa.vencimento) == int(ano)
                ]
                filtro_periodo_hist = [
                    sa_extract('month', models.HistoricoTarefa.vencimento) == int(mes),
                    sa_extract('year', models.HistoricoTarefa.vencimento) == int(ano)
                ]
            except ValueError:
                filtro_periodo = [models.Tarefa.mes_ano == periodo_selecionado]
                filtro_periodo_hist = [models.HistoricoTarefa.mes_ano == periodo_selecionado]
        else:
            filtro_periodo = [models.Tarefa.mes_ano == periodo_selecionado]
            filtro_periodo_hist = [models.HistoricoTarefa.mes_ano == periodo_selecionado]

    # Buscar lista de departamentos disponíveis para o filtro
    departamentos_db = db.query(models.Equipe.departamento).filter(
        models.Equipe.tenant_id == current_user.tenant_id
    ).distinct().order_by(models.Equipe.departamento).all()
    departamentos_lista = [d[0] for d in departamentos_db if d[0]]

    # Preparar filtro base
    filtro_depto = []
    if departamento and departamento != 'TODOS':
        filtro_depto = [models.Tarefa.departamento == departamento]
        
    filtro_depto_hist = []
    if departamento and departamento != 'TODOS':
        filtro_depto_hist = [models.HistoricoTarefa.departamento == departamento]

    # Pendentes do período
    filtro_pendentes = [
        models.Tarefa.tenant_id == current_user.tenant_id,
        models.Tarefa.status.notin_(['ENTREGUE'])
    ] + filtro_periodo
        
    pendentes = db.query(models.Tarefa).filter(
        *filtro_pendentes,
        *filtro_depto
    ).count()

    # Entregas do período: ENTREGUE na fila ativa + histórico
    filtro_entregues = [
        models.Tarefa.tenant_id == current_user.tenant_id,
        models.Tarefa.status == 'ENTREGUE'
    ] + filtro_periodo

    entregues_ativas = db.query(models.Tarefa).filter(
        *filtro_entregues,
        *filtro_depto
    ).count()
    
    filtro_entregues_hist = [
        models.HistoricoTarefa.tenant_id == current_user.tenant_id,
        models.HistoricoTarefa.status == 'ENTREGUE'
    ] + filtro_periodo_hist

    entregues_historico = db.query(models.HistoricoTarefa).filter(
        *filtro_entregues_hist,
        *filtro_depto_hist
    ).count()
    entregues = entregues_ativas + entregues_historico

    # Risco Legal: Tarefas não entregues (PENDENTE, REVISAO, etc) com vencimento_legal ou interno vencidos
    filtro_atrasadas_base = [
        models.Tarefa.tenant_id == current_user.tenant_id,
        models.Tarefa.status.notin_(['ENTREGUE'])
    ] + filtro_depto + filtro_periodo

    atrasadas_legal = db.query(models.Tarefa).filter(
        *filtro_atrasadas_base,
        models.Tarefa.vencimento_legal < hoje
    ).count()

    atrasadas_interno = db.query(models.Tarefa).filter(
        *filtro_atrasadas_base,
        models.Tarefa.vencimento < hoje,
        or_(
            models.Tarefa.vencimento_legal >= hoje,
            models.Tarefa.vencimento_legal == None
        )
    ).count()

    atrasadas = atrasadas_legal + atrasadas_interno

    
    # Protocolos pendentes de leitura foram movidos para o endpoint /api/badges

    # --- Desempenho e Ranking (Ativas + Histórico do Período) ---
    from sqlalchemy import select, union_all
    
    filtro_desempenho_ativa = [models.Tarefa.tenant_id == current_user.tenant_id] + filtro_periodo
        
    stmt1 = select(
        models.Tarefa.tenant_id,
        models.Tarefa.departamento,
        models.Tarefa.responsavel,
        models.Tarefa.status,
        models.Tarefa.id
    ).where(*filtro_desempenho_ativa)
    
    filtro_desempenho_hist = [models.HistoricoTarefa.tenant_id == current_user.tenant_id] + filtro_periodo_hist
        
    stmt2 = select(
        models.HistoricoTarefa.tenant_id,
        models.HistoricoTarefa.departamento,
        models.HistoricoTarefa.responsavel,
        models.HistoricoTarefa.status,
        models.HistoricoTarefa.id
    ).where(*filtro_desempenho_hist)
    
    subq = union_all(stmt1, stmt2).subquery()
    
    # Desempenho Setorial
    setores_raw = db.query(
        subq.c.departamento,
        func.count(subq.c.id).label('total'),
        func.sum(case((subq.c.status == 'ENTREGUE', 1), else_=0)).label('entregues')
    ).group_by(subq.c.departamento).all()
    
    desempenho_setorial = []
    for s in setores_raw:
        if not s.departamento: continue
        total_setor = s.total or 0
        entregues_setor = s.entregues or 0
        percentual = int((entregues_setor / total_setor * 100)) if total_setor > 0 else 0
        desempenho_setorial.append({
            "departamento": s.departamento,
            "total": total_setor,
            "entregues": entregues_setor,
            "percentual": percentual
        })
    desempenho_setorial.sort(key=lambda x: x['departamento'])

    # Ranking Equipe
    ranking_raw = db.query(
        subq.c.responsavel,
        subq.c.departamento,
        func.count(subq.c.id).label('total'),
        func.sum(case((subq.c.status == 'ENTREGUE', 1), else_=0)).label('entregues')
    ).group_by(subq.c.responsavel, subq.c.departamento).all()

    equipes_db = db.query(models.Equipe).filter(models.Equipe.tenant_id == current_user.tenant_id).all()
    email_to_equipe = {}
    dep_to_equipe = {}
    for eq in equipes_db:
        if eq.departamento not in dep_to_equipe:
            dep_to_equipe[eq.departamento] = eq.nome
        for m in eq.membros:
            if m.usuario and m.usuario.email:
                email_to_equipe[m.usuario.email.lower()] = eq.nome

    ranking_equipe_dict = {}
    for r in ranking_raw:
        if not r.responsavel: continue
        total_resp = r.total or 0
        entregues_resp = r.entregues or 0
        if total_resp == 0: continue
        
        primeiro_email = r.responsavel.split(',')[0].strip().lower()
        team_name = None
        if primeiro_email in email_to_equipe:
            team_name = email_to_equipe[primeiro_email]
        elif r.departamento in dep_to_equipe:
            team_name = dep_to_equipe[r.departamento]
        else:
            # Fallback legacy
            team_name = r.responsavel.split('@')[0].capitalize()

        if team_name not in ranking_equipe_dict:
            ranking_equipe_dict[team_name] = {"total": 0, "entregues": 0}
        
        ranking_equipe_dict[team_name]["total"] += total_resp
        ranking_equipe_dict[team_name]["entregues"] += entregues_resp

    ranking_equipe = []
    for team, data in ranking_equipe_dict.items():
        percentual = int((data["entregues"] / data["total"] * 100)) if data["total"] > 0 else 0
        ranking_equipe.append({
            "responsavel": team,
            "total": data["total"],
            "entregues": data["entregues"],
            "percentual": percentual
        })
    ranking_equipe.sort(key=lambda x: x['responsavel'])

    return templates.TemplateResponse(request=request, name="base.html", context={
        "request": request,
        "user": current_user,
        "chatwoot_token": getattr(request.state, "chatwoot_token", ""),
        "chatwoot_base_url": getattr(request.state, "chatwoot_base_url", ""),
        "pendentes": pendentes,
        "entregues": entregues,
        "atrasadas": atrasadas,
        "atrasadas_legal": atrasadas_legal,
        "atrasadas_interno": atrasadas_interno,
        "desempenho_setorial": desempenho_setorial,
        "ranking_equipe": ranking_equipe,
        "departamentos": departamentos_lista,
        "departamento_selecionado": departamento or 'TODOS',
        "periodos": periodos,
        "periodo_selecionado": periodo_selecionado,
        "tipo_pesquisa_selecionado": tipo_pesquisa
    })

@app.get("/api/badges")
async def get_badges(db: Session = Depends(get_db), current_user: models.Usuario = Depends(require_login)):
    from sqlalchemy import not_, or_
    from datetime import timedelta, date
    
    revisoes = db.query(models.Tarefa).filter(
        models.Tarefa.tenant_id == current_user.tenant_id,
        models.Tarefa.status == 'REVISAO'
    ).count()

    solicitacoes = db.query(models.Solicitacao).filter(
        models.Solicitacao.tenant_id == current_user.tenant_id,
        models.Solicitacao.status == 'PENDENTE'
    ).count()

    protocolos = db.query(models.Protocolo).filter(
        models.Protocolo.tenant_id == current_user.tenant_id,
        models.Protocolo.conf_recto == None,
        models.Protocolo.status_envio == 'ENVIADO',
        models.Protocolo.acao.ilike('%ENVIAR%'),
        or_(
            models.Protocolo.link_arquivo == None,
            not_(models.Protocolo.link_arquivo.startswith('SEM_ENVIO:'))
        )
    ).count()

    agora = agora_br()
    limite_online = agora - timedelta(seconds=90)
    hoje = agora.date()
    online_count = db.query(models.FrequenciaAcesso).filter(
        models.FrequenciaAcesso.tenant_id == current_user.tenant_id,
        models.FrequenciaAcesso.data == hoje,
        models.FrequenciaAcesso.atualizado_em >= limite_online
    ).count()

    from app.services.comunicacao_service import contar_pendencias_usuario
    pendencias_comunicacao = contar_pendencias_usuario(db, current_user.tenant_id, current_user.id)

    return {
        "revisoes": revisoes,
        "solicitacoes": solicitacoes,
        "protocolos": protocolos,
        "equipe": online_count,
        "comunicacoes": pendencias_comunicacao
    }

@app.get("/htmx-test", response_class=HTMLResponse)
async def htmx_test(request: Request):
    return "<p class='text-green-600 font-bold'>Requisição HTMX funcionou com sucesso!</p>"

@app.get("/atendimento", response_class=HTMLResponse)
async def atendimento_view(request: Request, current_user: models.Usuario = Depends(require_login)):
    chatwoot_url = getattr(request.state, "chatwoot_base_url", "https://chat.janiopontes.com.br")
    return templates.TemplateResponse(request, "atendimento.html", {
        "request": request,
        "user": current_user,
        "chatwoot_url": chatwoot_url
    })

@app.get("/atendimento/metricas", response_class=HTMLResponse)
async def atendimento_metricas_view(request: Request, current_user: models.Usuario = Depends(require_login)):
    return templates.TemplateResponse(request, "central_atendimento/metricas_dashboard.html", {
        "request": request,
        "user": current_user
    })

@app.get("/atendimento/dicionario", response_class=HTMLResponse)
async def atendimento_dicionario_view(request: Request, current_user: models.Usuario = Depends(require_login)):
    return templates.TemplateResponse(request, "central_atendimento/dicionario.html", {
        "request": request,
        "user": current_user
    })

@app.get("/chatwoot-sso")
async def chatwoot_sso(request: Request, current_user: models.Usuario = Depends(require_login)):
    """
    Tenta logar o agente automaticamente no Chatwoot via Platform API.
    Se não for possível, redireciona para a tela de login manual do Chatwoot.
    """
    from app.core.chatwoot_service import chatwoot_service
    from app.core.config import settings
    from fastapi.responses import RedirectResponse
    
    fallback_url = f"{settings.CHATWOOT_BASE_URL.rstrip('/')}/app/login"
    
    # 1. Encontra o agente pelo email
    agent_id = await chatwoot_service.get_agent_by_email(current_user.email)
    if not agent_id:
        return RedirectResponse(url=fallback_url)
        
    # 2. Gera o URL de SSO
    sso_url = await chatwoot_service.get_sso_url(agent_id)
    if not sso_url:
        return RedirectResponse(url=fallback_url)
        
    # 3. Redireciona com o token
    return RedirectResponse(url=sso_url)
