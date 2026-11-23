import datetime
import uuid
import logging
from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session
from sqlalchemy import or_
from fastapi import HTTPException
from app import models

logger = logging.getLogger(__name__)


def processar_workflow(db: Session, tarefa: models.Tarefa):
    """Verifica se a tarefa concluída é gatilho de um workflow e cria a próxima fase."""
    regras_wf = db.query(models.Workflow).filter(
        models.Workflow.tenant_id == tarefa.tenant_id,
        models.Workflow.fase_atual_id == tarefa.obrigacao_id
    ).all()
    
    for wf in regras_wf:
        novo_vcto = datetime.date.today() + datetime.timedelta(days=wf.dias or 0)
        
        obrigacao_id = wf.proxima_fase_id
        if not obrigacao_id:
            ob_db = db.query(models.Obrigacao).filter(
                models.Obrigacao.tenant_id == tarefa.tenant_id,
                models.Obrigacao.nome == wf.proxima_fase
            ).first()
            if ob_db:
                obrigacao_id = ob_db.id
            else:
                ob_db = models.Obrigacao(
                    tenant_id=tarefa.tenant_id,
                    nome=wf.proxima_fase,
                    departamento=wf.departamento or tarefa.departamento,
                    status="ATIVO"
                )
                db.add(ob_db)
                db.flush()
                obrigacao_id = ob_db.id

        nova_tarefa = models.Tarefa(
            tenant_id=tarefa.tenant_id,
            mes_ano=tarefa.mes_ano,
            cliente_id=tarefa.cliente_id,
            obrigacao_id=obrigacao_id,
            vencimento=novo_vcto,
            departamento=wf.departamento or tarefa.departamento,
            status="PENDENTE",
            acao=wf.acao or "ENVIAR",
            responsavel=wf.responsavel_padrao or tarefa.responsavel,
            id_controle=f"WF-{uuid.uuid4().hex[:8]}",
            nivel=tarefa.nivel
        )
        db.add(nova_tarefa)
        logger.info(f"[WORKFLOW] Nova tarefa gerada automaticamente: {nova_tarefa.obrigacao} ({nova_tarefa.cliente})")


def verificar_entrega_atrasada(tarefa: models.Tarefa, data_referencia: Optional[datetime.date] = None) -> bool:
    """Detecta se a entrega foi realizada com atraso, considerando regras de isenção temporária."""
    hoje = data_referencia or datetime.date.today()
    entrega_atrasada = bool(tarefa.vencimento and hoje > tarefa.vencimento)
    
    # Isenção temporária do departamento CONTABIL até 31/08/2026
    _depto = (tarefa.departamento or "").upper().replace("Á", "A").replace("É", "E").replace("Ó", "O").replace("Ú", "U")
    if _depto == "CONTABIL" and hoje <= datetime.date(2026, 8, 31):
        entrega_atrasada = False
        
    return entrega_atrasada


def aplicar_filtros_permissao_usuario(query, current_user: models.Usuario):
    """Aplica restrições de permissão por equipe/usuário para perfis comuns (não ADMIN/MASTER)."""
    if current_user.nivel in ['ADMIN', 'MASTER']:
        return query

    nomes_equipes = [eq.equipe.nome for eq in current_user.equipes]
    deptos_equipes = [eq.equipe.departamento for eq in current_user.equipes if eq.equipe.departamento]
    
    filtros_resp = [current_user.nome, current_user.email] + nomes_equipes
    filtros_resp = [f for f in filtros_resp if f]
    
    condicoes = []
    if filtros_resp:
        condicoes.append(or_(*[models.Tarefa.responsavel.ilike(f"%{f}%") for f in filtros_resp]))
    
    if deptos_equipes:
        # Tarefas não atribuídas ou do SISTEMA dentro dos departamentos do usuário
        condicoes.append(
            models.Tarefa.departamento.in_(deptos_equipes) &
            (
                models.Tarefa.responsavel.is_(None) |
                (models.Tarefa.responsavel == '') |
                models.Tarefa.responsavel.ilike('SISTEMA%')
            )
        )
        
    if condicoes:
        return query.filter(or_(*condicoes))
    else:
        return query.filter(models.Tarefa.responsavel == None)


