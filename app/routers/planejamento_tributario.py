"""
Roteador da API de Planejamento e Comparativo Tributário.
Acesso estritamente restrito a administradores (ADMIN e MASTER).
Suporta apuração simultânea de dois anos (Ano Atual vs Ano Seguinte Simulado na Reforma Tributária).
"""
import uuid
import re
import unicodedata
from typing import Optional, Dict, Any, List, Tuple
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified
from sqlalchemy import select

from app.database import get_db
from app.api.deps import require_login
from app.models.usuario import Usuario
from app.models.cliente import Cliente
from app.models.balancete import BalanceteAnalise
from app.models.reforma_tributaria import ClienteDossieReforma
from app.schemas.planejamento_tributario import (
    SubmodalidadesTrimestraisInput,
    SimularComparativoManualInput,
    PrejuizoFiscalManualInput
)
from app.services.planejamento_tributario import (
    PlanejamentoTributarioService,
    LucroRealSubmodalidadesEngine,
    DadosPlanejamentoInput,
    BalanceteTrimestralInput,
    RelatorioComparativoResult,
    RelatorioComparativoEvolutivoResult
)
from app.services.planejamento_tributario.pdf import ComparativoPdfGenerator

router = APIRouter(prefix="/api/planejamento-tributario", tags=["Planejamento Tributário"])


def _exigir_admin(current_user: Usuario) -> None:
    if not current_user or current_user.nivel not in ("ADMIN", "MASTER"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Acesso restrito a administradores."
        )


from app.routers.planejamento_tributario_helpers import (
    determinar_tipo_atividade as _determinar_tipo_atividade,
    serializar_relatorio as _serializar_relatorio,
    extrair_dados_financeiros_cliente as _extrair_dados_financeiros_cliente
)


@router.get("/{cliente_id}/comparativo")
async def obter_comparativo_tributario(
    cliente_id: str,
    ano_atual: int = Query(2026, ge=2024, le=2035),
    ano_seguinte: int = Query(2027, ge=2024, le=2035),
    crescimento_pct: float = Query(0.0, ge=-50.0, le=100.0),
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login)
):
    """
    Gera o comparativo em dois quadros: Ano Atual vs Ano Seguinte Simulado (Reforma Tributária).
    Acesso estritamente restrito a ADMINs e MASTERs.
    """
    _exigir_admin(current_user)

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

    dados_input, meta = _extrair_dados_financeiros_cliente(
        cliente, dossie, db, current_user.tenant_id, ano_atual
    )

    if not dados_input or meta["rec_anual"] <= 0:
        return {
            "status": "SEM_DADOS",
            "mensagem": "Nenhum balancete ou relatório com faturamento foi localizado para este cliente. Poste o balancete na coleta para gerar o comparativo.",
            "cliente": {
                "id": str(cliente.id),
                "razao_social": cliente.cliente,
                "cnpj": cliente.cnpj,
                "regime_cadastrado": cliente.regime
            }
        }

    evolutivo: RelatorioComparativoEvolutivoResult = PlanejamentoTributarioService.gerar_comparativo_dois_anos(
        dados=dados_input,
        ano_atual=ano_atual,
        ano_seguinte=ano_seguinte,
        crescimento_receita_pct=crescimento_pct
    )

    quadro_atual_dict = _serializar_relatorio(evolutivo.quadro_ano_atual)
    quadro_seguinte_dict = _serializar_relatorio(evolutivo.quadro_ano_seguinte)

    return {
        "status": "SUCESSO",
        "origem_dados": meta["origem_dados"],
        "cliente": {
            "id": str(cliente.id),
            "razao_social": cliente.cliente,
            "cnpj": cliente.cnpj,
            "regime_cadastrado": cliente.regime,
            "tipo_atividade": meta["tipo_atividade"],
            "cnae": meta["cnae_cliente"]
        },
        "dados_base": {
            "receita_bruta_anual": meta["rec_anual"],
            "despesas_pessoal_anual": meta["folha_anual"],
            "cmv_csp_anual": meta["cmv_anual"],
            "lucro_liquido_contabil": meta["lucro_contabil"],
            "prejuizo_acumulado_anterior": meta.get("prejuizo_acumulado_anterior", 0.0),
            "prejuizo_acumulado_manual": meta.get("prejuizo_acumulado_manual", False),
            "fator_r": evolutivo.quadro_ano_atual.fator_r,
            "diagnostico_fator_r": evolutivo.quadro_ano_atual.diagnostico_fator_r
        },
        "cenarios": quadro_atual_dict["cenarios"],
        "resultado": quadro_atual_dict["resultado"],
        "quadro_ano_atual": quadro_atual_dict,
        "quadro_ano_seguinte": quadro_seguinte_dict,
        "analise_evolutiva": {
            "ano_atual": evolutivo.ano_atual,
            "ano_seguinte": evolutivo.ano_seguinte,
            "crescimento_receita_pct": evolutivo.crescimento_receita_pct,
            "houve_virada_regime": evolutivo.houve_virada_regime,
            "regime_atual_vencedor": evolutivo.regime_atual_vencedor,
            "regime_seguinte_vencedor": evolutivo.regime_seguinte_vencedor,
            "diferenca_economia_evolucao": evolutivo.diferenca_economia_evolucao,
            "diagnostico_transicao": evolutivo.diagnostico_transicao
        }
    }


