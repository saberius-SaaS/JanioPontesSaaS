from pydantic import BaseModel
from typing import Optional, List


class ResponderRequest(BaseModel):
    content: str
    is_private: bool = False
    template_name: Optional[str] = None


class StatusRequest(BaseModel):
    status: str  # "open", "resolved", "pending"
    enviar_mensagem_encerramento: Optional[bool] = True


class TransferirRequest(BaseModel):
    target_area: str  # DIRETORIA, SOCIETARIO, PESSOAL, FISCAL, CONTABIL


class RespostaRapidaSchema(BaseModel):
    atalho: str
    titulo: str
    conteudo: str


class ContatoSchema(BaseModel):
    nome: str
    telefone: str
    email: Optional[str] = None
    cargo_funcao: Optional[str] = None
    tipo: Optional[str] = "CLIENTE_VINCULADO"
    cliente_id: Optional[str] = None
    observacoes: Optional[str] = None


class IniciarConversaSchema(BaseModel):
    area: str  # ex: "COMERCIAL", "SOCIETARIO", "PESSOAL", "FISCAL", "CONTABIL", "DIRETORIA"
    contato_id: Optional[str] = None
    telefone: Optional[str] = None
    nome: Optional[str] = None
    template_name: Optional[str] = None
    template_params: Optional[List[str]] = []
    mensagem_texto: Optional[str] = None


class AtribuirAgenteRequest(BaseModel):
    agent_id: Optional[int] = None


class EnviarTemplateConversaRequest(BaseModel):
    template_name: str
    template_params: Optional[List[str]] = []


class DestinatarioDisparoMultiplo(BaseModel):
    contato_id: Optional[str] = None
    nome: Optional[str] = None
    telefone: str


class DisparoMultiploRequest(BaseModel):
    area: str  # ex: "FISCAL", "PESSOAL", "CONTABIL", "SOCIETARIO", "DIRETORIA"
    template_name: str
    template_params: Optional[List[str]] = []
    destinatarios: List[DestinatarioDisparoMultiplo]


