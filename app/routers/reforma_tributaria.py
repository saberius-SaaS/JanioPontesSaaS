"""
Router da Reforma Tributária (FastAPI).
Endpoints protegidos por RBAC para apuração, dossiê contínuo, snapshots versionados,
sincronização normativa e governança de aprovação técnica.
"""
from fastapi import APIRouter, Depends, Request, HTTPException, status, UploadFile, File, Form, Query
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, StreamingResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified
from sqlalchemy import select, func, desc
from datetime import datetime
import uuid
from typing import List, Optional

from app.database import get_db
from app.api.deps import require_login
from app.models.usuario import Usuario
from app.models.cliente import Cliente
from app.models.reforma_tributaria import ParametrosReforma, ClienteDossieReforma, SimulacaoReforma
from app.services.reforma_tributaria import (
    ReformaTributariaEngine,
    SectorRulesEngine,
    NormativeSyncService,
    ReportChecklistService,
    ReportIngestionService
)
from app.services.reforma_tributaria.pdf_generator import ReformaPdfGenerator
from app.services.cnpj_service import CNPJService
from app.core.storage_service import storage_service
from app.core.timezone import agora_br, formatar_brasilia

from app.schemas.reforma_tributaria import (
    SimularReformaInput,
    SalvarDossieInput,
    SalvarSnapshotInput,
    AtualizarParametrosInput,
    ConfirmarExtracaoInput
)

router = APIRouter(prefix="/reforma-tributaria", tags=["Reforma Tributária"])
templates = Jinja2Templates(directory="app/templates")
templates.env.filters["brasilia"] = formatar_brasilia


def _obter_ou_criar_parametros(db: Session, tenant_id: uuid.UUID) -> ParametrosReforma:
    """Busca os parâmetros do tenant ou inicializa com os padrões oficiais."""
    stmt = select(ParametrosReforma).where(ParametrosReforma.tenant_id == tenant_id)
    params = db.execute(stmt).scalars().first()
    if not params:
        NormativeSyncService.sincronizar_parametros_oficiais(db, tenant_id, "Sistema (Auto-Init)")
        params = db.execute(stmt).scalars().first()
    return params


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
        aliq_sugerida = float(dossie.aliquota_iss_atual)
        if dossie.relatorios_anexados:
            try:
                prop = ReportIngestionService.consolidar_relatorios(dossie.relatorios_anexados)
                aliq_extraida = prop.get("dados_consolidados", {}).get("aliquota_das_atual") or prop.get("dados_consolidados", {}).get("aliquota_iss_atual")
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
            "aliquota_iss_atual": aliq_sugerida,
            "aliquota_das_atual": aliq_sugerida,
            "aliquota_icms_media_atual": float(dossie.aliquota_icms_media_atual),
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


@router.get("/cliente/{cliente_id}/checklist-relatorios")
async def obter_checklist_relatorios(
    cliente_id: str,
    atividade: Optional[str] = Query(None),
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

    import asyncio
    import httpx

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
                sistema_sugerido=rel.get("sistema_origem")
            )
            rel["tipo_relatorio"] = extracao.get("tipo_relatorio", rel.get("tipo_relatorio"))
            rel["sistema_origem"] = extracao.get("sistema_origem", rel.get("sistema_origem"))
            rel["periodo_detectado"] = extracao.get("periodo_detectado") or rel.get("periodo_detectado")
            rel["dados_extraidos"] = extracao.get("dados_extraidos", {})
            rel["sucesso"] = extracao.get("sucesso", True)

        return rel

    async with httpx.AsyncClient(timeout=10.0) as client_http:
        tasks = [_processar_unico_relatorio(dict(rel), client_http) for rel in dossie.relatorios_anexados]
        relatorios_atualizados = await asyncio.gather(*tasks)

    dossie.relatorios_anexados = relatorios_atualizados
    flag_modified(dossie, "relatorios_anexados")
    proposta_conferencia = ReportIngestionService.consolidar_relatorios(dossie.relatorios_anexados)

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


