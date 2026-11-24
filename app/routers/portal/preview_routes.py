import re
import urllib.parse
import uuid
from collections import defaultdict
from datetime import timezone

from fastapi import APIRouter, Depends, Request, HTTPException
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session
from sqlalchemy import text

from app import models
from app.database import get_db
from app.api.deps import require_admin
from app.models import BalanceteAnalise
from app.core.timezone import BRT as _tz_brasilia
from ._shared import templates, meses_pt, is_cliente_mei

router = APIRouter()

# ==========================================
# Administrador - Visualização do Portal do Cliente
# ==========================================

@router.get("/portal/preview/{cliente_id}", response_class=HTMLResponse)
async def portal_preview_dashboard(
    request: Request,
    cliente_id: str,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin)
):
    """
    Visualização do dashboard do portal do cliente pelo Administrador (modo leitura).
    """
    try:
        c_uuid = uuid.UUID(cliente_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="ID de cliente inválido")

    # Bypass RLS para buscar o cliente de qualquer tenant
    try:
        db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
    except Exception:
        pass

    cliente = db.query(models.Cliente).filter(models.Cliente.id == c_uuid).first()
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente não encontrado")

    cliente_nome = cliente.cliente

    query = db.query(models.Protocolo).filter(
        models.Protocolo.cliente_id == cliente.id
    )
    protocolos_db = query.order_by(models.Protocolo.data.desc()).limit(50).all()

    meses_grupos = defaultdict(list)

    # Buscar período (mes_ano) das tarefas vinculadas
    id_tarefas = [p.id_tarefa for p in protocolos_db if p.id_tarefa]
    mes_ano_lookup = {}
    if id_tarefas:
        tarefas_ref = db.query(models.Tarefa.id_controle, models.Tarefa.mes_ano).filter(
            models.Tarefa.id_controle.in_(id_tarefas)
        ).all()
        mes_ano_lookup = {t.id_controle: t.mes_ano for t in tarefas_ref}
        missing = [idt for idt in id_tarefas if idt not in mes_ano_lookup]
        if missing:
            hist_ref = db.query(models.HistoricoTarefa.id_controle, models.HistoricoTarefa.mes_ano).filter(
                models.HistoricoTarefa.id_controle.in_(missing)
            ).all()
            for h in hist_ref:
                mes_ano_lookup[h.id_controle] = h.mes_ano

    for p in protocolos_db:
        acao_tipo = (p.acao or "").upper()
        if acao_tipo in ["ARQUIVAR", "AUDITAR"]:
            continue

        link_bruto = p.link_arquivo or ""
        base_link = re.sub(r'\[.*?\]', '', link_bruto).strip()
        links = [l.strip() for l in base_link.split(' | ') if l.strip().startswith('http')]
        
        if acao_tipo != "COMUNICAR" and len(links) == 0:
            continue
        
        dt = p.data
        if dt and dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        if dt:
            dt = dt.astimezone(_tz_brasilia)
            mes_nome = meses_pt.get(dt.month, "")
            grupo_nome = f"{mes_nome} de {dt.year}"
        else:
            grupo_nome = "Anteriores"

        if acao_tipo == "COMUNICAR":
            mensagem_texto = p.link_arquivo.strip() if p.link_arquivo else ""
        else:
            mensagem_texto = ""

        safe_links = [f"/portal/download?url={urllib.parse.quote(l)}" for l in links]
        
        p_dict = {
            "id": p.id,
            "protocolo": p.protocolo,
            "obrigacao": p.obrigacao,
            "data_obj": dt,
            "lido": bool(p.conf_recto),
            "links": safe_links,
            "has_pdf": len(links) > 0 and any(".pdf" in l.lower() for l in links),
            "first_url": safe_links[0] if safe_links else None,
            "mes_ano": mes_ano_lookup.get(p.id_tarefa, ""),
            "acao": acao_tipo,
            "mensagem": mensagem_texto,
        }
        meses_grupos[grupo_nome].append(p_dict)

    return templates.TemplateResponse(request, "portal/dashboard.html", {
        "request": request,
        "cliente": cliente_nome,
        "meses_grupos": dict(meses_grupos),
        "preview_mode": True,
        "cliente_id": cliente_id,
        "is_mei": is_cliente_mei(db, c_uuid)
    })


