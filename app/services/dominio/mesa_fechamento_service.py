"""
Serviço de agregação da Mesa de Fechamento por Regime e Cockpit do Cliente (Fase A).
Opera com Gestão por Exceção: ~70-80% Prontos (lote) e ~20-30% Exceções (Cockpit).
"""
from decimal import Decimal
from typing import Any, Dict, List, Optional
import uuid

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.models.cliente import Cliente
from app.models.dominio import (
    DominioApuracaoFiscal,
    DominioAuditAchado,
    DominioEmpresaVinculo,
    DominioFiscalResumoTributario,
)
from app.models.simples_apuracao import ApuracaoSimplesNacional
from app.models.tarefa import Protocolo, Solicitacao, Tarefa


def _competencia_iso(competencia: str) -> str:
    raw = (competencia or "").strip()
    if "/" in raw and len(raw) == 7:
        mes, ano = raw.split("/", 1)
        return f"{ano}-{mes}"
    return raw


def _variantes_competencia(competencia: str) -> List[str]:
    raw = (competencia or "").strip()
    if "/" in raw and len(raw) == 7:
        mes, ano = raw.split("/", 1)
        return [f"{mes}/{ano}", f"{ano}-{mes}"]
    if "-" in raw and len(raw) == 7:
        ano, mes = raw.split("-", 1)
        return [f"{mes}/{ano}", f"{ano}-{mes}"]
    return [raw]

REGIMES_CANONICOS = ("SIMPLES", "PRESUMIDO", "REAL", "MEI", "OUTROS")


def normalizar_regime(raw: Optional[str]) -> str:
    """Agrupa variações textuais de regime em categorias canônicas da Mesa."""
    txt = (raw or "").strip().upper()
    if "MEI" in txt:
        return "MEI"
    if "SIMPLES" in txt:
        return "SIMPLES"
    if "PRESUMIDO" in txt:
        return "PRESUMIDO"
    if "REAL" in txt:
        return "REAL"
    return "OUTROS"


def traduzir_achado_didatico(achado: DominioAuditAchado) -> Dict[str, Any]:
    """Formata o achado no padrão didático: o que aconteceu, impacto (R$) e o que fazer."""
    exp = achado.explicacao_tecnica_json or {}
    impacto = Decimal(str(achado.impacto_financeiro_estimado or 0))
    return {
        "id": str(achado.id),
        "regra_codigo": achado.regra_codigo,
        "severidade": (achado.severidade or "ATENCAO").upper(),
        "status": (achado.status or "ABERTO").upper(),
        "o_que_aconteceu": str(getattr(achado, "titulo", None) or exp.get("titulo") or exp.get("resumo") or achado.regra_codigo),
        "detalhe": str(getattr(achado, "descricao", None) or exp.get("descricao") or exp.get("mensagem") or exp.get("detalhe") or ""),
        "impacto_rs": float(impacto),
        "o_que_fazer": str(
            exp.get("acao_recomendada")
            or "Conferir lançamento no Domínio e aguardar nova coleta, ou silenciar com justificativa legal."
        ),
        "departamento": str(exp.get("departamento") or "FISCAL").upper(),
    }


def _classificar_semaforo(
    vinculado: bool,
    achados_abertos: List[DominioAuditAchado],
    possui_coleta: bool = True,
) -> str:
    if not vinculado:
        return "SEM_VINCULO"
    if any((a.severidade or "").upper() == "CRITICO" for a in achados_abertos):
        return "BLOQUEADO"
    if achados_abertos:
        return "PENDENCIA"
    if not possui_coleta:
        return "SEM_COLETA"
    return "PRONTO"


