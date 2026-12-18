"""
Motor de Auditoria Preventiva, Auto-Resolução, Silenciamentos e Tarefas AUDITAR (Marco 3).
"""
from datetime import date
from decimal import Decimal
import hashlib
from typing import Any, Dict, List, Optional
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.timezone import hoje_br
from app.models.cliente import Cliente
from app.models.dominio import (
    DominioApuracaoFiscal,
    DominioAuditAchado,
    DominioAuditSilenciamento,
    DominioContabilSaldo,
    DominioFiscalDocumento,
    DominioFiscalProdutoST,
    DominioFiscalResumoTributario,
    DominioFolhaResumo,
)
from app.models.obrigacao import Obrigacao
from app.models.tarefa import Tarefa
from app.services.dominio.audit_rules_cruzado import avaliar_regras_cruzadas
from app.services.dominio.audit_rules_declaracoes import avaliar_matriz_declaracoes
from app.services.dominio.audit_rules_lucro import avaliar_regras_lucro
from app.services.dominio.audit_rules_simples import avaliar_regras_simples
from app.services.dominio.audit_rules_st import (
    avaliar_regras_icms_st_produto,
    competencias_janela_retroativa,
)


def inferir_departamento_regra(regra_codigo: str) -> str:
    """Mapeia o código da regra de auditoria para o departamento responsável."""
    cod = (regra_codigo or "").upper()
    if any(k in cod for k in ("CONTABIL", "BALANCETE", "CAIXA", "PASSIVO", "ECD", "ECF")):
        return "CONTABIL"
    if any(k in cod for k in ("FOLHA", "TRABALHISTA", "INSS", "FGTS", "ESOCIAL", "FATOR_R", "DP_")):
        return "TRABALHISTA"
    return "FISCAL"


def _enriquecer_evidencias_com_docs(
    evidencias: List[Dict[str, Any]],
    docs: List[DominioFiscalDocumento],
) -> List[Dict[str, Any]]:
    """Anexa os documentos fiscais detalhados (Q09) às evidências agregadas por CFOP/CST/NCM."""
    if not evidencias or not docs:
        return evidencias
    por_chave: Dict[tuple, List[Dict[str, Any]]] = {}
    for d in docs:
        chave = ((d.cfop or "").strip(), (d.cst_csosn or "").strip(), (d.ncm or "").strip())
        por_chave.setdefault(chave, []).append(
            {
                "numero_nf": d.numero_nf,
                "serie": d.serie,
                "modelo_doc": d.modelo_doc,
                "data_emissao": d.data_emissao,
                "chave_nfe": d.chave_nfe,
                "cancelada": d.cancelada,
                "cnpj_participante": d.cnpj_participante,
                "nome_participante": d.nome_participante,
                "uf": d.uf,
                "cfop": d.cfop,
                "cst": d.cst_csosn,
                "ncm": d.ncm,
                "valor_contabil": float(d.valor_contabil or 0),
                "base_calculo": float(d.base_calculo or 0),
                "valor_icms": float(d.valor_icms or 0),
            }
        )

    enriquecidas: List[Dict[str, Any]] = []
    for ev in evidencias:
        item = dict(ev)
        chave = (
            str(ev.get("cfop") or "").strip(),
            str(ev.get("cst") or ev.get("cst_csosn") or "").strip(),
            str(ev.get("ncm") or "").strip(),
        )
        matched = por_chave.get(chave)
        if matched is None and not chave[2]:
            # Fallback para regras sem NCM na chave (ex.: ICMS-ST por CFOP+CST)
            matched = [
                doc_item
                for (cf, cs, _), lst in por_chave.items()
                if cf == chave[0] and (not chave[1] or cs == chave[1])
                for doc_item in lst
            ]
        if matched:
            item["documentos"] = matched[:50]
        enriquecidas.append(item)
    return enriquecidas


def _carregar_regras_silenciadas(db: Session, tenant_id: uuid.UUID, cliente_id: uuid.UUID) -> set[str]:
    hoje = hoje_br()
    sils = (
        db.execute(
            select(DominioAuditSilenciamento).where(
                DominioAuditSilenciamento.tenant_id == tenant_id,
                DominioAuditSilenciamento.cliente_id == cliente_id,
            )
        )
        .scalars()
        .all()
    )
    return {s.regra_codigo for s in sils if s.valido_ate is None or s.valido_ate >= hoje}


def _resolver_obrigacao_auditoria(db: Session, tenant_id: uuid.UUID) -> Obrigacao:
    ob = (
        db.execute(
            select(Obrigacao).where(
                Obrigacao.tenant_id == tenant_id,
                Obrigacao.nome == "Auditoria Preventiva Domínio",
            )
        )
        .scalars()
        .first()
    )
    if not ob:
        ob = Obrigacao(
            tenant_id=tenant_id,
            nome="Auditoria Preventiva Domínio",
            departamento="FISCAL",
            status="ATIVO",
        )
        db.add(ob)
        db.flush()
    return ob


