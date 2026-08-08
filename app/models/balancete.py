from sqlalchemy import Column, DateTime, String, Numeric, Boolean, Text, ForeignKey
from sqlalchemy.orm import relationship
from sqlalchemy.dialects.postgresql import UUID
from app.models.base import Base, TenantMixin, gerar_uuid

class BalanceteAnalise(TenantMixin, Base):
    __tablename__ = "balancetes_analise"
    __table_args__ = {"comment": "Análises de balancete (CFO Virtual) - RLS Ativo"}

    id = Column(UUID(as_uuid=True), primary_key=True, default=gerar_uuid)
    cliente_id = Column(UUID(as_uuid=True), ForeignKey("clientes.id", ondelete="CASCADE"), nullable=False, index=True, comment="FK para clientes.id")
    cliente_obj = relationship("Cliente", foreign_keys=[cliente_id])

    @property
    def cliente(self):
        return self.cliente_obj.cliente if self.cliente_obj else None
    mes_ano = Column(String(20), nullable=False, index=True, comment="Competência MM/YYYY")
    
    # --- DRE ---
    receita_bruta = Column(Numeric(15, 2), nullable=False, default=0.0)
    deducoes_impostos = Column(Numeric(15, 2), nullable=False, default=0.0)
    cmv = Column(Numeric(15, 2), nullable=False, default=0.0)
    despesas_operacionais = Column(Numeric(15, 2), nullable=False, default=0.0)
    despesas_pessoal = Column(Numeric(15, 2), nullable=False, default=0.0)
    depreciacao_amortizacao = Column(Numeric(15, 2), nullable=False, default=0.0)
    resultado_financeiro = Column(Numeric(15, 2), nullable=False, default=0.0)
    lucro_liquido = Column(Numeric(15, 2), nullable=False, default=0.0)
    
    # --- Balanço Patrimonial ---
    ativo_circulante = Column(Numeric(15, 2), nullable=False, default=0.0)
    ativo_nao_circulante = Column(Numeric(15, 2), nullable=False, default=0.0)
    passivo_circulante = Column(Numeric(15, 2), nullable=False, default=0.0)
    passivo_nao_circulante = Column(Numeric(15, 2), nullable=False, default=0.0)
    patrimonio_liquido = Column(Numeric(15, 2), nullable=False, default=0.0)
    saldo_caixa = Column(Numeric(15, 2), nullable=False, default=0.0)
    
    # --- Indicadores Calculados (Cachê) ---
    ebitda = Column(Numeric(15, 2), nullable=True, comment="Calculado automaticamente")
    margem_ebitda = Column(Numeric(8, 4), nullable=True)
    liquidez_corrente = Column(Numeric(8, 4), nullable=True)
    
    # --- IA & Controle ---
    resumo_ia = Column(Text, nullable=True, comment="Análise executiva gerada pela Gemini API em HTML")
    disponibilizado_cliente = Column(Boolean, nullable=True, default=False, comment="Se False, é apenas rascunho do Admin")
    disponibilizado_em = Column(DateTime(timezone=True), nullable=True)
