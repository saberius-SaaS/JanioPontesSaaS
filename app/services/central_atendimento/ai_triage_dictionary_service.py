"""
Serviço de Gestão e Cache do Dicionário Dinâmico da Triagem (IA).
Garante governança estrita por equipe e performance com cache em memória (latência zero).
"""
import logging
import unicodedata
from typing import Dict, List, Optional
import uuid

from sqlalchemy.orm import Session
from sqlalchemy import text

from app.models.ai_triage_keyword import AiTriageKeyword
from app.models.usuario import Usuario

logger = logging.getLogger(__name__)

DEPARTAMENTOS_VALIDOS = ["PESSOAL", "FISCAL", "CONTABIL", "SOCIETARIO", "DIRETORIA"]


def _normalizar_texto(texto: str) -> str:
    """Remove acentos e converte para maiúsculas para comparações seguras."""
    if not texto:
        return ""
    nfkd = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in nfkd if not unicodedata.combining(c)).strip().upper()


class AiTriageDictionaryService:
    """Gerenciador central do vocabulário e palavras-chave de triagem por departamento."""

    def __init__(self):
        # Cache em memória: { tenant_key: { "FISCAL": ["termo1", ...], ... } }
        self._cache_departamentos: Dict[str, Dict[str, List[str]]] = {}

    def invalidar_cache(self, tenant_id: Optional[uuid.UUID] = None):
        """Invalida o cache em memória para recarregar do banco na próxima consulta."""
        chave = str(tenant_id) if tenant_id else "global"
        self._cache_departamentos.pop(chave, None)
        self._cache_departamentos.pop("global", None)

    def validar_permissao_usuario(self, user: Usuario, departamento: str) -> bool:
        """
        Governança:
        - ADMIN / MASTER: acesso irrestrito a todos os departamentos.
        - Outros colaboradores: só podem alterar palavras do departamento correspondente à sua equipe.
        """
        if not user:
            return False

        nivel = (getattr(user, "nivel", "") or "").upper()
        if nivel in ("ADMIN", "MASTER"):
            return True

        dept_norm = _normalizar_texto(departamento)
        equipes = getattr(user, "equipes", []) or []

        for ue in equipes:
            equipe_obj = getattr(ue, "equipe", None)
            nome_equipe = _normalizar_texto(getattr(equipe_obj, "nome", "") or "")
            if not nome_equipe:
                continue

            # Mapeamento semântico entre equipe e departamento
            if dept_norm == "PESSOAL" and ("PESSOAL" in nome_equipe or "DP" in nome_equipe):
                return True
            if dept_norm == "FISCAL" and "FISCAL" in nome_equipe:
                return True
            if dept_norm == "CONTABIL" and ("CONTABIL" in nome_equipe or "CONTABILIDADE" in nome_equipe):
                return True
            if dept_norm == "SOCIETARIO" and "SOCIETARIO" in nome_equipe:
                return True
            if dept_norm == "DIRETORIA" and ("DIRETORIA" in nome_equipe or "DIRECAO" in nome_equipe):
                return True

        return False

    def obter_dicionario_departamentos(
        self,
        db: Session,
        tenant_id: Optional[uuid.UUID] = None,
        force_reload: bool = False
    ) -> Dict[str, List[str]]:
        """
        Retorna dicionário { DEPARTAMENTO: [termos...] } para alimentar o AiTriageService.
        Utiliza cache em memória para latência zero em requisições de webhook.
        """
        chave = str(tenant_id) if tenant_id else "global"
        if not force_reload and chave in self._cache_departamentos:
            return self._cache_departamentos[chave]

        # Bypass RLS resiliente para carregamento em background/webhooks
        try:
            db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
        except Exception:
            pass

        query = db.query(AiTriageKeyword).filter(AiTriageKeyword.ativo == True)
        if tenant_id:
            query = query.filter(AiTriageKeyword.tenant_id == tenant_id)

        registros = query.all()

        resultado: Dict[str, List[str]] = {dep: [] for dep in DEPARTAMENTOS_VALIDOS}
        for r in registros:
            dep_key = r.departamento.upper()
            if dep_key in resultado:
                termo_limpo = (r.termo or "").strip().lower()
                if termo_limpo and termo_limpo not in resultado[dep_key]:
                    resultado[dep_key].append(termo_limpo)

        self._cache_departamentos[chave] = resultado
        return resultado

    def listar_termos(
        self,
        db: Session,
        tenant_id: Optional[uuid.UUID] = None
    ) -> List[AiTriageKeyword]:
        """Lista todos os termos ativos ordenados por departamento e criação."""
        try:
            db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
        except Exception:
            pass

        query = db.query(AiTriageKeyword).filter(AiTriageKeyword.ativo == True)
        if tenant_id:
            query = query.filter(AiTriageKeyword.tenant_id == tenant_id)

        return query.order_by(AiTriageKeyword.departamento.asc(), AiTriageKeyword.termo.asc()).all()

    def adicionar_termo(
        self,
        db: Session,
        departamento: str,
        termo: str,
        user: Usuario,
        tipo: str = "PALAVRA_CHAVE"
    ) -> AiTriageKeyword:
        """Adiciona um novo termo após validar estritamente a permissão do usuário."""
        dept_norm = departamento.strip().upper()
        if dept_norm not in DEPARTAMENTOS_VALIDOS:
            raise ValueError(f"Departamento '{departamento}' inválido. Opções: {DEPARTAMENTOS_VALIDOS}")

        termo_limpo = termo.strip()
        if len(termo_limpo) < 2:
            raise ValueError("O termo deve ter pelo menos 2 caracteres.")

        if not self.validar_permissao_usuario(user, dept_norm):
            raise PermissionError(
                f"Acesso negado: seu usuário não tem permissão para adicionar palavras no Departamento {dept_norm}."
            )

        tenant_id = getattr(user, "tenant_id", None)
        if not tenant_id:
            from app.models.tenant import Tenant
            tenant_db = db.query(Tenant).first()
            tenant_id = tenant_db.id if tenant_db else uuid.uuid4()

        # Verifica duplicata ativa
        existente = db.query(AiTriageKeyword).filter(
            AiTriageKeyword.departamento == dept_norm,
            AiTriageKeyword.termo.ilike(termo_limpo),
            AiTriageKeyword.tenant_id == tenant_id,
            AiTriageKeyword.ativo == True
        ).first()

        if existente:
            return existente

        novo = AiTriageKeyword(
            id=uuid.uuid4(),
            tenant_id=tenant_id,
            departamento=dept_norm,
            termo=termo_limpo,
            tipo=tipo,
            ativo=True,
            criado_por_id=getattr(user, "id", None),
            criado_por_nome=getattr(user, "nome", "Sistema")
        )
        db.add(novo)
        db.commit()
        db.refresh(novo)

        self.invalidar_cache(tenant_id)
        logger.info(f"[AiTriageDictionary] Novo termo adicionado: '{termo_limpo}' no setor {dept_norm} por {user.nome}")
        return novo

    def remover_termo(
        self,
        db: Session,
        keyword_id: uuid.UUID,
        user: Usuario
    ) -> bool:
        """Exclui ou desativa um termo após validar a permissão do usuário."""
        kw = db.query(AiTriageKeyword).filter(AiTriageKeyword.id == keyword_id).first()
        if not kw:
            return False

        if not self.validar_permissao_usuario(user, kw.departamento):
            raise PermissionError(
                f"Acesso negado: seu usuário não tem permissão para remover palavras do Departamento {kw.departamento}."
            )

        tenant_id = kw.tenant_id
        db.delete(kw)
        db.commit()

        self.invalidar_cache(tenant_id)
        logger.info(f"[AiTriageDictionary] Termo '{kw.termo}' removido do setor {kw.departamento} por {user.nome}")
        return True


ai_triage_dictionary_service = AiTriageDictionaryService()
