"""
Matriz de Auditoria Preventiva por Declaração Crítica (Marco 5).
Pré-validação: DAPI/SPED Fiscal, DCTFWeb/EFD-Reinf/eSocial, EFD-Contribuições/MIT, PGDAS-D e ECD/ECF.
"""
from decimal import Decimal
import unicodedata
from typing import Any, Dict, List, Optional

from app.models.dominio import (
    DominioApuracaoFiscal,
    DominioContabilSaldo,
    DominioFiscalDocumento,
    DominioFiscalResumoTributario,
    DominioFolhaResumo,
)
from app.models.tarefa import Tarefa

CFOPS_VEDADOS_CREDITO_ICMS = ("1556", "2556", "1551", "2551", "1407", "2407")
CSTS_ISENTOS_ICMS = ("040", "041", "060", "40", "41", "60")
CSTS_CREDITO_PIS_COFINS = ("50", "51", "52", "53", "54", "55", "56")


def _normalizar_texto(texto: str) -> str:
    """Remove acentos e converte para maiúsculas para comparação tolerante."""
    sem_acento = "".join(
        c for c in unicodedata.normalize("NFKD", texto or "") if not unicodedata.combining(c)
    )
    return sem_acento.upper()


def _achado(
    codigo: str,
    severidade: str,
    impacto: float,
    titulo: str,
    acao: str,
    evidencias: List[Dict[str, Any]],
) -> Dict[str, Any]:
    return {
        "regra_codigo": codigo,
        "severidade": severidade,
        "impacto_financeiro_estimado": round(float(impacto), 2),
        "explicacao": {"titulo": titulo, "acao_recomendada": acao},
        "evidencias": evidencias[:20],
    }


def _auditar_dapi_sped_fiscal(
    resumos: List[DominioFiscalResumoTributario],
    docs: List[DominioFiscalDocumento],
    apuracoes: List[DominioApuracaoFiscal],
    saldos: List[DominioContabilSaldo],
) -> List[Dict[str, Any]]:
    achados: List[Dict[str, Any]] = []

    # 1) Crédito indevido de ICMS/IPI em entradas (uso/consumo, ativo ou CST isento/ST)
    cred_indevido = Decimal("0.00")
    ev_cred: List[Dict[str, Any]] = []
    for r in resumos:
        if (r.tipo_op or "").upper() != "ENTRADA":
            continue
        cfop = (r.cfop or "").strip()
        cst = (r.cst_csosn or "").strip()
        icms_ipi = Decimal(str(r.valor_icms or 0)) + Decimal(str(r.valor_ipi or 0))
        if icms_ipi > 0 and (cfop in CFOPS_VEDADOS_CREDITO_ICMS or cst in CSTS_ISENTOS_ICMS):
            cred_indevido += icms_ipi
            ev_cred.append({"cfop": cfop, "cst": cst, "ncm": r.ncm, "credito": float(icms_ipi)})

    if ev_cred:
        achados.append(
            _achado(
                "DECL_SPED_CREDITO_INDEVIDO",
                "CRITICO",
                float(cred_indevido),
                "Crédito indevido de ICMS/IPI em entrada (EFD ICMS/IPI)",
                "Estornar créditos de ICMS/IPI em CFOPs 1556/2556/1551/2551 ou CST 040/041/060 antes do SPED.",
                ev_cred,
            )
        )

    # 2) Notas canceladas/denegadas com valor contábil > 0 na apuração
    canc_docs = [
        d for d in docs if (d.cancelada or "").upper() == "S" and float(d.valor_contabil or 0) > 0
    ]
    if canc_docs:
        soma_canc = sum(float(d.valor_contabil or 0) for d in canc_docs)
        achados.append(
            _achado(
                "DECL_SPED_NOTA_CANCELADA_APURACAO",
                "ALTO",
                soma_canc,
                "Notas canceladas/denegadas detectadas com valor na competência",
                "Conferir se as notas canceladas foram devidamente zeradas na EFD ICMS/IPI e PGDAS.",
                [
                    {
                        "numero_nf": d.numero_nf,
                        "tipo_op": d.tipo_op,
                        "chave_nfe": d.chave_nfe,
                        "valor_contabil": float(d.valor_contabil or 0),
                    }
                    for d in canc_docs[:20]
                ],
            )
        )

    # 3) Batimento ICMS das notas (Saída - Entrada - Saldo Credor Ant.) vs Apuração (Q05)
    icms_saidas = sum(Decimal(str(r.valor_icms or 0)) for r in resumos if (r.tipo_op or "").upper() == "SAIDA")
    icms_entradas = sum(Decimal(str(r.valor_icms or 0)) for r in resumos if (r.tipo_op or "").upper() == "ENTRADA")
    saldo_credor_ant = sum(
        Decimal(str(a.valor_apurado or 0))
        for a in apuracoes
        if (a.tributo or "").upper() == "ICMS_SALDO_CREDOR_ANT"
    )
    icms_apurado_guia = sum(
        Decimal(str(a.valor_apurado or 0))
        for a in apuracoes
        if "ICMS" in (a.tributo or "").upper() and (a.tributo or "").upper() != "ICMS_SALDO_CREDOR_ANT"
    )
    if apuracoes and resumos and icms_apurado_guia > 0:
        icms_liq_notas = max(Decimal("0.00"), icms_saidas - icms_entradas - saldo_credor_ant)
        diff = abs(icms_liq_notas - icms_apurado_guia)
        if diff > Decimal("1.00"):
            achados.append(
                _achado(
                    "DECL_DAPI_BATIMENTO_ICMS",
                    "CRITICO",
                    float(diff),
                    "Divergência no batimento de ICMS (Notas Fiscais × Saldo Credor × Apuração EFD ICMS/IPI)",
                    "Conciliar débitos/créditos de ICMS, saldo credor anterior e ajustes de apuração.",
                    [
                        {
                            "icms_saidas": float(icms_saidas),
                            "icms_entradas": float(icms_entradas),
                            "saldo_credor_ant": float(saldo_credor_ant),
                            "icms_liquido_estimado": float(icms_liq_notas),
                            "icms_apurado_guia": float(icms_apurado_guia),
                        }
                    ],
                )
            )
    return achados


