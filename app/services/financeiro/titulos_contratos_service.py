"""Serviço gerencial de Contas a Receber/Pagar, Contratos Próprios e Conciliação Bancária."""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Dict, List, Optional
from uuid import UUID
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.timezone import agora_br, hoje_br
from app.models.cliente import Cliente
from app.models.financeiro import FinanceiroContrato, FinanceiroTitulo
from app.models.financeiro_gerencial import (
    FinanceiroFornecedor,
    FinanceiroMovimentacao,
    FinanceiroPlanoConta,
)


def listar_titulos_gerenciais(
    db: Session,
    tenant_id: UUID,
    natureza: Optional[str] = None,
    status: Optional[str] = None,
    origem: Optional[str] = None,
    busca: Optional[str] = None,
    data_inicio: Optional[date] = None,
    data_fim: Optional[date] = None,
    plano_conta_id: Optional[UUID] = None,
    limit: int = 150,
) -> Dict:
    """Lista títulos a receber e a pagar com totais resumidos."""
    q = (
        db.query(FinanceiroTitulo, Cliente.cliente, FinanceiroPlanoConta.codigo, FinanceiroPlanoConta.nome)
        .outerjoin(Cliente, FinanceiroTitulo.cliente_id == Cliente.id)
        .outerjoin(FinanceiroPlanoConta, FinanceiroTitulo.plano_conta_id == FinanceiroPlanoConta.id)
        .filter(FinanceiroTitulo.tenant_id == tenant_id)
    )
    if natureza in ("receber", "pagar"):
        q = q.filter(FinanceiroTitulo.natureza == natureza)
    if status and status != "todos":
        if status == "em_aberto":
            q = q.filter(FinanceiroTitulo.status.in_(["aberto", "vencido"]))
        else:
            q = q.filter(FinanceiroTitulo.status == status)
    if origem:
        q = q.filter(FinanceiroTitulo.origem == origem)
    if data_inicio:
        q = q.filter(FinanceiroTitulo.data_vencimento >= data_inicio)
    if data_fim:
        q = q.filter(FinanceiroTitulo.data_vencimento <= data_fim)
    if plano_conta_id:
        q = q.filter(FinanceiroTitulo.plano_conta_id == plano_conta_id)
    if busca and busca.strip():
        termo = f"%{busca.strip()}%"
        q = q.filter(
            or_(
                Cliente.cliente.ilike(termo),
                FinanceiroTitulo.fornecedor_nome.ilike(termo),
                FinanceiroTitulo.descricao.ilike(termo),
                FinanceiroTitulo.numero_documento.ilike(termo),
            )
        )

    ordenacao = (
        FinanceiroTitulo.data_vencimento.asc()
        if natureza == "pagar"
        else FinanceiroTitulo.data_vencimento.desc()
    )
    rows = q.order_by(ordenacao).limit(limit).all()
    total_receber_aberto = 0.0
    total_pagar_aberto = 0.0
    itens: List[Dict] = []
    for tit, cli_nome, plano_cod, plano_nome in rows:
        val = float(tit.valor or 0)
        nat = getattr(tit, "natureza", "receber") or "receber"
        if tit.status in ("aberto", "vencido"):
            if nat == "pagar":
                total_pagar_aberto += val
            else:
                total_receber_aberto += val
        itens.append(
            {
                "id": str(tit.id),
                "natureza": nat,
                "origem": getattr(tit, "origem", "omie") or "omie",
                "parte_nome": cli_nome or getattr(tit, "fornecedor_nome", None) or "-",
                "cliente_id": str(tit.cliente_id) if tit.cliente_id else None,
                "fornecedor_id": str(tit.fornecedor_id) if getattr(tit, "fornecedor_id", None) else None,
                "plano_conta_id": str(tit.plano_conta_id) if tit.plano_conta_id else None,
                "plano_label": f"{plano_cod} · {plano_nome}" if plano_cod else None,
                "numero_documento": tit.numero_documento or "-",
                "descricao": getattr(tit, "descricao", None) or "",
                "parcela": getattr(tit, "parcela", None),
                "valor": val,
                "juros": float(getattr(tit, "juros", 0) or 0),
                "desconto": float(getattr(tit, "desconto", 0) or 0),
                "valor_pago": float(tit.valor_pago) if getattr(tit, "valor_pago", None) is not None else None,
                "data_vencimento": tit.data_vencimento.isoformat() if tit.data_vencimento else None,
                "data_pagamento": tit.data_pagamento.isoformat() if tit.data_pagamento else None,
                "status": tit.status,
                "codigo_lancamento_omie": getattr(tit, "codigo_lancamento_omie", None),
                "link_boleto": getattr(tit, "link_boleto", None),
                "pix_copia_cola": getattr(tit, "pix_copia_cola", None),
                "codigo_barras": getattr(tit, "codigo_barras", None),
            }
        )

    return {
        "resumo": {
            "total_receber_aberto": round(total_receber_aberto, 2),
            "total_pagar_aberto": round(total_pagar_aberto, 2),
            "quantidade": len(itens),
        },
        "itens": itens,
    }


