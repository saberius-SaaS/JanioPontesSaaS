"""
Sub-roteador de Snapshots, Governança, Pareceres e PDF da Reforma Tributária.
"""
import uuid
import re
import unicodedata
from typing import Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Body
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from sqlalchemy import select, func

from app.database import get_db
from app.api.deps import require_login
from app.models.usuario import Usuario
from app.models.cliente import Cliente
from app.models.reforma_tributaria import ClienteDossieReforma, SimulacaoReforma
from app.services.reforma_tributaria import (
    SectorRulesEngine,
    NormativeSyncService
)
from app.services.reforma_tributaria.pdf_generator import ReformaPdfGenerator
from app.core.timezone import agora_br
from app.schemas.reforma_tributaria import SalvarSnapshotInput

router = APIRouter(prefix="/reforma-tributaria")


@router.post("/salvar-snapshot")
async def salvar_snapshot(
    payload: SalvarSnapshotInput,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login)
):
    """Salva um snapshot versionado e imutável para a memória histórica."""
    try:
        c_uuid = uuid.UUID(payload.cliente_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="ID de cliente inválido.")

    # Próxima versão sequencial
    max_versao = db.execute(
        select(func.coalesce(func.max(SimulacaoReforma.versao), 0))
        .where(SimulacaoReforma.cliente_id == c_uuid)
    ).scalar_one()

    nova_versao = max_versao + 1

    dossie = db.execute(
        select(ClienteDossieReforma).where(ClienteDossieReforma.cliente_id == c_uuid)
    ).scalars().first()

    dados_entrada = dict(payload.dados_entrada_snapshot)
    if ("cnae" not in dados_entrada or not dados_entrada["cnae"]) and dossie and dossie.cnae_principal:
        dados_entrada["cnae"] = dossie.cnae_principal
    if ("setor" not in dados_entrada or not dados_entrada["setor"]) and dossie and dossie.setor_atuacao:
        dados_entrada["setor"] = dossie.setor_atuacao
    if dossie and dossie.relatorios_anexados:
        dados_entrada["relatorios_fontes"] = dossie.relatorios_anexados

    snapshot = SimulacaoReforma(
        tenant_id=current_user.tenant_id,
        cliente_id=c_uuid,
        dossie_id=dossie.id if dossie else None,
        versao=nova_versao,
        titulo=payload.titulo,
        regime_apurado=payload.regime_apurado,
        cenario_aplicado=payload.cenario_aplicado,
        dados_entrada_snapshot=dados_entrada,
        resultado_consolidado=payload.resultado_consolidado,
        cronograma_transicao=payload.cronograma_transicao,
        memoria_calculo=payload.memoria_calculo,
        indicadores_credito=payload.indicadores_credito,
        decisao_simples=payload.decisao_simples,
        status_aprovacao=payload.status_aprovacao,
        observacoes_internas=payload.observacoes_internas,
        criado_por=current_user.nome or current_user.email
    )
    db.add(snapshot)
    db.commit()
    db.refresh(snapshot)

    return {
        "status": "SUCESSO",
        "snapshot_id": str(snapshot.id),
        "versao": snapshot.versao,
        "mensagem": f"Snapshot Versão {snapshot.versao} registrado com sucesso."
    }


@router.post("/simulacao/{simulacao_id}/toggle-portal")
async def toggle_portal_cliente(
    simulacao_id: str,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login)
):
    """Alterna a visibilidade do parecer no Portal do Cliente."""
    if current_user.nivel not in ["ADMIN", "MASTER"]:
        raise HTTPException(status_code=403, detail="Apenas administradores podem liberar pareceres no Portal.")

    try:
        s_uuid = uuid.UUID(simulacao_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="ID de simulação inválido.")

    simulacao = db.execute(
        select(SimulacaoReforma).where(
            SimulacaoReforma.id == s_uuid,
            SimulacaoReforma.tenant_id == current_user.tenant_id
        )
    ).scalars().first()

    if not simulacao:
        raise HTTPException(status_code=404, detail="Simulação não encontrada.")

    simulacao.liberado_portal_cliente = not simulacao.liberado_portal_cliente
    db.commit()

    return {
        "status": "SUCESSO",
        "liberado_portal": simulacao.liberado_portal_cliente,
        "mensagem": "Visibilidade no Portal do Cliente atualizada com sucesso."
    }


