"""
Ingestão analítica compacta (Q04, Q06, Q07) e Settle Window anti-dirty-read (Marco 3).
"""
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional
import uuid

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.timezone import agora_br, para_brasilia
from app.models.dominio import (
    DominioApuracaoFiscal,
    DominioContabilSaldo,
    DominioEmpresaVinculo,
    DominioFiscalDocumento,
    DominioFiscalProdutoST,
    DominioFiscalResumoTributario,
    DominioFolhaResumo,
)

SETTLE_WINDOW_MINUTES = 15


def fora_da_janela_estabilizacao(data_evento: Optional[datetime], now_br: Optional[datetime] = None) -> bool:
    """Retorna True se o registro já passou pela Settle Window (15 min) contra dirty read."""
    if data_evento is None:
        return True
    agora = now_br or agora_br()
    dt = para_brasilia(data_evento)
    return (agora - dt) >= timedelta(minutes=SETTLE_WINDOW_MINUTES)


def _mapa_vinculos(db: Session, tenant_id: uuid.UUID) -> Dict[int, DominioEmpresaVinculo]:
    vinculos = (
        db.execute(select(DominioEmpresaVinculo).where(DominioEmpresaVinculo.tenant_id == tenant_id))
        .scalars()
        .all()
    )
    return {v.codi_emp: v for v in vinculos}


def _classificar_grupo_contabil(classificacao: Optional[str], nome_conta: Optional[str]) -> str:
    clas = (classificacao or "").strip()
    clas_digits = clas.replace(".", "")
    nome = (nome_conta or "").upper()
    if "IMPOSTO" in nome and ("RECOLHER" in nome or "PAGAR" in nome):
        return "IMPOSTOS_A_RECOLHER"
    if "CAIXA" in nome or "BANCO" in nome or clas.startswith("1.1.1") or clas_digits.startswith("111"):
        return "CAIXA_EQUIVALENTES"
    # Exclusões explícitas de Receita Bruta: custos/despesas (grupo 4),
    # deduções/impostos sobre vendas (3.1.2 / "(-)"), financeiras (3.1.3) e não operacionais (3.2).
    if clas_digits.startswith(("4", "312", "313", "32")) or nome.lstrip().startswith("(-)"):
        return "OUTROS"
    if any(k in nome for k in ("NAO OPERACIONA", "NÃO OPERACIONA", "DESCONTO FINANCEIR", "JUROS ")):
        return "OUTROS"
    if clas.startswith("3.1.1") or clas_digits.startswith("311") or "RECEITA BRUTA" in nome:
        return "RECEITA_BRUTA"
    return "OUTROS"


def registrar_fiscal_resumo(
    db: Session,
    tenant_id: uuid.UUID,
    competencia: str,
    records: List[Dict[str, Any]],
) -> int:
    """Substitui de forma idempotente o resumo fiscal por (tenant, codi_emp, competencia)."""
    mapa = _mapa_vinculos(db, tenant_id)
    codis_lote = {int(r["codi_emp"]) for r in records if r.get("codi_emp") and int(r["codi_emp"]) in mapa}
    for codi in codis_lote:
        db.execute(
            delete(DominioFiscalResumoTributario).where(
                DominioFiscalResumoTributario.tenant_id == tenant_id,
                DominioFiscalResumoTributario.codi_emp == codi,
                DominioFiscalResumoTributario.competencia == competencia,
            )
        )

    gravados = 0
    for rec in records:
        codi = rec.get("codi_emp")
        if not codi or int(codi) not in mapa:
            continue
        vinculo = mapa[int(codi)]
        db.add(
            DominioFiscalResumoTributario(
                tenant_id=tenant_id,
                cliente_id=vinculo.cliente_id,
                codi_emp=int(codi),
                competencia=competencia,
                tipo_op=str(rec.get("tipo_op") or "SAIDA").upper(),
                modelo_doc=rec.get("modelo_doc"),
                cfop=str(rec.get("cfop") or "")[:10] or None,
                cst_csosn=str(rec.get("cst_csosn") or rec.get("cst") or "")[:10] or None,
                ncm=str(rec.get("ncm") or "")[:16] or None,
                aliquota=rec.get("aliquota"),
                qtd_docs=int(rec.get("qtd_docs") or 0),
                valor_contabil=rec.get("valor_contabil") or 0,
                base_calculo=rec.get("base_calculo") or 0,
                valor_icms=rec.get("valor_icms") or 0,
                valor_icms_st=rec.get("valor_icms_st") or 0,
                valor_ipi=rec.get("valor_ipi") or 0,
                valor_pis=rec.get("valor_pis") or 0,
                valor_cofins=rec.get("valor_cofins") or 0,
                valor_iss=rec.get("valor_iss") or 0,
                retencoes=rec.get("retencoes") or 0,
            )
        )
        gravados += 1
    return gravados