@router.get("/{cliente_id}/parecer-pdf")
async def baixar_parecer_pdf(
    cliente_id: str,
    ano_atual: int = Query(2026, ge=2024, le=2035),
    ano_seguinte: int = Query(2027, ge=2024, le=2035),
    crescimento_pct: float = Query(0.0, ge=-50.0, le=100.0),
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login)
):
    """
    Gera e faz download do Parecer Técnico em PDF com o Comparativo de Regimes Tributários.
    Layout executivo para entrega institucional ao cliente (CFO Virtual).
    """
    _exigir_admin(current_user)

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

    dados_input, meta = _extrair_dados_financeiros_cliente(
        cliente, dossie, db, current_user.tenant_id, ano_atual
    )

    if not dados_input or meta["rec_anual"] <= 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Nenhum dado de faturamento ou balancete localizado para este cliente. "
                   "Poste o balancete na coleta para gerar o parecer em PDF."
        )

    evolutivo = PlanejamentoTributarioService.gerar_comparativo_dois_anos(
        dados=dados_input,
        ano_atual=ano_atual,
        ano_seguinte=ano_seguinte,
        crescimento_receita_pct=crescimento_pct
    )

    pdf_buffer = ComparativoPdfGenerator.gerar_parecer_pdf(
        razao_social=cliente.cliente or "Empresa",
        cnpj=cliente.cnpj or "Não informado",
        regime_atual=cliente.regime,
        tipo_atividade=meta["tipo_atividade"],
        cnae=meta["cnae_cliente"],
        receita_bruta=meta["rec_anual"],
        folha_anual=meta["folha_anual"],
        fator_r=evolutivo.quadro_ano_atual.fator_r,
        evolutivo=evolutivo
    )

    razao_ascii = unicodedata.normalize('NFKD', cliente.cliente or 'empresa').encode('ASCII', 'ignore').decode('ASCII')
    razao_limpa = re.sub(r'[^a-zA-Z0-9_-]', '_', razao_ascii.lower())[:25]
    filename = f"parecer_comparativo_regimes_{razao_limpa}_{ano_atual}_{ano_seguinte}.pdf"

    return StreamingResponse(
        pdf_buffer,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{filename}"'}
    )



@router.post("/{cliente_id}/submodalidades-trimestrais")
async def analisar_submodalidades_trimestrais(
    cliente_id: str,
    payload: SubmodalidadesTrimestraisInput,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login)
):
    _exigir_admin(current_user)

    try:
        c_uuid = uuid.UUID(cliente_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="ID de cliente inválido.")

    cliente = db.execute(
        select(Cliente).where(Cliente.id == c_uuid, Cliente.tenant_id == current_user.tenant_id)
    ).scalars().first()
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente não encontrado.")

    trimestres_inputs = [
        BalanceteTrimestralInput(
            trimestre=t.trimestre,
            receita_bruta=t.receita_bruta,
            cmv_csp=t.cmv_csp,
            despesas_pessoal=t.despesas_pessoal,
            despesas_operacionais=t.despesas_operacionais,
            lucro_liquido_contabil=t.lucro_liquido_contabil
        )
        for t in payload.trimestres
    ]

    resultado = LucroRealSubmodalidadesEngine.analisar(
        trimestres=trimestres_inputs,
        tipo_atividade=payload.tipo_atividade or "SERVICOS_GERAIS",
        aliquota_iss=payload.aliquota_iss or 0.05,
        aliquota_icms_efetiva=payload.aliquota_icms_efetiva or 0.04,
        aliquota_cpp_patronal=payload.aliquota_cpp_patronal or 0.288,
        prejuizo_acumulado_anterior=payload.prejuizo_acumulado_anterior or 0.0
    )

    return {
        "status": "SUCESSO",
        "cliente_id": str(cliente.id),
        "modalidade_recomendada": resultado.modalidade_recomendada,
        "total_trimestral": resultado.total_trimestral,
        "total_anual_estimativa": resultado.total_anual_estimativa,
        "diferenca_economia": resultado.diferenca_economia,
        "houve_prejuizo_trimestral": resultado.houve_prejuizo_trimestral,
        "impacto_trava_30_pct": resultado.impacto_trava_30_pct,
        "justificativa_tecnica": resultado.justificativa_tecnica,
        "detalhes_por_trimestre": resultado.trimestres_detalhes
    }