@router.post("/simulacao/{simulacao_id}/homologar")
async def homologar_simulacao(
    simulacao_id: str,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login)
):
    """Homologa tecnicamente o diagnóstico para emissão formal e liberação."""
    if current_user.nivel not in ["ADMIN", "MASTER"]:
        raise HTTPException(status_code=403, detail="Apenas administradores podem homologar diagnósticos.")

    try:
        s_uuid = uuid.UUID(simulacao_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="ID de simulação inválido.")

    simulacao = db.execute(
        select(SimulacaoReforma).where(
            SimulacaoReforma.id == s_uuid,
            SimulacaoReforma.tenant_id == current_user.tenant_id
        )
    ).scalars().first()

    if not simulacao:
        raise HTTPException(status_code=404, detail="Simulação não encontrada.")

    simulacao.status_aprovacao = "HOMOLOGADO_ADMIN"
    simulacao.homologado_por = current_user.nome or current_user.email
    simulacao.homologado_em = agora_br()
    db.commit()

    return {
        "status": "SUCESSO",
        "status_aprovacao": simulacao.status_aprovacao,
        "homologado_por": str(current_user.id),
        "homologado_em": simulacao.homologado_em.isoformat() if simulacao.homologado_em else None,
        "mensagem": "Diagnóstico homologado tecnicamente com sucesso."
    }


@router.delete("/simulacao/{simulacao_id}")
async def excluir_simulacao(
    simulacao_id: str,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login)
):
    """
    Exclui um parecer/snapshot técnico não homologado.
    Pareceres homologados possuem validade jurídica formal e são estritamente imutáveis.
    """
    if current_user.nivel not in ["ADMIN", "MASTER"]:
        raise HTTPException(status_code=403, detail="Apenas administradores podem excluir pareceres.")

    try:
        s_uuid = uuid.UUID(simulacao_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="ID de simulação inválido.")

    simulacao = db.execute(
        select(SimulacaoReforma).where(
            SimulacaoReforma.id == s_uuid,
            SimulacaoReforma.tenant_id == current_user.tenant_id
        )
    ).scalars().first()

    if not simulacao:
        raise HTTPException(status_code=404, detail="Simulação não encontrada.")

    if simulacao.homologado_por or simulacao.status_aprovacao == "HOMOLOGADO_ADMIN":
        raise HTTPException(
            status_code=400,
            detail="Pareceres homologados possuem validade jurídica formal e não podem ser excluídos."
        )

    db.delete(simulacao)
    db.commit()

    return {
        "status": "SUCESSO",
        "mensagem": "Parecer excluído com sucesso."
    }


@router.get("/consultar-normas-ia")
async def consultar_normas_oficiais_ia(
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login)
):
    """Consulta fontes legislativas e IA para propor atualização normativa antes da gravação."""
    return await NormativeSyncService.consultar_atualizacao_oficial_ia(
        db=db,
        tenant_id=current_user.tenant_id
    )


@router.post("/sincronizar-normas")
async def sincronizar_normas_oficiais(
    payload: Optional[Dict[str, Any]] = Body(default=None),
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login)
):
    """Dispara a sincronização atômica das normas oficiais e varredura de impacto na carteira."""
    parametros_customizados = None
    if isinstance(payload, dict) and any(
        k in payload for k in ("aliquota_cbs", "aliquota_ibs", "aliquota_otimista", "aliquota_estressada")
    ):
        parametros_customizados = payload

    relatorio = NormativeSyncService.sincronizar_parametros_oficiais(
        db=db,
        tenant_id=current_user.tenant_id,
        usuario_responsavel=current_user.nome or current_user.email,
        parametros_customizados=parametros_customizados
    )
    # Adicionar aliases compatíveis para o frontend e testes
    relatorio["versao"] = relatorio.get("pacote_versao")
    relatorio["clientes_impactados_total"] = len(relatorio.get("clientes_impactados", []))
    relatorio["aliquota_iva_padrao"] = relatorio.get("aliquota_padrao")
    return relatorio


