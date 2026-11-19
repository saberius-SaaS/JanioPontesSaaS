"""
Serviço Especializado de Contexto CRM para Triagem IA
Central de Atendimento - Janio Pontes Contabilidade
"""
import re
import logging
from dataclasses import dataclass, field
from typing import Optional, List, Dict
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.chatwoot_service import _phones_match
from app.models.contato import Contato
from app.models.cliente import Cliente

logger = logging.getLogger(__name__)


@dataclass
class EmpresaContext:
    id: str
    razao_social: str
    nome_fantasia: Optional[str] = None
    cnpj: Optional[str] = None
    status: Optional[str] = "ATIVO"
    analista_fiscal: Optional[str] = None
    analista_pessoal: Optional[str] = None
    analista_contabil: Optional[str] = None
    analista_societario: Optional[str] = None

    @property
    def nome_exibicao(self) -> str:
        return self.nome_fantasia or self.razao_social


@dataclass
class CRMContext:
    identificado: bool = False
    nome_contato: Optional[str] = None
    cargo_funcao: Optional[str] = None
    telefone: Optional[str] = None
    empresas: List[EmpresaContext] = field(default_factory=list)
    empresa_selecionada: Optional[EmpresaContext] = None

    @property
    def multiplas_empresas(self) -> bool:
        return len(self.empresas) > 1

    @property
    def empresa_principal(self) -> Optional[EmpresaContext]:
        if self.empresa_selecionada:
            return self.empresa_selecionada
        if len(self.empresas) == 1:
            return self.empresas[0]
        return None


@dataclass
class AiTriageResult:
    area_destino: Optional[str] = None
    resposta_cliente: str = ""
    resumo_demanda: str = ""
    precisa_fallback_menu: bool = False
    fora_expediente: bool = False
    desambiguar_empresas: bool = False
    briefing_nota_privada: Optional[str] = None
    is_admin: bool = False
    is_reset: bool = False


def is_admin_phone_crm(telefone: str) -> bool:
    """Valida se o telefone pertence a um dos administradores cadastrados."""
    if not telefone:
        return False
    digits = re.sub(r'[^0-9]', '', str(telefone))
    for admin_tel in getattr(settings, "AI_TRIAGE_ADMIN_PHONES", ["+5534999721001", "+5534998888000"]):
        admin_digits = re.sub(r'[^0-9]', '', admin_tel)
        if digits == admin_digits or digits.endswith(admin_digits) or admin_digits.endswith(digits):
            return True
    return False


def buscar_contexto_crm(db: Session, telefone: str) -> CRMContext:
    """
    Passo 1: Busca e Enriquecimento Cadastral (CRM Nativo).
    Consulta contatos e clientes pelo telefone com tolerância a formatações e 9º dígito.
    Aplica bypass_rls para leitura segura em contexto de webhooks assíncronos.
    """
    if not telefone:
        return CRMContext()

    digits_input = re.sub(r'[^0-9]', '', str(telefone))
    if not digits_input:
        return CRMContext()

    try:
        from sqlalchemy import text
        db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
    except Exception as e_rls:
        logger.debug(f"[AiTriageCRM] Bypass RLS ignorado ou não suportado no dialeto: {e_rls}")

    # 1. Busca na tabela contatos
    contatos_cand = db.query(Contato).all()
    contatos_encontrados = []
    for c in contatos_cand:
        if c.telefone and _phones_match(c.telefone, telefone):
            contatos_encontrados.append(c)

    empresas_dict: Dict[str, EmpresaContext] = {}
    nome_contato = None
    cargo_funcao = None

    for c in contatos_encontrados:
        if not nome_contato and c.nome:
            nome_contato = c.nome
        if not cargo_funcao and c.cargo_funcao:
            cargo_funcao = c.cargo_funcao

        if c.cliente_id:
            cliente = db.query(Cliente).filter(Cliente.id == c.cliente_id).first()
            if cliente and str(cliente.id) not in empresas_dict:
                empresas_dict[str(cliente.id)] = EmpresaContext(
                    id=str(cliente.id),
                    razao_social=cliente.cliente,
                    nome_fantasia=cliente.nome_fantasia,
                    cnpj=cliente.cnpj,
                    status=cliente.status or "ATIVO",
                    analista_fiscal=cliente.fiscal,
                    analista_pessoal=cliente.pessoal,
                    analista_contabil=cliente.contabil,
                    analista_societario=cliente.societario
                )

    # 2. Se não achou em contatos ou quer verificar telefones vinculados diretamente ao Cliente
    clientes_cand = db.query(Cliente).all()
    for cl in clientes_cand:
        if cl.telefone:
            tels = re.split(r'[,;/]', str(cl.telefone))
            for t in tels:
                if t.strip() and _phones_match(t.strip(), telefone):
                    if str(cl.id) not in empresas_dict:
                        empresas_dict[str(cl.id)] = EmpresaContext(
                            id=str(cl.id),
                            razao_social=cl.cliente,
                            nome_fantasia=cl.nome_fantasia,
                            cnpj=cl.cnpj,
                            status=cl.status or "ATIVO",
                            analista_fiscal=cl.fiscal,
                            analista_pessoal=cl.pessoal,
                            analista_contabil=cl.contabil,
                            analista_societario=cl.societario
                        )
                    if not nome_contato and cl.responsavel:
                        nome_contato = cl.responsavel

    lista_empresas = list(empresas_dict.values())
    identificado = bool(nome_contato or lista_empresas)

    # Para Administrador com múltiplas empresas, prioriza por padrão a Jânio Pontes Contabilidade
    empresa_selecionada = None
    if len(lista_empresas) == 1:
        empresa_selecionada = lista_empresas[0]
    elif len(lista_empresas) > 1 and is_admin_phone_crm(telefone):
        for emp in lista_empresas:
            if "JANIO PONTES" in emp.razao_social.upper():
                empresa_selecionada = emp
                break
        if not empresa_selecionada:
            empresa_selecionada = lista_empresas[0]

    return CRMContext(
        identificado=identificado,
        nome_contato=nome_contato,
        cargo_funcao=cargo_funcao,
        telefone=telefone,
        empresas=lista_empresas,
        empresa_selecionada=empresa_selecionada
    )
