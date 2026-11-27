"""
Sub-roteador de Relatórios, Checklist e Ingestão Documental da Reforma Tributária.
"""
import uuid
import asyncio
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, Query
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified
from sqlalchemy import select
import httpx

from app.database import get_db
from app.api.deps import require_login
from app.models.usuario import Usuario
from app.models.cliente import Cliente
from app.models.reforma_tributaria import ClienteDossieReforma
from app.services.reforma_tributaria import (
    ReportChecklistService,
    ReportIngestionService
)
from app.core.storage_service import storage_service
from app.core.timezone import agora_br
from app.schemas.reforma_tributaria import ConfirmarExtracaoInput

router = APIRouter(prefix="/reforma-tributaria")


@router.get("/cliente/{cliente_id}/checklist-relatorios")
async def obter_checklist_relatorios(
    cliente_id: str,
    atividade: Optional[str] = Query(None),
    simplificado: bool = Query(False),
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login)
):
    """Retorna o checklist adaptativo de relatórios exigidos para o regime e atividade do cliente."""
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

    regime_cliente = dossie.regime_apurado if (dossie and dossie.regime_apurado) else cliente.regime
    setor_cliente = dossie.setor_atuacao if (dossie and dossie.setor_atuacao) else None
    cnae_cliente = dossie.cnae_principal if (dossie and dossie.cnae_principal) else getattr(cliente, "cnae", None)

    tipo_atividade = ReportChecklistService.normalizar_tipo_atividade(
        tipo_atividade=atividade,
        setor_chave=setor_cliente,
        cnae=cnae_cliente,
        razao_social=cliente.cliente
    )

    if atividade and dossie and dossie.setor_atuacao != tipo_atividade:
        dossie.setor_atuacao = tipo_atividade
        db.commit()

    if simplificado:
        checklist_base = ReportChecklistService.obter_checklist_simplificado(regime=regime_cliente)
    else:
        checklist_base = ReportChecklistService.obter_checklist(
            regime=regime_cliente,
            setor_chave=setor_cliente,
            tipo_atividade=tipo_atividade,
            razao_social=cliente.cliente,
            cnae=cnae_cliente
        )

    relatorios_enviados = dossie.relatorios_anexados if (dossie and dossie.relatorios_anexados) else []

    status_validado = ReportChecklistService.validar_status_envio(checklist_base, relatorios_enviados)
    return {
        "cliente_id": str(cliente.id),
        "razao_social": cliente.cliente,
        "regime": ReportChecklistService.normalizar_regime(regime_cliente),
        "tipo_atividade": tipo_atividade,
        **status_validado,
        "relatorios_enviados": relatorios_enviados
    }


