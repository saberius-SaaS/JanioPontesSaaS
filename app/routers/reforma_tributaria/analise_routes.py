"""
Sub-roteador de Análise, Telas e Cadastro da Reforma Tributária.
"""
import uuid
from typing import Optional
from fastapi import APIRouter, Depends, Request, HTTPException, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session
from sqlalchemy import select, desc

from app.database import get_db
from app.api.deps import require_login
from app.models.usuario import Usuario
from app.models.cliente import Cliente
from app.models.reforma_tributaria import ClienteDossieReforma, SimulacaoReforma
from app.services.reforma_tributaria import (
    SectorRulesEngine,
    ReportIngestionService
)
from app.services.cnpj_service import CNPJService
from ._shared import templates, _obter_ou_criar_parametros

router = APIRouter(prefix="/reforma-tributaria")


@router.get("", response_class=HTMLResponse)
async def pagina_reforma_tributaria(
    request: Request,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login)
):
    """Tela principal do módulo da Reforma Tributária."""
    if current_user.nivel not in ["ADMIN", "MASTER", "GERENTE", "COLABORADOR"]:
        return RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)

    # Clientes ativos da carteira do tenant para seleção rápida
    clientes = db.execute(
        select(Cliente)
        .where(Cliente.tenant_id == current_user.tenant_id, Cliente.status == "ATIVO")
        .order_by(Cliente.cliente)
    ).scalars().all()

    # Parâmetros vigentes
    params = _obter_ou_criar_parametros(db, current_user.tenant_id)

    # Diagnósticos/Snapshots recentes gerados
    snapshots_recentes = db.execute(
        select(SimulacaoReforma)
        .where(SimulacaoReforma.tenant_id == current_user.tenant_id)
        .order_by(desc(SimulacaoReforma.criado_em))
        .limit(20)
    ).scalars().all()

    return templates.TemplateResponse(
        request=request,
        name="reforma_tributaria/index.html",
        context={
            "request": request,
            "user": current_user,
            "clientes": clientes,
            "parametros": params,
            "snapshots_recentes": snapshots_recentes
        }
    )


