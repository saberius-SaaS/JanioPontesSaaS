"""
Router de Gestão Financeira, Limites e Livro Caixa MEI.
Fornece o Painel do Escritório (/gestao-mei), Ficha do MEI e Conciliação.
"""
from decimal import Decimal
import datetime
import re
import uuid
from typing import Optional, List

from fastapi import APIRouter, Depends, Request, Form, UploadFile, File, HTTPException, status
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from sqlalchemy import text, func, extract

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


@router.post("/gestao-mei/cliente/{cliente_id}/movimentacoes")
def cadastrar_movimentacao_manual(
    cliente_id: uuid.UUID,
    request: Request,
    data_movimento: str = Form(...),
    tipo: str = Form(...),
    valor: str = Form(...),
    descricao: str = Form(...),
    origem_receita: Optional[str] = Form(None),
    natureza_saida: Optional[str] = Form(None),
    categoria: Optional[str] = Form(None),
    numero_documento: Optional[str] = Form(None),
    lembrar_regra: Optional[str] = Form(None),
    db: Session = Depends(get_db)
):
    """
    Registra uma movimentação manual no Livro Caixa e atualiza o termômetro.
    """
    user = get_user_from_cookie(request, db)
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)

    try:
        dt_mov = datetime.date.fromisoformat(data_movimento)
    except ValueError:
        dt_mov = agora_br().date()

    # Limpa formatação de valor
    valor_limpo = valor.replace("R$", "").replace(".", "").replace(",", ".").strip()
    try:
        val_dec = Decimal(valor_limpo)
    except Exception:
        val_dec = Decimal("0.00")

    db.add(MeiMovimentacaoCaixa(
        tenant_id=user.tenant_id, cliente_id=cliente_id, data_movimento=dt_mov, tipo=tipo.upper(),
        valor=abs(val_dec), origem_receita=origem_receita if tipo.upper() == "ENTRADA" else None,
        natureza_saida=natureza_saida if tipo.upper() == "SAIDA" else None, descricao=descricao.strip(),
        categoria=categoria.strip() if categoria else None, numero_documento=numero_documento.strip() if numero_documento else None,
        origem_registro="MANUAL_ESCRITORIO", conciliado=True
    ))

    # Se marcou para salvar como regra aprendida
    if lembrar_regra and descricao.strip():
        padrao_texto = " ".join(descricao.strip().split()[0:4]).upper()
        regra_existente = db.query(MeiRegraClassificacao).filter(
            MeiRegraClassificacao.tenant_id == user.tenant_id,
            MeiRegraClassificacao.cliente_id == cliente_id,
            MeiRegraClassificacao.padrao_texto == padrao_texto
        ).first()

        if not regra_existente:
            db.add(MeiRegraClassificacao(
                tenant_id=user.tenant_id, cliente_id=cliente_id, padrao_texto=padrao_texto,
                tipo=tipo.upper(), origem_receita=origem_receita if tipo.upper() == "ENTRADA" else None,
                natureza_saida=natureza_saida if tipo.upper() == "SAIDA" else None,
                categoria=categoria.strip() if categoria else None, prioridade=50, ativo=True
            ))

    db.commit()

    # Recalcula o controle do ano da movimentação
    MeiFaturamentoService.recalcular_controle(
        db=db,
        tenant_id=user.tenant_id,
        cliente_id=cliente_id,
        ano_calendario=dt_mov.year
    )

    return RedirectResponse(
        url=f"/gestao-mei/cliente/{cliente_id}?ano={dt_mov.year}",
        status_code=status.HTTP_302_FOUND
    )


@router.post("/gestao-mei/movimentacoes/{mov_id}/excluir")
def excluir_movimentacao(
    mov_id: uuid.UUID,
    request: Request,
    db: Session = Depends(get_db)
):
    """
    Remove uma movimentação do Livro Caixa e estorna dos limites.
    """
    user = get_user_from_cookie(request, db)
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    mov = db.query(MeiMovimentacaoCaixa).filter_by(id=mov_id, tenant_id=user.tenant_id).first()
    if not mov:
        raise HTTPException(status_code=404, detail="Movimentação não encontrada.")
    cid, ano_mov = mov.cliente_id, mov.data_movimento.year
    db.delete(mov)
    db.commit()
    MeiFaturamentoService.recalcular_controle(db, user.tenant_id, cid, ano_mov)
    return RedirectResponse(url=f"/gestao-mei/cliente/{cid}?ano={ano_mov}", status_code=status.HTTP_302_FOUND)