@router.post("/simular")
async def simular_impacto_reforma(
    payload: SimularReformaInput,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login)
):
    """Executa a simulação e retorna o diagnóstico determinístico em tempo real."""
    params = _obter_ou_criar_parametros(db, current_user.tenant_id)
    aliquota_padrao = float(params.aliquota_total_padrao)

    # Se especificou cenário
    if payload.cenario == "OTIMISTA":
        aliquota_padrao = float(params.aliquota_otimista)
    elif payload.cenario == "ESTRESSADO":
        aliquota_padrao = float(params.aliquota_estressada)
    elif payload.aliquota_padrao_reforma and payload.aliquota_padrao_reforma > 0:
        aliquota_padrao = payload.aliquota_padrao_reforma

    origem_b2b = "ESTIMADO_SEM_A10"
    aliq_das_efetiva = payload.aliquota_das_atual
    if payload.cliente_id:
        try:
            c_uuid = uuid.UUID(payload.cliente_id)
            dossie_check = db.execute(
                select(ClienteDossieReforma).where(ClienteDossieReforma.cliente_id == c_uuid)
            ).scalars().first()
            if dossie_check and dossie_check.relatorios_anexados:
                tem_dom_servicos = any(
                    (r.get("tipo_relatorio") == "DOMINIO_SERVICOS" or "SERVIC" in str(r.get("nome_arquivo", "")).upper())
                    for r in dossie_check.relatorios_anexados if r.get("sucesso")
                )
                tem_a10 = any(
                    (r.get("sistema_origem") == "A10" or r.get("tipo_relatorio") == "A10_FATURAMENTO" or "A10" in str(r.get("nome_arquivo", "")).upper())
                    for r in dossie_check.relatorios_anexados if r.get("sucesso")
                )
                if tem_dom_servicos:
                    origem_b2b = "DOMINIO_SERVICOS_AUDITADO"
                elif tem_a10:
                    origem_b2b = "A10_AUDITADO"

                # No Simples Nacional: se o payload veio com alíquota default (5.0 ou 10.0), adota a alíquota apurada no balancete
                if "SIMPLES" in payload.regime.upper():
                    prop = ReportIngestionService.consolidar_relatorios(dossie_check.relatorios_anexados)
                    aliq_apurada = prop.get("dados_consolidados", {}).get("aliquota_das_atual")
                    if aliq_apurada and aliq_apurada > 0 and (aliq_das_efetiva <= 5.0 or aliq_das_efetiva == 10.0):
                        aliq_das_efetiva = float(aliq_apurada)
        except Exception:
            pass

    try:
        diagnostico = ReformaTributariaEngine.calcular_diagnostico_completo(
            regime=payload.regime,
            faturamento_servicos=payload.faturamento_servicos,
            faturamento_produtos=payload.faturamento_produtos,
            compras_insumos_com_credito=payload.compras_insumos_com_credito,
            despesas_folha_salarios=payload.despesas_folha_salarios,
            percentual_b2b=payload.percentual_b2b,
            percentual_compras_simples=payload.percentual_compras_simples,
            percentual_compras_mei_sem_credito=payload.percentual_compras_mei_sem_credito,
            setor_chave=payload.setor_chave,
            cnae=payload.cnae,
            aliquota_iss_atual=payload.aliquota_iss_atual,
            aliquota_icms_atual=payload.aliquota_icms_atual,
            aliquota_das_atual=aliq_das_efetiva,
            aliquota_padrao_reforma=aliquota_padrao,
            cenario=payload.cenario,
            origem_b2b=origem_b2b
        )

        # Campos de conveniência no nível raiz para a interface e relatórios
        setor_identificado = (
            payload.setor_chave
            if payload.setor_chave and payload.setor_chave != "GERAL"
            else SectorRulesEngine.identificar_setor_por_cnae(payload.cnae)
        )
        diagnostico["enquadramento_setorial"] = SectorRulesEngine.calcular_aliquota_efetiva(aliquota_padrao, setor_identificado)
        resumo = diagnostico.get("resumo", {})

        diagnostico["carga_atual_anual"] = resumo.get("tributo_atual_anual", 0.0)
        diagnostico["carga_nova_anual"] = resumo.get("tributo_futuro_anual", 0.0)
        diagnostico["saldo_credor_acumulado"] = resumo.get("saldo_credor_acumulado", 0.0)
        diagnostico["tem_saldo_credor"] = resumo.get("tem_saldo_credor", False)
        diagnostico["variacao_nominal_anual"] = resumo.get("variacao_nominal_anual", 0.0)
        diagnostico["variacao_percentual"] = resumo.get("variacao_percentual_imposto", 0.0)
        diagnostico["aliquota_efetiva_atual"] = resumo.get("carga_atual_percentual", 0.0)
        diagnostico["aliquota_efetiva_reforma"] = resumo.get("carga_futura_percentual", 0.0)
        diagnostico["credito_total_anual"] = diagnostico.get("detalhamento_futuro", {}).get("creditos_insumos", 0.0)
        diagnostico["debito_bruto_anual"] = diagnostico.get("detalhamento_futuro", {}).get("imposto_bruto", 0.0)
        diagnostico["analise_creditos"] = {
            "termometro_folha_insumos": diagnostico.get("indicadores_credito", {}).get("termometro_folha", {}),
            "ponto_equilibrio": diagnostico.get("indicadores_credito", {}).get("ponto_equilibrio", {})
        }
        diagnostico["memorial_auditavel"] = {
            "passos": diagnostico.get("memoria_calculo", [])
        }
        return diagnostico
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/salvar-dossie")
async def salvar_dossie_cliente(
    payload: SalvarDossieInput,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login)
):
    """Salva ou atualiza o Dossiê Permanente do cliente para persistência contínua."""
    try:
        c_uuid = uuid.UUID(payload.cliente_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="ID de cliente inválido.")

    stmt = select(ClienteDossieReforma).where(ClienteDossieReforma.cliente_id == c_uuid)
    dossie = db.execute(stmt).scalars().first()

    if not dossie:
        dossie = ClienteDossieReforma(
            tenant_id=current_user.tenant_id,
            cliente_id=c_uuid,
            regime_apurado=payload.regime_apurado,
            setor_atuacao=payload.setor_atuacao,
            cnae_principal=payload.cnae_principal,
            competencia_base=payload.competencia_base,
            faturamento_anual_total=payload.faturamento_anual_total,
            faturamento_servicos=payload.faturamento_servicos,
            faturamento_produtos=payload.faturamento_produtos,
            percentual_b2b=payload.percentual_b2b,
            percentual_b2c=payload.percentual_b2c,
            compras_insumos_com_credito=payload.compras_insumos_com_credito,
            despesas_folha_salarios=payload.despesas_folha_salarios,
            percentual_compras_simples=payload.percentual_compras_simples,
            percentual_compras_mei_sem_credito=payload.percentual_compras_mei_sem_credito,
            aliquota_iss_atual=payload.aliquota_iss_atual,
            aliquota_icms_media_atual=payload.aliquota_icms_media_atual,
            dados_complementares=payload.dados_complementares,
            atualizado_por=current_user.nome or current_user.email
        )
        db.add(dossie)
    else:
        dossie.regime_apurado = payload.regime_apurado
        dossie.setor_atuacao = payload.setor_atuacao
        dossie.cnae_principal = payload.cnae_principal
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
        dossie.dados_complementares = payload.dados_complementares
        dossie.atualizado_por = current_user.nome or current_user.email

    db.commit()
    db.refresh(dossie)

    return {
        "status": "SUCESSO",
        "mensagem": "Dossiê permanente do cliente salvo com sucesso.",
        "dossie_id": str(dossie.id)
    }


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


@router.post("/sincronizar-normas")
async def sincronizar_normas_oficiais(
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login)
):
    """Dispara a sincronização atômica das normas oficiais e varredura de impacto na carteira."""
    relatorio = NormativeSyncService.sincronizar_parametros_oficiais(
        db=db,
        tenant_id=current_user.tenant_id,
        usuario_responsavel=current_user.nome or current_user.email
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

    import re
    import unicodedata

    razao_ascii = unicodedata.normalize('NFKD', razao_social).encode('ASCII', 'ignore').decode('ASCII')
    razao_limpa = re.sub(r'[^a-zA-Z0-9_-]', '_', razao_ascii.lower())[:25]
    filename = f"parecer_reforma_{razao_limpa}_v{simulacao.versao}.pdf"

    return StreamingResponse(
        pdf_buffer,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{filename}"'}
    )