@router.post("/cliente/{cliente_id}/upload-relatorios")
async def upload_relatorios(
    cliente_id: str,
    arquivos: List[UploadFile] = File(...),
    tipo_relatorio: Optional[str] = Form(None),
    sistema_origem: Optional[str] = Form(None),
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login)
):
    """Recebe múltiplos relatórios, salva no Storage, executa extração e retorna proposta de conferência."""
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
            tenant_id=current_user.tenant_id,
            cliente_id=c_uuid,
            regime_apurado=ReportChecklistService.normalizar_regime(cliente.regime),
            atualizado_por=current_user.nome or current_user.email,
            relatorios_anexados=[]
        )
        db.add(dossie)
        db.flush()

    relatorios_existentes = list(dossie.relatorios_anexados or [])
    novos_processados = []

    # Se múltiplos arquivos foram enviados de uma vez, nunca forçar tipo único para o lote todo,
    # permitindo a identificação inteligente individual de cada relatório (ex: Folha + Balancete + DRE).
    tipo_forcado_lote = tipo_relatorio if len(arquivos) == 1 else None

    for arq in arquivos:
        content = await arq.read()
        if not content:
            continue

        extracao = ReportIngestionService.processar_relatorio(
            content=content,
            filename=arq.filename,
            tipo_forcado=tipo_forcado_lote,
            sistema_sugerido=sistema_origem
        )

        await arq.seek(0)
        url_storage = await storage_service.upload_file(arq, cliente_nome=f"Reforma_{cliente.cliente}")

        relatorio_id = str(uuid.uuid4())
        item_anexo = {
            "id": relatorio_id,
            "tipo_relatorio": extracao.get("tipo_relatorio", "OUTROS_DOCUMENTOS"),
            "sistema_origem": extracao.get("sistema_origem", sistema_origem or "INDEFINIDO"),
            "nome_arquivo": arq.filename,
            "storage_path": url_storage,
            "periodo_detectado": extracao.get("periodo_detectado"),
            "dados_extraidos": extracao.get("dados_extraidos", {}),
            "enviado_em": agora_br().strftime("%d/%m/%Y %H:%M"),
            "enviado_por": current_user.nome or current_user.email,
            "sucesso": extracao.get("sucesso", True)
        }
        novos_processados.append(item_anexo)

    # Atualização dos relatórios no dossiê:
    # 1. Preserva 100% dos relatórios do lote atual recém-enviados (nenhum sobrescreve o outro no lote).
    # 2. Em relação aos relatórios previamente armazenados, substitui se tiver o mesmo nome de arquivo
    #    ou se for atualização do mesmo tipo específico com mesma competência.
    nomes_novos = {item["nome_arquivo"] for item in novos_processados}
    tipos_especificos_novos = {
        item["tipo_relatorio"] for item in novos_processados
        if item["tipo_relatorio"] != "OUTROS_DOCUMENTOS"
    }

    relatorios_preservados = []
    for r_antigo in relatorios_existentes:
        # Se for o mesmo nome de arquivo, será substituído pela nova versão
        if r_antigo.get("nome_arquivo") in nomes_novos:
            continue
        # Se um novo relatório do mesmo tipo específico foi enviado e não há distinção clara de períodos, substitui
        tipo_ant = r_antigo.get("tipo_relatorio")
        if tipo_ant in tipos_especificos_novos:
            novo_corresp = next((n for n in novos_processados if n.get("tipo_relatorio") == tipo_ant), None)
            per_ant = r_antigo.get("periodo_detectado")
            per_novo = novo_corresp.get("periodo_detectado") if novo_corresp else None
            # Se períodos diferem (ex: 1º Semestre vs 2º Semestre), preserva ambos no histórico
            if per_ant and per_novo and per_ant != per_novo:
                relatorios_preservados.append(r_antigo)
            else:
                continue
        else:
            relatorios_preservados.append(r_antigo)

    dossie.relatorios_anexados = relatorios_preservados + novos_processados
    flag_modified(dossie, "relatorios_anexados")
    dossie.atualizado_por = current_user.nome or current_user.email

    proposta_conferencia = ReportIngestionService.consolidar_relatorios(dossie.relatorios_anexados)

    # Atualiza automaticamente o dossiê contínuo com os dados consolidados extraídos
    dc = proposta_conferencia.get("dados_consolidados", {})
    if dc.get("faturamento_anual_total", 0.0) > 0:
        dossie.faturamento_anual_total = dc["faturamento_anual_total"]
    if dc.get("faturamento_produtos", 0.0) > 0:
        dossie.faturamento_produtos = dc["faturamento_produtos"]
        if dc.get("faturamento_servicos", 0.0) == 0.0:
            dossie.faturamento_servicos = 0.0
    if dc.get("faturamento_servicos", 0.0) > 0:
        dossie.faturamento_servicos = dc["faturamento_servicos"]
    if dc.get("compras_insumos_com_credito", 0.0) > 0:
        dossie.compras_insumos_com_credito = dc["compras_insumos_com_credito"]
    if dc.get("despesas_folha_salarios", 0.0) > 0:
        dossie.despesas_folha_salarios = dc["despesas_folha_salarios"]
    if dc.get("percentual_b2b", 0.0) > 0:
        dossie.percentual_b2b = dc["percentual_b2b"]
        dossie.percentual_b2c = dc.get("percentual_b2c", max(0.0, 100.0 - dc["percentual_b2b"]))
    if dc.get("percentual_compras_simples", 0.0) > 0:
        dossie.percentual_compras_simples = dc["percentual_compras_simples"]
    if dc.get("percentual_compras_mei_sem_credito", 0.0) > 0:
        dossie.percentual_compras_mei_sem_credito = dc["percentual_compras_mei_sem_credito"]
    if dc.get("aliquota_iss_atual", 0.0) > 0:
        dossie.aliquota_iss_atual = dc["aliquota_iss_atual"]
    if dc.get("aliquota_icms_media_atual", 0.0) > 0:
        dossie.aliquota_icms_media_atual = dc["aliquota_icms_media_atual"]
    if proposta_conferencia.get("competencia_base"):
        dossie.competencia_base = proposta_conferencia["competencia_base"]

    db.commit()
    db.refresh(dossie)

    return {
        "status": "SUCESSO",
        "mensagem": f"{len(novos_processados)} relatório(s) processado(s) e anexado(s) com sucesso.",
        "novos_processados": novos_processados,
        "proposta_conferencia": proposta_conferencia,
        "total_anexados": len(dossie.relatorios_anexados)
    }


