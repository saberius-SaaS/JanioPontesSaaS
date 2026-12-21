"""Serviço de Auditoria, Diagnóstico e Reconciliação de Extrato OFX vs. Movimentações do SaaS."""
from __future__ import annotations

import hashlib
from datetime import date, timedelta
from decimal import Decimal
from typing import Dict, List, Optional
from uuid import UUID
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.timezone import agora_br
from app.models.financeiro_gerencial import FinanceiroContaBancaria, FinanceiroMovimentacao
from app.services.financeiro.ofx_importer import (
    extrair_metadados_ofx,
    parse_transacoes_ofx,
    verificar_compatibilidade_conta_ofx,
)
from app.services.financeiro.regras_classificacao_service import (
    carregar_regras_ativas,
    encontrar_plano_por_regra,
)


def _calcular_saldo_conta_ate(
    db: Session,
    tenant_id: UUID,
    conta: FinanceiroContaBancaria,
    data_limite: Optional[date] = None,
) -> Decimal:
    """Calcula o saldo da conta no SaaS somando saldo_inicial + entradas - saídas até data_limite."""
    q = db.query(
        FinanceiroMovimentacao.tipo,
        func.coalesce(func.sum(FinanceiroMovimentacao.valor), 0),
    ).filter(
        FinanceiroMovimentacao.tenant_id == tenant_id,
        FinanceiroMovimentacao.conta_bancaria_id == conta.id,
    )
    if data_limite is not None:
        q = q.filter(FinanceiroMovimentacao.data_competencia <= data_limite)
    totais = dict(q.group_by(FinanceiroMovimentacao.tipo).all())
    entradas = Decimal(str(totais.get("entrada", 0) or 0))
    saidas = Decimal(str(totais.get("saida", 0) or 0))
    saldo_ini = Decimal(str(conta.saldo_inicial or 0))
    return (saldo_ini + entradas - saidas).quantize(Decimal("0.01"))


def _extrair_fitid_tx(tx: Dict) -> Optional[str]:
    if tx.get("fitid"):
        return str(tx["fitid"])
    ident = str(tx.get("identificador_externo") or "")
    if ident.startswith("ofx:"):
        return ident[4:] or None
    return ident or None


def _hash_tx_ofx(conta_id: UUID, tx: Dict) -> str:
    chave = f"{conta_id}|{tx['data'].isoformat()}|{tx['tipo']}|{tx['valor']}|{_extrair_fitid_tx(tx) or tx['descricao']}"
    return hashlib.sha256(chave.encode("utf-8")).hexdigest()[:48]


