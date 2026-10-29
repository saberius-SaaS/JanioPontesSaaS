import asyncio
from typing import Optional, List
from fastapi import APIRouter, Depends, Request, Form, UploadFile, File, BackgroundTasks
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from sqlalchemy import text

from app import models
from app.database import get_db
from app.api.deps import require_login
from app.core.email_service import email_service
from app.core.task_engine import run_task_engine
from app.core.timezone import agora_br
import logging

logger = logging.getLogger(__name__)
router = APIRouter()
templates = Jinja2Templates(directory="app/templates")

@router.get("/ferramentas", response_class=HTMLResponse)
async def list_ferramentas(
    request: Request,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login)
):
    if current_user.nivel not in ['ADMIN', 'MASTER']:
        return RedirectResponse(url="/", status_code=303)
        
    clientes = db.query(models.Cliente).filter(
        models.Cliente.tenant_id == current_user.tenant_id,
        models.Cliente.status == 'ATIVO'
    ).order_by(models.Cliente.cliente).all()

    regimes = sorted({c.regime for c in clientes if c.regime})

    obrigacoes = db.query(models.RegraObrigacao.obrigacao).filter(
        models.RegraObrigacao.tenant_id == current_user.tenant_id,
        models.RegraObrigacao.status == 'ATIVO'
    ).distinct().order_by(models.RegraObrigacao.obrigacao).all()
    lista_obrigacoes = [o[0] for o in obrigacoes]

    return templates.TemplateResponse(request=request, name="ferramentas.html", context={
        "request": request,
        "user": current_user,
        "clientes": clientes,
        "regimes": regimes,
        "obrigacoes": lista_obrigacoes,
        "chatwoot_token": getattr(request.state, "chatwoot_token", ""),
        "chatwoot_base_url": getattr(request.state, "chatwoot_base_url", "")
    })

@router.post("/ferramentas/gerador", response_class=HTMLResponse)
async def trigger_gerador(
    request: Request,
    competencia: str = Form(""),
    obrigacao_filtro: str = Form(""),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login)
):
    if current_user.nivel not in ['ADMIN', 'MASTER']:
        return RedirectResponse(url="/", status_code=303)
        
    try:
        db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
        db.execute(text(f"SET LOCAL app.current_tenant = '{str(current_user.tenant_id)}';"))
    except Exception:
        pass

    force_comp = None
    if competencia and competencia.strip():
        import datetime
        try:
            parts = competencia.strip().split("-")
            force_comp = datetime.date(int(parts[0]), int(parts[1]), 1)
        except Exception:
            pass

    filtro_obrig = obrigacao_filtro.strip() if obrigacao_filtro else None
        
    logger.info(f"Gerador de tarefas acionado manualmente por {current_user.nome} | competencia={competencia or 'atual'} | obrigacao={filtro_obrig or 'TODAS'}")
    resultado = run_task_engine(db, current_user.tenant_id, force_competencia=force_comp, filter_obrigacao=filtro_obrig)
    
    msg = f"Gerador concluído! Mês referência: {resultado.get('mes_referencia')}. Tarefas Novas: {resultado.get('novas')}, Atualizadas: {resultado.get('atualizadas')}."
    logger.info(msg)
    
    # Redireciona de volta
    return RedirectResponse(url="/ferramentas", status_code=303)


async def _disparar_comunicado_background(
    destinatarios: list,
    assunto: str,
    corpo: str,
    imagens_inline: Optional[list],
    remetente_nome: str
):
    """Executa o envio em massa em background sem prender conexões do banco nem o event loop."""
    total = len(destinatarios)
    logger.info(f"[COMUNICADO BATCH] Iniciando envio de '{assunto}' para {total} destinatários por {remetente_nome}...")
    sucessos = 0
    falhas = 0

    for idx, dest in enumerate(destinatarios, start=1):
        try:
            ok = await email_service.enviar_email(dest, assunto, corpo, imagens_inline=imagens_inline)
            if ok:
                sucessos += 1
            else:
                falhas += 1
        except Exception as ex:
            falhas += 1
            logger.error(f"[COMUNICADO BATCH] Erro ao enviar para {dest}: {ex}")

        # Pequeno throttle defensivo para respeitar quotas da API sem congelar workers
        if idx % 10 == 0:
            logger.info(f"[COMUNICADO BATCH] Progresso: {idx}/{total} processados...")
        await asyncio.sleep(0.05)

    logger.info(f"[COMUNICADO BATCH] Concluído! Total: {total} | Sucessos: {sucessos} | Falhas: {falhas}")


