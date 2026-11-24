import re
import urllib.parse
import uuid
from collections import defaultdict
from datetime import timezone

from fastapi import APIRouter, Depends, Request, HTTPException, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session
from sqlalchemy import text

from app import models
from app.database import get_db
from app.api.deps import require_cliente_login
from app.core.timezone import agora_br, BRT as _tz_brasilia
from ._shared import templates, meses_pt, is_cliente_mei

router = APIRouter()

@router.get("/portal", response_class=HTMLResponse)
async def portal_dashboard(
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
        cliente_id_uuid = uuid.UUID(str(cliente_id))
    except Exception:
        cliente_id_uuid = cliente_id

    # Buscar protocolos recentes (até 50 para uma timeline legal)
    query = db.query(models.Protocolo).filter(
        models.Protocolo.cliente_id == cliente_id_uuid
    )
    if email_usuario:
        query = query.filter(models.Protocolo.email.ilike(f"%{email_usuario}%"))
    protocolos_db = query.order_by(models.Protocolo.data.desc()).limit(50).all()

    meses_grupos = defaultdict(list)

    # Buscar período (mes_ano) das tarefas vinculadas (batch para evitar N+1)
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
        
        # 1. Bloquear ações estritamente internas (justificativas, auditorias)
        if acao_tipo in ["ARQUIVAR", "AUDITAR"]:
            continue

        link_bruto = p.link_arquivo or ""
        base_link = re.sub(r'\[.*?\]', '', link_bruto).strip()
        links = [l.strip() for l in base_link.split(' | ') if l.strip().startswith('http')]
        
        # 2. Se não for comunicado e não tiver link de arquivo, é apenas uma baixa justificada antiga/sem arquivo
        if acao_tipo != "COMUNICAR" and len(links) == 0:
            continue
        
        # Pega a data real de criação e converte para UTC-3 (Brasília)
        dt = p.data
        if dt and dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        if dt:
            dt = dt.astimezone(_tz_brasilia)
            mes_nome = meses_pt.get(dt.month, "")
            grupo_nome = f"{mes_nome} de {dt.year}"
        else:
            grupo_nome = "Anteriores"

        # Dados da ação e mensagem para COMUNICAR
        if acao_tipo == "COMUNICAR":
            mensagem_texto = p.link_arquivo.strip() if p.link_arquivo else ""
        else:
            mensagem_texto = ""

        # Criar um dicionário com os dados formatados
        safe_links = [f"/portal/download?url={urllib.parse.quote(l)}&prot={p.id}" for l in links]
        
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
        "is_mei": is_cliente_mei(db, cliente_id)
    })


@router.get("/portal/documento/{id}", response_class=HTMLResponse)
async def portal_documento(
    request: Request,
    id: str,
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
    query = db.query(models.Protocolo).filter(
        models.Protocolo.id == id,
        models.Protocolo.cliente_id == cliente_id
    )
    if email_usuario:
        query = query.filter(models.Protocolo.email.ilike(f"%{email_usuario}%"))
    protocolo = query.first()

    if not protocolo:
        raise HTTPException(status_code=404, detail="Documento não encontrado")
    if not protocolo.conf_recto:
        protocolo.conf_recto = agora_br()
        db.commit()

    # Extrair os links anexos (se hover mais de um, separados por ' | ')
    link_bruto = protocolo.link_arquivo or ""
    base_link = re.sub(r'\[.*?\]', '', link_bruto).strip()
    links_orig = [l.strip() for l in base_link.split(' | ') if l.strip().startswith('http')]
    links = [f"/portal/download?url={urllib.parse.quote(l)}&prot={protocolo.id}" for l in links_orig]

    return templates.TemplateResponse(request, "portal/documento.html", {
        "request": request,
        "cliente": cliente_nome,
        "protocolo": protocolo,
        "links": links,
        "is_mei": is_cliente_mei(db, cliente_data["cliente_id"])
    })


@router.get("/portal/download")
async def portal_download(url: str, request: Request, prot: str = None, db: Session = Depends(get_db)):
    from app.api.deps import get_cliente_from_cookie, get_user_from_cookie
    cliente_data = get_cliente_from_cookie(request)
    if not cliente_data:
        user = get_user_from_cookie(request, db)
        if not user or (user.nivel != "ADMIN" and user.nivel != "MASTER"):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Acesso negado para download.")
    elif prot:
        try:
            p_obj = db.query(models.Protocolo).filter(models.Protocolo.id == prot, models.Protocolo.conf_recto == None).first()
            if p_obj:
                p_obj.conf_recto = agora_br()
                db.commit()
        except Exception:
            pass
    from app.core.storage_service import storage_service
    return RedirectResponse(url=storage_service.refresh_signed_url(url), status_code=status.HTTP_302_FOUND)


@router.get("/portal/repositorio", response_class=HTMLResponse)
async def portal_repositorio(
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
    cliente = db.query(models.Cliente).filter(
        models.Cliente.id == cliente_id
    ).first()

    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente não encontrado")

    magic_link = cliente_data.get("magic_link", False)

    acesso_negado = False
    if not magic_link:
        if not cliente.email_societario or not email_usuario:
            acesso_negado = True
        else:
            # Verifica se o email logado está no campo email_societario (que pode ter múltiplos emails separados por vírgula)
            emails_permitidos = [e.strip().lower() for e in cliente.email_societario.split(",")]
            if email_usuario.strip().lower() not in emails_permitidos:
                acesso_negado = True

    documentos_lista = []
    
    if not acesso_negado:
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

        # Busca Certificados Digitais (Apenas informativo)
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
        avcbs = db.query(models.AVCB).filter(
            models.AVCB.cliente_id == cliente.id,
            models.AVCB.arquivo_url.isnot(None)
        ).all()
        for d in avcbs:
            documentos_lista.append({
                "nome": "AVCB",
                "tipo": "AVCB",
                "vencimento": d.vencimento.strftime("%d/%m/%Y") if d.vencimento else "Indeterminado",
                "url": d.arquivo_url
            })

        # Busca Inscrições Municipais
        insc = db.query(models.InscricaoMunicipal).filter(
            models.InscricaoMunicipal.cliente_id == cliente.id,
            models.InscricaoMunicipal.arquivo_url.isnot(None)
        ).all()
        for d in insc:
            documentos_lista.append({
                "nome": "Inscrição Municipal",
                "tipo": "Inscrição Municipal",
                "vencimento": d.vencimento.strftime("%d/%m/%Y") if d.vencimento else "Indeterminado",
                "url": d.arquivo_url
            })

        # Ordenar por nome (case insensitive)
        documentos_lista.sort(key=lambda x: x["nome"].lower())

    return templates.TemplateResponse(request, "portal/repositorio.html", {
        "request": request,
        "cliente": cliente_nome,
        "acesso_negado": acesso_negado,
        "documentos": documentos_lista,
        "is_mei": is_cliente_mei(db, cliente_data["cliente_id"])
    })
