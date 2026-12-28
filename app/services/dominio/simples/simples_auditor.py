"""
Motor de auditoria do Simples Nacional (PGDAS-D) com as 5 travas de segurança:
1. Movimento Zerado
2. Consistência DAS SaaS x Domínio (tolerância R$ 0,05)
3. Fator R (>= 0,28 para enquadramento no Anexo III)
4. Desvio > 50% vs média de faturamento dos últimos 3 meses
5. Conferência Cruzada de Receita (tolerância R$ 0,02)
"""
from decimal import Decimal, ROUND_HALF_UP
from typing import List, Optional, Tuple

from app.schemas.simples_apuracao import (
    SimplesCalculoInput,
    SimplesCalculoOutput,
    TravaAuditoriaResultado,
)
from app.services.dominio.simples.simples_calculator import calcular_simples_nacional

TOLERANCIA_DAS = Decimal("0.05")
TOLERANCIA_CRUZADA = Decimal("0.02")
LIMITE_FATOR_R = Decimal("0.2800")


def _q2(v: Decimal) -> Decimal:
    return v.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _avaliar_travas(
    dados: SimplesCalculoInput,
    receita_total: Decimal,
    das_calculado: Decimal,
    fator_r: Optional[Decimal],
) -> Tuple[List[TravaAuditoriaResultado], str, Optional[str]]:
    travas: List[TravaAuditoriaResultado] = []

    # 1. Movimento Zerado
    if receita_total <= Decimal("0.00"):
        travas.append(
            TravaAuditoriaResultado(
                codigo="SIMPLES_MOVIMENTO_ZERADO",
                titulo="Movimento zerado na competência",
                severidade="ALERTA",
                o_que_aconteceu="A receita bruta apurada no mês é R$ 0,00.",
                impacto_valor=Decimal("0.00"),
                o_que_fazer="Confirmar se a empresa realmente não faturou antes de liberar a declaração sem movimento.",
                aprovada=False,
            )
        )
    else:
        travas.append(
            TravaAuditoriaResultado(
                codigo="SIMPLES_MOVIMENTO_ZERADO",
                titulo="Movimento identificado",
                severidade="OK",
                o_que_aconteceu=f"Receita bruta apurada de R$ {receita_total}.",
                impacto_valor=Decimal("0.00"),
                o_que_fazer="Nenhuma ação necessária.",
                aprovada=True,
            )
        )

    # 2. Consistência SaaS x Domínio (R$ 0,05)
    if dados.das_dominio is not None:
        diff_das = _q2(abs(das_calculado - dados.das_dominio))
        if diff_das > TOLERANCIA_DAS:
            travas.append(
                TravaAuditoriaResultado(
                    codigo="SIMPLES_CONSISTENCIA_DAS",
                    titulo="Divergência entre DAS calculado e Domínio",
                    severidade="BLOQUEIO",
                    o_que_aconteceu=f"DAS calculado (R$ {das_calculado}) difere do Domínio (R$ {dados.das_dominio}).",
                    impacto_valor=diff_das,
                    o_que_fazer="Conferir enquadramento de anexo, RBT12 e segregação de receitas no Domínio.",
                    aprovada=False,
                )
            )
        else:
            travas.append(
                TravaAuditoriaResultado(
                    codigo="SIMPLES_CONSISTENCIA_DAS",
                    titulo="Consistência DAS validada",
                    severidade="OK",
                    o_que_aconteceu=f"Diferença de R$ {diff_das} dentro da tolerância de R$ 0,05.",
                    impacto_valor=diff_das,
                    o_que_fazer="Nenhuma ação necessária.",
                    aprovada=True,
                )
            )

    # 3. Fator R (>= 0,28)
    tem_fator_r = any(i.sujeita_fator_r for i in dados.itens_receita)
    if tem_fator_r and fator_r is not None:
        if fator_r < LIMITE_FATOR_R:
            travas.append(
                TravaAuditoriaResultado(
                    codigo="SIMPLES_FATOR_R",
                    titulo="Fator R abaixo de 28%",
                    severidade="ALERTA",
                    o_que_aconteceu=f"Fator R em {fator_r * 100:.2f}%, mantendo tributação no Anexo V.",
                    impacto_valor=Decimal("0.00"),
                    o_que_fazer="Avaliar pró-labore/folha dos próximos meses para eventual enquadramento no Anexo III.",
                    aprovada=False,
                )
            )
        else:
            travas.append(
                TravaAuditoriaResultado(
                    codigo="SIMPLES_FATOR_R",
                    titulo="Fator R enquadrado no Anexo III",
                    severidade="OK",
                    o_que_aconteceu=f"Fator R em {fator_r * 100:.2f}% (>= 28%).",
                    impacto_valor=Decimal("0.00"),
                    o_que_fazer="Nenhuma ação necessária.",
                    aprovada=True,
                )
            )

    # 4. Desvio > 50% vs média 3m
    if dados.media_receita_3m is not None and dados.media_receita_3m > Decimal("0.00"):
        desvio = abs(receita_total - dados.media_receita_3m) / dados.media_receita_3m
        if desvio > Decimal("0.50"):
            travas.append(
                TravaAuditoriaResultado(
                    codigo="SIMPLES_DESVIO_MEDIA_3M",
                    titulo="Variação de faturamento acima de 50%",
                    severidade="ALERTA",
                    o_que_aconteceu=f"Receita do mês variou {desvio * 100:.1f}% frente à média dos últimos 3 meses.",
                    impacto_valor=_q2(abs(receita_total - dados.media_receita_3m)),
                    o_que_fazer="Confirmar se todas as notas fiscais da competência foram importadas no Domínio.",
                    aprovada=False,
                )
            )
        else:
            travas.append(
                TravaAuditoriaResultado(
                    codigo="SIMPLES_DESVIO_MEDIA_3M",
                    titulo="Faturamento dentro da curva esperada",
                    severidade="OK",
                    o_que_aconteceu=f"Variação de {desvio * 100:.1f}% frente à média 3m.",
                    impacto_valor=Decimal("0.00"),
                    o_que_fazer="Nenhuma ação necessária.",
                    aprovada=True,
                )
            )

    # 5. Conferência Cruzada (R$ 0,02)
    if dados.receita_declarada_cruzada is not None:
        diff_cruz = _q2(abs(receita_total - dados.receita_declarada_cruzada))
        if diff_cruz > TOLERANCIA_CRUZADA:
            travas.append(
                TravaAuditoriaResultado(
                    codigo="SIMPLES_CONFERENCIA_CRUZADA",
                    titulo="Divergência na conferência cruzada de receitas",
                    severidade="BLOQUEIO",
                    o_que_aconteceu=f"Receita apurada (R$ {receita_total}) difere da base cruzada (R$ {dados.receita_declarada_cruzada}).",
                    impacto_valor=diff_cruz,
                    o_que_fazer="Revisar notas canceladas, devoluções ou receitas fora da escrituração antes da transmissão.",
                    aprovada=False,
                )
            )
        else:
            travas.append(
                TravaAuditoriaResultado(
                    codigo="SIMPLES_CONFERENCIA_CRUZADA",
                    titulo="Conferência cruzada validada",
                    severidade="OK",
                    o_que_aconteceu=f"Diferença de R$ {diff_cruz} dentro da tolerância de R$ 0,02.",
                    impacto_valor=diff_cruz,
                    o_que_fazer="Nenhuma ação necessária.",
                    aprovada=True,
                )
            )

    bloqueios = [t for t in travas if t.severidade == "BLOQUEIO"]
    alertas = [t for t in travas if t.severidade == "ALERTA"]
    if bloqueios:
        return travas, "BLOQUEADO", bloqueios[0].o_que_aconteceu
    if alertas:
        return travas, "PENDENCIA", None
    return travas, "PRONTO", None


def auditar_apuracao_simples(dados: SimplesCalculoInput) -> SimplesCalculoOutput:
    """Executa o cálculo LC 123/2006 e aplica as 5 travas de auditoria do PGDAS-D."""
    receita_total, das_calculado, fator_r, anexo_principal, itens_memoria = calcular_simples_nacional(dados)
    aliquota_efetiva = Decimal("0.0000")
    if receita_total > Decimal("0.00"):
        aliquota_efetiva = (das_calculado / receita_total).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)

    travas, status_sugerido, bloqueado_motivo = _avaliar_travas(dados, receita_total, das_calculado, fator_r)

    return SimplesCalculoOutput(
        competencia=dados.competencia,
        receita_bruta_mes=receita_total,
        rbt12=dados.rbt12,
        folha_12m=dados.folha_12m,
        fator_r=fator_r,
        anexo_principal=anexo_principal,
        aliquota_efetiva=aliquota_efetiva,
        das_calculado=das_calculado,
        itens_memoria=itens_memoria,
        travas=travas,
        status_sugerido=status_sugerido,
        bloqueado_motivo=bloqueado_motivo,
    )