def _auditar_dctfweb_reinf_dp(
    resumos: List[DominioFiscalResumoTributario],
    apuracoes: List[DominioApuracaoFiscal],
    folhas: List[DominioFolhaResumo],
    tarefas: List[Tarefa],
) -> List[Dict[str, Any]]:
    achados: List[Dict[str, Any]] = []
    nomes_tarefas = " ".join(
        ((t.obrigacao_obj.nome if getattr(t, "obrigacao_obj", None) else None) or getattr(t, "notas_validacao", None) or "").upper()
        for t in tarefas
    )

    # 1) Retenções em serviços sem tarefa EFD-Reinf / DCTFWeb
    total_ret = sum(Decimal(str(r.retencoes or 0)) for r in resumos if float(r.retencoes or 0) > 0)
    if total_ret > 0 and not any(k in nomes_tarefas for k in ("REINF", "DCTFWEB", "DCTF WEB")):
        achados.append(
            _achado(
                "DECL_REINF_RETENCAO_SEM_OBRIGACAO",
                "CRITICO",
                float(total_ret),
                "Retenções em serviços (IRRF/CSRF/INSS) sem tarefa de EFD-Reinf/DCTFWeb",
                "Gerar/verificar tarefa de EFD-Reinf e DCTFWeb na competência antes do vencimento.",
                [{"total_retencoes": float(total_ret), "qtd_tarefas_comp": len(tarefas)}],
            )
        )

    # 2) Batimento INSS Folha vs Guia Apurada (FOVGUIAINSS / EFVIMPOSTOS_A_PAGAR)
    inss_folha = sum(Decimal(str(f.valor_inss or 0)) for f in folhas)
    inss_guia = sum(
        Decimal(str(a.valor_apurado or 0)) for a in apuracoes if "INSS" in (a.tributo or "").upper()
    )
    if inss_folha > 0 and inss_guia > 0:
        diff_inss = abs(inss_folha - inss_guia)
        if diff_inss > Decimal("1.00"):
            achados.append(
                _achado(
                    "DECL_DCTFWEB_BATIMENTO_INSS",
                    "CRITICO",
                    float(diff_inss),
                    "Divergência entre INSS calculado na Folha e guia INSS/DCTFWeb",
                    "Conferir retenções Lei 9.711, RAT/FAP ou fechamento do eSocial antes da confissão.",
                    [{"inss_folha": float(inss_folha), "inss_guia": float(inss_guia), "diferenca": float(diff_inss)}],
                )
            )
    elif inss_folha > 0 and inss_guia == 0:
        achados.append(
            _achado(
                "DECL_DCTFWEB_GUIA_NAO_COLETADA",
                "ALTO",
                float(inss_folha),
                "INSS calculado na Folha sem guia INSS/DCTFWeb apurada/coletada",
                "Confirmar se a guia INSS/DCTFWeb foi gerada/sincronizada no Domínio ou se há imunidade/isenção/compensação integral.",
                [{"inss_folha": float(inss_folha), "inss_guia": 0.0}],
            )
        )

    # 3) Eventos trabalhistas (admissões/rescisões/férias) sem tarefa no DP
    eventos_dp = sum(int(f.qtd_admissoes or 0) + int(f.qtd_rescisoes or 0) + int(f.qtd_ferias or 0) for f in folhas)
    tem_tarefa_dp = any((t.departamento or "").upper() in ("PESSOAL", "TRABALHISTA", "DP") for t in tarefas)
    if eventos_dp > 0 and not tem_tarefa_dp:
        achados.append(
            _achado(
                "DECL_DP_EVENTO_SEM_TAREFA",
                "ALTO",
                0.0,
                "Eventos trabalhistas (admissão/rescisão/férias) sem tarefa ativa no DP",
                "Validar eventos S-2200/S-2299/S-2230 e obrigações trabalhistas da competência.",
                [{"eventos_dp": eventos_dp}],
            )
        )
    return achados


