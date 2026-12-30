"""
Serviço de Prévia Validada — DCTFWeb / EFD-Reinf / Folha (Fase D).
Consolida retenções em serviços (Q11), guia INSS/DCTFWeb (FOVGUIAINSS / EFVIMPOSTOS_A_PAGAR),
resumo de folha e eventos de DP, com validação cruzada contra tarefas da competência.
"""
from decimal import Decimal
from typing import Any, Dict, List, Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.dominio import (
    DominioApuracaoFiscal,
    DominioEmpresaVinculo,
    DominioFiscalResumoTributario,
    DominioFolhaResumo,
)
from app.models.tarefa import Tarefa

TOLERANCIA_BATIMENTO_INSS = Decimal("1.00")


def _normalizar_competencias(competencia: str) -> List[str]:
    """Retorna variantes YYYY-MM e MM/YYYY para compatibilidade com a base."""
    raw = (competencia or "").strip()
    if "-" in raw and len(raw) == 7:
        ano, mes = raw.split("-", 1)
        return [f"{ano}-{mes}", f"{mes}/{ano}"]
    if "/" in raw and len(raw) == 7:
        mes, ano = raw.split("/", 1)
        return [f"{ano}-{mes}", f"{mes}/{ano}"]
    return [raw]


def _buscar_vinculo(db: Session, tenant_id: UUID, cliente_id: UUID) -> Optional[DominioEmpresaVinculo]:
    stmt = select(DominioEmpresaVinculo).where(
        DominioEmpresaVinculo.tenant_id == tenant_id,
        DominioEmpresaVinculo.cliente_id == cliente_id,
    )
    return db.execute(stmt).scalar_one_or_none()