def montar_mesa_fechamento(
    db: Session,
    *,
    tenant_id: uuid.UUID,
    competencia: str,
    regime: Optional[str] = None,
    status_filtro: Optional[str] = None,
    busca: Optional[str] = None,
) -> Dict[str, Any]:
    """Retorna linhas agregadas e KPIs da Mesa de Fechamento para a competência."""
    clientes = (
        db.execute(
            select(Cliente)
            .where(Cliente.tenant_id == tenant_id, Cliente.status == "ATIVO")
            .order_by(Cliente.cliente.asc())
        )
        .scalars()
        .all()
    )
    vinculos = {
        v.cliente_id: v
        for v in db.execute(
            select(DominioEmpresaVinculo).where(DominioEmpresaVinculo.tenant_id == tenant_id)
        )
        .scalars()
        .all()
    }
    achados_abertos = (
        db.execute(
            select(DominioAuditAchado).where(
                DominioAuditAchado.tenant_id == tenant_id,
                DominioAuditAchado.competencia == competencia,
                DominioAuditAchado.status == "ABERTO",
            )
        )
        .scalars()
        .all()
    )
    achados_por_cliente: Dict[uuid.UUID, List[DominioAuditAchado]] = {}
    for a in achados_abertos:
        achados_por_cliente.setdefault(a.cliente_id, []).append(a)

    comp_vars = _variantes_competencia(competencia)
    clientes_com_coleta = set(
        db.execute(
            select(DominioFiscalResumoTributario.cliente_id).where(
                DominioFiscalResumoTributario.tenant_id == tenant_id,
                DominioFiscalResumoTributario.competencia.in_(comp_vars),
            )
        )
        .scalars()
        .all()
    )
    clientes_com_simples = set(
        db.execute(
            select(ApuracaoSimplesNacional.cliente_id).where(
                ApuracaoSimplesNacional.tenant_id == tenant_id,
                ApuracaoSimplesNacional.competencia.in_(comp_vars),
            )
        )
        .scalars()
        .all()
    )
    clientes_com_apuracao = set(
        db.execute(
            select(DominioApuracaoFiscal.cliente_id).where(
                DominioApuracaoFiscal.tenant_id == tenant_id,
                DominioApuracaoFiscal.competencia.in_(comp_vars),
            )
        )
        .scalars()
        .all()
    )
    clientes_com_coleta |= clientes_com_simples | clientes_com_apuracao

    resumo_regime: Dict[str, int] = {r: 0 for r in REGIMES_CANONICOS}
    resumo_status: Dict[str, int] = {"PRONTO": 0, "PENDENCIA": 0, "BLOQUEADO": 0, "SEM_COLETA": 0, "SEM_VINCULO": 0}
    linhas_all: List[Dict[str, Any]] = []

    for c in clientes:
        vinc = vinculos.get(c.id)
        reg_canon = normalizar_regime(c.regime or (vinc.regime_dominio if vinc else None))
        achs = achados_por_cliente.get(c.id, [])
        possui_coleta = c.id in clientes_com_coleta
        semaforo = _classificar_semaforo(vinc is not None, achs, possui_coleta=possui_coleta)
        impacto = sum(Decimal(str(a.impacto_financeiro_estimado or 0)) for a in achs)
        criticos = sum(1 for a in achs if (a.severidade or "").upper() == "CRITICO")

        resumo_regime[reg_canon] = resumo_regime.get(reg_canon, 0) + 1
        resumo_status[semaforo] = resumo_status.get(semaforo, 0) + 1

        linhas_all.append({
            "cliente_id": str(c.id),
            "razao_social": c.cliente,
            "cnpj": c.cnpj or "",
            "regime_label": c.regime or (vinc.regime_dominio if vinc else "Não definido"),
            "regime_grupo": reg_canon,
            "codi_emp": vinc.codi_emp if vinc else None,
            "semaforo": semaforo,
            "qtd_achados": len(achs),
            "qtd_criticos": criticos,
            "impacto_rs": float(impacto),
            "responsavel": c.fiscal or c.responsavel or "-",
        })

    reg_clean = (regime or "").strip().upper()
    st_clean = (status_filtro or "").strip().upper()
    termo = (busca or "").strip().lower()

    linhas = []
    for item in linhas_all:
        if reg_clean and reg_clean != "TODOS" and item["regime_grupo"] != reg_clean:
            continue
        if st_clean and st_clean != "TODOS" and item["semaforo"] != st_clean:
            continue
        if termo and termo not in item["razao_social"].lower() and termo not in item["cnpj"].lower():
            continue
        linhas.append(item)

    ordem_sev = {"BLOQUEADO": 0, "PENDENCIA": 1, "SEM_COLETA": 2, "SEM_VINCULO": 3, "PRONTO": 4}
    linhas.sort(key=lambda x: (ordem_sev.get(x["semaforo"], 9), -x["impacto_rs"], x["razao_social"]))

    return {
        "competencia": competencia,
        "total_empresas": len(linhas_all),
        "resumo_regime": resumo_regime,
        "resumo_status": resumo_status,
        "linhas": linhas,
    }


