"""Router de consultas financeiras: Clientes Vinculados, Títulos (pagos/em aberto) e NFS-e com impressão."""
from __future__ import annotations

import html
from typing import Optional
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app import models
from app.api.deps import require_admin
from app.database import get_db
from app.models.cliente import Cliente
from app.models.financeiro import FinanceiroNFSe, FinanceiroTitulo, OmieClienteVinculo

router = APIRouter(prefix="/api/financeiro/consultas", tags=["Financeiro Consultas"])


@router.get("/clientes-vinculados")
def listar_clientes_vinculados(
    q: Optional[str] = Query(default=None),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    query = (
        db.query(OmieClienteVinculo, Cliente)
        .join(Cliente, OmieClienteVinculo.cliente_id == Cliente.id)
        .filter(OmieClienteVinculo.tenant_id == current_user.tenant_id)
    )
    if q and q.strip():
        termo = f"%{q.strip()}%"
        query = query.filter(or_(Cliente.cliente.ilike(termo), Cliente.cnpj.ilike(termo)))

    rows = query.order_by(Cliente.cliente.asc()).limit(limit).all()
    return [
        {
            "cliente_id": str(cli.id),
            "cliente_nome": cli.cliente,
            "cnpj": cli.cnpj or vinc.cnpj_cpf,
            "codigo_cliente_omie": vinc.codigo_cliente_omie,
        }
        for vinc, cli in rows
    ]


@router.get("/titulos")
def listar_titulos_consulta(
    cliente_id: Optional[UUID] = Query(default=None),
    status: Optional[str] = Query(default=None),
    q: Optional[str] = Query(default=None),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    query = (
        db.query(FinanceiroTitulo, Cliente)
        .join(Cliente, FinanceiroTitulo.cliente_id == Cliente.id)
        .filter(FinanceiroTitulo.tenant_id == current_user.tenant_id)
    )
    if cliente_id:
        query = query.filter(FinanceiroTitulo.cliente_id == cliente_id)
    if status and status != "todos":
        if status == "em_aberto":
            query = query.filter(FinanceiroTitulo.status.in_(["aberto", "vencido"]))
        else:
            query = query.filter(FinanceiroTitulo.status == status)
    if q and q.strip():
        termo = f"%{q.strip()}%"
        query = query.filter(
            or_(
                Cliente.cliente.ilike(termo),
                Cliente.cnpj.ilike(termo),
                FinanceiroTitulo.numero_documento.ilike(termo),
            )
        )

    rows = query.order_by(FinanceiroTitulo.data_vencimento.desc()).limit(limit).all()
    total_em_aberto = 0.0
    total_pago = 0.0
    itens = []
    for tit, cli in rows:
        val = float(tit.valor or 0)
        if tit.status in ("aberto", "vencido"):
            total_em_aberto += val
        elif tit.status == "pago":
            total_pago += val
        itens.append(
            {
                "id": str(tit.id),
                "cliente_id": str(cli.id) if cli else None,
                "cliente_nome": cli.cliente if cli else (tit.fornecedor_nome or "-"),
                "cnpj": cli.cnpj if cli else "",
                "numero_documento": tit.numero_documento or "-",
                "valor": val,
                "data_vencimento": tit.data_vencimento.isoformat() if tit.data_vencimento else None,
                "data_pagamento": tit.data_pagamento.isoformat() if tit.data_pagamento else None,
                "status": tit.status,
                "codigo_barras": tit.codigo_barras,
                "link_boleto": tit.link_boleto,
                "pix_copia_cola": tit.pix_copia_cola,
            }
        )

    return {
        "resumo": {
            "total_em_aberto": round(total_em_aberto, 2),
            "total_pago": round(total_pago, 2),
            "quantidade": len(itens),
        },
        "itens": itens,
    }


@router.get("/nfse")
def listar_nfse_consulta(
    cliente_id: Optional[UUID] = Query(default=None),
    status: Optional[str] = Query(default=None),
    q: Optional[str] = Query(default=None),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    query = (
        db.query(FinanceiroNFSe, Cliente)
        .join(Cliente, FinanceiroNFSe.cliente_id == Cliente.id)
        .filter(FinanceiroNFSe.tenant_id == current_user.tenant_id)
    )
    if cliente_id:
        query = query.filter(FinanceiroNFSe.cliente_id == cliente_id)
    if status and status != "todos":
        query = query.filter(FinanceiroNFSe.status == status)
    if q and q.strip():
        termo = f"%{q.strip()}%"
        query = query.filter(
            or_(
                Cliente.cliente.ilike(termo),
                Cliente.cnpj.ilike(termo),
                FinanceiroNFSe.numero_nfse.ilike(termo),
            )
        )

    rows = query.order_by(FinanceiroNFSe.data_emissao.desc().nullslast()).limit(limit).all()
    return [
        {
            "id": str(nf.id),
            "cliente_id": str(cli.id),
            "cliente_nome": cli.cliente,
            "cnpj": cli.cnpj or "",
            "codigo_nfse_omie": nf.codigo_nfse_omie,
            "numero_nfse": nf.numero_nfse or "-",
            "rps": nf.rps or "-",
            "valor": float(nf.valor or 0),
            "data_emissao": nf.data_emissao.isoformat() if nf.data_emissao else None,
            "status": nf.status,
            "url_pdf": nf.url_pdf,
            "url_xml": nf.url_xml,
        }
        for nf, cli in rows
    ]


@router.get("/nfse/{nfse_id}/imprimir")
def imprimir_nfse(
    nfse_id: UUID,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    row = (
        db.query(FinanceiroNFSe, Cliente)
        .join(Cliente, FinanceiroNFSe.cliente_id == Cliente.id)
        .filter(
            FinanceiroNFSe.id == nfse_id,
            FinanceiroNFSe.tenant_id == current_user.tenant_id,
        )
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="NFS-e não encontrada.")

    nf, cli = row
    if nf.url_pdf:
        return RedirectResponse(url=nf.url_pdf)

    numero = html.escape(nf.numero_nfse or "-")
    rps = html.escape(nf.rps or "-")
    cliente_nome = html.escape(cli.cliente or "-")
    cnpj = html.escape(cli.cnpj or "-")
    emissao = nf.data_emissao.strftime("%d/%m/%Y") if nf.data_emissao else "-"
    valor = f"R$ {float(nf.valor or 0):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    status_nf = html.escape((nf.status or "emitida").upper())
    cod_omie = html.escape(nf.codigo_nfse_omie or "-")

    pagina = f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<title>NFS-e {numero}</title>
<style>
  body {{ font-family: Arial, sans-serif; margin: 32px; color: #1e293b; }}
  .box {{ max-width: 720px; margin: auto; border: 1px solid #cbd5e1; border-radius: 8px; padding: 24px; }}
  .topo {{ display: flex; justify-content: space-between; border-bottom: 2px solid #0f172a; padding-bottom: 12px; margin-bottom: 18px; }}
  .grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin-bottom: 18px; }}
  .label {{ font-size: 11px; text-transform: uppercase; color: #64748b; }}
  .val {{ font-size: 15px; font-weight: bold; margin-top: 2px; }}
  @media print {{ .no-print {{ display: none; }} }}
</style>
</head>
<body>
<div class="box">
  <div class="topo">
    <div><div class="label">Documento Auxiliar / Espelho</div><h2 style="margin:4px 0 0">NFS-e Nº {numero}</h2></div>
    <div style="text-align:right"><div class="label">Status</div><div class="val">{status_nf}</div></div>
  </div>
  <div class="grid">
    <div><div class="label">Tomador / Cliente</div><div class="val">{cliente_nome}</div></div>
    <div><div class="label">CNPJ / CPF</div><div class="val">{cnpj}</div></div>
    <div><div class="label">Data de Emissão</div><div class="val">{emissao}</div></div>
    <div><div class="label">Valor do Serviço</div><div class="val">{valor}</div></div>
    <div><div class="label">RPS</div><div class="val">{rps}</div></div>
    <div><div class="label">Código Omie</div><div class="val">{cod_omie}</div></div>
  </div>
  <button class="no-print" onclick="window.print()" style="padding:10px 18px;background:#0284c7;color:#fff;border:none;border-radius:6px;cursor:pointer;">Imprimir / Salvar PDF</button>
</div>
</body>
</html>"""
    return HTMLResponse(content=pagina)