@router.get("/simulacao/{simulacao_id}/pdf")
async def baixar_parecer_pdf(
    simulacao_id: str,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login)
):
    """Gera e faz streaming do Parecer Executivo da Reforma Tributária em PDF."""
    try:
        s_uuid = uuid.UUID(simulacao_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="ID de simulação inválido.")

    simulacao = db.execute(
        select(SimulacaoReforma).where(
            SimulacaoReforma.id == s_uuid,
            SimulacaoReforma.tenant_id == current_user.tenant_id
        )
    ).scalars().first()

    if not simulacao:
        raise HTTPException(status_code=404, detail="Parecer não encontrado.")

    cliente = db.execute(
        select(Cliente).where(Cliente.id == simulacao.cliente_id)
    ).scalars().first()

    razao_social = cliente.cliente if cliente else "Contribuinte"
    cnpj = cliente.cnpj if cliente else ""
    dossie = db.execute(
        select(ClienteDossieReforma).where(ClienteDossieReforma.cliente_id == simulacao.cliente_id)
    ).scalars().first()

    dados_snap = simulacao.dados_entrada_snapshot or {}
    cnae = (
        dados_snap.get("cnae")
        or dados_snap.get("cnae_principal")
        or (dossie.cnae_principal if dossie else None)
        or ""
    )
    setor = (
        dados_snap.get("setor")
        or dados_snap.get("setor_atuacao")
        or (dossie.setor_atuacao if dossie else None)
        or SectorRulesEngine.identificar_setor_por_cnae(cnae)
    )

    resultado_apuracao = dict(simulacao.resultado_consolidado or {})
    if "decisao_simples" not in resultado_apuracao and simulacao.decisao_simples:
        resultado_apuracao["decisao_simples"] = simulacao.decisao_simples
    if "indicadores_credito" not in resultado_apuracao and simulacao.indicadores_credito:
        resultado_apuracao["indicadores_credito"] = simulacao.indicadores_credito

    # Determinar origem_b2b se não estiver explicitada
    if "origem_b2b" not in resultado_apuracao:
        origem = "ESTIMADO_SEM_A10"
        if dossie and dossie.relatorios_anexados:
            if any((r.get("sistema_origem") == "A10" or r.get("tipo_relatorio") == "A10_FATURAMENTO" or "A10" in str(r.get("nome_arquivo", "")).upper()) for r in dossie.relatorios_anexados if r.get("sucesso")):
                origem = "A10_AUDITADO"
        resultado_apuracao["origem_b2b"] = origem

    periodo_ref = None
    if dossie and dossie.competencia_base:
        periodo_ref = dossie.competencia_base
    elif simulacao.dados_entrada_snapshot:
        periodo_ref = simulacao.dados_entrada_snapshot.get("competencia_base") or simulacao.dados_entrada_snapshot.get("periodo_referencia")
    if not periodo_ref:
        periodo_ref = resultado_apuracao.get("competencia_base") or resultado_apuracao.get("periodo_referencia")

    pdf_buffer = ReformaPdfGenerator.gerar_parecer_pdf(
        razao_social=razao_social,
        cnpj=cnpj,
        regime_atual=simulacao.regime_apurado,
        cnae=cnae,
        versao_parecer=simulacao.versao,
        resultado_apuracao=resultado_apuracao,
        homologado_por=simulacao.homologado_por,
        homologado_em=simulacao.homologado_em,
        setor=setor,
        periodo_referencia=periodo_ref
    )

    razao_ascii = unicodedata.normalize('NFKD', razao_social).encode('ASCII', 'ignore').decode('ASCII')
    razao_limpa = re.sub(r'[^a-zA-Z0-9_-]', '_', razao_ascii.lower())[:25]
    filename = f"parecer_reforma_{razao_limpa}_v{simulacao.versao}.pdf"

    return StreamingResponse(
        pdf_buffer,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{filename}"'}
    )