@router.get("/portal/preview/{cliente_id}/repositorio", response_class=HTMLResponse)
async def portal_preview_repositorio(
    request: Request,
    cliente_id: str,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin)
):
    """
    Visualização do repositório legal do portal do cliente pelo Administrador (modo leitura).
    """
    try:
        c_uuid = uuid.UUID(cliente_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="ID de cliente inválido")

    try:
        db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
    except Exception:
        pass

    cliente = db.query(models.Cliente).filter(models.Cliente.id == c_uuid).first()
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente não encontrado")

    documentos_lista = []

    # Busca documentos do Repositório Legal
    docs_rep = db.query(models.DocumentoRepositorioLegal).filter(
        models.DocumentoRepositorioLegal.cliente_id == cliente.id,
        models.DocumentoRepositorioLegal.arquivo_url.isnot(None)
    ).all()
    for d in docs_rep:
        documentos_lista.append({
            "nome": d.nome_documento,
            "tipo": "Documento Legal",
            "vencimento": None,
            "url": d.arquivo_url
        })

    # Busca Certificados Digitais
    certificados = db.query(models.CertificadoDigital).filter(
        models.CertificadoDigital.cliente_id == cliente.id
    ).all()
    for c in certificados:
        documentos_lista.append({
            "nome": f"Certificado Digital - {c.tipo}",
            "tipo": "Certificado",
            "vencimento": c.vencimento.strftime("%d/%m/%Y") if c.vencimento else "Indeterminado",
            "url": None
        })

    # Busca Alvarás Sanitários
    alv_san = db.query(models.AlvaraSanitario).filter(
        models.AlvaraSanitario.cliente_id == cliente.id,
        models.AlvaraSanitario.arquivo_url.isnot(None)
    ).all()
    for d in alv_san:
        documentos_lista.append({
            "nome": "Alvará Sanitário",
            "tipo": "Alvará Sanitário",
            "vencimento": d.vencimento.strftime("%d/%m/%Y") if d.vencimento else "Indeterminado",
            "url": d.arquivo_url
        })

    # Busca Licenças de Localização
    lic_loc = db.query(models.LicencaLocalizacao).filter(
        models.LicencaLocalizacao.cliente_id == cliente.id,
        models.LicencaLocalizacao.arquivo_url.isnot(None)
    ).all()
    for d in lic_loc:
        documentos_lista.append({
            "nome": "Licença/Localização",
            "tipo": "Licença/Localização",
            "vencimento": d.vencimento.strftime("%d/%m/%Y") if d.vencimento else "Indeterminado",
            "url": d.arquivo_url
        })

    # Busca AVCBs
    avcb = db.query(models.AVCB).filter(
        models.AVCB.cliente_id == cliente.id,
        models.AVCB.arquivo_url.isnot(None)
    ).all()
    for d in avcb:
        documentos_lista.append({
            "nome": "AVCB (Bombeiros)",
            "tipo": "AVCB",
            "vencimento": d.vencimento.strftime("%d/%m/%Y") if d.vencimento else "Indeterminado",
            "url": d.arquivo_url
        })

    # Busca Inscrição Municipal
    insc_mun = db.query(models.InscricaoMunicipal).filter(
        models.InscricaoMunicipal.cliente_id == cliente.id,
        models.InscricaoMunicipal.arquivo_url.isnot(None)
    ).all()
    for d in insc_mun:
        documentos_lista.append({
            "nome": "Inscrição Municipal",
            "tipo": "Inscrição Municipal",
            "vencimento": d.vencimento.strftime("%d/%m/%Y") if d.vencimento else "Indeterminado",
            "url": d.arquivo_url
        })

    return templates.TemplateResponse(request, "portal/repositorio.html", {
        "request": request,
        "cliente": cliente.cliente,
        "acesso_negado": False,
        "documentos": documentos_lista,
        "preview_mode": True,
        "cliente_id": cliente_id,
        "is_mei": is_cliente_mei(db, c_uuid)
    })