@router.post("/gestao-mei/movimentacoes/{mov_id}/editar")
def editar_movimentacao_caixa(
    mov_id: uuid.UUID,
    request: Request,
    data_movimento: str = Form(...),
    tipo: str = Form(...),
    valor: str = Form(...),
    descricao: str = Form(...),
    origem_receita: Optional[str] = Form(None),
    natureza_saida: Optional[str] = Form(None),
    categoria: Optional[str] = Form(None),
    numero_documento: Optional[str] = Form(None),
    lembrar_regra: Optional[str] = Form(None),
    db: Session = Depends(get_db)
):
    """Edita uma movimentação do Livro Caixa e atualiza o termômetro."""
    user = get_user_from_cookie(request, db)
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    try:
        dt_mov = datetime.date.fromisoformat(data_movimento)
    except ValueError:
        dt_mov = agora_br().date()
    val_dec = Decimal(valor.replace("R$", "").replace(".", "").replace(",", ".").strip() or "0")
    mov, ano_mov = MeiClassificacaoService.editar_movimentacao(
        db=db, tenant_id=user.tenant_id, mov_id=mov_id, data_movimento=dt_mov, tipo=tipo,
        valor=val_dec, descricao=descricao, origem_receita=origem_receita,
        natureza_saida=natureza_saida, categoria=categoria, numero_documento=numero_documento,
        lembrar_regra=bool(lembrar_regra)
    )
    return RedirectResponse(url=f"/gestao-mei/cliente/{mov.cliente_id}?ano={ano_mov}&editado=1", status_code=status.HTTP_302_FOUND)


@router.post("/gestao-mei/cliente/{cliente_id}/importar-ofx")
async def importar_extrato_ofx(
    cliente_id: uuid.UUID,
    request: Request,
    arquivo_ofx: UploadFile = File(...),
    db: Session = Depends(get_db)
):
    """
    Processador de arquivo OFX com auto-classificação inteligente pelo dicionário e regras aprendidas.
    """
    user = get_user_from_cookie(request, db)
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)

    conteudo = await arquivo_ofx.read()
    texto_ofx = conteudo.decode("latin-1", errors="ignore")

    # Regras customizadas do cliente para classificação
    regras = db.query(MeiRegraClassificacao).filter(
        MeiRegraClassificacao.tenant_id == user.tenant_id,
        (MeiRegraClassificacao.cliente_id == cliente_id) | (MeiRegraClassificacao.cliente_id.is_(None))
    ).all()

    # Parser regex de blocos <STMTTRN> do formato OFX
    transacoes = re.findall(r"<STMTTRN>(.*?)</STMTTRN>", texto_ofx, re.DOTALL | re.IGNORECASE)

    importadas = 0
    ano_referencia = agora_br().year

    for trn in transacoes:
        # Extrai tipo, data, valor, descrição
        tipo_match = re.search(r"<TRNTYPE>(.*)", trn, re.IGNORECASE)
        dt_match = re.search(r"<DTPOSTED>(\d{8})", trn, re.IGNORECASE)
        val_match = re.search(r"<TRNAMT>([\-\d\.,]+)", trn, re.IGNORECASE)
        memo_match = re.search(r"<(?:MEMO|NAME)>(.*)", trn, re.IGNORECASE)
        doc_match = re.search(r"<FITID>(.*)", trn, re.IGNORECASE)

        if not (dt_match and val_match):
            continue

        raw_dt = dt_match.group(1).strip()
        data_mov = datetime.date(int(raw_dt[0:4]), int(raw_dt[4:6]), int(raw_dt[6:8]))
        ano_referencia = data_mov.year

        val_str = val_match.group(1).strip().replace(",", ".")
        try:
            val_num = Decimal(val_str)
        except Exception:
            continue

        tipo_bancario = "CREDITO" if val_num > Decimal("0.00") else "DEBITO"
        descricao = MeiClassificacaoService.sanitizar_descricao_ofx(memo_match.group(1) if memo_match else "Lançamento bancário")
        doc_num = doc_match.group(1).strip() if doc_match else None

        # Auto-classifica
        classif = MeiClassificacaoService.classificar_transacao(
            descricao=descricao,
            valor=val_num,
            tipo_bancario=tipo_bancario,
            regras_customizadas=regras
        )

        db.add(MeiMovimentacaoCaixa(
            tenant_id=user.tenant_id, cliente_id=cliente_id, data_movimento=data_mov,
            tipo=classif["tipo"], valor=abs(val_num), origem_receita=classif["origem_receita"],
            natureza_saida=classif["natureza_saida"], descricao=descricao,
            categoria=classif["categoria"], numero_documento=doc_num,
            origem_registro="IMPORTACAO_OFX", conciliado=True
        ))
        importadas += 1

    db.commit()

    # Recalcula os totais anuais
    MeiFaturamentoService.recalcular_controle(
        db=db,
        tenant_id=user.tenant_id,
        cliente_id=cliente_id,
        ano_calendario=ano_referencia
    )

    return RedirectResponse(
        url=f"/gestao-mei/cliente/{cliente_id}?ano={ano_referencia}&importadas={importadas}",
        status_code=status.HTTP_302_FOUND
    )