def enriquecer_tarefas_com_regras(tarefas_raw: list, db: Session, tenant_id: str) -> list:
    """Mapeia flags de revisão e comprovante nas tarefas consultando as regras de obrigação ativas."""
    regras_db = db.query(
        models.RegraObrigacao.obrigacao_id, 
        models.RegraObrigacao.revisao, 
        models.RegraObrigacao.exige_comprovante
    ).filter(
        models.RegraObrigacao.tenant_id == tenant_id,
        models.RegraObrigacao.status == 'ATIVO'
    ).all()
    revisao_map = {r[0]: str(r[1]).strip().upper() for r in regras_db if r[0] and r[1]}
    comprovante_map = {r[0]: bool(r[2]) for r in regras_db if r[0]}
    
    tarefas = []
    for t in tarefas_raw:
        rev = revisao_map.get(t.obrigacao_id)
        t.precisa_revisao_flag = 'S' if rev == 'S' else 'N'
        t.exige_comprovante_flag = 'S' if comprovante_map.get(t.obrigacao_id) else 'N'
        tarefas.append(t)
    return tarefas


def obter_dados_painel_tarefas(db: Session, current_user: models.Usuario) -> Dict[str, Any]:
    """Recupera todas as tarefas ativas do tenant e entidades auxiliares para o painel."""
    query = db.query(models.Tarefa).filter(
        models.Tarefa.tenant_id == current_user.tenant_id,
        models.Tarefa.status.in_(['PENDENTE', 'ATRASADO'])
    )
    query = aplicar_filtros_permissao_usuario(query, current_user)
    tarefas_raw = query.order_by(models.Tarefa.vencimento.asc()).limit(400).all()
    
    tarefas = enriquecer_tarefas_com_regras(tarefas_raw, db, current_user.tenant_id)
    
    clientes = db.query(models.Cliente).filter(
        models.Cliente.tenant_id == current_user.tenant_id, 
        models.Cliente.status == 'ATIVO'
    ).order_by(models.Cliente.cliente).all()
    
    usuarios = db.query(models.Usuario).filter(
        models.Usuario.tenant_id == current_user.tenant_id, 
        models.Usuario.ativo == True
    ).all()
    
    equipes = db.query(models.Equipe).filter(
        models.Equipe.tenant_id == current_user.tenant_id
    ).order_by(models.Equipe.nome).all()
    
    tipos_raw = db.query(models.TipoTarefaAvulsa).filter(
        models.TipoTarefaAvulsa.tenant_id == current_user.tenant_id,
        models.TipoTarefaAvulsa.status == 'ATIVO'
    ).order_by(models.TipoTarefaAvulsa.nome).all()
    tipos_avulsa = [t.nome for t in tipos_raw]
    
    deptos_raw = db.query(models.RegraObrigacao.departamento).filter(
        models.RegraObrigacao.tenant_id == current_user.tenant_id,
        models.RegraObrigacao.departamento != None
    ).distinct().all()
    departamentos = sorted(set(d[0] for d in deptos_raw if d[0]))
    
    return {
        "tarefas": tarefas,
        "clientes": clientes,
        "usuarios": usuarios,
        "equipes": equipes,
        "tipos_avulsa": tipos_avulsa,
        "departamentos": departamentos
    }


def pesquisar_tarefas_db(db: Session, current_user: models.Usuario, q: str = "") -> list:
    """Pesquisa dinâmica de tarefas pendentes e atrasadas por múltiplos termos."""
    query = db.query(models.Tarefa).outerjoin(
        models.Cliente,
        (models.Cliente.tenant_id == models.Tarefa.tenant_id) &
        (models.Cliente.id == models.Tarefa.cliente_id)
    ).outerjoin(
        models.Obrigacao,
        (models.Obrigacao.tenant_id == models.Tarefa.tenant_id) &
        (models.Obrigacao.id == models.Tarefa.obrigacao_id)
    ).filter(
        models.Tarefa.tenant_id == current_user.tenant_id,
        models.Tarefa.status.in_(['PENDENTE', 'ATRASADO'])
    )
    
    if q:
        termos = [t.strip() for t in q.split() if t.strip()]
        for termo in termos:
            search_term = f"%{termo}%"
            query = query.filter(or_(
                models.Cliente.cliente.ilike(search_term),
                models.Obrigacao.nome.ilike(search_term),
                models.Tarefa.responsavel.ilike(search_term),
                models.Tarefa.departamento.ilike(search_term),
                models.Tarefa.mes_ano.ilike(search_term)
            ))
        
    query = aplicar_filtros_permissao_usuario(query, current_user)
    tarefas_raw = query.order_by(models.Tarefa.vencimento.asc()).limit(100).all()
    return enriquecer_tarefas_com_regras(tarefas_raw, db, current_user.tenant_id)