@router.post("/ferramentas/comunicado", response_class=HTMLResponse)
async def trigger_comunicado(
    request: Request,
    background_tasks: BackgroundTasks,
    assunto: str = Form(...),
    mensagem: str = Form(""),
    alvo: str = Form(...),
    tipo: str = Form("texto"),
    imagem: UploadFile = File(None),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login)
):
    """
    Dispara comunicado oficial para os clientes de forma assíncrona em background.
    Libera a conexão do banco de dados imediatamente antes do disparo dos e-mails.
    """
    if current_user.nivel not in ['ADMIN', 'MASTER']:
        return RedirectResponse(url="/", status_code=303)

    clientes_emails = []
    
    if alvo == "TODOS":
        clientes = db.query(models.Cliente).filter(
            models.Cliente.tenant_id == current_user.tenant_id,
            models.Cliente.status == 'ATIVO'
        ).all()
        clientes_emails = [c.email for c in clientes if c.email]
    elif alvo.startswith("REGIME:"):
        regime_filtro = alvo.replace("REGIME:", "", 1)
        clientes = db.query(models.Cliente).filter(
            models.Cliente.tenant_id == current_user.tenant_id,
            models.Cliente.status == 'ATIVO',
            models.Cliente.regime == regime_filtro
        ).all()
        clientes_emails = [c.email for c in clientes if c.email]
    else:
        cli = db.query(models.Cliente).filter(
            models.Cliente.tenant_id == current_user.tenant_id,
            models.Cliente.cliente == alvo
        ).first()
        if cli and cli.email:
            clientes_emails = [cli.email]

    # Deduplicação e normalização rigorosa de e-mails
    destinatarios_set = set()
    for raw in clientes_emails:
        if raw:
            for parte in raw.replace(";", ",").split(","):
                clean = parte.strip().lower()
                if clean and "@" in clean:
                    destinatarios_set.add(clean)

    destinatarios_unicos = sorted(list(destinatarios_set))
            
    if not destinatarios_unicos:
        logger.warning("Comunicado não enviado: Nenhum e-mail de destino válido encontrado.")
        return RedirectResponse(url="/ferramentas?aviso=sem_destinatarios", status_code=303)

    imagens_inline = None
    if tipo == "imagem" and imagem and imagem.size:
        conteudo = await imagem.read()
        mime = imagem.content_type or "image/png"
        cid = "comunicado_img"
        imagens_inline = [{'content': conteudo, 'cid': cid, 'mimetype': mime}]

        corpo = f"""
    <div style="font-family: 'Inter', Arial, sans-serif; max-width: 600px; margin: 0 auto; background: #f8fafc; padding: 20px;">
        <div style="background: #1C3051; color: white; padding: 30px; border-radius: 16px 16px 0 0; text-align: center;">
            <h1 style="margin: 0; font-size: 18px; letter-spacing: 1px;">JANIO PONTES CONTABILIDADE, SOLUÇÕES E NEGÓCIOS LTDA</h1>
            <p style="margin: 8px 0 0; opacity: 0.8; font-size: 12px; font-weight: bold; text-transform: uppercase;">Comunicado Oficial</p>
        </div>
        <div style="background: white; border-radius: 0 0 16px 16px; border: 1px solid #e2e8f0; border-top: none; overflow: hidden;">
            <div style="padding: 20px;">
                <img src="cid:{cid}" style="width: 100%; height: auto; display: block; border-radius: 8px;" alt="Comunicado">
            </div>
            <div style="text-align: center; border-top: 1px solid #e2e8f0; padding: 20px;">
                <p style="color: #64748b; font-size: 12px; margin: 0; font-weight: bold;">Enviado por: {current_user.nome}</p>
                <p style="color: #94a3b8; font-size: 10px; margin: 5px 0 0;">Este é um aviso automático.</p>
            </div>
        </div>
    </div>
    """
    else:
        corpo = f"""
    <div style="font-family: 'Inter', Arial, sans-serif; max-width: 600px; margin: 0 auto; background: #f8fafc; padding: 20px;">
        <div style="background: #1C3051; color: white; padding: 30px; border-radius: 16px 16px 0 0; text-align: center;">
            <h1 style="margin: 0; font-size: 18px; letter-spacing: 1px;">JANIO PONTES CONTABILIDADE, SOLUÇÕES E NEGÓCIOS LTDA</h1>
            <p style="margin: 8px 0 0; opacity: 0.8; font-size: 12px; font-weight: bold; text-transform: uppercase;">Comunicado Oficial</p>
        </div>
        <div style="background: white; padding: 30px; border-radius: 0 0 16px 16px; border: 1px solid #e2e8f0; border-top: none;">
            <p style="color: #334155; font-size: 14px; margin: 0 0 20px;">Prezado(a) Cliente,</p>
            <div style="background: #f1f5f9; padding: 20px; border-radius: 8px; margin-bottom: 20px; font-size: 14px; color: #1e293b; line-height: 1.6;">
                {mensagem}
            </div>
            <div style="margin-top: 30px; text-align: center; border-top: 1px solid #e2e8f0; padding-top: 20px;">
                <p style="color: #64748b; font-size: 12px; margin: 0; font-weight: bold;">Enviado por: {current_user.nome}</p>
                <p style="color: #94a3b8; font-size: 10px; margin: 5px 0 0;">Este é um aviso automático.</p>
            </div>
        </div>
    </div>
    """

    # Enfileira o envio em background e libera a requisição HTTP imediatamente
    background_tasks.add_task(
        _disparar_comunicado_background,
        destinatarios=destinatarios_unicos,
        assunto=assunto,
        corpo=corpo,
        imagens_inline=imagens_inline,
        remetente_nome=current_user.nome
    )

    logger.info(f"Comunicado '{assunto}' agendado em background para {len(destinatarios_unicos)} e-mails únicos por {current_user.nome}.")
    return RedirectResponse(url=f"/ferramentas?status=enviando&total={len(destinatarios_unicos)}", status_code=303)


