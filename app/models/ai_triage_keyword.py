"""
Modelo: AiTriageKeyword (Dicionário Dinâmico de Termos e Palavras-Chave da Central de Atendimento)
"""
from sqlalchemy import Column, String, Boolean, ForeignKey
from sqlalchemy.dialects.postgresql import UUID

from app.models.base import Base, TenantMixin, gerar_uuid


class AiTriageKeyword(TenantMixin, Base):
    __tablename__ = "ai_triage_keywords"
    __table_args__ = {"comment": "Vocabulário dinâmico e palavras-chave de triagem por departamento"}

    id = Column(UUID(as_uuid=True), primary_key=True, default=gerar_uuid)

    departamento = Column(
        String(50),
        nullable=False,
        index=True,
        comment="Departamento associado: PESSOAL, FISCAL, CONTABIL, SOCIETARIO, DIRETORIA"
    )

    termo = Column(
        String(150),
        nullable=False,
        index=True,
        comment="Termo, palavra-chave ou expressão (ex: 'análise de balanço', 'dre', 'difal')"
    )

    tipo = Column(
        String(50),
        nullable=False,
        default="PALAVRA_CHAVE",
        comment="Tipo: PALAVRA_CHAVE, SINONIMO, PROFISSIONAL"
    )

    ativo = Column(
        Boolean,
        nullable=False,
        default=True,
        index=True,
        comment="Indica se o termo está ativo na triagem"
    )

    criado_por_id = Column(
        UUID(as_uuid=True),
        ForeignKey("usuarios.id", ondelete="SET NULL"),
        nullable=True,
        comment="Usuário autor da inclusão para auditoria"
    )

    criado_por_nome = Column(
        String(150),
        nullable=True,
        comment="Nome do usuário no momento do cadastro"
    )