@router.post("/simulacao-rapida")
async def simulacao_rapida(
    payload: SimularComparativoManualInput,
    current_user: Usuario = Depends(require_login)
):
    _exigir_admin(current_user)

    dados = DadosPlanejamentoInput(
        receita_bruta_anual=payload.receita_bruta_anual,
        despesas_pessoal_anual=payload.despesas_pessoal_anual,
        cmv_csp_anual=payload.cmv_csp_anual,
        despesas_operacionais_anual=payload.despesas_operacionais_anual,
        lucro_liquido_contabil=payload.lucro_liquido_contabil,
        tributos_pagos_atual=payload.tributos_pagos_atual,
        regime_atual=payload.regime_atual,
        tipo_atividade=payload.tipo_atividade,
        aliquota_iss=payload.aliquota_iss,
        aliquota_icms_efetiva=payload.aliquota_icms_efetiva,
        prejuizo_acumulado_anterior=payload.prejuizo_acumulado_anterior
    )

    relatorio = PlanejamentoTributarioService.gerar_relatorio_comparativo(dados)

    return {
        "status": "SUCESSO",
        "dados_base": {
            "receita_bruta_anual": payload.receita_bruta_anual,
            "despesas_pessoal_anual": payload.despesas_pessoal_anual,
            "fator_r": relatorio.fator_r,
            "diagnostico_fator_r": relatorio.diagnostico_fator_r
        },
        "cenarios": {
            k: {
                "regime": v.regime,
                "elegivel": v.elegivel,
                "total_tributos": v.total_tributos,
                "aliquota_efetiva": v.aliquota_efetiva,
                "detalhes": v.detalhes
            }
            for k, v in relatorio.cenarios.items()
        },
        "resultado": {
            "regime_recomendado": relatorio.regime_recomendado,
            "economia_anual_estimada": relatorio.economia_anual_estimada,
            "percentual_economia": relatorio.percentual_economia,
            "alerta_estrategico": relatorio.alerta_estrategico,
            "solicitar_balancetes_trimestrais": relatorio.solicitar_balancetes_trimestrais
        }
    }


@router.post("/{cliente_id}/prejuizo-fiscal-manual")
async def salvar_prejuizo_fiscal_manual(
    cliente_id: str,
    payload: PrejuizoFiscalManualInput,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login)
):
    """
    Grava e sobrepõe o saldo de Prejuízos Fiscais / Base Negativa de CSLL do cliente.
    Garante persistência permanente no Dossiê, impedindo que novas ingestões de balancetes
    sobreponham o valor auditado na Parte B do LALUR.
    """
    _exigir_admin(current_user)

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

    if not dossie:
        dossie = ClienteDossieReforma(
            cliente_id=cliente.id,
            tenant_id=current_user.tenant_id,
            dados_complementares={},
            atualizado_por=current_user.nome or current_user.email
        )
        db.add(dossie)

    dc = dict(dossie.dados_complementares or {})
    novo_valor = round(float(payload.prejuizo_acumulado), 2)
    dc["prejuizo_acumulado_manual"] = novo_valor
    dc["prejuizo_acumulado_anterior"] = novo_valor
    dc["prejuizo_manual_data"] = payload.origem_ajuste
    
    dossie.dados_complementares = dc
    flag_modified(dossie, "dados_complementares")
    dossie.atualizado_por = current_user.nome or current_user.email

    db.commit()
    db.refresh(dossie)

    return {
        "status": "SUCESSO",
        "mensagem": "Saldo de prejuízos fiscais gravado com sucesso e protegido contra novas extrações.",
        "prejuizo_acumulado": novo_valor
    }

