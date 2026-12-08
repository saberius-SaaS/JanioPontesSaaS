import uuid
import datetime
from app.models.cliente import Cliente
from app.models.obrigacao import Obrigacao
from app.models.regra import RegraObrigacao
from app.models.tarefa import Tarefa
from app.core.task_engine import run_task_engine


def test_task_engine_idempotency(db):
    """Garante que rodar o task_engine múltiplas vezes não gera tarefas duplicadas."""
    tenant_id = uuid.uuid4()
    
    # Setup de dados de teste isolados
    cliente = Cliente(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        cliente="Empresa Teste Idempotencia",
        cnpj="11.222.333/0001-99",
        regime="SIMPLES",
        perfis_ativos="GLOBAL",
        status="ATIVO",
        data_entrada=datetime.date(2026, 11, 1),
    )
    db.add(cliente)
    
    obrigacao = Obrigacao(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        nome="OBRIGACAO_TESTE_IDEMPOTENCIA",
        departamento="FISCAL"
    )
    db.add(obrigacao)
    
    regra = RegraObrigacao(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        obrigacao="OBRIGACAO_TESTE_IDEMPOTENCIA",
        obrigacao_id=obrigacao.id,
        departamento="FISCAL",
        grupo_regra="GLOBAL",
        dia=15,
        desloca=0,
        status="ATIVO"
    )
    db.add(regra)
    db.commit()
    
    data_ref = datetime.date(2026, 11, 1)
    
    try:
        # Primeira execução: deve gerar 1 tarefa
        res1 = run_task_engine(db, tenant_id, force_competencia=data_ref)
        assert res1["novas"] == 1
        
        tarefas1 = db.query(Tarefa).filter(
            Tarefa.tenant_id == tenant_id,
            Tarefa.mes_ano == "11/2026"
        ).all()
        assert len(tarefas1) == 1
        
        # Segunda execução imediata: deve identificar que a tarefa já existe (novas == 0)
        res2 = run_task_engine(db, tenant_id, force_competencia=data_ref)
        assert res2["novas"] == 0
        
        tarefas2 = db.query(Tarefa).filter(
            Tarefa.tenant_id == tenant_id,
            Tarefa.mes_ano == "11/2026"
        ).all()
        assert len(tarefas2) == 1
        assert tarefas2[0].id == tarefas1[0].id

    finally:
        # Limpeza
        db.query(Tarefa).filter(Tarefa.tenant_id == tenant_id).delete()
        db.query(RegraObrigacao).filter(RegraObrigacao.tenant_id == tenant_id).delete()
        db.query(Obrigacao).filter(Obrigacao.tenant_id == tenant_id).delete()
        db.query(Cliente).filter(Cliente.tenant_id == tenant_id).delete()
        db.commit()


def test_task_engine_resolves_missing_obrigacao_id(db):
    """Garante que regras sem obrigacao_id não causam NotNullViolation ao rodar o gerador."""
    tenant_id = uuid.uuid4()

    cliente = Cliente(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        cliente="Empresa Teste Sem ObrigacaoId",
        cnpj="22.333.444/0001-88",
        regime="SIMPLES",
        perfis_ativos="GLOBAL",
        status="ATIVO",
        data_entrada=datetime.date(2026, 11, 1),
    )
    db.add(cliente)

    regra = RegraObrigacao(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        obrigacao="OBRIGACAO_SEM_ID_TESTE",
        obrigacao_id=None,
        departamento="FISCAL",
        grupo_regra="GLOBAL",
        dia=15,
        desloca=0,
        status="ATIVO",
    )
    db.add(regra)
    db.commit()

    data_ref = datetime.date(2026, 11, 1)

    try:
        res = run_task_engine(
            db,
            tenant_id,
            force_competencia=data_ref,
            filter_obrigacao="OBRIGACAO_SEM_ID_TESTE",
        )
        assert res["novas"] == 1

        db.refresh(regra)
        assert regra.obrigacao_id is not None

        tarefas = db.query(Tarefa).filter(
            Tarefa.tenant_id == tenant_id,
            Tarefa.mes_ano == "11/2026",
        ).all()
        assert len(tarefas) == 1
        assert tarefas[0].obrigacao_id == regra.obrigacao_id
    finally:
        db.query(Tarefa).filter(Tarefa.tenant_id == tenant_id).delete()
        db.query(RegraObrigacao).filter(RegraObrigacao.tenant_id == tenant_id).delete()
        db.query(Obrigacao).filter(Obrigacao.tenant_id == tenant_id).delete()
        db.query(Cliente).filter(Cliente.tenant_id == tenant_id).delete()
        db.commit()
