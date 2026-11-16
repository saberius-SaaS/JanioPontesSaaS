"""
Serviço de Faturamento, Termômetro e Análise Preditiva do MEI.
Gerencia cálculos de limites, riscos de desenquadramento e consolidações do Livro Caixa.
"""
import logging
from decimal import Decimal, ROUND_HALF_UP
import datetime
import uuid
from typing import Optional, Dict, Any, Tuple
from sqlalchemy.orm import Session
from sqlalchemy import func, extract

from app.models.mei import MeiControleAnual, MeiMovimentacaoCaixa, MeiParametroFiscal
from app.models.cliente import Cliente
from app.services.mei.parametro_service import MeiParametroService

logger = logging.getLogger(__name__)


class MeiFaturamentoService:
    @staticmethod
    def calcular_status_limite(
        faturamento_acumulado: Decimal,
        limite_anual: Decimal,
        tolerancia_pct: Decimal = Decimal("20.00")
    ) -> tuple[Decimal, str]:
        """
        Calcula o percentual atingido e classifica a faixa de risco:
          - REGULAR: 0% a 79.99%
          - ATENCAO: 80.00% a 100.00%
          - EXCESSO_LEVE: 100.01% a (100 + tolerancia)% (Desenquadramento ano seguinte)
          - EXCESSO_GRAVE: Acima de (100 + tolerancia)% (Desenquadramento retroativo)
        """
        fat = Decimal(str(faturamento_acumulado))
        lim = Decimal(str(limite_anual))

        if lim <= Decimal("0.00"):
            return Decimal("0.00"), "REGULAR"

        pct = (fat / lim) * Decimal("100.00")
        pct = pct.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        limite_max_tolerado = lim * (Decimal("1.00") + (tolerancia_pct / Decimal("100.00")))

        if fat > limite_max_tolerado:
            status = "EXCESSO_GRAVE"
        elif fat > lim:
            status = "EXCESSO_LEVE"
        elif pct >= Decimal("80.00"):
            status = "ATENCAO"
        else:
            status = "REGULAR"

        return pct, status

    @staticmethod
    def calcular_projecao_anual(
        faturamento_acumulado: Decimal,
        mes_referencia: int,
        limite_vigente: Decimal
    ) -> Dict[str, Any]:
        """
        Realiza análise preditiva com base no ritmo atual de faturamento:
        Projeção = (Faturamento / Meses Decorridos) * 12
        """
        fat = Decimal(str(faturamento_acumulado))
        lim = Decimal(str(limite_vigente))
        meses_decorridos = max(1, min(12, mes_referencia))

        media_mensal = (fat / Decimal(meses_decorridos)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        projecao_final = (media_mensal * Decimal("12")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        ultrapassa_limite = projecao_final > lim
        mes_estimado_estouro = None

        if ultrapassa_limite and media_mensal > Decimal("0.00"):
            meses_necessarios = (lim / media_mensal)
            # Mês inteiro em que o limite é excedido
            mes_calculado = int(meses_necessarios) + 1
            if mes_calculado <= 12:
                mes_estimado_estouro = mes_calculado

        return {
            "media_mensal": media_mensal,
            "projecao_anual": projecao_final,
            "ultrapassa_limite": ultrapassa_limite,
            "mes_estimado_estouro": mes_estimado_estouro,
            "valor_excedente_projetado": max(Decimal("0.00"), projecao_final - lim)
        }

    @classmethod
    def obter_ou_inicializar_controle(
        cls,
        db: Session,
        tenant_id: uuid.UUID,
        cliente_id: uuid.UUID,
        ano_calendario: int
    ) -> MeiControleAnual:
        """
        Recupera ou inicializa o controle anual do MEI com os limites calculados
        com base na data oficial de registro do CNPJ na Receita Federal (data_abertura).
        """
        controle = db.query(MeiControleAnual).filter(
            MeiControleAnual.tenant_id == tenant_id,
            MeiControleAnual.cliente_id == cliente_id,
            MeiControleAnual.ano_calendario == ano_calendario
        ).first()

        cliente = db.query(Cliente).filter(Cliente.id == cliente_id).first()
        data_abertura = getattr(cliente, "data_abertura", None) if cliente else None
        param = MeiParametroService.obter_ou_criar_parametros(db, tenant_id, ano_calendario)

        if not controle:
            limite_prop, meses = MeiParametroService.calcular_limite_proporcional(
                parametro=param,
                data_abertura=data_abertura,
                ano_calendario=ano_calendario
            )

            controle = MeiControleAnual(
                tenant_id=tenant_id,
                cliente_id=cliente_id,
                parametro_fiscal_id=param.id,
                ano_calendario=ano_calendario,
                data_inicio_atividade=data_abertura,
                meses_ativos=meses,
                limite_faturamento_anual=limite_prop,
                faturamento_acumulado=Decimal("0.00"),
                despesas_acumuladas=Decimal("0.00"),
                lucro_contabil_acumulado=Decimal("0.00"),
                percentual_atingido=Decimal("0.00"),
                status_limite="REGULAR"
            )
            db.add(controle)
            db.commit()
            db.refresh(controle)
        else:
            # Auto-correção para controles legados:
            # Se o controle foi criado com a data_entrada do escritório (ou desatualizado em relação a data_abertura oficial)
            data_entrada_escritorio = getattr(cliente, "data_entrada", None) if cliente else None
            precisa_recalculo = False

            if data_abertura and controle.data_inicio_atividade != data_abertura:
                precisa_recalculo = True
                data_calculo = data_abertura
            elif not data_abertura and data_entrada_escritorio and controle.data_inicio_atividade == data_entrada_escritorio:
                # Foi incorretamente associado à data_entrada do escritório. Restaura para None (limite integral de 12 meses)
                precisa_recalculo = True
                data_calculo = None
            else:
                data_calculo = controle.data_inicio_atividade

            if precisa_recalculo:
                limite_prop, meses = MeiParametroService.calcular_limite_proporcional(
                    parametro=param,
                    data_abertura=data_calculo,
                    ano_calendario=ano_calendario
                )
                controle.data_inicio_atividade = data_calculo
                controle.meses_ativos = meses
                controle.limite_faturamento_anual = limite_prop
                pct, status = cls.calcular_status_limite(
                    faturamento_acumulado=controle.faturamento_acumulado,
                    limite_anual=limite_prop
                )
                controle.percentual_atingido = pct
                controle.status_limite = status
                db.commit()
                db.refresh(controle)

        return controle

    @classmethod
    async def sincronizar_dados_cnpj(
        cls,
        db: Session,
        tenant_id: uuid.UUID,
        cliente_id: uuid.UUID,
        ano_calendario: int
    ) -> Tuple[MeiControleAnual, Optional[Dict[str, Any]]]:
        """
        Consulta a Receita Federal / BrasilAPI para o CNPJ do MEI, atualiza a data oficial de abertura
        no cadastro do cliente e recalcula o limite vigente anual e o termômetro.
        """
        from app.services.cnpj_service import CNPJService

        cliente = db.query(Cliente).filter(
            Cliente.id == cliente_id,
            Cliente.tenant_id == tenant_id
        ).first()

        if not cliente:
            raise ValueError("Cliente não encontrado.")

        dados_cnpj = None
        if cliente.cnpj:
            try:
                dados_cnpj = await CNPJService.consultar_cnpj(cliente.cnpj)
            except Exception as e:
                logger.warning(f"Erro ao consultar CNPJ {cliente.cnpj} na Receita: {e}")
                dados_cnpj = None

        if dados_cnpj:
            dt_raw = dados_cnpj.get("data_inicio_atividade")
            if dt_raw:
                try:
                    dt_abertura = datetime.date.fromisoformat(str(dt_raw).strip()[:10])
                    cliente.data_abertura = dt_abertura
                except Exception:
                    pass

            if not cliente.nome_fantasia and dados_cnpj.get("nome_fantasia"):
                cliente.nome_fantasia = dados_cnpj["nome_fantasia"]

            db.commit()
            db.refresh(cliente)

        controle = cls.obter_ou_inicializar_controle(db, tenant_id, cliente_id, ano_calendario)

        param = MeiParametroService.obter_ou_criar_parametros(db, tenant_id, ano_calendario)
        data_abertura = getattr(cliente, "data_abertura", None)
        limite_prop, meses = MeiParametroService.calcular_limite_proporcional(
            parametro=param,
            data_abertura=data_abertura,
            ano_calendario=ano_calendario
        )

        controle.data_inicio_atividade = data_abertura
        controle.meses_ativos = meses
        controle.limite_faturamento_anual = limite_prop

        pct, status = cls.calcular_status_limite(
            faturamento_acumulado=controle.faturamento_acumulado,
            limite_anual=limite_prop
        )
        controle.percentual_atingido = pct
        controle.status_limite = status

        db.commit()
        db.refresh(controle)

        return controle, dados_cnpj


    @classmethod
    def recalcular_controle(
        cls,
        db: Session,
        tenant_id: uuid.UUID,
        cliente_id: uuid.UUID,
        ano_calendario: int
    ) -> MeiControleAnual:
        """
        Recalcula totais de entradas e saídas conciliadas do ano a partir de mei_movimentacoes_caixa.
        """
        controle = cls.obter_ou_inicializar_controle(db, tenant_id, cliente_id, ano_calendario)

        # Soma entradas conciliadas no ano
        total_entradas = db.query(func.coalesce(func.sum(MeiMovimentacaoCaixa.valor), 0.00)).filter(
            MeiMovimentacaoCaixa.tenant_id == tenant_id,
            MeiMovimentacaoCaixa.cliente_id == cliente_id,
            MeiMovimentacaoCaixa.tipo == "ENTRADA",
            MeiMovimentacaoCaixa.conciliado.is_(True),
            extract("year", MeiMovimentacaoCaixa.data_movimento) == ano_calendario
        ).scalar()

        # Soma saídas operacionais conciliadas no ano
        total_saidas = db.query(func.coalesce(func.sum(MeiMovimentacaoCaixa.valor), 0.00)).filter(
            MeiMovimentacaoCaixa.tenant_id == tenant_id,
            MeiMovimentacaoCaixa.cliente_id == cliente_id,
            MeiMovimentacaoCaixa.tipo == "SAIDA",
            MeiMovimentacaoCaixa.conciliado.is_(True),
            extract("year", MeiMovimentacaoCaixa.data_movimento) == ano_calendario
        ).scalar()

        try:
            fat = Decimal(str(total_entradas)) if total_entradas is not None else Decimal("0.00")
        except Exception:
            fat = Decimal("0.00")

        try:
            desp = Decimal(str(total_saidas)) if total_saidas is not None else Decimal("0.00")
        except Exception:
            desp = Decimal("0.00")

        lucro = fat - desp

        pct, status = cls.calcular_status_limite(
            faturamento_acumulado=fat,
            limite_anual=controle.limite_faturamento_anual
        )

        controle.faturamento_acumulado = fat
        controle.despesas_acumuladas = desp
        controle.lucro_contabil_acumulado = lucro
        controle.percentual_atingido = pct
        controle.status_limite = status

        db.commit()
        db.refresh(controle)
        return controle