@router.post("/gestao-mei/cliente/{cliente_id}/sincronizar-cnpj")
async def sincronizar_cnpj_mei(
    cliente_id: uuid.UUID,
    request: Request,
    ano: Optional[int] = None,
    db: Session = Depends(get_db)
):
    """
    Sincroniza os dados cadastrais e a data de abertura do CNPJ na Receita Federal
    recalculando o limite vigente proporcional e o termômetro.
    """
    user = get_user_from_cookie(request, db)
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)

    ano_vigente = ano or agora_br().year
    await MeiFaturamentoService.sincronizar_dados_cnpj(
        db=db,
        tenant_id=user.tenant_id,
        cliente_id=cliente_id,
        ano_calendario=ano_vigente
    )

    return RedirectResponse(
        url=f"/gestao-mei/cliente/{cliente_id}?ano={ano_vigente}&sincronizado=1",
        status_code=status.HTTP_302_FOUND
    )


@router.get("/gestao-mei/cliente/{cliente_id}/relatorio-mensal-pdf")
def baixar_relatorio_mensal_cgsn_pdf(
    cliente_id: uuid.UUID,
    request: Request,
    competencia: str = "",
    db: Session = Depends(get_db)
):
    """
    Gera e transmite o Relatório Mensal das Receitas Brutas (Resolução CGSN nº 140/2018) em PDF oficial.
    """
    user = get_user_from_cookie(request, db)
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)

    cliente = db.query(models.Cliente).filter(
        models.Cliente.id == cliente_id,
        models.Cliente.tenant_id == user.tenant_id
    ).first()

    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente MEI não encontrado.")

    # Converte competencia "2026-10" em ano e mês
    try:
        ano_str, mes_str = competencia.split("-")
        ano_int = int(ano_str)
        mes_int = int(mes_str)
    except Exception:
        ano_int = agora_br().year
        mes_int = agora_br().month
        competencia = f"{ano_int:04d}-{mes_int:02d}"

    # Busca movimentações da competência
    movs = db.query(MeiMovimentacaoCaixa).filter(
        MeiMovimentacaoCaixa.tenant_id == user.tenant_id,
        MeiMovimentacaoCaixa.cliente_id == cliente_id,
        MeiMovimentacaoCaixa.tipo == "ENTRADA",
        MeiMovimentacaoCaixa.conciliado.is_(True),
        extract("year", MeiMovimentacaoCaixa.data_movimento) == ano_int,
        extract("month", MeiMovimentacaoCaixa.data_movimento) == mes_int
    ).all()

    totais = {f"{s}_{t}": Decimal("0.00") for s in ["comercio", "industria", "servico"] for t in ["sem_nf", "com_nf"]}

    for m in movs:
        origem = (m.origem_receita or "").lower()
        setor = "comercio" if "comercio" in origem else ("industria" if "industria" in origem else "servico")
        sufixo = "com_nf" if "com_nf" in origem else "sem_nf"
        totais[f"{setor}_{sufixo}"] += Decimal(str(m.valor))

    meses_nomes = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro"]
    mes_nome = meses_nomes[mes_int - 1]
    competencia_extenso = f"{mes_nome} de {ano_int}"

    from app.services.mei.relatorio_cgsn_pdf import MeiRelatorioCgsnPdfService
    pdf_bytes = MeiRelatorioCgsnPdfService.gerar_pdf(
        razao_social=cliente.cliente,
        cnpj=cliente.cnpj or "",
        competencia_formatada=competencia_extenso,
        totais_quadrantes=totais,
        data_emissao_str=agora_br().strftime("%d/%m/%Y")
    )

    from fastapi.responses import Response
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="relatorio_cgsn_{competencia}_{cliente.cnpj or "mei"}.pdf"'
        }
    )