def _auditar_efd_contrib_mit_pgdas_ecd(
    regime: str,
    resumos: List[DominioFiscalResumoTributario],
    apuracoes: List[DominioApuracaoFiscal],
    saldos: List[DominioContabilSaldo],
    rbt12: Optional[Decimal],
) -> List[Dict[str, Any]]:
    achados: List[Dict[str, Any]] = []
    reg = (regime or "").upper()

    # 1) EFD-Contribuições: Crédito de PIS/COFINS vedado (Presumido ou uso/consumo no Real)
    if "PRESUMIDO" in reg or "REAL" in reg:
        cred_pc = Decimal("0.00")
        ev_pc: List[Dict[str, Any]] = []
        for r in resumos:
            if (r.tipo_op or "").upper() != "ENTRADA":
                continue
            cst = (r.cst_csosn or "").strip()
            cfop = (r.cfop or "").strip()
            pc_val = Decimal(str(r.valor_pis or 0)) + Decimal(str(r.valor_cofins or 0))
            vedado_presumido = "PRESUMIDO" in reg and (cst in CSTS_CREDITO_PIS_COFINS or pc_val > 0)
            vedado_real = "REAL" in reg and cfop in CFOPS_VEDADOS_CREDITO_ICMS and pc_val > 0
            if (vedado_presumido or vedado_real) and pc_val > 0:
                cred_pc += pc_val
                ev_pc.append({"cfop": cfop, "cst": cst, "pis_cofins": float(pc_val)})
        if ev_pc:
            achados.append(
                _achado(
                    "DECL_EFD_CONTRIB_CREDITO_VEDADO",
                    "CRITICO",
                    float(cred_pc),
                    "Crédito de PIS/COFINS vedado detectado em entradas (EFD-Contribuições)",
                    "Remover crédito de PIS/COFINS incompatível com o regime ou CFOP de uso/consumo.",
                    ev_pc,
                )
            )

    # 2) MIT / DCTF: Passivo tributário contábil vs guias apuradas
    passivo_trib = sum(
        Decimal(str(s.saldo_atual or 0)) for s in saldos if s.grupo_canonico == "IMPOSTOS_A_RECOLHER"
    )
    total_guias = sum(
        Decimal(str(a.valor_apurado or 0))
        for a in apuracoes
        if (a.tributo or "").upper() != "ICMS_SALDO_CREDOR_ANT"
    )
    if saldos and apuracoes and total_guias > 0 and passivo_trib != 0:
        diff_pass = abs(abs(passivo_trib) - total_guias)
        if diff_pass > Decimal("1.00"):
            achados.append(
                _achado(
                    "DECL_MIT_PASSIVO_TRIBUTARIO_DIVERGENTE",
                    "ALTO",
                    float(diff_pass),
                    "Divergência entre Impostos a Recolher na Contabilidade e Guias Apuradas",
                    "Conciliar provisões tributárias contábeis com os débitos confessados em MIT/DCTF/PGDAS.",
                    [{"passivo_contabil": float(passivo_trib), "total_guias": float(total_guias)}],
                )
            )

    # 3) PGDAS-D: Sublimite / Teto Simples Nacional
    if "SIMPLES" in reg and rbt12 is not None and rbt12 >= Decimal("3240000.00"):
        em_teto = rbt12 >= Decimal("4320000.00")
        achados.append(
            _achado(
                "DECL_PGDAS_SUBLIMITE_TETO",
                "CRITICO" if em_teto else "ALTO",
                0.0,
                "RBT12 próximo ao teto (R$ 4,8M)" if em_teto else "RBT12 próximo ao sublimite estadual (R$ 3,6M)",
                "Avaliar planejamento de transição de regime e impacto de ICMS/ISS fora do DAS.",
                [{"rbt12": float(rbt12)}],
            )
        )

    # 4) ECD / ECF: Caixa/Bancos com saldo credor (invertido) ou transitórias não zeradas
    caixas_neg = [
        s for s in saldos if s.grupo_canonico == "CAIXA_EQUIVALENTES" and Decimal(str(s.saldo_atual or 0)) < 0
    ]
    if caixas_neg:
        soma_inv = sum(abs(float(s.saldo_atual or 0)) for s in caixas_neg)
        achados.append(
            _achado(
                "DECL_ECD_CAIXA_CREDOR",
                "CRITICO",
                soma_inv,
                "Saldo credor (invertido) em conta de Caixa/Bancos (ECD/ECF)",
                "Regularizar suprimentos, pagamentos não contabilizados ou conciliação bancária.",
                [{"conta": s.codigo_conta, "nome": s.nome_conta, "saldo": float(s.saldo_atual or 0)} for s in caixas_neg[:10]],
            )
        )

    transitorias = [
        s
        for s in saldos
        if any(k in _normalizar_texto(s.nome_conta or "") for k in ("TRANSITORIA", "PENDENTE"))
        and abs(Decimal(str(s.saldo_atual or 0))) > Decimal("0.01")
    ]
    if transitorias:
        soma_tr = sum(abs(float(s.saldo_atual or 0)) for s in transitorias)
        achados.append(
            _achado(
                "DECL_ECD_TRANSITORIA_NAO_ZERADA",
                "MEDIO",
                soma_tr,
                "Conta transitória/pendente não zerada no encerramento mensal (ECD)",
                "Classificar lançamentos pendentes antes do fechamento contábil da competência.",
                [{"conta": s.codigo_conta, "nome": s.nome_conta, "saldo": float(s.saldo_atual or 0)} for s in transitorias[:10]],
            )
        )

    return achados


def avaliar_matriz_declaracoes(
    *,
    regime: str,
    resumos: List[DominioFiscalResumoTributario],
    docs_fiscais: List[DominioFiscalDocumento],
    apuracoes: List[DominioApuracaoFiscal],
    saldos: List[DominioContabilSaldo],
    folhas: List[DominioFolhaResumo],
    tarefas: List[Tarefa],
    rbt12: Optional[Decimal] = None,
) -> List[Dict[str, Any]]:
    """Executa a Matriz Completa de Auditoria Preventiva por Declaração Crítica."""
    achados: List[Dict[str, Any]] = []
    achados.extend(_auditar_dapi_sped_fiscal(resumos, docs_fiscais, apuracoes, saldos))
    achados.extend(_auditar_dctfweb_reinf_dp(resumos, apuracoes, folhas, tarefas))
    achados.extend(_auditar_efd_contrib_mit_pgdas_ecd(regime, resumos, apuracoes, saldos, rbt12))
    return achados
