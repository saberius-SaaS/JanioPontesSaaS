"""
Router de Gestão Financeira, Limites e Livro Caixa MEI.
Fornece o Painel do Escritório (/gestao-mei) e Ficha do MEI.
As operações de movimentações, conciliação e relatórios PDF estão modularizadas em app.routers.gestao_mei_movimentacoes.
"""
from decimal import Decimal
import datetime
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, Request, HTTPException, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from sqlalchemy import extract

from app import models
from app.database import get_db
from app.api.deps import get_user_from_cookie
from app.core.timezone import agora_br
from app.models.mei import (
    MeiParametroFiscal,
    MeiControleAnual,
    MeiMovimentacaoCaixa,
    MeiRelatorioMensal,
    MeiRegraClassificacao
)
from app.services.mei import (
    MeiParametroService,
    MeiFaturamentoService,
    MeiIrpfService,
    MeiClassificacaoService
)

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")
templates.env.globals["max"] = max
templates.env.globals["min"] = min
templates.env.globals["agora_br"] = agora_br


@router.get("/gestao-mei", response_class=HTMLResponse)
def painel_gestao_mei(
    request: Request,
    ano: Optional[int] = None,
    filtro_status: Optional[str] = None,
    busca: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """
    Painel Geral da Carteira MEI.
    Exibe termômetros de faturamento, alertas de risco e atalhos de conciliação.
    """
    user = get_user_from_cookie(request, db)
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)

    ano_vigente = ano or agora_br().year

    # Busca clientes da carteira que são MEI ou possuem controle cadastrado
    query_clientes = db.query(models.Cliente).filter(
        models.Cliente.tenant_id == user.tenant_id,
        models.Cliente.status == "ATIVO"
    )

    if busca:
        termo = f"%{busca.strip()}%"
        query_clientes = query_clientes.filter(
            (models.Cliente.cliente.ilike(termo)) |
            (models.Cliente.nome_fantasia.ilike(termo)) |
            (models.Cliente.cnpj.ilike(termo))
        )

    todos_clientes = query_clientes.all()

    # Filtra os que são MEI (pelo campo regime ou que já possuem controle)
    clientes_mei = [
        c for c in todos_clientes
        if (c.regime and "MEI" in c.regime.upper()) or
        (c.perfis_ativos and "MEI" in c.perfis_ativos.upper())
    ]

    # Se a busca estiver vazia e a carteira não tiver o regime MEI marcado explicitamente,
    # inclui clientes cujo regime contenha SIMPLES ou todos da busca se houver
    if not clientes_mei and busca:
        clientes_mei = todos_clientes

    # Monta a lista enriquecida com o controle anual
    lista_cards = []
    totais = {
        "total_meis": len(clientes_mei),
        "seguros": 0,
        "atencao": 0,
        "excesso_leve": 0,
        "excesso_grave": 0,
        "pendentes_conciliacao": 0,
        "faturamento_total": Decimal("0.00")
    }

    mes_atual = agora_br().month

    for cli in clientes_mei:
        controle = MeiFaturamentoService.obter_ou_inicializar_controle(
            db=db,
            tenant_id=user.tenant_id,
            cliente_id=cli.id,
            ano_calendario=ano_vigente
        )

        totais["faturamento_total"] += controle.faturamento_acumulado
        status_key = {"REGULAR": "seguros", "ATENCAO": "atencao", "EXCESSO_LEVE": "excesso_leve", "EXCESSO_GRAVE": "excesso_grave"}.get(controle.status_limite)
        if status_key:
            totais[status_key] += 1

        # Conta pendências de conciliação
        pendencias = db.query(MeiMovimentacaoCaixa).filter(
            MeiMovimentacaoCaixa.tenant_id == user.tenant_id,
            MeiMovimentacaoCaixa.cliente_id == cli.id,
            MeiMovimentacaoCaixa.conciliado.is_(False)
        ).count()

        if pendencias > 0:
            totais["pendentes_conciliacao"] += 1

        # Análise preditiva
        projecao = MeiFaturamentoService.calcular_projecao_anual(
            faturamento_acumulado=controle.faturamento_acumulado,
            mes_referencia=mes_atual,
            limite_vigente=controle.limite_faturamento_anual
        )

        # Filtro de status se solicitado
        if filtro_status:
            status_map = {
                "SEGURO": controle.status_limite == "REGULAR",
                "ATENCAO": controle.status_limite == "ATENCAO",
                "EXCESSO": controle.status_limite in ["EXCESSO_LEVE", "EXCESSO_GRAVE"],
                "PENDENTE": pendencias > 0,
            }
            if not status_map.get(filtro_status, True):
                continue

        lista_cards.append({
            "cliente": cli,
            "controle": controle,
            "pendencias": pendencias,
            "projecao": projecao
        })

    # Ordena: primeiros os com pendências, depois os com maior percentual de faturamento
    lista_cards.sort(
        key=lambda x: (x["pendencias"] > 0, x["controle"].percentual_atingido),
        reverse=True
    )

    return templates.TemplateResponse(request, "gestao_mei/index.html", {
        "request": request,
        "user": user,
        "ano_vigente": ano_vigente,
        "filtro_status": filtro_status,
        "busca": busca or "",
        "totais": totais,
        "meis": lista_cards
    })