def registrar_contabil_saldos(
    db: Session,
    tenant_id: uuid.UUID,
    competencia: str,
    records: List[Dict[str, Any]],
) -> int:
    """Substitui de forma idempotente os saldos contábeis por (tenant, codi_emp, competencia)."""
    mapa = _mapa_vinculos(db, tenant_id)
    codis_lote = {int(r["codi_emp"]) for r in records if r.get("codi_emp") and int(r["codi_emp"]) in mapa}
    for codi in codis_lote:
        db.execute(
            delete(DominioContabilSaldo).where(
                DominioContabilSaldo.tenant_id == tenant_id,
                DominioContabilSaldo.codi_emp == codi,
                DominioContabilSaldo.competencia == competencia,
            )
        )

    gravados = 0
    for rec in records:
        codi = rec.get("codi_emp")
        if not codi or int(codi) not in mapa:
            continue
        vinculo = mapa[int(codi)]
        clas = rec.get("classificacao")
        nome = rec.get("nome_conta")
        deb = float(rec.get("debitos") or 0)
        cred = float(rec.get("creditos") or 0)
        ant = float(rec.get("saldo_anterior") or 0)
        saldo_atual = rec.get("saldo_atual") if rec.get("saldo_atual") is not None else (ant + cred - deb)

        db.add(
            DominioContabilSaldo(
                tenant_id=tenant_id,
                cliente_id=vinculo.cliente_id,
                codi_emp=int(codi),
                competencia=competencia,
                codigo_conta=str(rec.get("codigo_conta") or ""),
                classificacao=clas,
                nome_conta=nome,
                grupo_canonico=rec.get("grupo_canonico") or _classificar_grupo_contabil(clas, nome),
                saldo_anterior=ant,
                debitos=deb,
                creditos=cred,
                saldo_atual=saldo_atual,
            )
        )
        gravados += 1
    return gravados


def registrar_folha_resumo(
    db: Session,
    tenant_id: uuid.UUID,
    competencia: str,
    records: List[Dict[str, Any]],
) -> int:
    """Substitui de forma idempotente o resumo agregado de folha por (tenant, codi_emp, competencia)."""
    mapa = _mapa_vinculos(db, tenant_id)
    codis_lote = {int(r["codi_emp"]) for r in records if r.get("codi_emp") and int(r["codi_emp"]) in mapa}
    for codi in codis_lote:
        db.execute(
            delete(DominioFolhaResumo).where(
                DominioFolhaResumo.tenant_id == tenant_id,
                DominioFolhaResumo.codi_emp == codi,
                DominioFolhaResumo.competencia == competencia,
            )
        )

    gravados = 0
    for rec in records:
        codi = rec.get("codi_emp")
        if not codi or int(codi) not in mapa:
            continue
        vinculo = mapa[int(codi)]
        db.add(
            DominioFolhaResumo(
                tenant_id=tenant_id,
                cliente_id=vinculo.cliente_id,
                codi_emp=int(codi),
                competencia=competencia,
                qtd_ativos=int(rec.get("qtd_ativos") or 0),
                qtd_admissoes=int(rec.get("qtd_admissoes") or 0),
                qtd_rescisoes=int(rec.get("qtd_rescisoes") or 0),
                qtd_ferias=int(rec.get("qtd_ferias") or 0),
                possui_prolabore=bool(rec.get("possui_prolabore", False)),
                total_proventos=rec.get("total_proventos") or 0,
                base_inss=rec.get("base_inss") or 0,
                valor_inss=rec.get("valor_inss") or 0,
                base_fgts=rec.get("base_fgts") or 0,
                valor_fgts=rec.get("valor_fgts") or 0,
            )
        )
        gravados += 1
    return gravados


