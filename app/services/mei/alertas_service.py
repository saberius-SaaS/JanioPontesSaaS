"""
Serviço de Alertas Preventivos de Faturamento MEI (WhatsApp e E-mail).
Monitora a carteira e dispara avisos preventivos nos marcos de 80% e 100% do teto.
"""
from decimal import Decimal
import datetime
import uuid
import logging
from typing import Dict, Any, List
from sqlalchemy.orm import Session

from app.models.mei import MeiControleAnual, MeiParametroFiscal
from app.models.cliente import Cliente
from app.services.mei.faturamento_service import MeiFaturamentoService

logger = logging.getLogger(__name__)


class MeiAlertasService:
    @classmethod
    def verificar_e_gerar_alertas_carteira(
        cls,
        db: Session,
        tenant_id: uuid.UUID,
        ano_calendario: int
    ) -> Dict[str, Any]:
        """
        Analisa todos os controles do ano e gera a lista de empresas que exigem notificação.
        Retorna relatório de triagem para a equipe ou disparo automático.
        """
        controles = db.query(MeiControleAnual).filter(
            MeiControleAnual.tenant_id == tenant_id,
            MeiControleAnual.ano_calendario == ano_calendario
        ).all()

        alertas_80 = []
        alertas_100 = []

        for c in controles:
            pct = Decimal(str(c.percentual_atingido))
            cli = c.cliente

            if not cli or cli.status != "ATIVO":
                continue

            info_alerta = {
                "cliente_id": str(cli.id),
                "razao_social": cli.cliente,
                "cnpj": cli.cnpj,
                "telefone": cli.telefone,
                "email": cli.email,
                "faturado": Decimal(str(c.faturamento_acumulado)),
                "limite": Decimal(str(c.limite_faturamento_anual)),
                "percentual": pct,
                "status": c.status_limite
            }

            if pct >= Decimal("100.00"):
                info_alerta["tipo_alerta"] = "EXCESSO_TETO"
                info_alerta["mensagem_sugerida"] = (
                    f"Prezado(a) {cli.cliente}, seu faturamento acumulado em {ano_calendario} "
                    f"atingiu R$ {c.faturamento_acumulado:,.2f} ({pct}%), ultrapassando o limite MEI. "
                    f"O escritório já está analisando as medidas de enquadramento para sua empresa."
                )
                alertas_100.append(info_alerta)
            elif pct >= Decimal("80.00"):
                info_alerta["tipo_alerta"] = "ATENCAO_80"
                info_alerta["mensagem_sugerida"] = (
                    f"Olá, {cli.cliente}! Identificamos que o faturamento da sua empresa atingiu {pct}% "
                    f"do limite anual do MEI em {ano_calendario}. Restam R$ {(c.limite_faturamento_anual - c.faturamento_acumulado):,.2f} "
                    f"para o teto. Acompanhe seu extrato atualizado no Portal do Cliente."
                )
                alertas_80.append(info_alerta)

        return {
            "ano_calendario": ano_calendario,
            "total_analisados": len(controles),
            "total_alertas_80": len(alertas_80),
            "total_alertas_100": len(alertas_100),
            "clientes_atencao": alertas_80,
            "clientes_criticos": alertas_100
        }
