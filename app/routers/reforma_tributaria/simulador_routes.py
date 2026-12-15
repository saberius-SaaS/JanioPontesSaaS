"""
Sub-roteador de Simulação, Motor de Cálculo e Dossiê da Reforma Tributária.
"""
import uuid
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import select

from app.database import get_db
from app.api.deps import require_login
from app.models.usuario import Usuario
from app.models.reforma_tributaria import ClienteDossieReforma
from app.services.reforma_tributaria import (
    ReformaTributariaEngine,
    SectorRulesEngine,
    ReportIngestionService
)
from app.schemas.reforma_tributaria import SimularReformaInput, SalvarDossieInput
from ._shared import _obter_ou_criar_parametros

router = APIRouter(prefix="/reforma-tributaria")


@router.post("/simular")
async def simular_impacto_reforma(
    payload: SimularReformaInput,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login)
):
    """Executa a simulação e retorna o diagnóstico determinístico em tempo real."""
    params = _obter_ou_criar_parametros(db, current_user.tenant_id)
    aliquota_padrao_base = float(params.aliquota_total_padrao)
    aliquota_cbs_base = float(params.aliquota_cbs)
    aliquota_ibs_base = float(params.aliquota_ibs)

    aliquota_padrao = aliquota_padrao_base
    if payload.cenario == "OTIMISTA":
        aliquota_padrao = float(params.aliquota_otimista)
    elif payload.cenario == "ESTRESSADO":
        aliquota_padrao = float(params.aliquota_estressada)
    elif payload.aliquota_padrao_reforma and payload.aliquota_padrao_reforma > 0:
        aliquota_padrao = float(payload.aliquota_padrao_reforma)

    fator_escala = (aliquota_padrao / aliquota_padrao_base) if aliquota_padrao_base > 0 else 1.0
    aliquota_cbs = float(payload.aliquota_cbs) if (payload.aliquota_cbs and payload.aliquota_cbs > 0) else round(aliquota_cbs_base * fator_escala, 2)
    aliquota_ibs = float(payload.aliquota_ibs) if (payload.aliquota_ibs and payload.aliquota_ibs > 0) else round(aliquota_ibs_base * fator_escala, 2)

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
            aliquota_cbs=aliquota_cbs,
            aliquota_ibs=aliquota_ibs,
            cenario=payload.cenario,
            origem_b2b=origem_b2b,
            outras_despesas_operacionais=payload.outras_despesas_operacionais,
            total_despesas_balancete=payload.total_despesas_balancete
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
        
        dc = dict(payload.dados_complementares or dossie.dados_complementares or {})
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
        "mensagem": "Dossiê permanente do cliente salvo com sucesso.",
        "dossie_id": str(dossie.id)
    }
