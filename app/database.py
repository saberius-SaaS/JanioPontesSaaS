"""
Configuração de conexão com o banco de dados PostgreSQL (Cloud SQL).
Carrega variáveis do .env e expõe a engine e a session factory.
"""
import os

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from urllib.parse import quote_plus

load_dotenv()

DB_USER = os.getenv("DB_USER", "postgres")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_HOST = os.getenv("DB_HOST", "127.0.0.1")
DB_PORT = os.getenv("DB_PORT", "5432")
DB_NAME = os.getenv("DB_NAME", "postgres")

# Encode password to handle special characters like @ safely
encoded_password = quote_plus(DB_PASSWORD)

if DB_HOST.startswith("/cloudsql"):
    DATABASE_URL = f"postgresql+psycopg2://{DB_USER}:{encoded_password}@/{DB_NAME}?host={DB_HOST}"
else:
    DATABASE_URL = f"postgresql://{DB_USER}:{encoded_password}@{DB_HOST}:{DB_PORT}/{DB_NAME}"

if os.getenv("TESTING") == "true":
    from sqlalchemy.pool import NullPool
    engine = create_engine(
        DATABASE_URL,
        echo=False,
        poolclass=NullPool,
        connect_args={"options": "-c timezone=America/Sao_Paulo"}
    )
else:
    pool_size = int(os.getenv("DB_POOL_SIZE", "10"))
    max_overflow = int(os.getenv("DB_MAX_OVERFLOW", "10"))
    engine = create_engine(
        DATABASE_URL,
        echo=False,
        pool_pre_ping=True,
        pool_size=pool_size,
        max_overflow=max_overflow,
        pool_timeout=30,
        pool_recycle=1800,
        connect_args={"options": "-c timezone=America/Sao_Paulo"}
    )

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


from sqlalchemy import event
from sqlalchemy import text

def get_db():
    """Dependency injection para rotas FastAPI."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

@event.listens_for(SessionLocal, "after_begin")
def set_tenant_on_begin(session, transaction, connection):
    """
    Reaplica as configurações de RLS a cada nova transação do banco.
    Resolve o problema de perda de contexto (SET LOCAL) após um db.commit().
    """
    if connection.dialect.name != "postgresql":
        return

    tenant_id = session.info.get("tenant_id")
    bypass_rls = session.info.get("bypass_rls")
    
    if bypass_rls:
        try:
            connection.execute(text("SET LOCAL app.bypass_rls = 'on';"))
        except Exception:
            pass
    elif tenant_id:
        try:
            connection.execute(text(f"SET LOCAL app.current_tenant = '{tenant_id}';"))
            connection.execute(text("SET LOCAL app.bypass_rls = 'off';"))
        except Exception:
            pass

@event.listens_for(SessionLocal, "before_flush")
def validate_cliente_id_before_flush(session, flush_context, instances):
    """
    Monitora inserções/atualizações nas tabelas críticas para avisar se o cliente_id estiver nulo.
    """
    import logging
    import traceback
    
    logger = logging.getLogger("app.database.monitor")
    
    monitored_tables = {
        "tarefas", 
        "protocolos", 
        "historico_tarefas", 
        "solicitacoes", 
        "balancetes", 
        "chat_cfos"
    }
    
    for obj in session.new.union(session.dirty):
        table_name = getattr(obj, "__tablename__", None)
        if table_name in monitored_tables:
            cliente_id = getattr(obj, "cliente_id", None)
            if cliente_id is None or str(cliente_id).strip() == "":
                obj_id = getattr(obj, "id", "N/A")
                cliente_nome = getattr(obj, "cliente", "Desconhecido")
                
                info_extra = ""
                if table_name == "protocolos":
                    info_extra = f", Protocolo: {getattr(obj, 'protocolo', 'N/A')}"
                elif table_name == "tarefas":
                    info_extra = f", ID Controle: {getattr(obj, 'id_controle', 'N/A')}"
                
                # Coleta os últimos frames relevantes para saber onde no código ocorreu o save
                stack = "".join(traceback.format_stack(limit=6))
                logger.warning(
                    f"[MONITOR-CLIENTE-ID] Alerta: Gravação com cliente_id NULO na tabela '{table_name}'. "
                    f"Cliente: '{cliente_nome}', Registro ID: {obj_id}{info_extra}.\n"
                    f"Rastro de execução (Stack Trace):\n{stack}"
                )