@router.get("/gestao-mei/cliente/{cliente_id}", response_class=HTMLResponse)
def ficha_cliente_mei(
    cliente_id: uuid.UUID,
    request: Request,
    ano: Optional[int] = None,
    db: Session = Depends(get_db)
):
    """
    Ficha Financeira e Livro Caixa Individual do MEI.
    """
    user = get_user_from_cookie(request, db)
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)

    ano_vigente = ano or agora_br().year

    cliente = db.query(models.Cliente).filter(
        models.Cliente.id == cliente_id,
        models.Cliente.tenant_id == user.tenant_id
    ).first()

    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente MEI não encontrado.")

    # Recalcula o controle e saneia eventuais descrições legadas com tags OFX
    MeiClassificacaoService.sanitizar_descricoes_banco(db=db, tenant_id=user.tenant_id, cliente_id=cliente_id)
    controle = MeiFaturamentoService.recalcular_controle(
        db=db,
        tenant_id=user.tenant_id,
        cliente_id=cliente_id,
        ano_calendario=ano_vigente
    )

    # Movimentações do ano
    movimentacoes = db.query(MeiMovimentacaoCaixa).filter(
        MeiMovimentacaoCaixa.tenant_id == user.tenant_id,
        MeiMovimentacaoCaixa.cliente_id == cliente_id,
        extract("year", MeiMovimentacaoCaixa.data_movimento) == ano_vigente
    ).order_by(MeiMovimentacaoCaixa.data_movimento.desc(), MeiMovimentacaoCaixa.criado_em.desc()).all()

    # Análise Preditiva
    projecao = MeiFaturamentoService.calcular_projecao_anual(
        faturamento_acumulado=controle.faturamento_acumulado,
        mes_referencia=agora_br().month,
        limite_vigente=controle.limite_faturamento_anual
    )

    # Demonstrativo de IRPF do Titular
    demonstrativo_irpf = MeiIrpfService.calcular_demonstrativo_irpf(
        receita_bruta_anual=controle.faturamento_acumulado,
        despesas_comprovadas=controle.despesas_acumuladas,
        tipo_atividade="SERVICO"
    )

    # Regras de Auto-Aprendizado cadastradas para este cliente ou gerais
    regras = db.query(MeiRegraClassificacao).filter(
        MeiRegraClassificacao.tenant_id == user.tenant_id,
        (MeiRegraClassificacao.cliente_id == cliente_id) | (MeiRegraClassificacao.cliente_id.is_(None))
    ).order_by(MeiRegraClassificacao.prioridade.desc()).all()

    return templates.TemplateResponse(request, "gestao_mei/ficha_cliente.html", {
        "request": request,
        "user": user,
        "cliente": cliente,
        "controle": controle,
        "ano_vigente": ano_vigente,
        "movimentacoes": movimentacoes,
        "projecao": projecao,
        "irpf": demonstrativo_irpf,
        "regras": regras,
        "data_hoje": agora_br().strftime('%Y-%m-%d')
    })


# --- PADRÃO FACADE & CONEXÃO DE SUB-ROTEADORES ---
from app.routers.gestao_mei_movimentacoes import (
    router as movimentacoes_router,
    cadastrar_movimentacao_manual,
    excluir_movimentacao,
    editar_movimentacao_caixa,
    importar_extrato_ofx,
    sincronizar_cnpj_mei,
    baixar_relatorio_mensal_cgsn_pdf,
)

# Conecta todos os endpoints operacionais ao router principal
router.include_router(movimentacoes_router)