@router.get("/portal/preview/{cliente_id}/solicitacoes", response_class=HTMLResponse)
async def portal_preview_solicitacoes(
    request: Request,
    cliente_id: str,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin)
):
    """
    Visualização da lista de solicitações do portal do cliente pelo Administrador (modo leitura).
    """
    try:
        c_uuid = uuid.UUID(cliente_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="ID de cliente inválido")

    try:
        db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
    except Exception:
        pass

    cliente = db.query(models.Cliente).filter(models.Cliente.id == c_uuid).first()
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente não encontrado")

    solicitacoes = db.query(models.Solicitacao).filter(
        models.Solicitacao.cliente_id == cliente.id
    ).order_by(models.Solicitacao.data.desc()).all()

    return templates.TemplateResponse(request, "portal/solicitacoes.html", {
        "request": request,
        "cliente": cliente.cliente,
        "solicitacoes": solicitacoes,
        "preview_mode": True,
        "cliente_id": cliente_id,
        "is_mei": is_cliente_mei(db, c_uuid)
    })


@router.get("/portal/preview/{cliente_id}/solicitacoes/{id_legado}", response_class=HTMLResponse)
async def portal_preview_solicitacao_view(
    request: Request,
    cliente_id: str,
    id_legado: str,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin)
):
    """
    Visualização de uma solicitação específica do portal do cliente pelo Administrador (modo leitura).
    """
    try:
        c_uuid = uuid.UUID(cliente_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="ID de cliente inválido")

    try:
        db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
    except Exception:
        pass

    cliente = db.query(models.Cliente).filter(models.Cliente.id == c_uuid).first()
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente não encontrado")

    solic = db.query(models.Solicitacao).filter(
        models.Solicitacao.id_legado == id_legado,
        models.Solicitacao.cliente_id == cliente.id
    ).first()

    if not solic:
        raise HTTPException(status_code=404, detail="Solicitação não encontrada")

    return templates.TemplateResponse(request, "portal/solicitacao_view.html", {
        "request": request,
        "cliente": cliente.cliente,
        "solicitacao": solic,
        "sucesso": False,
        "preview_mode": True,
        "cliente_id": cliente_id,
        "is_mei": is_cliente_mei(db, c_uuid)
    })


@router.get("/portal/preview/{cliente_id}/analise-financeira", response_class=HTMLResponse)
async def portal_preview_analise_financeira(
    request: Request,
    cliente_id: str,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin)
):
    """
    Visualização da análise financeira/contábil (CFO) do portal do cliente pelo Administrador (modo leitura).
    """
    try:
        c_uuid = uuid.UUID(cliente_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="ID de cliente inválido")

    try:
        db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
    except Exception:
        pass

    cliente = db.query(models.Cliente).filter(models.Cliente.id == c_uuid).first()
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente não encontrado")

    cliente_nome = cliente.cliente

    balancetes = db.query(BalanceteAnalise).filter(
        BalanceteAnalise.cliente_id == cliente.id,
        BalanceteAnalise.disponibilizado_cliente == True
    ).order_by(BalanceteAnalise.mes_ano.asc()).all()

    if not balancetes:
        return templates.TemplateResponse(request, "portal/analise_financeira.html", {
            "request": request,
            "cliente": cliente_nome,
            "dados": [],
            "ultimo": None,
            "resumo_ia": "<p>Nenhuma análise contábil disponível ainda.</p>",
            "preview_mode": True,
            "cliente_id": cliente_id,
            "is_mei": is_cliente_mei(db, c_uuid)
        })

    ultimo = balancetes[-1]
    resumo_ia = ultimo.resumo_ia if ultimo.resumo_ia else ""

    labels = [b.mes_ano for b in balancetes]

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
        "preview_mode": True,
        "cliente_id": cliente_id,
        "is_mei": is_cliente_mei(db, c_uuid)
    })