def registrar_fiscal_documentos(
    db: Session,
    tenant_id: uuid.UUID,
    competencia: str,
    records: List[Dict[str, Any]],
) -> int:
    """Substitui de forma idempotente os documentos fiscais detalhados (Q09) por (tenant, codi_emp, competencia)."""
    mapa = _mapa_vinculos(db, tenant_id)
    codis_lote = {int(r["codi_emp"]) for r in records if r.get("codi_emp") and int(r["codi_emp"]) in mapa}
    for codi in codis_lote:
        db.execute(
            delete(DominioFiscalDocumento).where(
                DominioFiscalDocumento.tenant_id == tenant_id,
                DominioFiscalDocumento.codi_emp == codi,
                DominioFiscalDocumento.competencia == competencia,
            )
        )

    gravados = 0
    for rec in records:
        codi = rec.get("codi_emp")
        if not codi or int(codi) not in mapa:
            continue
        vinculo = mapa[int(codi)]
        data_em = rec.get("data_emissao")
        data_em_str = str(data_em)[:20] if data_em is not None else None
        db.add(
            DominioFiscalDocumento(
                tenant_id=tenant_id,
                cliente_id=vinculo.cliente_id,
                codi_emp=int(codi),
                competencia=competencia,
                tipo_op=str(rec.get("tipo_op") or "SAIDA").upper()[:12],
                codi_doc=int(rec["codi_sai"]) if rec.get("codi_sai") is not None else None,
                numero_nf=str(rec.get("numero_nf") or "")[:30] or None,
                serie=str(rec.get("serie") or "")[:10] or None,
                modelo_doc=str(rec.get("modelo_doc") or "")[:20] or None,
                data_emissao=data_em_str,
                chave_nfe=str(rec.get("chave_nfe") or "")[:60] or None,
                cancelada=str(rec.get("cancelada") or "")[:5] or None,
                cnpj_participante=str(rec.get("cnpj_participante") or "")[:20] or None,
                nome_participante=str(rec.get("nome_participante") or "")[:160] or None,
                uf=str(rec.get("uf") or "")[:4] or None,
                cfop=str(rec.get("cfop") or "")[:10] or None,
                cst_csosn=str(rec.get("cst_csosn") or rec.get("cst") or "")[:10] or None,
                ncm=str(rec.get("ncm") or "")[:16] or None,
                valor_contabil=rec.get("valor_contabil") or 0,
                base_calculo=rec.get("base_calculo") or 0,
                valor_icms=rec.get("valor_icms") or 0,
            )
        )
        gravados += 1
    db.flush()
    return gravados


