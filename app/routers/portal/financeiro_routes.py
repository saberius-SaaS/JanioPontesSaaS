from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session
from sqlalchemy import text

from app import models
from app.database import get_db
from app.api.deps import require_cliente_login
from app.models import BalanceteAnalise
from ._shared import templates, is_cliente_mei

router = APIRouter()

@router.get("/portal/analise-financeira", response_class=HTMLResponse)
async def portal_analise_financeira(
    request: Request,
    db: Session = Depends(get_db),
    cliente_data: dict = Depends(require_cliente_login)
):
    cliente_nome = cliente_data["cliente"]
    tenant_id = cliente_data["tenant_id"]
    email_usuario = cliente_data.get("email_usuario", "")

    try:
        db.execute(text(f"SET LOCAL app.current_tenant = '{tenant_id}';"))
        db.execute(text("SET LOCAL app.bypass_rls = 'off';"))
    except Exception:
        pass

    cliente_id = cliente_data["cliente_id"]
    try:
        import uuid
        cliente_id_uuid = uuid.UUID(str(cliente_id))
    except Exception:
        cliente_id_uuid = cliente_id

    cliente = db.query(models.Cliente).filter(
        models.Cliente.id == cliente_id_uuid
    ).first()

    magic_link = cliente_data.get("magic_link", False)
    is_admin = cliente_data.get("is_admin", False)
    acesso_negado = False
    if not magic_link and not is_admin:
        if not cliente or not cliente.email_acesso_sensivel or not email_usuario:
            acesso_negado = True
        else:
            emails_permitidos = [e.strip().lower() for e in cliente.email_acesso_sensivel.split(",")]
            if email_usuario.strip().lower() not in emails_permitidos:
                acesso_negado = True

    is_mei = is_cliente_mei(db, cliente_id_uuid)

    if acesso_negado:
        return templates.TemplateResponse(request, "portal/analise_financeira.html", {
            "request": request,
            "cliente": cliente_nome,
            "acesso_negado": True,
            "dados_grafico": None,
            "is_mei": is_mei
        })

    # Busca balancetes do cliente
    balancetes = db.query(BalanceteAnalise).filter(
        BalanceteAnalise.cliente_id == cliente_id_uuid,
        BalanceteAnalise.disponibilizado_cliente == True
    ).order_by(BalanceteAnalise.mes_ano.asc()).all()

    if not balancetes:
        return templates.TemplateResponse(request, "portal/analise_financeira.html", {
            "request": request,
            "cliente": cliente_nome,
            "dados": [],
            "ultimo": None,
            "resumo_ia": "<p>Nenhuma análise contábil disponível ainda.</p>",
            "is_mei": is_mei
        })

    ultimo = balancetes[-1]
    resumo_ia = ultimo.resumo_ia if ultimo.resumo_ia else ""

    labels = [b.mes_ano for b in balancetes]

    # Dados para gráficos e tabelas dos 3 pilares
    dados_financeiro = {
        "labels": labels,
        "caixa": [float(b.saldo_caixa) for b in balancetes],
        "ativo_circ": [float(b.ativo_circulante) for b in balancetes],
        "passivo_circ": [float(b.passivo_circulante) for b in balancetes],
        "patrimonio": [float(b.patrimonio_liquido) for b in balancetes],
        "liquidez": [float(b.liquidez_corrente) if b.liquidez_corrente else 0 for b in balancetes],
        "ccl": [float(b.ativo_circulante) - float(b.passivo_circulante) for b in balancetes],
        "liq_geral": [(float(b.ativo_circulante) + float(b.ativo_nao_circulante)) / (float(b.passivo_circulante) + float(b.passivo_nao_circulante)) if (float(b.passivo_circulante) + float(b.passivo_nao_circulante)) > 0 else 0 for b in balancetes],
        "endividamento": [(float(b.passivo_circulante) + float(b.passivo_nao_circulante)) / float(b.patrimonio_liquido) * 100 if float(b.patrimonio_liquido) > 0 else 0 for b in balancetes],
        "comp_endividamento": [float(b.passivo_circulante) / (float(b.passivo_circulante) + float(b.passivo_nao_circulante)) * 100 if (float(b.passivo_circulante) + float(b.passivo_nao_circulante)) > 0 else 0 for b in balancetes],
    }

    dados_economico = {
        "labels": labels,
        "receita": [float(b.receita_bruta) for b in balancetes],
        "ebitda": [float(b.ebitda) if b.ebitda else 0 for b in balancetes],
        "lucro": [float(b.lucro_liquido) for b in balancetes],
        "margem": [round(float(b.margem_ebitda) * 100, 2) if b.margem_ebitda else 0 for b in balancetes],
        "resultado_fin": [float(b.resultado_financeiro) for b in balancetes],
        "margem_liquida": [float(b.lucro_liquido) / float(b.receita_bruta) * 100 if float(b.receita_bruta) > 0 else 0 for b in balancetes],
        "roe": [float(b.lucro_liquido) / float(b.patrimonio_liquido) * 100 if float(b.patrimonio_liquido) > 0 else 0 for b in balancetes],
        "roa": [float(b.lucro_liquido) / (float(b.ativo_circulante) + float(b.ativo_nao_circulante)) * 100 if (float(b.ativo_circulante) + float(b.ativo_nao_circulante)) > 0 else 0 for b in balancetes],
    }

    dados_operacional = {
        "labels": labels,
        "receita": [float(b.receita_bruta) for b in balancetes],
        "impostos": [float(b.deducoes_impostos) for b in balancetes],
        "cmv": [float(b.cmv) for b in balancetes],
        "desp_oper": [float(b.despesas_operacionais) for b in balancetes],
        "desp_pessoal": [float(b.despesas_pessoal) for b in balancetes],
        "deprec": [float(b.depreciacao_amortizacao) for b in balancetes],
        "margem_contrib": [(float(b.receita_bruta) - float(b.deducoes_impostos) - float(b.cmv)) / float(b.receita_bruta) * 100 if float(b.receita_bruta) > 0 else 0 for b in balancetes],
        "peso_trib": [float(b.deducoes_impostos) / float(b.receita_bruta) * 100 if float(b.receita_bruta) > 0 else 0 for b in balancetes],
        "rep_pessoal": [float(b.despesas_pessoal) / float(b.receita_bruta) * 100 if float(b.receita_bruta) > 0 else 0 for b in balancetes],
        "runway": [float(b.saldo_caixa) / (float(b.despesas_operacionais) + float(b.despesas_pessoal)) if (float(b.despesas_operacionais) + float(b.despesas_pessoal)) > 0 else 0 for b in balancetes],
    }

    # Tabela comparativa completa (mais recente primeiro)
    tabela = []
    for b in reversed(balancetes):
        rec = float(b.receita_bruta)
        desp_total = float(b.despesas_operacionais) + float(b.despesas_pessoal) + float(b.cmv) + float(b.deducoes_impostos)
        ativo_total = float(b.ativo_circulante) + float(b.ativo_nao_circulante)
        passivo_total = float(b.passivo_circulante) + float(b.passivo_nao_circulante)
        patrimonio = float(b.patrimonio_liquido)
        lucro = float(b.lucro_liquido)
        
        tabela.append({
            "mes_ano": b.mes_ano,
            "receita": rec,
            "cmv": float(b.cmv),
            "impostos": float(b.deducoes_impostos),
            "desp_oper": float(b.despesas_operacionais),
            "desp_pessoal": float(b.despesas_pessoal),
            "ebitda": float(b.ebitda) if b.ebitda else 0,
            "margem_ebitda": float(b.margem_ebitda) if b.margem_ebitda else 0,
            "lucro": lucro,
            "caixa": float(b.saldo_caixa),
            "ativo_circ": float(b.ativo_circulante),
            "passivo_circ": float(b.passivo_circulante),
            "patrimonio": patrimonio,
            "liquidez": float(b.liquidez_corrente) if b.liquidez_corrente else 0,
            "comprometimento": round((desp_total / rec * 100), 1) if rec else 0,
            "ccl": float(b.ativo_circulante) - float(b.passivo_circulante),
            "liq_geral": ativo_total / passivo_total if passivo_total > 0 else 0,
            "endividamento": (passivo_total / patrimonio * 100) if patrimonio > 0 else 0,
            "comp_endividamento": (float(b.passivo_circulante) / passivo_total * 100) if passivo_total > 0 else 0,
            "margem_liquida": (lucro / rec * 100) if rec > 0 else 0,
            "roe": (lucro / patrimonio * 100) if patrimonio > 0 else 0,
            "roa": (lucro / ativo_total * 100) if ativo_total > 0 else 0,
            "margem_contrib": ((rec - float(b.deducoes_impostos) - float(b.cmv)) / rec * 100) if rec > 0 else 0,
            "peso_trib": (float(b.deducoes_impostos) / rec * 100) if rec > 0 else 0,
            "rep_pessoal": (float(b.despesas_pessoal) / rec * 100) if rec > 0 else 0,
            "runway": float(b.saldo_caixa) / (float(b.despesas_operacionais) + float(b.despesas_pessoal)) if (float(b.despesas_operacionais) + float(b.despesas_pessoal)) > 0 else 0,
        })

    # KPIs do último período
    ult_rec = float(ultimo.receita_bruta)
    ult_desp = float(ultimo.despesas_operacionais) + float(ultimo.despesas_pessoal)
    kpis = {
        "mes_ano": ultimo.mes_ano,
        "receita": ult_rec,
        "ebitda": float(ultimo.ebitda) if ultimo.ebitda else 0,
        "lucro": float(ultimo.lucro_liquido),
        "margem": round(float(ultimo.margem_ebitda) * 100, 2) if ultimo.margem_ebitda else 0,
        "caixa": float(ultimo.saldo_caixa),
        "liquidez": float(ultimo.liquidez_corrente) if ultimo.liquidez_corrente else 0,
        "patrimonio": float(ultimo.patrimonio_liquido),
        "comprometimento": round((ult_desp / ult_rec * 100), 1) if ult_rec else 0,
    }

    return templates.TemplateResponse(request, "portal/analise_financeira.html", {
        "request": request,
        "cliente": cliente_nome,
        "kpis": kpis,
        "dados_financeiro": dados_financeiro,
        "dados_economico": dados_economico,
        "dados_operacional": dados_operacional,
        "tabela": tabela,
        "resumo_ia": resumo_ia,
        "is_mei": is_mei
    })