def baixar_titulo_gerencial(
    db: Session,
    tenant_id: UUID,
    titulo_id: UUID,
    data_pagamento: date,
    valor_pago: Optional[Decimal],
    conta_bancaria_id: Optional[UUID],
    criado_por: str,
    gerar_movimentacao: bool = True,
    juros: Decimal = Decimal("0"),
    desconto: Decimal = Decimal("0"),
) -> FinanceiroTitulo:
    """Efetua baixa de título (receber/pagar) e opcionalmente gera movimentação bancária conciliada."""
    titulo = (
        db.query(FinanceiroTitulo)
        .filter(FinanceiroTitulo.id == titulo_id, FinanceiroTitulo.tenant_id == tenant_id)
        .first()
    )
    if not titulo:
        raise ValueError("Título não encontrado.")
    if titulo.status == "cancelado":
        raise ValueError("Não é possível baixar um título cancelado.")

    juros_abs = abs(Decimal(juros or 0))
    desconto_abs = abs(Decimal(desconto or 0))
    if valor_pago is not None:
        valor_final = abs(Decimal(valor_pago))
    else:
        valor_final = max(Decimal("0.01"), abs(Decimal(titulo.valor)) + juros_abs - desconto_abs)

    titulo.status = "pago"
    titulo.data_pagamento = data_pagamento
    titulo.juros = juros_abs
    titulo.desconto = desconto_abs
    titulo.valor_pago = valor_final
    if conta_bancaria_id:
        titulo.conta_bancaria_id = conta_bancaria_id
    titulo.atualizado_em = agora_br()

    if gerar_movimentacao and conta_bancaria_id:
        nat = getattr(titulo, "natureza", "receber") or "receber"
        tipo_mov = "entrada" if nat == "receber" else "saida"
        desc = (
            getattr(titulo, "descricao", None)
            or getattr(titulo, "fornecedor_nome", None)
            or f"Baixa título {titulo.numero_documento or titulo.id}"
        )
        db.add(
            FinanceiroMovimentacao(
                tenant_id=tenant_id,
                conta_bancaria_id=conta_bancaria_id,
                plano_conta_id=getattr(titulo, "plano_conta_id", None),
                cliente_id=titulo.cliente_id,
                titulo_id=titulo.id,
                origem=getattr(titulo, "origem", "saas") or "saas",
                tipo=tipo_mov,
                valor=valor_final,
                data_competencia=titulo.data_vencimento or data_pagamento,
                data_caixa=data_pagamento,
                descricao=desc[:500],
                afeta_resultado=True,
                conciliado=True,
                criado_por=criado_por,
                criado_em=agora_br(),
            )
        )

    db.commit()
    return titulo


def conciliar_movimento_com_titulo(
    db: Session,
    tenant_id: UUID,
    mov_id: UUID,
    titulo_id: UUID,
) -> Dict:
    """Vincula movimentação do extrato a um título em aberto e efetua sua baixa automática."""
    mov = (
        db.query(FinanceiroMovimentacao)
        .filter(FinanceiroMovimentacao.id == mov_id, FinanceiroMovimentacao.tenant_id == tenant_id)
        .first()
    )
    if not mov:
        raise ValueError("Movimentação bancária não encontrada.")
    if not getattr(mov, "afeta_resultado", True):
        raise ValueError("Transferências entre contas não podem ser conciliadas com títulos.")

    titulo = (
        db.query(FinanceiroTitulo)
        .filter(FinanceiroTitulo.id == titulo_id, FinanceiroTitulo.tenant_id == tenant_id)
        .first()
    )
    if not titulo:
        raise ValueError("Título não encontrado.")

    mov.titulo_id = titulo.id
    mov.conciliado = True
    if not mov.plano_conta_id and getattr(titulo, "plano_conta_id", None):
        mov.plano_conta_id = titulo.plano_conta_id
    if not mov.cliente_id and titulo.cliente_id:
        mov.cliente_id = titulo.cliente_id

    titulo.status = "pago"
    titulo.data_pagamento = mov.data_caixa or mov.data_competencia
    titulo.valor_pago = mov.valor
    titulo.conta_bancaria_id = mov.conta_bancaria_id
    titulo.atualizado_em = agora_br()

    db.commit()
    return {"movimentacao_id": str(mov.id), "titulo_id": str(titulo.id), "status": "conciliado"}


