import datetime
import re
import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, Request, HTTPException, status, File, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session
from sqlalchemy import text

from app import models
from app.database import get_db
from app.api.deps import require_cliente_login, require_admin
from app.models.mei import MeiMovimentacaoCaixa
from app.services.mei import MeiFaturamentoService, MeiIrpfService, MeiClassificacaoService
from app.core.timezone import agora_br
from ._shared import templates, is_cliente_mei

router = APIRouter()

# ─────────────────────────────────────────────
# Módulo Meu MEI & Caixa no Portal do Cliente
# ─────────────────────────────────────────────

@router.get("/portal/meu-mei", response_class=HTMLResponse)
async def portal_meu_mei(
    request: Request,
    db: Session = Depends(get_db),
    cliente_data: dict = Depends(require_cliente_login)
):
    cliente_nome = cliente_data["cliente"]
    tenant_id = cliente_data["tenant_id"]
    cliente_id = cliente_data["cliente_id"]

    try:
        db.execute(text(f"SET LOCAL app.current_tenant = '{tenant_id}';"))
        db.execute(text("SET LOCAL app.bypass_rls = 'off';"))
    except Exception:
        pass

    cliente_uuid = uuid.UUID(cliente_id) if isinstance(cliente_id, str) else cliente_id
    if not is_cliente_mei(db, cliente_uuid):
        return RedirectResponse(url="/portal", status_code=status.HTTP_303_SEE_OTHER)

    ano_vigente = agora_br().year

    # Controle e termômetro
    controle = MeiFaturamentoService.obter_ou_inicializar_controle(
        db=db,
        tenant_id=uuid.UUID(tenant_id) if isinstance(tenant_id, str) else tenant_id,
        cliente_id=cliente_uuid,
        ano_calendario=ano_vigente
    )

    # Últimas movimentações auditadas
    movimentacoes = db.query(MeiMovimentacaoCaixa).filter(
        MeiMovimentacaoCaixa.cliente_id == cliente_uuid,
        MeiMovimentacaoCaixa.conciliado.is_(True)
    ).order_by(MeiMovimentacaoCaixa.data_movimento.desc()).limit(15).all()

    # Conta pendências enviadas pelo cliente ainda não auditadas
    pendencias_count = db.query(MeiMovimentacaoCaixa).filter(
        MeiMovimentacaoCaixa.cliente_id == cliente_uuid,
        MeiMovimentacaoCaixa.conciliado.is_(False)
    ).count()

    # Demonstrativo IRPF
    irpf = MeiIrpfService.calcular_demonstrativo_irpf(
        receita_bruta_anual=controle.faturamento_acumulado,
        despesas_comprovadas=controle.despesas_acumuladas,
        tipo_atividade="SERVICO"
    )

    return templates.TemplateResponse(request, "portal/meu_mei.html", {
        "request": request,
        "cliente": cliente_nome,
        "cliente_id": str(cliente_id),
        "ano_vigente": ano_vigente,
        "controle": controle,
        "movimentacoes": movimentacoes,
        "pendencias_count": pendencias_count,
        "irpf": irpf,
        "preview_mode": False,
        "is_mei": True
    })


@router.get("/portal/preview/{cliente_id}/meu-mei", response_class=HTMLResponse)
async def portal_preview_meu_mei(
    request: Request,
    cliente_id: str,
    db: Session = Depends(get_db),
    admin_user: models.Usuario = Depends(require_admin)
):
    try:
        db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
    except Exception:
        pass

    cliente_uuid = uuid.UUID(cliente_id)
    cliente_obj = db.query(models.Cliente).filter(models.Cliente.id == cliente_uuid).first()
    if not cliente_obj:
        raise HTTPException(status_code=404, detail="Cliente não encontrado")

    ano_vigente = agora_br().year
    controle = MeiFaturamentoService.obter_ou_inicializar_controle(
        db=db,
        tenant_id=cliente_obj.tenant_id,
        cliente_id=cliente_uuid,
        ano_calendario=ano_vigente
    )

    movimentacoes = db.query(MeiMovimentacaoCaixa).filter(
        MeiMovimentacaoCaixa.cliente_id == cliente_uuid,
        MeiMovimentacaoCaixa.conciliado.is_(True)
    ).order_by(MeiMovimentacaoCaixa.data_movimento.desc()).limit(15).all()

    pendencias_count = db.query(MeiMovimentacaoCaixa).filter(
        MeiMovimentacaoCaixa.cliente_id == cliente_uuid,
        MeiMovimentacaoCaixa.conciliado.is_(False)
    ).count()

    irpf = MeiIrpfService.calcular_demonstrativo_irpf(
        receita_bruta_anual=controle.faturamento_acumulado,
        despesas_comprovadas=controle.despesas_acumuladas,
        tipo_atividade="SERVICO"
    )

    return templates.TemplateResponse(request, "portal/meu_mei.html", {
        "request": request,
        "cliente": cliente_obj.cliente,
        "cliente_id": str(cliente_id),
        "ano_vigente": ano_vigente,
        "controle": controle,
        "movimentacoes": movimentacoes,
        "pendencias_count": pendencias_count,
        "irpf": irpf,
        "preview_mode": True,
        "is_mei": is_cliente_mei(db, cliente_uuid)
    })