def registrar_canceladas_denegadas(
    db: Session,
    tenant_id: uuid.UUID,
    competencia: str,
    records: List[Dict[str, Any]],
) -> int:
    """Registra documentos cancelados/denegados (Q10) em DominioFiscalDocumento sem apagar Q09."""
    mapa = _mapa_vinculos(db, tenant_id)
    codis_lote = {int(r["codi_emp"]) for r in records if r.get("codi_emp") and int(r["codi_emp"]) in mapa}
    for codi in codis_lote:
        db.execute(
            delete(DominioFiscalDocumento).where(
                DominioFiscalDocumento.tenant_id == tenant_id,
                DominioFiscalDocumento.codi_emp == codi,
                DominioFiscalDocumento.competencia == competencia,
                DominioFiscalDocumento.cancelada == "S",
            )
        )

    gravados = 0
    for rec in records:
        codi = rec.get("codi_emp")
        if not codi or int(codi) not in mapa:
            continue
        vinculo = mapa[int(codi)]
        data_em = rec.get("data_emissao")
        db.add(
            DominioFiscalDocumento(
                tenant_id=tenant_id,
                cliente_id=vinculo.cliente_id,
                codi_emp=int(codi),
                competencia=competencia,
                tipo_op=str(rec.get("tipo_op") or "SAIDA").upper()[:12],
                codi_doc=int(rec["codi_doc"]) if rec.get("codi_doc") is not None else None,
                numero_nf=str(rec.get("numero_nf") or "")[:30] or None,
                serie=str(rec.get("serie") or "")[:10] or None,
                data_emissao=str(data_em)[:20] if data_em is not None else None,
                chave_nfe=str(rec.get("chave_nfe") or "")[:60] or None,
                cancelada=str(rec.get("cancelada") or "S")[:5],
                valor_contabil=rec.get("valor_contabil") or 0,
            )
        )
        gravados += 1
    db.flush()
    return gravados


def registrar_servicos_retencoes(
    db: Session,
    tenant_id: uuid.UUID,
    competencia: str,
    records: List[Dict[str, Any]],
) -> int:
    """Registra resumo de serviços e retenções (Q11) sem sobrescrever saídas Q04."""
    mapa = _mapa_vinculos(db, tenant_id)
    codis_lote = {int(r["codi_emp"]) for r in records if r.get("codi_emp") and int(r["codi_emp"]) in mapa}
    for codi in codis_lote:
        db.execute(
            delete(DominioFiscalResumoTributario).where(
                DominioFiscalResumoTributario.tenant_id == tenant_id,
                DominioFiscalResumoTributario.codi_emp == codi,
                DominioFiscalResumoTributario.competencia == competencia,
                DominioFiscalResumoTributario.tipo_op == "SERVICO_RETENCAO",
            )
        )

    gravados = 0
    for rec in records:
        codi = rec.get("codi_emp")
        if not codi or int(codi) not in mapa:
            continue
        vinculo = mapa[int(codi)]
        db.add(
            DominioFiscalResumoTributario(
                tenant_id=tenant_id,
                cliente_id=vinculo.cliente_id,
                codi_emp=int(codi),
                competencia=competencia,
                tipo_op="SERVICO_RETENCAO",
                cfop=str(rec.get("cfop") or "")[:10] or None,
                qtd_docs=int(rec.get("qtd_docs") or 0),
                valor_contabil=rec.get("valor_contabil") or 0,
                base_calculo=rec.get("base_retencao") or 0,
                retencoes=rec.get("retencoes") or 0,
            )
        )
        gravados += 1
    db.flush()
    return gravados


def registrar_icms_saldo_credor_anterior(
    db: Session,
    tenant_id: uuid.UUID,
    competencia: str,
    records: List[Dict[str, Any]],
) -> int:
    """Registra saldo credor anterior de ICMS/IPI (Q12) em DominioApuracaoFiscal."""
    mapa = _mapa_vinculos(db, tenant_id)
    codis_lote = {int(r["codi_emp"]) for r in records if r.get("codi_emp") and int(r["codi_emp"]) in mapa}
    for codi in codis_lote:
        db.execute(
            delete(DominioApuracaoFiscal).where(
                DominioApuracaoFiscal.tenant_id == tenant_id,
                DominioApuracaoFiscal.codi_emp == codi,
                DominioApuracaoFiscal.competencia == competencia,
                DominioApuracaoFiscal.tributo == "ICMS_SALDO_CREDOR_ANT",
            )
        )

    gravados = 0
    for rec in records:
        codi = rec.get("codi_emp")
        if not codi or int(codi) not in mapa:
            continue
        vinculo = mapa[int(codi)]
        db.add(
            DominioApuracaoFiscal(
                tenant_id=tenant_id,
                cliente_id=vinculo.cliente_id,
                codi_emp=int(codi),
                competencia=competencia,
                tributo="ICMS_SALDO_CREDOR_ANT",
                valor_apurado=rec.get("valor_apurado") or 0,
                status_fechamento=str(rec.get("competencia_ref") or "ANTERIOR")[:30],
            )
        )
        gravados += 1
    db.flush()
    return gravados