@router.post("/cliente/{cliente_id}/reprocessar-relatorios")
async def reprocessar_relatorios(
    cliente_id: str,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login)
):
    """
    Reprocessa e reextrai os dados fiscais e contábeis de todos os relatórios
    já anexados ao dossiê do cliente, atualizando os parâmetros da empresa.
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
    if not dossie or not dossie.relatorios_anexados:
        raise HTTPException(status_code=400, detail="Nenhum relatório anexado encontrado para este cliente.")

    async def _processar_unico_relatorio(rel: dict, client_http: httpx.AsyncClient) -> dict:
        storage_path = rel.get("storage_path")
        nome_arquivo = rel.get("nome_arquivo", "documento.pdf")
        conteudo = None

        # 1. Tenta baixar diretamente via client nativo do GCS (muito mais rápido e imune a expiração)
        try:
            conteudo = storage_service.download_file_bytes(storage_path)
        except Exception:
            conteudo = None

        # 2. Fallback via HTTP com retentativa de refresh de URL assinada
        if not conteudo and storage_path and storage_path.startswith("http"):
            try:
                resp = await client_http.get(storage_path)
                if resp.status_code == 200:
                    conteudo = resp.content
            except Exception:
                try:
                    nova_url = storage_service.refresh_signed_url(storage_path)
                    if nova_url and nova_url != storage_path:
                        rel["storage_path"] = nova_url
                        resp = await client_http.get(nova_url)
                        if resp.status_code == 200:
                            conteudo = resp.content
                except Exception:
                    pass

        if conteudo:
            extracao = ReportIngestionService.processar_relatorio(
                content=conteudo,
                filename=nome_arquivo,
                sistema_sugerido=rel.get("sistema_origem"),
                regime=dossie.regime_apurado or cliente.regime
            )
            rel["tipo_relatorio"] = extracao.get("tipo_relatorio", rel.get("tipo_relatorio"))
            rel["sistema_origem"] = extracao.get("sistema_origem", rel.get("sistema_origem"))
            rel["periodo_detectado"] = extracao.get("periodo_detectado") or rel.get("periodo_detectado")
            rel["dados_extraidos"] = extracao.get("dados_extraidos", {})
            rel["sucesso"] = extracao.get("sucesso", True)

        return rel

    import gc
    relatorios_atualizados = []
    async with httpx.AsyncClient(timeout=15.0) as client_http:
        for rel in dossie.relatorios_anexados:
            rel_proc = await _processar_unico_relatorio(dict(rel), client_http)
            relatorios_atualizados.append(rel_proc)
            gc.collect()

    dossie.relatorios_anexados = relatorios_atualizados
    flag_modified(dossie, "relatorios_anexados")
    proposta_conferencia = ReportIngestionService.consolidar_relatorios(dossie.relatorios_anexados)

    dc = proposta_conferencia.get("dados_consolidados", {})
    for k in ["faturamento_anual_total", "faturamento_produtos", "faturamento_servicos", "compras_insumos_com_credito", "despesas_folha_salarios", "percentual_b2b", "percentual_compras_simples", "percentual_compras_mei_sem_credito"]:
        if dc.get(k, 0.0) > 0:
            setattr(dossie, k, dc[k])
    if dc.get("percentual_b2b", 0.0) > 0:
        dossie.percentual_b2c = dc.get("percentual_b2c", max(0.0, 100.0 - dc["percentual_b2b"]))
    if dc.get("faturamento_produtos", 0.0) > 0 and dc.get("faturamento_servicos", 0.0) == 0.0:
        dossie.faturamento_servicos = 0.0
        dossie.aliquota_iss_atual = 0.0
    elif dc.get("aliquota_iss_atual", 0.0) > 0:
        dossie.aliquota_iss_atual = dc["aliquota_iss_atual"]
    if dc.get("aliquota_icms_media_atual", 0.0) > 0:
        dossie.aliquota_icms_media_atual = dc["aliquota_icms_media_atual"]
    if proposta_conferencia.get("competencia_base"):
        dossie.competencia_base = proposta_conferencia["competencia_base"]

    dossie.atualizado_por = current_user.nome or current_user.email
    db.commit()
    db.refresh(dossie)

    return {
        "status": "SUCESSO",
        "mensagem": f"{len(relatorios_atualizados)} relatório(s) reprocessado(s) com sucesso.",
        "proposta_conferencia": proposta_conferencia,
        "total_anexados": len(dossie.relatorios_anexados)
    }


@router.post("/cliente/{cliente_id}/confirmar-extracao")
async def confirmar_extracao(
    cliente_id: str,
    payload: ConfirmarExtracaoInput,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login)
):
    """Persiste os números conferidos e validados pelo analista no Dossiê Permanente do cliente."""
    try:
        c_uuid = uuid.UUID(cliente_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="ID de cliente inválido.")

    dossie = db.execute(
        select(ClienteDossieReforma).where(ClienteDossieReforma.cliente_id == c_uuid)
    ).scalars().first()

    if not dossie:
        raise HTTPException(status_code=404, detail="Dossiê do cliente não encontrado.")

    dossie.competencia_base = payload.competencia_base
    dossie.faturamento_anual_total = payload.faturamento_anual_total
    dossie.faturamento_servicos = payload.faturamento_servicos
    dossie.faturamento_produtos = payload.faturamento_produtos
    dossie.percentual_b2b = payload.percentual_b2b
    dossie.percentual_b2c = payload.percentual_b2c
    dossie.compras_insumos_com_credito = payload.compras_insumos_com_credito
    dossie.despesas_folha_salarios = payload.despesas_folha_salarios
    dossie.percentual_compras_simples = payload.percentual_compras_simples
    dossie.percentual_compras_mei_sem_credito = payload.percentual_compras_mei_sem_credito
    dossie.aliquota_iss_atual = payload.aliquota_iss_atual
    dossie.aliquota_icms_media_atual = payload.aliquota_icms_media_atual
    
    dc = dict(dossie.dados_complementares or {})
    if payload.total_despesas_balancete:
        dc["total_despesas_balancete"] = payload.total_despesas_balancete
    if payload.outras_despesas_operacionais:
        dc["outras_despesas_operacionais"] = payload.outras_despesas_operacionais
    dossie.dados_complementares = dc
    
    dossie.atualizado_por = current_user.nome or current_user.email
    db.commit()
    db.refresh(dossie)

    return {
        "status": "SUCESSO",
        "mensagem": "Dados da extração conferidos e consolidados no Dossiê com sucesso.",
        "dossie_id": str(dossie.id)
    }


@router.delete("/cliente/{cliente_id}/relatorios/{relatorio_id}")
async def remover_relatorio(
    cliente_id: str,
    relatorio_id: str,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login)
):
    """Exclui um relatório anexado do Dossiê do cliente e recalcula a proposta de dados."""
    try:
        c_uuid = uuid.UUID(cliente_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="ID de cliente inválido.")

    dossie = db.execute(
        select(ClienteDossieReforma).where(ClienteDossieReforma.cliente_id == c_uuid)
    ).scalars().first()

    if not dossie or not dossie.relatorios_anexados:
        raise HTTPException(status_code=404, detail="Nenhum relatório encontrado para este cliente.")

    relatorios = [r for r in dossie.relatorios_anexados if r.get("id") != relatorio_id]
    dossie.relatorios_anexados = relatorios
    dossie.atualizado_por = current_user.nome or current_user.email
    db.commit()
    db.refresh(dossie)

    proposta_recalculada = ReportIngestionService.consolidar_relatorios(dossie.relatorios_anexados)

    return {
        "status": "SUCESSO",
        "mensagem": "Relatório removido com sucesso.",
        "proposta_conferencia": proposta_recalculada,
        "total_anexados": len(dossie.relatorios_anexados)
    }