def diagnosticar_extrato_ofx(
    db: Session,
    tenant_id: UUID,
    conta_id: UUID,
    conteudo_bytes: bytes,
) -> Dict:
    """Cruza um arquivo OFX completo com as movimentações do SaaS no período e aponta diferenças."""
    conta = (
        db.query(FinanceiroContaBancaria)
        .filter(
            FinanceiroContaBancaria.id == conta_id,
            FinanceiroContaBancaria.tenant_id == tenant_id,
        )
        .first()
    )
    if not conta:
        raise ValueError("Conta bancária não encontrada.")

    meta = extrair_metadados_ofx(conteudo_bytes)
    transacoes = parse_transacoes_ofx(conteudo_bytes)
    compat_erro = verificar_compatibilidade_conta_ofx(conta, meta)

    dt_inicio = date.fromisoformat(meta["dt_start"]) if meta.get("dt_start") else None
    dt_fim = date.fromisoformat(meta["dt_end"]) if meta.get("dt_end") else None
    if transacoes:
        datas_tx = [t["data"] for t in transacoes]
        if dt_inicio is None or min(datas_tx) < dt_inicio:
            dt_inicio = min(datas_tx)
        if dt_fim is None or max(datas_tx) > dt_fim:
            dt_fim = max(datas_tx)

    dt_asof = date.fromisoformat(meta["dt_asof"]) if meta.get("dt_asof") else dt_fim

    movs_saas: List[FinanceiroMovimentacao] = []
    if dt_inicio and dt_fim:
        movs_saas = (
            db.query(FinanceiroMovimentacao)
            .filter(
                FinanceiroMovimentacao.tenant_id == tenant_id,
                FinanceiroMovimentacao.conta_bancaria_id == conta.id,
                FinanceiroMovimentacao.data_competencia >= dt_inicio,
                FinanceiroMovimentacao.data_competencia <= dt_fim,
            )
            .order_by(FinanceiroMovimentacao.data_competencia.asc(), FinanceiroMovimentacao.id.asc())
            .all()
        )

    usados_ofx = set()
    usados_saas = set()
    conciliados_count = 0

    # 1. Match exato por identificador_externo (ofx:<fitid>) ou hash
    saas_por_ext = {m.identificador_externo: m for m in movs_saas if m.identificador_externo}

    for idx, tx in enumerate(transacoes):
        h = _hash_tx_ofx(conta.id, tx)
        ext_tx = tx.get("identificador_externo")
        m = saas_por_ext.get(ext_tx) if ext_tx else None
        if not m:
            m = saas_por_ext.get(f"ofx:{h}")
        if m and m.id not in usados_saas:
            val_tx = Decimal(str(tx["valor"])).quantize(Decimal("0.01"))
            val_m = Decimal(str(m.valor or 0)).quantize(Decimal("0.01"))
            if val_tx == val_m and tx["tipo"] == m.tipo and tx["data"] == m.data_competencia:
                usados_ofx.add(idx)
                usados_saas.add(m.id)
                conciliados_count += 1

    # 2. Match exato por (data, tipo, valor)
    for idx, tx in enumerate(transacoes):
        if idx in usados_ofx:
            continue
        val_tx = Decimal(str(tx["valor"])).quantize(Decimal("0.01"))
        for m in movs_saas:
            if m.id in usados_saas:
                continue
            val_m = Decimal(str(m.valor or 0)).quantize(Decimal("0.01"))
            if m.data_competencia == tx["data"] and m.tipo == tx["tipo"] and val_m == val_tx:
                usados_ofx.add(idx)
                usados_saas.add(m.id)
                conciliados_count += 1
                break

    # 3. Divergentes: mesmo (tipo, valor) com data próxima (+/- 3 dias)
    divergentes: List[Dict] = []
    for idx, tx in enumerate(transacoes):
        if idx in usados_ofx:
            continue
        val_tx = Decimal(str(tx["valor"])).quantize(Decimal("0.01"))
        for m in movs_saas:
            if m.id in usados_saas:
                continue
            val_m = Decimal(str(m.valor or 0)).quantize(Decimal("0.01"))
            diff_dias = abs((m.data_competencia - tx["data"]).days)
            if m.tipo == tx["tipo"] and val_m == val_tx and 1 <= diff_dias <= 3:
                usados_ofx.add(idx)
                usados_saas.add(m.id)
                divergentes.append({
                    "motivo": f"Data diferente ({diff_dias}d)",
                    "ofx": {
                        "data": tx["data"].isoformat(),
                        "tipo": tx["tipo"],
                        "valor": float(val_tx),
                        "descricao": tx["descricao"],
                        "fitid": tx.get("fitid"),
                    },
                    "saas": {
                        "id": str(m.id),
                        "data_competencia": m.data_competencia.isoformat(),
                        "tipo": m.tipo,
                        "valor": float(val_m),
                        "descricao": m.descricao,
                        "origem": m.origem,
                    },
                })
                break

    faltantes = [
        {
            "data": tx["data"].isoformat(),
            "tipo": tx["tipo"],
            "valor": float(Decimal(str(tx["valor"])).quantize(Decimal("0.01"))),
            "descricao": tx["descricao"],
            "fitid": _extrair_fitid_tx(tx),
        }
        for idx, tx in enumerate(transacoes)
        if idx not in usados_ofx
    ]

    excedentes = [
        {
            "id": str(m.id),
            "data_competencia": m.data_competencia.isoformat(),
            "tipo": m.tipo,
            "valor": float(Decimal(str(m.valor or 0)).quantize(Decimal("0.01"))),
            "descricao": m.descricao,
            "origem": m.origem,
            "fitid": m.identificador_externo,
        }
        for m in movs_saas
        if m.id not in usados_saas
    ]

    saldo_saas_na_data = _calcular_saldo_conta_ate(db, tenant_id, conta, dt_asof)
    saldo_ofx = Decimal(str(meta["ledger_bal"])).quantize(Decimal("0.01")) if meta.get("ledger_bal") is not None else None
    diferenca = (saldo_ofx - saldo_saas_na_data).quantize(Decimal("0.01")) if saldo_ofx is not None else None

    return {
        "conta": {
            "id": str(conta.id),
            "nome": conta.nome,
            "banco": conta.banco_codigo,
            "saldo_inicial": float(conta.saldo_inicial or 0),
        },
        "periodo": {
            "dt_inicio": dt_inicio.isoformat() if dt_inicio else None,
            "dt_fim": dt_fim.isoformat() if dt_fim else None,
            "dt_asof": dt_asof.isoformat() if dt_asof else None,
        },
        "saldos": {
            "saldo_ofx_ledger": float(saldo_ofx) if saldo_ofx is not None else None,
            "saldo_saas_na_data": float(saldo_saas_na_data),
            "diferenca": float(diferenca) if diferenca is not None else None,
        },
        "resumo": {
            "total_ofx": len(transacoes),
            "total_saas": len(movs_saas),
            "conciliados": conciliados_count,
            "faltantes": len(faltantes),
            "excedentes": len(excedentes),
            "divergentes": len(divergentes),
        },
        "aviso_conta": compat_erro,
        "faltantes": faltantes,
        "excedentes": excedentes,
        "divergentes": divergentes,
    }