from app.services.dominio.icms_ajustes_ingestion_service import (  # noqa: E402,F401
    TRIBUTOS_AJUSTE_ICMS_PERMITIDOS,
    registrar_icms_ajustes_apuracao,
)


def registrar_fiscal_produtos_st(
    db: Session,
    tenant_id: uuid.UUID,
    competencia: str,
    records: List[Dict[str, Any]],
) -> int:
    """Grava de forma idempotente (upsert por item) os produtos fiscais (Q13) preservando múltiplos lotes."""
    mapa = _mapa_vinculos(db, tenant_id)
    gravados = 0
    for rec in records:
        codi = rec.get("codi_emp")
        codigo_prod = str(rec.get("codigo_produto") or rec.get("codi_pdi") or "").strip()[:60]
        if not codi or int(codi) not in mapa or not codigo_prod:
            continue
        codi_int = int(codi)
        vinculo = mapa[codi_int]
        tipo_op = str(rec.get("tipo_op") or "ENTRADA").upper()[:12]
        cfop = str(rec.get("cfop") or "")[:10] or None
        cst_csosn = str(rec.get("cst_csosn") or rec.get("cst") or "")[:10] or None

        existente = (
            db.execute(
                select(DominioFiscalProdutoST).where(
                    DominioFiscalProdutoST.tenant_id == tenant_id,
                    DominioFiscalProdutoST.codi_emp == codi_int,
                    DominioFiscalProdutoST.competencia == competencia,
                    DominioFiscalProdutoST.tipo_op == tipo_op,
                    DominioFiscalProdutoST.codigo_produto == codigo_prod,
                    DominioFiscalProdutoST.cfop == cfop,
                    DominioFiscalProdutoST.cst_csosn == cst_csosn,
                )
            )
            .scalars()
            .first()
        )

        descricao = str(rec.get("descricao_produto") or rec.get("desc_pdi") or "")[:200] or None
        ncm = str(rec.get("ncm") or "")[:16] or None
        qtd_docs = int(rec.get("qtd_docs") or 0)
        quantidade = rec.get("quantidade") or 0
        valor_contabil = rec.get("valor_contabil") or 0
        valor_icms = rec.get("valor_icms") or 0
        valor_icms_st = rec.get("valor_icms_st") or 0
        ultima_mov = str(rec.get("ultima_movimentacao") or "")[:20] or None

        if existente:
            existente.cliente_id = vinculo.cliente_id
            existente.descricao_produto = descricao
            existente.ncm = ncm
            existente.qtd_docs = qtd_docs
            existente.quantidade = quantidade
            existente.valor_contabil = valor_contabil
            existente.valor_icms = valor_icms
            existente.valor_icms_st = valor_icms_st
            existente.ultima_movimentacao = ultima_mov
        else:
            db.add(
                DominioFiscalProdutoST(
                    tenant_id=tenant_id,
                    cliente_id=vinculo.cliente_id,
                    codi_emp=codi_int,
                    competencia=competencia,
                    tipo_op=tipo_op,
                    codigo_produto=codigo_prod,
                    descricao_produto=descricao,
                    ncm=ncm,
                    cfop=cfop,
                    cst_csosn=cst_csosn,
                    qtd_docs=qtd_docs,
                    quantidade=quantidade,
                    valor_contabil=valor_contabil,
                    valor_icms=valor_icms,
                    valor_icms_st=valor_icms_st,
                    ultima_movimentacao=ultima_mov,
                )
            )
        gravados += 1
    db.flush()
    return gravados