def montar_previa_dctfweb(
    db: Session,
    tenant_id: UUID,
    cliente_id: UUID,
    competencia: str,
) -> Dict[str, Any]:
    """Monta a memória de cálculo e o semáforo de validação DCTFWeb / EFD-Reinf / Folha."""
    vinculo = _buscar_vinculo(db, tenant_id, cliente_id)
    comps = _normalizar_competencias(competencia)
    comp_canon = comps[0]

    resumos: List[DominioFiscalResumoTributario] = []
    apuracoes: List[DominioApuracaoFiscal] = []
    folhas: List[DominioFolhaResumo] = []

    if vinculo is not None:
        codi_emp = vinculo.codi_emp
        resumos = list(
            db.execute(
                select(DominioFiscalResumoTributario).where(
                    DominioFiscalResumoTributario.tenant_id == tenant_id,
                    DominioFiscalResumoTributario.codi_emp == codi_emp,
                    DominioFiscalResumoTributario.competencia.in_(comps),
                )
            ).scalars().all()
        )
        apuracoes = list(
            db.execute(
                select(DominioApuracaoFiscal).where(
                    DominioApuracaoFiscal.tenant_id == tenant_id,
                    DominioApuracaoFiscal.codi_emp == codi_emp,
                    DominioApuracaoFiscal.competencia.in_(comps),
                )
            ).scalars().all()
        )
        folhas = list(
            db.execute(
                select(DominioFolhaResumo).where(
                    DominioFolhaResumo.tenant_id == tenant_id,
                    DominioFolhaResumo.codi_emp == codi_emp,
                    DominioFolhaResumo.competencia.in_(comps),
                )
            ).scalars().all()
        )

    tarefas = list(
        db.execute(
            select(Tarefa).where(
                Tarefa.tenant_id == tenant_id,
                Tarefa.cliente_id == cliente_id,
                Tarefa.mes_ano.in_(comps),
            )
        ).scalars().all()
    )

    # Q11 repete o total de EFVDARF_IRRF em cada linha agrupada por CFPS;
    # usar max() evita multiplicar o valor da retenção pela quantidade de CFPS.
    valores_retencao = [
        Decimal(str(r.retencoes or 0))
        for r in resumos
        if float(r.retencoes or 0) > 0
    ]
    retencoes_servicos = max(valores_retencao, default=Decimal("0.00"))
    inss_guia_fiscal = sum(
        (
            Decimal(str(a.valor_apurado or 0))
            for a in apuracoes
            if "INSS" in (a.tributo or "").upper() and "RET" not in (a.tributo or "").upper()
        ),
        Decimal("0.00"),
    )
    inss_retido = sum(
        (
            Decimal(str(a.valor_apurado or 0))
            for a in apuracoes
            if "INSS" in (a.tributo or "").upper() and "RET" in (a.tributo or "").upper()
        ),
        Decimal("0.00"),
    )

    qtd_ativos = sum(int(f.qtd_ativos or 0) for f in folhas)
    qtd_admissoes = sum(int(f.qtd_admissoes or 0) for f in folhas)
    qtd_rescisoes = sum(int(f.qtd_rescisoes or 0) for f in folhas)
    qtd_ferias = sum(int(f.qtd_ferias or 0) for f in folhas)
    eventos_dp = qtd_admissoes + qtd_rescisoes + qtd_ferias
    possui_prolabore = any(bool(f.possui_prolabore) for f in folhas)

    total_proventos = sum((Decimal(str(f.total_proventos or 0)) for f in folhas), Decimal("0.00"))
    base_inss = sum((Decimal(str(f.base_inss or 0)) for f in folhas), Decimal("0.00"))
    inss_folha = sum((Decimal(str(f.valor_inss or 0)) for f in folhas), Decimal("0.00"))
    base_fgts = sum((Decimal(str(f.base_fgts or 0)) for f in folhas), Decimal("0.00"))
    fgts_folha = sum((Decimal(str(f.valor_fgts or 0)) for f in folhas), Decimal("0.00"))

    # EFVIMPOSTOS_A_PAGAR (módulo Fiscal) não espelha a guia de INSS da Folha (apenas INSS-RB/INSS-RET).
    # Quando não há guia no Fiscal, a própria FOVGUIAINSS (inss_folha) é a guia oficial da competência.
    inss_guia = inss_guia_fiscal if inss_guia_fiscal > 0 else inss_folha

    diferenca_inss = (
        abs(inss_folha - inss_guia)
        if (inss_folha > 0 and inss_guia > 0)
        else Decimal("0.00")
    )

    nomes_tarefas = " ".join(
        ((t.obrigacao_obj.nome if getattr(t, "obrigacao_obj", None) else None) or getattr(t, "notas_validacao", None) or "").upper()
        for t in tarefas
    )
    tem_tarefa_reinf_dctfweb = any(k in nomes_tarefas for k in ("REINF", "DCTFWEB", "DCTF WEB"))
    tem_tarefa_dp = any((t.departamento or "").upper() in ("PESSOAL", "TRABALHISTA", "DP") for t in tarefas)

    divergencias: List[Dict[str, Any]] = []
    if retencoes_servicos > 0 and not tem_tarefa_reinf_dctfweb:
        divergencias.append(
            {
                "codigo": "REINF_RETENCAO_SEM_OBRIGACAO",
                "severidade": "CRITICO",
                "o_que_aconteceu": "Existem retenções em serviços (IRRF/CSRF/INSS) sem tarefa de EFD-Reinf/DCTFWeb na competência.",
                "impacto_rs": round(float(retencoes_servicos), 2),
                "o_que_fazer": "Gerar ou conferir a tarefa de EFD-Reinf e DCTFWeb antes do vencimento.",
            }
        )
    if inss_folha > 0 and inss_guia > 0 and diferenca_inss > TOLERANCIA_BATIMENTO_INSS:
        divergencias.append(
            {
                "codigo": "DCTFWEB_BATIMENTO_INSS",
                "severidade": "CRITICO",
                "o_que_aconteceu": "O INSS calculado na Folha diverge do valor apurado na guia INSS/DCTFWeb do Domínio.",
                "impacto_rs": round(float(diferenca_inss), 2),
                "o_que_fazer": "Conferir retenções Lei 9.711, RAT/FAP ou fechamento do eSocial antes da confissão.",
            }
        )
    elif inss_guia > 0 and inss_folha == 0:
        divergencias.append(
            {
                "codigo": "DCTFWEB_FOLHA_NAO_COLETADA",
                "severidade": "ALTO",
                "o_que_aconteceu": "Há guia INSS/DCTFWeb apurada, mas nenhum valor de INSS de Folha foi encontrado para a competência.",
                "impacto_rs": round(float(inss_guia), 2),
                "o_que_fazer": "Confirmar se a folha foi fechada/sincronizada no Domínio ou se a guia refere-se apenas a retenções/EFD-Reinf.",
            }
        )
    elif inss_folha > 0 and inss_guia == 0:
        divergencias.append(
            {
                "codigo": "DCTFWEB_GUIA_NAO_COLETADA",
                "severidade": "INFO",
                "o_que_aconteceu": (
                    "O INSS da Folha (FOVGUIAINSS) foi coletado normalmente, mas não foi encontrada "
                    "guia espelhada em EFVIMPOSTOS_A_PAGAR (módulo Fiscal/DCTFWeb) para a competência."
                ),
                "impacto_rs": round(float(inss_folha), 2),
                "o_que_fazer": "Confirmar o envio/espelhamento da DCTFWeb no módulo Fiscal do Domínio ou se há imunidade/isenção/compensação integral.",
            }
        )
    if eventos_dp > 0 and not tem_tarefa_dp:
        divergencias.append(
            {
                "codigo": "DP_EVENTO_SEM_TAREFA",
                "severidade": "ALTO",
                "o_que_aconteceu": f"Foram detectados {eventos_dp} evento(s) trabalhista(s) (admissão/rescisão/férias) sem tarefa ativa no DP.",
                "impacto_rs": 0.0,
                "o_que_fazer": "Validar eventos S-2200/S-2299/S-2230 e obrigações trabalhistas da competência.",
            }
        )

    possui_dados = bool(folhas or retencoes_servicos > 0 or inss_guia > 0 or inss_retido > 0)
    status_previa = "PENDENCIA" if divergencias else ("PRONTO" if possui_dados else "SEM_DADOS")

    return {
        "declaracao": "DCTFWeb / EFD-Reinf / Folha",
        "cliente_id": str(cliente_id),
        "codi_emp": vinculo.codi_emp if vinculo else None,
        "competencia": comp_canon,
        "status": status_previa,
        "possui_dados": possui_dados,
        "memoria": {
            "retencoes_servicos": round(float(retencoes_servicos), 2),
            "inss_folha": round(float(inss_folha), 2),
            "inss_guia": round(float(inss_guia), 2),
            "inss_retido": round(float(inss_retido), 2),
            "diferenca_inss": round(float(diferenca_inss), 2),
            "base_inss": round(float(base_inss), 2),
            "fgts_folha": round(float(fgts_folha), 2),
            "base_fgts": round(float(base_fgts), 2),
            "total_proventos": round(float(total_proventos), 2),
            "qtd_ativos": qtd_ativos,
            "qtd_admissoes": qtd_admissoes,
            "qtd_rescisoes": qtd_rescisoes,
            "qtd_ferias": qtd_ferias,
            "eventos_dp": eventos_dp,
            "possui_prolabore": possui_prolabore,
            "tem_tarefa_reinf_dctfweb": tem_tarefa_reinf_dctfweb,
            "tem_tarefa_dp": tem_tarefa_dp,
        },
        "divergencias": divergencias,
    }