def carregar_aba_cockpit(
    db: Session,
    *,
    tenant_id: uuid.UUID,
    cliente_id: uuid.UUID,
    competencia: str,
    aba: str,
) -> Dict[str, Any]:
    """Carregamento lazy por aba do Cockpit do Cliente (protege o pool do Cloud SQL)."""
    aba_key = (aba or "visao_geral").strip().lower()

    if aba_key == "visao_geral":
        cliente = db.execute(
            select(Cliente).where(Cliente.id == cliente_id, Cliente.tenant_id == tenant_id)
        ).scalars().first()
        if not cliente:
            raise ValueError("Cliente não encontrado.")
        vinc = db.execute(
            select(DominioEmpresaVinculo).where(
                DominioEmpresaVinculo.tenant_id == tenant_id,
                DominioEmpresaVinculo.cliente_id == cliente_id,
            )
        ).scalars().first()
        tarefas = (
            db.execute(
                select(Tarefa)
                .where(Tarefa.tenant_id == tenant_id, Tarefa.cliente_id == cliente_id)
                .order_by(desc(Tarefa.criado_em))
                .limit(10)
            )
            .scalars()
            .all()
        )
        protocolos = (
            db.execute(
                select(Protocolo)
                .where(Protocolo.tenant_id == tenant_id, Protocolo.cliente_id == cliente_id)
                .order_by(desc(Protocolo.criado_em))
                .limit(10)
            )
            .scalars()
            .all()
        )
        solicitacoes = (
            db.execute(
                select(Solicitacao)
                .where(Solicitacao.tenant_id == tenant_id, Solicitacao.cliente_id == cliente_id)
                .order_by(desc(Solicitacao.criado_em))
                .limit(10)
            )
            .scalars()
            .all()
        )
        return {
            "aba": "visao_geral",
            "cliente": {
                "id": str(cliente.id),
                "razao_social": cliente.cliente,
                "cnpj": cliente.cnpj,
                "regime": cliente.regime,
                "status": cliente.status,
                "codi_emp": vinc.codi_emp if vinc else None,
                "regime_dominio": vinc.regime_dominio if vinc else None,
            },
            "tarefas": [
                {"id": str(t.id), "titulo": getattr(t, "titulo", None) or getattr(t, "obrigacao", "-"), "status": getattr(t, "status", "-")}
                for t in tarefas
            ],
            "protocolos": [
                {
                    "id": str(p.id),
                    "titulo": getattr(p, "obrigacao", None) or getattr(p, "protocolo", None) or "-",
                    "status": getattr(p, "status_envio", None) or "-",
                }
                for p in protocolos
            ],
            "solicitacoes": [
                {
                    "id": str(s.id),
                    "titulo": getattr(s, "pedido", None) or getattr(s, "id_tarefa", None) or "-",
                    "status": getattr(s, "status", None) or "-",
                }
                for s in solicitacoes
            ],
        }

    if aba_key == "auditoria":
        achados = (
            db.execute(
                select(DominioAuditAchado)
                .where(
                    DominioAuditAchado.tenant_id == tenant_id,
                    DominioAuditAchado.cliente_id == cliente_id,
                    DominioAuditAchado.competencia == competencia,
                    DominioAuditAchado.status == "ABERTO",
                )
                .order_by(desc(DominioAuditAchado.impacto_financeiro_estimado))
            )
            .scalars()
            .all()
        )
        return {
            "aba": "auditoria",
            "competencia": competencia,
            "itens": [traduzir_achado_didatico(a) for a in achados],
        }

    if aba_key == "inteligencia":
        comp_vars = _variantes_competencia(competencia)
        resumos = (
            db.execute(
                select(DominioFiscalResumoTributario).where(
                    DominioFiscalResumoTributario.tenant_id == tenant_id,
                    DominioFiscalResumoTributario.cliente_id == cliente_id,
                    DominioFiscalResumoTributario.competencia.in_(comp_vars),
                )
            )
            .scalars()
            .all()
        )
        faturamento_notas = sum(
            Decimal(str(r.valor_contabil or 0))
            for r in resumos
            if (r.tipo_op or "").upper() in ("SAIDA", "SERVICO", "SERVICO_RETENCAO")
        )
        ap_simples = db.execute(
            select(ApuracaoSimplesNacional).where(
                ApuracaoSimplesNacional.tenant_id == tenant_id,
                ApuracaoSimplesNacional.cliente_id == cliente_id,
                ApuracaoSimplesNacional.competencia.in_(comp_vars),
            )
        ).scalars().first()
        possui_apuracao_fiscal = (
            db.execute(
                select(DominioApuracaoFiscal.id)
                .where(
                    DominioApuracaoFiscal.tenant_id == tenant_id,
                    DominioApuracaoFiscal.cliente_id == cliente_id,
                    DominioApuracaoFiscal.competencia.in_(comp_vars),
                )
                .limit(1)
            ).first()
            is not None
        )
        receita_simples = Decimal(str(ap_simples.receita_bruta_mes or 0)) if ap_simples else Decimal("0")
        possui_resumo = len(resumos) > 0
        possui_coleta = possui_resumo or (ap_simples is not None) or possui_apuracao_fiscal

        if possui_resumo and faturamento_notas > 0 and receita_simples > 0:
            origem_receita = "NOTAS_E_PGDAS"
            origem_label = "Notas Fiscais (Resumo Tributário) e Apuração Simples Nacional (Q14 Domínio)"
            faturamento = faturamento_notas
            observacao = None
        elif possui_resumo and faturamento_notas > 0:
            origem_receita = "NOTAS_FISCAIS"
            origem_label = "Notas Fiscais (Resumo Tributário do Domínio)"
            faturamento = faturamento_notas
            observacao = None
        elif receita_simples > 0:
            origem_receita = "SIMPLES_Q14"
            origem_label = "Apuração Simples Nacional (Q14 — efsdoimp_simples_nacional)"
            faturamento = receita_simples
            observacao = (
                "Há registros no Resumo Tributário, mas sem faturamento de saída/serviço nesta competência. "
                "A receita exibida foi obtida diretamente da apuração oficial do Simples Nacional importada do Domínio (Q14)."
                if possui_resumo
                else (
                    "Não há notas fiscais coletadas no Resumo Tributário desta competência. "
                    "A receita exibida foi obtida diretamente da apuração oficial do Simples Nacional importada do Domínio (Q14)."
                )
            )
        elif possui_resumo:
            origem_receita = "NOTAS_FISCAIS"
            origem_label = "Notas Fiscais (Resumo Tributário do Domínio — sem saídas/serviços)"
            faturamento = Decimal("0")
            observacao = None
        elif possui_apuracao_fiscal:
            origem_receita = "APURACAO_FISCAL"
            origem_label = "Apuração Fiscal do Domínio (sem resumo de notas)"
            faturamento = Decimal("0")
            observacao = (
                "Há apuração fiscal registrada no Domínio para esta competência, "
                "mas ainda não há notas coletadas no Resumo Tributário."
            )
        else:
            origem_receita = "SEM_DADOS"
            origem_label = "Sem dados coletados nesta competência"
            faturamento = Decimal("0")
            observacao = None

        return {
            "aba": "inteligencia",
            "competencia": competencia,
            "possui_coleta": possui_coleta,
            "possui_resumo_fiscal": possui_resumo,
            "possui_apuracao_fiscal": possui_apuracao_fiscal,
            "faturamento": float(faturamento),
            "faturamento_notas": float(faturamento_notas),
            "faturamento_simples_q14": float(receita_simples),
            "origem_receita": origem_receita,
            "origem_receita_label": origem_label,
            "observacao_origem": observacao,
        }

    return {
        "aba": "declaracoes",
        "competencia": competencia,
        "status": "SEM_PREVIA",
        "mensagem": (
            f"Ainda não há prévia de PGDAS-D ou DAPI processada para a competência {competencia}. "
            "Verifique se o agente local já coletou os dados desta empresa na competência ou execute a apuração."
        ),
    }