# --- DIAGNÓSTICO DE PERFIS E TAREFAS ---

from uuid import UUID
from datetime import datetime
from app.core.task_engine import normalize, verify_tag_match

@router.get("/ferramentas/diagnostico", response_class=HTMLResponse)
async def diagnostico_page(
    request: Request,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login)
):
    if current_user.nivel not in ['ADMIN', 'MASTER']:
        return RedirectResponse(url="/", status_code=303)

    clientes = db.query(models.Cliente).filter(
        models.Cliente.tenant_id == current_user.tenant_id,
        models.Cliente.status == 'ATIVO'
    ).order_by(models.Cliente.cliente).all()

    perfis = db.query(models.Perfil).filter(
        models.Perfil.tenant_id == current_user.tenant_id,
        models.Perfil.status == 'ATIVO'
    ).order_by(models.Perfil.nome).all()

    regras = db.query(models.RegraObrigacao).filter(
        models.RegraObrigacao.tenant_id == current_user.tenant_id,
        models.RegraObrigacao.status == 'ATIVO'
    ).order_by(models.RegraObrigacao.obrigacao).all()

    # Todos os regimes únicos presentes nos clientes
    regimes = sorted({c.regime for c in clientes if c.regime})

    return templates.TemplateResponse(request=request, name="diagnostico.html", context={
        "request": request,
        "user": current_user,
        "clientes": clientes,
        "perfis": perfis,
        "regras": regras,
        "regimes": regimes,
        "datetime": datetime
    })