@router.post("/portal/meu-mei/upload-extrato")
async def portal_meu_mei_upload_extrato(
    request: Request,
    arquivo_extrato: UploadFile = File(...),
    db: Session = Depends(get_db),
    cliente_data: dict = Depends(require_cliente_login)
):
    tenant_id = cliente_data["tenant_id"]
    cliente_id = cliente_data["cliente_id"]

    try:
        db.execute(text(f"SET LOCAL app.current_tenant = '{tenant_id}';"))
        db.execute(text("SET LOCAL app.bypass_rls = 'off';"))
    except Exception:
        pass

    cliente_uuid = uuid.UUID(cliente_id) if isinstance(cliente_id, str) else cliente_id
    if not is_cliente_mei(db, cliente_uuid):
        raise HTTPException(status_code=403, detail="Serviço disponível apenas para clientes MEI")

    tenant_uuid = uuid.UUID(tenant_id) if isinstance(tenant_id, str) else tenant_id

    conteudo = await arquivo_extrato.read()
    nome_arquivo = arquivo_extrato.filename or "extrato.ofx"

    if nome_arquivo.lower().endswith(".ofx"):
        texto_ofx = conteudo.decode("latin-1", errors="ignore")
        transacoes = re.findall(r"<STMTTRN>(.*?)</STMTTRN>", texto_ofx, re.DOTALL | re.IGNORECASE)

        for trn in transacoes:
            dt_match = re.search(r"<DTPOSTED>(\d{8})", trn, re.IGNORECASE)
            val_match = re.search(r"<TRNAMT>([\-\d\.,]+)", trn, re.IGNORECASE)
            memo_match = re.search(r"<(?:MEMO|NAME)>(.*)", trn, re.IGNORECASE)
            doc_match = re.search(r"<FITID>(.*)", trn, re.IGNORECASE)

            if not (dt_match and val_match):
                continue

            raw_dt = dt_match.group(1).strip()
            data_mov = datetime.date(int(raw_dt[0:4]), int(raw_dt[4:6]), int(raw_dt[6:8]))
            val_str = val_match.group(1).strip().replace(",", ".")
            try:
                val_num = Decimal(val_str)
            except Exception:
                continue

            tipo_bancario = "CREDITO" if val_num > Decimal("0.00") else "DEBITO"
            descricao = MeiClassificacaoService.sanitizar_descricao_ofx(memo_match.group(1) if memo_match else "Extrato enviado pelo cliente")
            doc_num = doc_match.group(1).strip() if doc_match else None

            classif = MeiClassificacaoService.classificar_transacao(
                descricao=descricao,
                valor=val_num,
                tipo_bancario=tipo_bancario
            )

            # Salva como conciliado=False para aguardar auditoria da contabilidade!
            mov = MeiMovimentacaoCaixa(
                tenant_id=tenant_uuid,
                cliente_id=cliente_uuid,
                data_movimento=data_mov,
                tipo=classif["tipo"],
                valor=abs(val_num),
                origem_receita=classif["origem_receita"],
                natureza_saida=classif["natureza_saida"],
                descricao=descricao,
                categoria=classif["categoria"],
                numero_documento=doc_num,
                origem_registro="PORTAL_CLIENTE",
                conciliado=False
            )
            db.add(mov)

        db.commit()
    else:
        # Registro placeholder para PDF enviado pelo cliente
        mov = MeiMovimentacaoCaixa(
            tenant_id=tenant_uuid,
            cliente_id=cliente_uuid,
            data_movimento=agora_br().date(),
            tipo="ENTRADA",
            valor=Decimal("0.00"),
            descricao=f"Extrato PDF enviado: {nome_arquivo}",
            categoria="Extrato em Auditoria",
            origem_registro="PORTAL_CLIENTE",
            conciliado=False
        )
        db.add(mov)
        db.commit()

    return RedirectResponse(url="/portal/meu-mei", status_code=status.HTTP_303_SEE_OTHER)
