"""Helper para importação de fornecedores do sistema legado e vínculo com títulos."""
from __future__ import annotations

import re
import uuid
from typing import Dict, List, Optional, Tuple
from uuid import UUID
from sqlalchemy.orm import Session

from app.core.timezone import agora_br
from app.models.financeiro_gerencial import FinanceiroFornecedor


def limpar_valor_legado(valor) -> str:
    txt = str(valor or "").strip()
    if not txt or txt.upper() == "NULL":
        return ""
    return txt


def limpar_cnpj_cpf(valor) -> Optional[str]:
    digits = re.sub(r"\D", "", limpar_valor_legado(valor))
    if len(digits) in (11, 14) and len(set(digits)) > 1:
        return digits
    return None


def processar_fornecedores_legado(
    db: Session,
    tenant_id: UUID,
    registros: List[Dict],
    mapa_planos: Dict[str, UUID],
    dry_run: bool = True,
) -> Tuple[Dict[str, Dict], Dict[str, int]]:
    """Cadastra/atualiza fornecedores legados e retorna mapa codigo_fornecedor -> dados locais."""
    existentes = (
        db.query(FinanceiroFornecedor)
        .filter(FinanceiroFornecedor.tenant_id == tenant_id)
        .all()
    )
    por_doc: Dict[str, FinanceiroFornecedor] = {}
    por_nome: Dict[str, FinanceiroFornecedor] = {}
    for f in existentes:
        doc_limpo = limpar_cnpj_cpf(getattr(f, "cnpj_cpf", None))
        if doc_limpo:
            por_doc[doc_limpo] = f
        if getattr(f, "nome", None):
            por_nome[f.nome.strip().lower()] = f

    mapa_codigo: Dict[str, Dict] = {}
    novos = 0
    ja_existentes = 0

    for row in registros:
        cod = limpar_valor_legado(
            row.get("codigo fornecedor") or row.get("codigo_fornecedor") or row.get("codigo")
        )
        nome = limpar_valor_legado(
            row.get("nome fornecedor") or row.get("nome_fornecedor") or row.get("nome")
        )
        if not nome:
            continue

        fantasia = limpar_valor_legado(row.get("nome fantasia") or row.get("nome_fantasia"))
        cnpj = limpar_cnpj_cpf(row.get("cnpj") or row.get("cnpj cpf") or row.get("cpf"))
        tel = (limpar_valor_legado(row.get("celular")) or limpar_valor_legado(row.get("telefone")))[:40] or None
        email = (limpar_valor_legado(row.get("email")) or limpar_valor_legado(row.get("email contato")))[:180] or None
        tradutor = limpar_valor_legado(row.get("tradutor") or row.get("plano codigo") or row.get("plano_codigo"))
        plano_id = mapa_planos.get(tradutor)

        forn = (por_doc.get(cnpj) if cnpj else None) or por_nome.get(nome.lower())
        if forn:
            ja_existentes += 1
            if not dry_run:
                if cnpj and not forn.cnpj_cpf:
                    forn.cnpj_cpf = cnpj
                if tel and not forn.telefone:
                    forn.telefone = tel
                if email and not forn.email:
                    forn.email = email
                if plano_id and not forn.plano_conta_id:
                    forn.plano_conta_id = plano_id
                forn.atualizado_em = agora_br()
            plano_final = forn.plano_conta_id or plano_id
        else:
            novos += 1
            obs_parts = []
            if fantasia and fantasia.upper() != nome.upper():
                obs_parts.append(f"Fantasia: {fantasia}")
            obs_orig = limpar_valor_legado(row.get("observacoes"))
            if obs_orig:
                obs_parts.append(obs_orig)
            if cod:
                obs_parts.append(f"[Legado cod={cod}]")

            forn = FinanceiroFornecedor(
                id=uuid.uuid4(),
                tenant_id=tenant_id,
                nome=nome[:180],
                cnpj_cpf=cnpj,
                plano_conta_id=plano_id,
                telefone=tel,
                email=email,
                observacoes=" | ".join(obs_parts)[:1000] if obs_parts else None,
                ativo=True,
                atualizado_em=agora_br(),
            )
            if not dry_run:
                db.add(forn)
            if cnpj:
                por_doc[cnpj] = forn
            por_nome[nome.lower()] = forn
            plano_final = plano_id

        if cod:
            mapa_codigo[cod] = {
                "id": forn.id,
                "nome": forn.nome,
                "plano_conta_id": plano_final,
            }

    if not dry_run and novos > 0:
        db.flush()

    return mapa_codigo, {
        "fornecedores_novos": novos,
        "fornecedores_existentes": ja_existentes,
    }