def executar_auditoria_preventiva(
    db: Session,
    *,
    tenant_id: uuid.UUID,
    cliente_id: uuid.UUID,
    competencia: str,
    criar_tarefas_auditar: bool = False,
    folha_12m: Optional[Decimal] = None,
    rbt12: Optional[Decimal] = None,
) -> Dict[str, Any]:
    """
    Executa regras declarativas para cliente+competência, grava em dominio_audit_achados
    e auto-resolve achados que desapareceram. Em Shadow Mode (criar_tarefas_auditar=False),
    não cria tarefas na fila ativa.
    """
    cliente = (
        db.execute(select(Cliente).where(Cliente.id == cliente_id, Cliente.tenant_id == tenant_id))
        .scalars()
        .first()
    )
    if not cliente:
        raise ValueError("Cliente não encontrado.")

    resumos = (
        db.execute(
            select(DominioFiscalResumoTributario).where(
                DominioFiscalResumoTributario.tenant_id == tenant_id,
                DominioFiscalResumoTributario.cliente_id == cliente_id,
                DominioFiscalResumoTributario.competencia == competencia,
            )
        )
        .scalars()
        .all()
    )
    docs_fiscais = (
        db.execute(
            select(DominioFiscalDocumento).where(
                DominioFiscalDocumento.tenant_id == tenant_id,
                DominioFiscalDocumento.cliente_id == cliente_id,
                DominioFiscalDocumento.competencia == competencia,
            )
        )
        .scalars()
        .all()
    )
    saldos = (
        db.execute(
            select(DominioContabilSaldo).where(
                DominioContabilSaldo.tenant_id == tenant_id,
                DominioContabilSaldo.cliente_id == cliente_id,
                DominioContabilSaldo.competencia == competencia,
            )
        )
        .scalars()
        .all()
    )
    folhas = (
        db.execute(
            select(DominioFolhaResumo).where(
                DominioFolhaResumo.tenant_id == tenant_id,
                DominioFolhaResumo.cliente_id == cliente_id,
                DominioFolhaResumo.competencia == competencia,
            )
        )
        .scalars()
        .all()
    )
    apuracoes = (
        db.execute(
            select(DominioApuracaoFiscal).where(
                DominioApuracaoFiscal.tenant_id == tenant_id,
                DominioApuracaoFiscal.cliente_id == cliente_id,
                DominioApuracaoFiscal.competencia == competencia,
            )
        )
        .scalars()
        .all()
    )
    tarefas = (
        db.execute(
            select(Tarefa).where(
                Tarefa.tenant_id == tenant_id,
                Tarefa.cliente_id == cliente_id,
                Tarefa.mes_ano == competencia,
            )
        )
        .scalars()
        .all()
    )
    janela_6m = competencias_janela_retroativa(competencia, meses=6)
    produtos_st_saidas = (
        db.execute(
            select(DominioFiscalProdutoST).where(
                DominioFiscalProdutoST.tenant_id == tenant_id,
                DominioFiscalProdutoST.cliente_id == cliente_id,
                DominioFiscalProdutoST.competencia == competencia,
                DominioFiscalProdutoST.tipo_op == "SAIDA",
            )
        )
        .scalars()
        .all()
    )
    produtos_st_entradas = (
        db.execute(
            select(DominioFiscalProdutoST).where(
                DominioFiscalProdutoST.tenant_id == tenant_id,
                DominioFiscalProdutoST.cliente_id == cliente_id,
                DominioFiscalProdutoST.competencia.in_(janela_6m),
                DominioFiscalProdutoST.tipo_op == "ENTRADA",
            )
        )
        .scalars()
        .all()
    )

    candidatos: List[Dict[str, Any]] = []
    regime = (cliente.regime or "").upper()
    if "SIMPLES" in regime:
        candidatos.extend(avaliar_regras_simples(resumos, folha_12m=folha_12m, rbt12=rbt12))
    else:
        candidatos.extend(avaliar_regras_lucro(resumos))
    candidatos.extend(avaliar_regras_cruzadas(resumos, saldos, folhas, tarefas))
    candidatos.extend(avaliar_regras_icms_st_produto(produtos_st_saidas, produtos_st_entradas))
    candidatos.extend(
        avaliar_matriz_declaracoes(
            regime=regime,
            resumos=resumos,
            docs_fiscais=docs_fiscais,
            apuracoes=apuracoes,
            saldos=saldos,
            folhas=folhas,
            tarefas=tarefas,
            rbt12=rbt12,
        )
    )

    silenciadas = _carregar_regras_silenciadas(db, tenant_id, cliente_id)
    ativos = [c for c in candidatos if c["regra_codigo"] not in silenciadas]
    codigos_ativos = {c["regra_codigo"] for c in ativos}

    existentes = (
        db.execute(
            select(DominioAuditAchado).where(
                DominioAuditAchado.tenant_id == tenant_id,
                DominioAuditAchado.cliente_id == cliente_id,
                DominioAuditAchado.competencia == competencia,
            )
        )
        .scalars()
        .all()
    )
    mapa_exist = {a.regra_codigo: a for a in existentes}

    abertos = 0
    resolvidos_auto = 0
    tarefas_criadas = 0

    for codigo, achado in mapa_exist.items():
        if codigo not in codigos_ativos and achado.status == "ABERTO":
            achado.status = "RESOLVIDO_AUTO"
            resolvidos_auto += 1

    for c in ativos:
        codigo = c["regra_codigo"]
        depto = inferir_departamento_regra(codigo)
        explicacao = dict(c.get("explicacao") or {})
        explicacao["departamento"] = depto
        evidencias = _enriquecer_evidencias_com_docs(c.get("evidencias") or [], docs_fiscais)

        achado = mapa_exist.get(codigo)
        if achado:
            achado.severidade = c["severidade"]
            achado.impacto_financeiro_estimado = c["impacto_financeiro_estimado"]
            achado.explicacao_tecnica_json = explicacao
            achado.evidencia_docs_json = evidencias
            if achado.status == "RESOLVIDO_AUTO":
                achado.status = "ABERTO"
        else:
            achado = DominioAuditAchado(
                tenant_id=tenant_id,
                cliente_id=cliente_id,
                regra_codigo=codigo,
                severidade=c["severidade"],
                competencia=competencia,
                impacto_financeiro_estimado=c["impacto_financeiro_estimado"],
                explicacao_tecnica_json=explicacao,
                evidencia_docs_json=evidencias,
                status="ABERTO",
            )
            db.add(achado)
            db.flush()

        if criar_tarefas_auditar and c["severidade"] == "CRITICO" and not achado.tarefa_id:
            digest = hashlib.sha1(f"{cliente_id}:{codigo}:{competencia}".encode("utf-8")).hexdigest()[:16]
            id_ctrl = f"AUD-{digest}"
            t_exist = db.execute(select(Tarefa).where(Tarefa.id_controle == id_ctrl)).scalars().first()
            if not t_exist:
                ob = _resolver_obrigacao_auditoria(db, tenant_id)
                t_exist = Tarefa(
                    tenant_id=tenant_id,
                    mes_ano=competencia,
                    cliente_id=cliente_id,
                    obrigacao_id=ob.id,
                    vencimento=hoje_br(),
                    vencimento_legal=hoje_br(),
                    departamento=depto,
                    status="PENDENTE",
                    acao="AUDITAR",
                    nivel=5,
                    id_controle=id_ctrl,
                    notas_validacao=(
                        f"[{codigo}] {explicacao.get('titulo', codigo)} | "
                        f"Impacto estimado: R$ {c['impacto_financeiro_estimado']:.2f} | "
                        f"{explicacao.get('acao_recomendada', '')}"
                    ),
                )
                db.add(t_exist)
                db.flush()
                tarefas_criadas += 1
            achado.tarefa_id = t_exist.id

        abertos += 1

    db.commit()
    return {
        "cliente_id": str(cliente_id),
        "competencia": competencia,
        "achados_abertos": abertos,
        "resolvidos_auto": resolvidos_auto,
        "tarefas_criadas": tarefas_criadas,
        "shadow_mode": not criar_tarefas_auditar,
    }


def silenciar_achado(
    db: Session,
    *,
    tenant_id: uuid.UUID,
    cliente_id: uuid.UUID,
    regra_codigo: str,
    motivo: str,
    aprovado_por: str,
    valido_ate: Optional[date] = None,
) -> DominioAuditSilenciamento:
    """Homologa falso positivo e silencia achados abertos da regra para o cliente."""
    sil = DominioAuditSilenciamento(
        tenant_id=tenant_id,
        cliente_id=cliente_id,
        regra_codigo=regra_codigo,
        motivo=motivo,
        valido_ate=valido_ate,
        aprovado_por=aprovado_por,
    )
    db.add(sil)

    abertos = (
        db.execute(
            select(DominioAuditAchado).where(
                DominioAuditAchado.tenant_id == tenant_id,
                DominioAuditAchado.cliente_id == cliente_id,
                DominioAuditAchado.regra_codigo == regra_codigo,
                DominioAuditAchado.status == "ABERTO",
            )
        )
        .scalars()
        .all()
    )
    for a in abertos:
        a.status = "SILENCIADO"

    db.commit()
    db.refresh(sil)
    return sil