@router.get("/cliente/{cliente_id}")
async def obter_dados_cliente(
    cliente_id: str,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login)
):
    """
    Retorna os dados cadastrais do cliente e seu Dossiê Permanente (se já existente).
    Permite carregar o formulário instantaneamente e continuar de onde o colega parou.
    """
    try:
        c_uuid = uuid.UUID(cliente_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="ID de cliente inválido.")

    cliente = db.execute(
        select(Cliente).where(Cliente.id == c_uuid, Cliente.tenant_id == current_user.tenant_id)
    ).scalars().first()

    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente não encontrado.")

    dossie = db.execute(
        select(ClienteDossieReforma).where(ClienteDossieReforma.cliente_id == c_uuid)
    ).scalars().first()

    # Busca histórico de simulações do cliente
    simulacoes = db.execute(
        select(SimulacaoReforma)
        .where(SimulacaoReforma.cliente_id == c_uuid)
        .order_by(desc(SimulacaoReforma.versao))
    ).scalars().all()

    simulacoes_data = [
        {
            "id": str(s.id),
            "versao": s.versao,
            "titulo": s.titulo,
            "cenario": s.cenario_aplicado,
            "status_aprovacao": s.status_aprovacao,
            "liberado_portal": s.liberado_portal_cliente,
            "criado_em": s.criado_em.strftime("%d/%m/%Y %H:%M") if s.criado_em else "-",
            "criado_por": s.criado_por,
            "resultado_resumo": s.resultado_consolidado.get("resumo", {}) if s.resultado_consolidado else {}
        }
        for s in simulacoes
    ]

    # Normalização de regime tributário cadastral
    regime_cliente = cliente.regime
    regime_normalizado = "SIMPLES NACIONAL"
    if regime_cliente:
        r_up = regime_cliente.strip().upper()
        if "SIMPLES" in r_up:
            regime_normalizado = "SIMPLES NACIONAL"
        elif "REAL" in r_up:
            regime_normalizado = "LUCRO REAL"
        elif "PRESUMIDO" in r_up:
            regime_normalizado = "LUCRO PRESUMIDO"
        elif "MEI" in r_up:
            regime_normalizado = "MEI"
        else:
            regime_normalizado = regime_cliente.strip()

    # Identificação do CNAE e Enquadramento Setorial
    dados_cnpj = None
    cnaes_secundarios = []
    cnae_descricao = ""
    cnae_identificado = None

    if dossie and dossie.cnae_principal:
        cnae_identificado = dossie.cnae_principal
        setor_sugerido = dossie.setor_atuacao or SectorRulesEngine.identificar_setor_por_cnae(cnae_identificado)
    else:
        # Se não há CNAE gravado no dossiê, busca automaticamente via CNPJ na Receita Federal
        if cliente.cnpj:
            try:
                dados_cnpj = await CNPJService.consultar_cnpj(cliente.cnpj)
            except Exception:
                dados_cnpj = None

            if dados_cnpj and dados_cnpj.get("cnae_principal"):
                cnae_identificado = dados_cnpj["cnae_principal"]
                cnae_descricao = dados_cnpj.get("cnae_principal_descricao", "")
                setor_sugerido = dados_cnpj.get("setor_sugerido") or SectorRulesEngine.identificar_setor_por_cnae(cnae_identificado)
                cnaes_secundarios = dados_cnpj.get("cnaes_secundarios", [])

                # Persiste no dossiê contínuo para evitar consultas redundantes no futuro
                if dossie:
                    dossie.cnae_principal = cnae_identificado
                    if not dossie.setor_atuacao:
                        dossie.setor_atuacao = setor_sugerido
                    dossie.atualizado_por = "Receita Federal (Automático)"
                    db.commit()
                else:
                    dossie = ClienteDossieReforma(
                        tenant_id=cliente.tenant_id,
                        cliente_id=c_uuid,
                        cnae_principal=cnae_identificado,
                        setor_atuacao=setor_sugerido,
                        regime_apurado=regime_normalizado,
                        atualizado_por="Receita Federal (Automático)"
                    )
                    db.add(dossie)
                    db.commit()
                    db.refresh(dossie)
            else:
                setor_sugerido = SectorRulesEngine.identificar_setor_por_cnae(None)
        else:
            setor_sugerido = SectorRulesEngine.identificar_setor_por_cnae(None)

    dossie_data = None
    if dossie:
        is_ind = float(dossie.faturamento_produtos or 0) > 0 and float(dossie.faturamento_servicos or 0) == 0
        aliq_sugerida = float(dossie.aliquota_icms_media_atual if is_ind else dossie.aliquota_iss_atual)
        if dossie.relatorios_anexados:
            try:
                prop = ReportIngestionService.consolidar_relatorios(dossie.relatorios_anexados)
                dc = prop.get("dados_consolidados", {})
                aliq_extraida = dc.get("aliquota_efetiva_consumo_atual") or dc.get("aliquota_das_atual") or (dc.get("aliquota_icms_media_atual") if is_ind else dc.get("aliquota_iss_atual"))
                if aliq_extraida and aliq_extraida > 0:
                    aliq_sugerida = float(aliq_extraida)
            except Exception:
                pass

        dossie_data = {
            "id": str(dossie.id),
            "regime_apurado": dossie.regime_apurado,
            "setor_atuacao": dossie.setor_atuacao,
            "cnae_principal": dossie.cnae_principal,
            "competencia_base": dossie.competencia_base,
            "faturamento_anual_total": float(dossie.faturamento_anual_total),
            "faturamento_servicos": float(dossie.faturamento_servicos),
            "faturamento_produtos": float(dossie.faturamento_produtos),
            "percentual_b2b": float(dossie.percentual_b2b),
            "percentual_b2c": float(dossie.percentual_b2c),
            "compras_insumos_com_credito": float(dossie.compras_insumos_com_credito),
            "despesas_folha_salarios": float(dossie.despesas_folha_salarios),
            "percentual_compras_simples": float(dossie.percentual_compras_simples),
            "percentual_compras_mei_sem_credito": float(getattr(dossie, "percentual_compras_mei_sem_credito", 0.0) or 0.0),
            "total_despesas_balancete": float((dossie.dados_complementares or {}).get("total_despesas_balancete", 0.0)) or (float(prop.get("dados_consolidados", {}).get("total_despesas_balancete", 0.0)) if dossie.relatorios_anexados else 0.0),
            "outras_despesas_operacionais": float((dossie.dados_complementares or {}).get("outras_despesas_operacionais", 0.0)) or (float(prop.get("dados_consolidados", {}).get("outras_despesas_operacionais", 0.0)) if dossie.relatorios_anexados else 0.0),
            "dados_complementares": dossie.dados_complementares or {},
            "aliquota_iss_atual": 0.0 if is_ind else aliq_sugerida,
            "aliquota_das_atual": aliq_sugerida,
            "aliquota_icms_media_atual": float(dossie.aliquota_icms_media_atual or aliq_sugerida),
            "aliquota_efetiva_consumo_atual": aliq_sugerida,
            "relatorios_anexados": dossie.relatorios_anexados or [],
            "atualizado_por": dossie.atualizado_por,
            "atualizado_em": dossie.atualizado_em.strftime("%d/%m/%Y %H:%M") if dossie.atualizado_em else "-"
        }

    return {
        "cliente": {
            "id": str(cliente.id),
            "razao_social": cliente.cliente,
            "nome_fantasia": cliente.nome_fantasia or cliente.cliente,
            "cnpj": cliente.cnpj or "",
            "cnae": dossie.cnae_principal if dossie else (cnae_identificado or ""),
            "cnae_descricao": cnae_descricao,
            "regime": regime_normalizado,
            "regime_cadastral": cliente.regime or "",
            "setor_sugerido": setor_sugerido,
            "regras_setor": SectorRulesEngine.obter_regras_setor(setor_sugerido),
            "cnaes_secundarios": cnaes_secundarios
        },
        "dossie": dossie_data,
        "historico_simulacoes": simulacoes_data
    }


@router.get("/cnpj/{cnpj}/consultar")
async def consultar_dados_cnpj(
    cnpj: str,
    current_user: Usuario = Depends(require_login)
):
    """Consulta dados cadastrais, CNAE principal e secundários de um CNPJ na base pública."""
    resultado = await CNPJService.consultar_cnpj(cnpj)
    if not resultado:
        raise HTTPException(
            status_code=404,
            detail="CNPJ não localizado na base pública ou serviço temporariamente indisponível."
        )
    return resultado
