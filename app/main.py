"""Ponto de entrada principal da aplicação FastAPI - Janio Pontes SaaS.

Configura a instância FastAPI, middlewares de segurança, arquivos estáticos,
migrações em segundo plano e inclusão dos roteadores modulares.
"""
import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from slowapi.errors import RateLimitExceeded
from slowapi import _rate_limit_exceeded_handler

from app.core.limiter import limiter
from app.core.middlewares import (
    MAINTENANCE_MODE,
    setup_middlewares,
    maintenance_middleware,
    add_global_template_context_and_security
)
from app.core.schema_migrations import ensure_schema_updates
from app.routers import (
    home,
    auth,
    cliente,
    regra,
    protocolo,
    webhook,
    scheduler,
    usuario,
    equipe,
    perfil,
    tarefa,
    historico,
    solicitacao,
    tipo_tarefa,
    workflow,
    compliance,
    portal,
    ferramentas,
    certificados,
    sobre,
    institucional,
    relatorio,
    processos_internos,
    comunicacoes,
    controle_societario,
    balancete,
    chat,
    solicitacao_recorrente,
    chatwoot_router,
    central_atendimento,
    painel_gestao,
    justificativa,
    reforma_tributaria,
    gestao_mei,
    planejamento_tributario
)

ENVIRONMENT = os.getenv("ENVIRONMENT", "development")

# Inicialização da aplicação FastAPI
app = FastAPI(
    title="Janio Pontes SaaS", 
    description="API para a plataforma Janio Pontes SaaS",
    docs_url="/docs" if ENVIRONMENT != "production" else None,
    redoc_url="/redoc" if ENVIRONMENT != "production" else None,
    openapi_url="/openapi.json" if ENVIRONMENT != "production" else None
)

# Rate Limiter
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# Configuração de CORS (SEC-013: allowlist explícita)
_raw_cors_origins = os.getenv("CORS_ALLOW_ORIGINS", "")
if _raw_cors_origins.strip():
    _cors_origins = [o.strip() for o in _raw_cors_origins.split(",") if o.strip()]
elif ENVIRONMENT == "production":
    _cors_origins = ["https://app.janiopontes.com.br"]
else:
    _cors_origins = [
        "https://app.janiopontes.com.br",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Requested-With", "HX-Request", "HX-Trigger", "HX-Target", "HX-Current-URL"],
)

# Arquivos estáticos (CSS, JS, Imagens)
app.mount("/static", StaticFiles(directory="app/static"), name="static")

# Middlewares globais (Manutenção e Segurança/Template Context)
setup_middlewares(app)

# Inicialização de Schema em Background
app.on_event("startup")(ensure_schema_updates)

# Roteadores do Sistema
app.include_router(home.router)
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
app.include_router(controle_societario.router, tags=["Controle Societário"])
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
app.include_router(solicitacao_recorrente.router, tags=["Solicitações Recorrentes"])
app.include_router(chatwoot_router.router)
app.include_router(central_atendimento.router)
app.include_router(painel_gestao.router, tags=["Painel de Gestão"])
app.include_router(justificativa.router, tags=["Justificativas"])
app.include_router(reforma_tributaria.router, tags=["Reforma Tributária"])
app.include_router(gestao_mei.router, tags=["Gestão MEI"])
app.include_router(planejamento_tributario.router)

from app.routers import omie_webhook
app.include_router(omie_webhook.router)

from app.routers import financeiro_admin
app.include_router(financeiro_admin.router)

from app.routers import financeiro_gerencial
app.include_router(financeiro_gerencial.router)

from app.routers import financeiro_movimentos
app.include_router(financeiro_movimentos.router)

from app.routers import financeiro_titulos
app.include_router(financeiro_titulos.router)

from app.routers import financeiro_relatorios
app.include_router(financeiro_relatorios.router)
from app.routers import financeiro_comportamento
app.include_router(financeiro_comportamento.router)

from app.routers import financeiro_regras
app.include_router(financeiro_regras.router)

from app.routers import financeiro_consultas
app.include_router(financeiro_consultas.router)

from app.routers import financeiro_depara
app.include_router(financeiro_depara.router)

from app.routers import financeiro_conciliacao
app.include_router(financeiro_conciliacao.router)

from app.routers import financeiro_legado
app.include_router(financeiro_legado.router)

from app.routers import financeiro_fornecedores
app.include_router(financeiro_fornecedores.router)

from app.routers import financeiro_contratos_omie
app.include_router(financeiro_contratos_omie.router)

from app.routers import financeiro_classificacoes
app.include_router(financeiro_classificacoes.router)

from app.routers import dominio as dominio_router
app.include_router(dominio_router.router)

# Reexportações Facade para 100% de Retrocompatibilidade
templates = home.templates
health_check = home.health_check
root = home.root
get_badges = home.get_badges
htmx_test = home.htmx_test
atendimento_view = home.atendimento_view
atendimento_metricas_view = home.atendimento_metricas_view
atendimento_dicionario_view = home.atendimento_dicionario_view
chatwoot_sso = home.chatwoot_sso
