"""
Modelo: Obrigações (Catálogo unificado de obrigações recorrentes e avulsas)
"""
from sqlalchemy import Column, String, Boolean
from sqlalchemy.dialects.postgresql import UUID

from app.models.base import Base, TenantMixin, gerar_uuid


class Obrigacao(TenantMixin, Base):
    __tablename__ = "obrigacoes"
    __table_args__ = {"comment": "Catálogo unificado de obrigações recorrentes e avulsas"}

    id = Column(UUID(as_uuid=True), primary_key=True, default=gerar_uuid)
    nome = Column(String(255), nullable=False, index=True, comment="Nome da obrigação (ex: DCTF, EFD, CERTIDÃO)")
    departamento = Column(String(50), nullable=True, comment="CONTABIL, FISCAL, PESSOAL, SOCIETARIO")
    status = Column(String(20), nullable=False, default="ATIVO", comment="ATIVO ou INATIVO")
    exige_comprovante = Column(Boolean, nullable=False, default=False, comment="Exige anexo de comprovante/recibo interno para tarefas ARQUIVAR")

