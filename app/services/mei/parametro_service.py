"""
Serviço de Gestão de Parâmetros Fiscais do MEI.
Controla os tetos vigentes, alíquotas de presunção e regras de proporcionalidade.
"""
from decimal import Decimal
import datetime
import uuid
from typing import Optional
from sqlalchemy.orm import Session
from sqlalchemy import select

from app.models.mei import MeiParametroFiscal


class MeiParametroService:
    TETO_ANUAL_PADRAO = Decimal("81000.00")
    TETO_MENSAL_PADRAO = Decimal("6750.00")
    TOLERANCIA_PADRAO = Decimal("20.00")

    @classmethod
    def obter_ou_criar_parametros(
        cls,
        db: Session,
        tenant_id: uuid.UUID,
        ano_calendario: int
    ) -> MeiParametroFiscal:
        """
        Retorna os parâmetros vigentes para o ano. Se não existirem para o tenant,
        cria o registro com as diretrizes oficiais vigentes do CGSN.
        """
        param = db.query(MeiParametroFiscal).filter(
            MeiParametroFiscal.tenant_id == tenant_id,
            MeiParametroFiscal.ano_calendario == ano_calendario,
            MeiParametroFiscal.ativo.is_(True)
        ).first()

        if not param:
            param = MeiParametroFiscal(
                tenant_id=tenant_id,
                ano_calendario=ano_calendario,
                teto_anual=cls.TETO_ANUAL_PADRAO,
                teto_mensal_proporcional=cls.TETO_MENSAL_PADRAO,
                tolerancia_excesso_percentual=cls.TOLERANCIA_PADRAO,
                aliquota_presuncao_comercio=Decimal("8.00"),
                aliquota_presuncao_transporte=Decimal("16.00"),
                aliquota_presuncao_servicos=Decimal("32.00"),
                descricao_legislacao="Resolução CGSN nº 140/2018",
                ativo=True
            )
            db.add(param)
            db.commit()
            db.refresh(param)

        return param

    @classmethod
    def calcular_limite_proporcional(
        cls,
        parametro: MeiParametroFiscal,
        data_abertura: Optional[datetime.date],
        ano_calendario: int
    ) -> tuple[Decimal, int]:
        """
        Calcula o limite de faturamento anual específico para a empresa no ano.
        Se a empresa foi aberta no ano corrente, aplica o teto proporcional:
        Meses Ativos = (12 - mes_abertura + 1)
        Limite = Meses Ativos * teto_mensal_proporcional
        """
        if not data_abertura or data_abertura.year < ano_calendario:
            # Ativa durante todos os 12 meses do ano
            meses_ativos = 12
            limite = Decimal(str(parametro.teto_anual))
            return limite, meses_ativos

        if data_abertura.year == ano_calendario:
            # Aberta no próprio ano: conta o mês de abertura até dezembro
            meses_ativos = max(1, 12 - data_abertura.month + 1)
            teto_mensal = Decimal(str(parametro.teto_mensal_proporcional))
            limite = Decimal(meses_ativos) * teto_mensal
            return limite, meses_ativos

        # Caso seja data futura (ano posterior ao ano apurado)
        return Decimal("0.00"), 0