def aplicar_ajustes_auditoria_ofx(
    db: Session,
    tenant_id: UUID,
    conta_id: UUID,
    importar_faltantes: List[Dict],
    excluir_ids: List[UUID],
    editar_itens: List[Dict],
    ajuste_saldo: Optional[Dict] = None,
) -> Dict:
    """Aplica em lote os ajustes selecionados na auditoria OFX (importar, excluir, editar, ajustar saldo)."""
    conta = (
        db.query(FinanceiroContaBancaria)
        .filter(
            FinanceiroContaBancaria.id == conta_id,
            FinanceiroContaBancaria.tenant_id == tenant_id,
        )
        .first()
    )
    if not conta:
        raise ValueError("Conta bancária não encontrada.")

    importados = 0
    excluidos = 0
    editados = 0
    ajuste_criado = False

    if importar_faltantes:
        regras = carregar_regras_ativas(db, tenant_id)
        for item in importar_faltantes:
            dt = date.fromisoformat(item["data"])
            val = Decimal(str(item["valor"])).quantize(Decimal("0.01"))
            tipo = item["tipo"]
            desc = (item.get("descricao") or "Lançamento OFX")[:255]
            fitid = item.get("fitid")
            h = _hash_tx_ofx(conta.id, {"data": dt, "tipo": tipo, "valor": val, "fitid": fitid, "descricao": desc})
            ident_ext = f"ofx:{fitid[:100]}" if fitid else f"ofx:{h}"
            existe = (
                db.query(FinanceiroMovimentacao.id)
                .filter(
                    FinanceiroMovimentacao.tenant_id == tenant_id,
                    FinanceiroMovimentacao.conta_bancaria_id == conta.id,
                    FinanceiroMovimentacao.identificador_externo == ident_ext,
                )
                .first()
            )
            if existe:
                continue
            plano_id = encontrar_plano_por_regra(regras, desc, tipo)
            mov = FinanceiroMovimentacao(
                tenant_id=tenant_id,
                conta_bancaria_id=conta.id,
                plano_conta_id=plano_id,
                data_competencia=dt,
                data_caixa=dt,
                tipo=tipo,
                valor=val,
                descricao=desc,
                origem="ofx",
                identificador_externo=ident_ext,
                afeta_resultado=True,
                conciliado=True,
            )
            db.add(mov)
            importados += 1

    if excluir_ids:
        excluidos = (
            db.query(FinanceiroMovimentacao)
            .filter(
                FinanceiroMovimentacao.tenant_id == tenant_id,
                FinanceiroMovimentacao.conta_bancaria_id == conta.id,
                FinanceiroMovimentacao.id.in_(excluir_ids),
            )
            .delete(synchronize_session=False)
        )

    if editar_itens:
        for ed in editar_itens:
            m = (
                db.query(FinanceiroMovimentacao)
                .filter(
                    FinanceiroMovimentacao.id == UUID(str(ed["id"])),
                    FinanceiroMovimentacao.tenant_id == tenant_id,
                    FinanceiroMovimentacao.conta_bancaria_id == conta.id,
                )
                .first()
            )
            if not m:
                continue
            if ed.get("data_competencia"):
                m.data_competencia = date.fromisoformat(ed["data_competencia"])
            if ed.get("valor") is not None:
                m.valor = Decimal(str(ed["valor"])).quantize(Decimal("0.01"))
            if ed.get("tipo") in ("entrada", "saida"):
                m.tipo = ed["tipo"]
            if ed.get("descricao"):
                m.descricao = str(ed["descricao"])[:255]
            editados += 1

    if ajuste_saldo and ajuste_saldo.get("valor_diferenca"):
        diff = Decimal(str(ajuste_saldo["valor_diferenca"])).quantize(Decimal("0.01"))
        if diff != Decimal("0.00"):
            dt_aj = (
                date.fromisoformat(ajuste_saldo["data"])
                if ajuste_saldo.get("data")
                else agora_br().date()
            )
            tipo_aj = "entrada" if diff > 0 else "saida"
            val_aj = abs(diff)
            desc_aj = (ajuste_saldo.get("descricao") or "Ajuste de conciliação OFX")[:255]
            db.add(
                FinanceiroMovimentacao(
                    tenant_id=tenant_id,
                    conta_bancaria_id=conta.id,
                    data_competencia=dt_aj,
                    data_caixa=dt_aj,
                    tipo=tipo_aj,
                    valor=val_aj,
                    descricao=desc_aj,
                    origem="ajuste_conciliacao",
                    afeta_resultado=False,
                    conciliado=True,
                )
            )
            ajuste_criado = True

    db.commit()
    return {
        "importados": importados,
        "excluidos": excluidos,
        "editados": editados,
        "ajuste_criado": ajuste_criado,
    }