@router.get("/ferramentas/diagnostico/cliente/{cliente_id}", response_class=HTMLResponse)
async def diagnostico_cliente(
    request: Request,
    cliente_id: UUID,
    mes_ref: str = None,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login)
):
    if current_user.nivel not in ['ADMIN', 'MASTER']:
        return HTMLResponse("Acesso negado", status_code=403)

    cli = db.query(models.Cliente).filter(
        models.Cliente.id == cliente_id,
        models.Cliente.tenant_id == current_user.tenant_id
    ).first()

    if not cli:
        return HTMLResponse("Cliente não encontrado", status_code=404)

    if not mes_ref:
        mes_ref = agora_br().strftime("%m/%Y")

    # Todas as regras ativas
    regras = db.query(models.RegraObrigacao).filter(
        models.RegraObrigacao.tenant_id == current_user.tenant_id,
        models.RegraObrigacao.status == 'ATIVO'
    ).order_by(models.RegraObrigacao.obrigacao).all()

    # Analisar quais regras se aplicam
    excecoes_lista = [x.strip().upper() for x in (cli.excecoes or "").split(",") if x.strip()]
    perfis_cli = [p.strip().upper() for p in (cli.perfis_ativos or "").split(",") if p.strip()]

    regras_analise = []
    for reg in regras:
        obrig_norm = normalize(reg.obrigacao)
        possui_tag = verify_tag_match(cli.perfis_ativos, reg.grupo_regra)
        eh_excecao = obrig_norm in excecoes_lista
        regime_bate = (normalize(reg.regime) == "TODOS" or normalize(reg.regime) == normalize(cli.regime))
        
        meses_str = str(reg.meses or "")
        mes_bate = True
        if meses_str.strip():
            try:
                mes_atual = int(mes_ref.split("/")[0])
                meses_arr = [int(m.strip()) for m in meses_str.split(',') if m.strip()]
                mes_bate = mes_atual in meses_arr
            except:
                pass

        se_aplica = possui_tag and not eh_excecao and regime_bate and mes_bate

        motivo = []
        if not possui_tag:
            motivo.append(f"Perfil não corresponde (Regra exige: {reg.grupo_regra})")
        if eh_excecao:
            motivo.append("Marcado como exceção no cadastro do cliente")
        if not regime_bate:
            motivo.append(f"Regime incompatível (Regra exige: {reg.regime})")
        if not mes_bate:
            motivo.append(f"Não aplicável ao mês (Regra meses: {reg.meses})")

        regras_analise.append({
            "regra": reg,
            "se_aplica": se_aplica,
            "motivos": " / ".join(motivo) if motivo else "Atende a todos os critérios"
        })

    # Tarefas reais geradas para este cliente no mês de referência
    tarefas = db.query(models.Tarefa).filter(
        models.Tarefa.cliente_id == cli.id,
        models.Tarefa.mes_ano == mes_ref,
        models.Tarefa.tenant_id == current_user.tenant_id
    ).all()
    tarefas.sort(key=lambda t: t.obrigacao or "")

    todos_perfis = db.query(models.Perfil).filter(
        models.Perfil.tenant_id == current_user.tenant_id,
        models.Perfil.status == 'ATIVO'
    ).order_by(models.Perfil.nome).all()

    # Todas as regras ativas de obrigações para a lista de exceções
    opcoes_excecoes = sorted(list({r.obrigacao for r in regras}))

    return templates.TemplateResponse(request=request, name="partials/diagnostico_cliente_resultado.html", context={
        "cli": cli,
        "regras_analise": regras_analise,
        "tarefas": tarefas,
        "mes_ref": mes_ref,
        "todos_perfis": todos_perfis,
        "opcoes_excecoes": opcoes_excecoes,
        "perfis_cli": perfis_cli
    })


@router.post("/ferramentas/diagnostico/cliente/{cliente_id}/salvar", response_class=HTMLResponse)
async def salvar_diagnostico_cliente(
    request: Request,
    cliente_id: UUID,
    regime: str = Form(None),
    perfis_ativos: list[str] = Form([]),
    excecoes: list[str] = Form([]),
    mes_ref: str = Form(None),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login)
):
    if current_user.nivel not in ['ADMIN', 'MASTER']:
        return HTMLResponse("Acesso negado", status_code=403)

    cli = db.query(models.Cliente).filter(
        models.Cliente.id == cliente_id,
        models.Cliente.tenant_id == current_user.tenant_id
    ).first()

    if not cli:
        return HTMLResponse("Cliente não encontrado", status_code=404)

    cli.regime = regime
    cli.perfis_ativos = ",".join(perfis_ativos) if perfis_ativos else None
    cli.excecoes = ",".join(excecoes) if excecoes else None
    db.commit()

    # Redireciona via HTMX chamando a rota GET para renderizar com os novos dados
    response = HTMLResponse()
    response.headers["HX-Trigger"] = "configuracaoClienteSalva"
    response.headers["HX-Redirect"] = f"/ferramentas/diagnostico?cliente_id={cliente_id}&mes_ref={mes_ref or ''}"
    # Mas como queremos atualizar inline, vamos apenas retornar o html renderizado novamente chamando a lógica do GET diretamente
    return await diagnostico_cliente(request=request, cliente_id=cliente_id, mes_ref=mes_ref, db=db, current_user=current_user)