def gerar_titulo_de_contrato(
    db: Session,
    tenant_id: UUID,
    contrato_id: UUID,
    data_vencimento: date,
    numero_documento: Optional[str] = None,
) -> FinanceiroTitulo:
    """Gera um título a receber a partir de um contrato cadastrado no SaaS."""
    contrato = (
        db.query(FinanceiroContrato)
        .filter(FinanceiroContrato.id == contrato_id, FinanceiroContrato.tenant_id == tenant_id)
        .first()
    )
    if not contrato:
        raise ValueError("Contrato não encontrado.")

    doc = numero_documento or f"CTR-{contrato.numero_contrato or str(contrato.id)[:6]}-{data_vencimento.strftime('%m%Y')}"
    titulo = FinanceiroTitulo(
        tenant_id=tenant_id,
        natureza="receber",
        origem=getattr(contrato, "origem", "saas") or "saas",
        cliente_id=contrato.cliente_id,
        contrato_id=contrato.id,
        plano_conta_id=getattr(contrato, "plano_conta_id", None),
        numero_documento=doc[:64],
        descricao=getattr(contrato, "descricao", None) or f"Honorários contrato {contrato.numero_contrato or ''}".strip(),
        valor=contrato.valor_mensal,
        data_vencimento=data_vencimento,
        status="aberto",
        atualizado_em=agora_br(),
    )
    db.add(titulo)
    db.commit()
    db.refresh(titulo)
    return titulo


def atualizar_titulo_gerencial(
    db: Session,
    tenant_id: UUID,
    titulo_id: UUID,
    dados: Dict,
) -> FinanceiroTitulo:
    """Atualiza dados editáveis de um título em aberto/vencido."""
    titulo = (
        db.query(FinanceiroTitulo)
        .filter(FinanceiroTitulo.id == titulo_id, FinanceiroTitulo.tenant_id == tenant_id)
        .first()
    )
    if not titulo:
        raise ValueError("Título não encontrado.")
    if titulo.status == "pago":
        raise ValueError("Estorne a baixa antes de editar um título já pago.")

    for campo in ("cliente_id", "fornecedor_id", "plano_conta_id", "conta_bancaria_id", "numero_documento", "descricao"):
        if campo in dados:
            setattr(titulo, campo, dados[campo])
    if dados.get("fornecedor_nome") is not None:
        titulo.fornecedor_nome = (dados["fornecedor_nome"] or "").strip()[:180] or None
    if dados.get("valor") is not None:
        titulo.valor = abs(Decimal(dados["valor"]))
    if dados.get("data_vencimento") is not None:
        titulo.data_vencimento = dados["data_vencimento"]
        if titulo.status in ("aberto", "vencido"):
            titulo.status = "vencido" if titulo.data_vencimento < hoje_br() else "aberto"

    titulo.atualizado_em = agora_br()
    db.commit()
    return titulo


def cancelar_titulo_gerencial(db: Session, tenant_id: UUID, titulo_id: UUID) -> FinanceiroTitulo:
    titulo = (
        db.query(FinanceiroTitulo)
        .filter(FinanceiroTitulo.id == titulo_id, FinanceiroTitulo.tenant_id == tenant_id)
        .first()
    )
    if not titulo:
        raise ValueError("Título não encontrado.")
    if titulo.status == "pago":
        raise ValueError("Estorne a baixa antes de cancelar um título pago.")
    titulo.status = "cancelado"
    titulo.atualizado_em = agora_br()
    db.commit()
    return titulo


def estornar_baixa_titulo(db: Session, tenant_id: UUID, titulo_id: UUID) -> FinanceiroTitulo:
    """Reverte a baixa de um título pago e desvincula/remove movimentações geradas pela baixa."""
    titulo = (
        db.query(FinanceiroTitulo)
        .filter(FinanceiroTitulo.id == titulo_id, FinanceiroTitulo.tenant_id == tenant_id)
        .first()
    )
    if not titulo:
        raise ValueError("Título não encontrado.")
    if titulo.status != "pago":
        raise ValueError("Apenas títulos pagos podem ter a baixa estornada.")

    movs = (
        db.query(FinanceiroMovimentacao)
        .filter(
            FinanceiroMovimentacao.tenant_id == tenant_id,
            FinanceiroMovimentacao.titulo_id == titulo.id,
        )
        .all()
    )
    for m in movs:
        if getattr(m, "identificador_externo", None):
            m.titulo_id = None
            m.conciliado = False
        else:
            db.delete(m)

    hoje = hoje_br()
    titulo.status = "vencido" if (titulo.data_vencimento and titulo.data_vencimento < hoje) else "aberto"
    titulo.data_pagamento = None
    titulo.valor_pago = None
    titulo.juros = Decimal("0")
    titulo.desconto = Decimal("0")
    titulo.atualizado_em = agora_br()
    db.commit()
    return titulo


def atualizar_titulos_vencidos(db: Session, tenant_id: Optional[UUID] = None) -> int:
    """Marca automaticamente como 'vencido' todos os títulos em aberto cuja data de vencimento passou."""
    hoje = hoje_br()
    q = db.query(FinanceiroTitulo).filter(
        FinanceiroTitulo.status == "aberto",
        FinanceiroTitulo.data_vencimento < hoje,
    )
    if tenant_id is not None:
        q = q.filter(FinanceiroTitulo.tenant_id == tenant_id)
    atualizados = q.update({"status": "vencido", "atualizado_em": agora_br()}, synchronize_session=False)
    db.commit()
    return int(atualizados or 0)