def criar_tarefa_avulsa_db(
    db: Session,
    current_user: models.Usuario,
    cliente: str,
    obrigacao: str,
    vencimento: str,
    departamento: str = "AVULSA",
    responsavel: str = "",
    complemento: str = "",
    acao: str = "ENVIAR"
) -> bool:
    """Cria e persiste uma tarefa avulsa no banco de dados."""
    obrigacao_final = f"{obrigacao} - {complemento}" if complemento else obrigacao

    cliente_db = db.query(models.Cliente).filter(
        models.Cliente.tenant_id == current_user.tenant_id,
        models.Cliente.cliente == cliente
    ).first()
    if not cliente_db:
        raise HTTPException(status_code=400, detail="Cliente não encontrado")
    cliente_id = cliente_db.id

    obrigacao_db = db.query(models.Obrigacao).filter(
        models.Obrigacao.tenant_id == current_user.tenant_id,
        models.Obrigacao.nome == obrigacao_final
    ).first()
    if not obrigacao_db:
        obrigacao_db = db.query(models.Obrigacao).filter(
            models.Obrigacao.tenant_id == current_user.tenant_id,
            models.Obrigacao.nome.like(f"{obrigacao_final}%")
        ).first()
    if not obrigacao_db:
        obrigacao_db = models.Obrigacao(
            tenant_id=current_user.tenant_id,
            nome=obrigacao_final,
            departamento=departamento,
            status="ATIVO"
        )
        db.add(obrigacao_db)
        db.flush()

    obrigacao_id = obrigacao_db.id

    nova_tarefa = models.Tarefa(
        tenant_id=current_user.tenant_id,
        mes_ano=datetime.datetime.strptime(vencimento, '%Y-%m-%d').strftime('%m/%Y'),
        cliente_id=cliente_id,
        obrigacao_id=obrigacao_id,
        vencimento=datetime.datetime.strptime(vencimento, '%Y-%m-%d').date(),
        departamento=departamento,
        status="PENDENTE",
        acao=acao,
        responsavel=responsavel,
        id_controle=f"AVULSA-{uuid.uuid4().hex[:8]}",
        nivel=1
    )
    db.add(nova_tarefa)
    db.commit()
    return True


def editar_tarefa_avulsa_db(
    db: Session,
    current_user: models.Usuario,
    tarefa_id: str,
    cliente: str,
    obrigacao: str,
    mes_ano: str,
    vencimento: str,
    vencimento_legal: str,
    departamento: str
) -> Dict[str, Any]:
    """Edita uma tarefa avulsa existente no banco de dados (restrito a ADMIN/MASTER)."""
    if current_user.nivel not in ['ADMIN', 'MASTER']:
        raise HTTPException(status_code=403, detail="Apenas administradores podem editar tarefas.")
        
    tarefa = db.query(models.Tarefa).filter(
        models.Tarefa.id == tarefa_id,
        models.Tarefa.tenant_id == current_user.tenant_id
    ).first()
    
    if not tarefa:
        tarefa = db.query(models.HistoricoTarefa).filter(
            models.HistoricoTarefa.id == tarefa_id,
            models.HistoricoTarefa.tenant_id == current_user.tenant_id
        ).first()
        
    if not tarefa:
        raise HTTPException(status_code=404, detail="Tarefa não encontrada")
        
    if not tarefa.id_controle or not tarefa.id_controle.startswith('AVULSA-'):
        return {"success": False, "message": "Apenas tarefas avulsas podem ser editadas por esta ferramenta.", "status_code": 400}
        
    if isinstance(tarefa, models.Tarefa):
        cliente_db = db.query(models.Cliente).filter(
            models.Cliente.tenant_id == current_user.tenant_id,
            models.Cliente.cliente == cliente
        ).first()
        if not cliente_db:
            return {"success": False, "message": "Cliente não encontrado.", "status_code": 400}
        tarefa.cliente_id = cliente_db.id

        obrigacao_db = db.query(models.Obrigacao).filter(
            models.Obrigacao.tenant_id == current_user.tenant_id,
            models.Obrigacao.nome == obrigacao
        ).first()
        if not obrigacao_db:
            obrigacao_db = db.query(models.Obrigacao).filter(
                models.Obrigacao.tenant_id == current_user.tenant_id,
                models.Obrigacao.nome.like(f"{obrigacao}%")
            ).first()
        if not obrigacao_db:
            obrigacao_db = models.Obrigacao(
                tenant_id=current_user.tenant_id,
                nome=obrigacao,
                departamento=departamento,
                status="ATIVO"
            )
            db.add(obrigacao_db)
            db.flush()
        tarefa.obrigacao_id = obrigacao_db.id
    else:
        tarefa.cliente = cliente
        tarefa.obrigacao = obrigacao
        
    tarefa.mes_ano = mes_ano
    tarefa.departamento = departamento
    if vencimento:
        tarefa.vencimento = datetime.datetime.strptime(vencimento, '%Y-%m-%d').date()
    if vencimento_legal:
        tarefa.vencimento_legal = datetime.datetime.strptime(vencimento_legal, '%Y-%m-%d').date()
    
    db.commit()
    return {"success": True, "message": "Tarefa avulsa editada com sucesso.", "status_code": 200}