@router.get("/ferramentas/diagnostico/perfil/{perfil_nome}", response_class=HTMLResponse)
async def diagnostico_perfil(
    request: Request,
    perfil_nome: str,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login)
):
    if current_user.nivel not in ['ADMIN', 'MASTER']:
        return HTMLResponse("Acesso negado", status_code=403)

    # Buscar regras que estão vinculadas a esse perfil
    # O vínculo de regra se dá quando o grupo_regra contém o perfil_nome (como tag)
    regras = db.query(models.RegraObrigacao).filter(
        models.RegraObrigacao.tenant_id == current_user.tenant_id,
        models.RegraObrigacao.status == 'ATIVO'
    ).order_by(models.RegraObrigacao.obrigacao).all()

    regras_vinculadas = []
    regras_outras = []
    for r in regras:
        if verify_tag_match(perfil_nome, r.grupo_regra):
            regras_vinculadas.append(r)
        else:
            regras_outras.append(r)

    # Clientes com esse perfil ativo
    clientes = db.query(models.Cliente).filter(
        models.Cliente.tenant_id == current_user.tenant_id,
        models.Cliente.status == 'ATIVO'
    ).order_by(models.Cliente.cliente).all()

    clientes_vinculados = []
    clientes_outros = []
    for c in clientes:
        if verify_tag_match(c.perfis_ativos, perfil_nome):
            clientes_vinculados.append(c)
        else:
            clientes_outros.append(c)

    return templates.TemplateResponse(request=request, name="partials/diagnostico_perfil_resultado.html", context={
        "perfil_nome": perfil_nome,
        "regras_vinculadas": regras_vinculadas,
        "regras_outras": regras_outras,
        "clientes_vinculados": clientes_vinculados,
        "clientes_outros": clientes_outros
    })


@router.post("/ferramentas/diagnostico/perfil/salvar", response_class=HTMLResponse)
async def salvar_diagnostico_perfil(
    request: Request,
    perfil_nome: str = Form(...),
    regras_ids: list[UUID] = Form([]),
    clientes_ids: list[UUID] = Form([]),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login)
):
    if current_user.nivel not in ['ADMIN', 'MASTER']:
        return HTMLResponse("Acesso negado", status_code=403)

    # 1. Atualizar regras: para todas as regras do tenant, se o ID estiver na lista, garantir que perfil_nome esteja no grupo_regra.
    # Caso contrário, remover o perfil_nome do grupo_regra.
    regras = db.query(models.RegraObrigacao).filter(
        models.RegraObrigacao.tenant_id == current_user.tenant_id,
        models.RegraObrigacao.status == 'ATIVO'
    ).all()

    for r in regras:
        tags = [t.strip() for t in (r.grupo_regra or "").split(",") if t.strip()]
        contem = any(normalize(t) == normalize(perfil_nome) for t in tags)
        deve_conter = r.id in regras_ids

        if deve_conter and not contem:
            tags.append(perfil_nome)
            r.grupo_regra = ",".join(tags)
        elif not deve_conter and contem:
            tags = [t for t in tags if normalize(t) != normalize(perfil_nome)]
            r.grupo_regra = ",".join(tags) if tags else None

    # 2. Atualizar clientes: similarmente
    clientes = db.query(models.Cliente).filter(
        models.Cliente.tenant_id == current_user.tenant_id,
        models.Cliente.status == 'ATIVO'
    ).all()

    for c in clientes:
        tags = [t.strip() for t in (c.perfis_ativos or "").split(",") if t.strip()]
        contem = any(normalize(t) == normalize(perfil_nome) for t in tags)
        deve_conter = c.id in clientes_ids

        if deve_conter and not contem:
            tags.append(perfil_nome)
            c.perfis_ativos = ",".join(tags)
        elif not deve_conter and contem:
            tags = [t for t in tags if normalize(t) != normalize(perfil_nome)]
            c.perfis_ativos = ",".join(tags) if tags else None

    db.commit()

    return await diagnostico_perfil(request=request, perfil_nome=perfil_nome, db=db, current_user=current_user)

