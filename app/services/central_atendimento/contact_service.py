import re
import time
import asyncio
import uuid
import logging
from typing import Optional, Any
from sqlalchemy.orm import Session
from sqlalchemy import func, or_
from fastapi import HTTPException

from app.core.config import settings
from app.core.chatwoot_service import chatwoot_service
from app.models.cliente import Cliente
from app.models.contato import Contato
from app.services.central_atendimento.helpers import (
    MAPA_NOMES_AREAS,
    _obter_contas_permitidas_usuario
)

logger = logging.getLogger(__name__)


class ContactService:
    """
    Serviço especializado na gestão, resolução e sincronização de contatos
    da Central de Atendimento com o banco de dados e o Chatwoot.
    """

    def formatar_contato_dict(self, ct: Contato, cliente_nome: Optional[str] = None) -> dict:
        """Serializa o modelo Contato para o formato de resposta da API."""
        res = {
            "id": str(ct.id),
            "nome": ct.nome,
            "telefone": ct.telefone,
            "email": ct.email or "",
            "cargo_funcao": ct.cargo_funcao or "",
            "tipo": ct.tipo or "CLIENTE_VINCULADO",
            "cliente_id": str(ct.cliente_id) if ct.cliente_id else None,
            "observacoes": ct.observacoes or ""
        }
        if cliente_nome is not None:
            res["cliente_nome"] = cliente_nome
        return res

    def gerar_nome_chatwoot(self, nome: str, cliente_id: Optional[Any], db: Session) -> str:
        """
        Padroniza o nome de exibição no Chatwoot incluindo a empresa vinculada, se houver.
        Ex: 'João Silva (Alfa Transportes)'
        """
        nome_empresa = None
        if cliente_id:
            try:
                c_uuid = uuid.UUID(str(cliente_id)) if not isinstance(cliente_id, uuid.UUID) else cliente_id
                cli = db.query(Cliente).filter(Cliente.id == c_uuid).first()
                if cli:
                    nome_empresa = (cli.nome_fantasia.strip() if cli.nome_fantasia else None) or (cli.cliente.strip() if cli.cliente else None)
            except Exception:
                pass
        return f"{nome.strip()} ({nome_empresa})" if nome_empresa else nome.strip()

    def obter_clientes_simplificados(self, db: Session, user: Optional[Any] = None) -> list[dict]:
        """
        Retorna a lista simplificada de todas as empresas clientes ativas para dropdowns.
        """
        q = db.query(Cliente).filter(
            or_(
                Cliente.status.is_(None),
                func.upper(Cliente.status) == "ATIVO",
                func.upper(Cliente.status) != "INATIVO"
            )
        )
        if user and getattr(user, "tenant_id", None):
            q = q.filter(Cliente.tenant_id == user.tenant_id)

        clientes_todos = q.order_by(func.coalesce(Cliente.cliente, Cliente.nome_fantasia).asc()).all()
        lista = []
        for cl in clientes_todos:
            razao = (cl.cliente or "").strip()
            fantasia = (cl.nome_fantasia or "").strip()
            if fantasia and fantasia.lower() != razao.lower():
                nome_exibicao = f"{razao} ({fantasia})"
            else:
                nome_exibicao = razao or fantasia or "Empresa sem nome"

            lista.append({
                "id": str(cl.id),
                "nome": nome_exibicao,
                "razao_social": razao,
                "nome_fantasia": fantasia,
                "cnpj": cl.cnpj or ""
            })
        return lista

    def obter_raio_x_cliente(self, db: Session, phone: Optional[str] = None, user: Optional[Any] = None) -> dict:
        """
        Busca no banco PostgreSQL a resolução de contato/cliente pelo telefone (Raio-X).
        """
        lista_clientes_simplificada = [
            {
                "id": c["id"],
                "nome": c["nome"],
                "cnpj": c["cnpj"]
            }
            for c in self.obter_clientes_simplificados(db, user)
        ]

        if not phone or phone == "test_list":
            return {
                "status": "not_found",
                "message": "Lista de clientes disponibilizada",
                "clientes_disponiveis": lista_clientes_simplificada
            }

        digits_phone = re.sub(r'[^0-9]', '', phone)
        if not digits_phone:
            return {
                "status": "not_found",
                "message": "Telefone inválido",
                "clientes_disponiveis": lista_clientes_simplificada
            }

        contatos = db.query(Contato).all()
        target_contato = None
        for ct in contatos:
            if ct.telefone:
                ct_digits = re.sub(r'[^0-9]', '', ct.telefone)
                if ct_digits and (ct_digits == digits_phone or ct_digits.endswith(digits_phone[-8:]) or digits_phone.endswith(ct_digits[-8:])):
                    target_contato = ct
                    break

        if target_contato:
            target_cliente = None
            if target_contato.cliente_id:
                target_cliente = db.query(Cliente).filter(Cliente.id == target_contato.cliente_id).first()

            cliente_payload = None
            if target_cliente:
                cliente_payload = {
                    "id": str(target_cliente.id),
                    "razao_social": target_cliente.cliente,
                    "nome_fantasia": target_cliente.nome_fantasia or target_cliente.cliente,
                    "cnpj": target_cliente.cnpj or "Não informado",
                    "responsavel": target_cliente.responsavel or "Não informado",
                    "email": target_cliente.email or "Não informado",
                    "telefone": target_cliente.telefone or phone,
                    "regime": target_cliente.regime or "Simples Nacional",
                    "status": target_cliente.status or "ATIVO",
                    "pasta_drive": target_cliente.pasta_drive or "#",
                    "setor_fiscal": target_cliente.fiscal or "Padrão",
                    "setor_pessoal": target_cliente.pessoal or "Padrão",
                    "setor_contabil": target_cliente.contabil or "Padrão",
                    "setor_societario": target_cliente.societario or "Padrão",
                }

            return {
                "status": "success",
                "contato": {
                    "id": str(target_contato.id),
                    "nome": target_contato.nome,
                    "telefone": target_contato.telefone,
                    "email": target_contato.email or "",
                    "cargo_funcao": target_contato.cargo_funcao or "Não informado",
                    "tipo": target_contato.tipo or "CLIENTE_VINCULADO",
                    "cliente_id": str(target_contato.cliente_id) if target_contato.cliente_id else None,
                    "observacoes": target_contato.observacoes or ""
                },
                "cliente": cliente_payload,
                "clientes_disponiveis": lista_clientes_simplificada
            }

        # Busca direta na tabela Cliente por telefone
        clientes_query = db.query(Cliente).filter(
            or_(
                Cliente.status.is_(None),
                func.upper(Cliente.status) == "ATIVO",
                func.upper(Cliente.status) != "INATIVO"
            )
        )
        if user and getattr(user, "tenant_id", None):
            clientes_query = clientes_query.filter(Cliente.tenant_id == user.tenant_id)
        clientes_todos = clientes_query.all()

        target_cliente = None
        for c in clientes_todos:
            if c.telefone:
                c_digits = re.sub(r'[^0-9]', '', c.telefone)
                if c_digits and (c_digits == digits_phone or c_digits.endswith(digits_phone[-8:]) or digits_phone.endswith(c_digits[-8:])):
                    target_cliente = c
                    break

        if target_cliente:
            return {
                "status": "success",
                "contato": None,
                "cliente": {
                    "id": str(target_cliente.id),
                    "razao_social": target_cliente.cliente,
                    "nome_fantasia": target_cliente.nome_fantasia or target_cliente.cliente,
                    "cnpj": target_cliente.cnpj or "Não informado",
                    "responsavel": target_cliente.responsavel or "Não informado",
                    "email": target_cliente.email or "Não informado",
                    "telefone": target_cliente.telefone or phone,
                    "regime": target_cliente.regime or "Simples Nacional",
                    "status": target_cliente.status or "ATIVO",
                    "pasta_drive": target_cliente.pasta_drive or "#",
                    "setor_fiscal": target_cliente.fiscal or "Padrão",
                    "setor_pessoal": target_cliente.pessoal or "Padrão",
                    "setor_contabil": target_cliente.contabil or "Padrão",
                    "setor_societario": target_cliente.societario or "Padrão",
                },
                "clientes_disponiveis": lista_clientes_simplificada
            }

        return {
            "status": "not_found",
            "message": "Telefone não localizado na base de contatos",
            "phone": phone,
            "clientes_disponiveis": lista_clientes_simplificada
        }

    async def importar_contatos_chatwoot(self, db: Session, user: Optional[Any] = None) -> dict:
        """
        Importa/Sincroniza todos os contatos do Chatwoot para a base PostgreSQL.
        """
        contas = _obter_contas_permitidas_usuario(user, db)

        total_processados = 0
        criados = 0
        atualizados = 0
        tenant_id = user.tenant_id if user else None

        contatos_db = db.query(Contato).all()
        mapa_contatos = {}

        def _obter_chave_tel(tel: str) -> Optional[str]:
            if not tel:
                return None
            d = re.sub(r'[^0-9]', '', str(tel))
            if len(d) >= 8:
                return d[-8:]
            return d if d else None

        for ct in contatos_db:
            key = _obter_chave_tel(ct.telefone)
            if key:
                mapa_contatos[key] = ct

        contas_ordenadas = sorted(contas.items(), key=lambda x: 0 if x[1] == settings.CHATWOOT_ACCOUNT_ID else x[1])

        for area_key, acc_id in contas_ordenadas:
            contacts_cw = await chatwoot_service.list_all_contacts(account_id=acc_id)
            for cw in contacts_cw:
                name = cw.get("name") or "Contato Chatwoot"
                phone = cw.get("phone_number") or (cw.get("additional_attributes") or {}).get("phone_number") or cw.get("identifier")
                email = cw.get("email")

                if not phone:
                    continue

                digits = re.sub(r'[^0-9]', '', str(phone))
                if not digits or len(digits) < 8:
                    continue

                total_processados += 1
                key = _obter_chave_tel(digits)
                existente = mapa_contatos.get(key) if key else None

                if existente:
                    modificado = False
                    if email and not existente.email and "@" in str(email):
                        existente.email = str(email)
                        modificado = True
                    if name and (not existente.nome or existente.nome in ("Sem Nome", "Contato Chatwoot")):
                        existente.nome = str(name)
                        modificado = True
                    if modificado:
                        atualizados += 1
                else:
                    novo_contato = Contato(
                        tenant_id=tenant_id,
                        nome=str(name),
                        telefone=str(phone),
                        email=str(email) if email and "@" in str(email) else None,
                        tipo="AVULSO",
                        cargo_funcao="Importado do Chatwoot",
                        observacoes=f"Importado da conta {area_key} ({acc_id}) no Chatwoot"
                    )
                    db.add(novo_contato)
                    if key:
                        mapa_contatos[key] = novo_contato
                    criados += 1

        db.commit()

        return {
            "status": "success",
            "message": f"Sincronização concluída com sucesso! Criados: {criados}, Atualizados: {atualizados}, Total validados: {total_processados}",
            "criados": criados,
            "atualizados": atualizados,
            "total_processados": total_processados
        }

    async def consultar_status_janela(
        self,
        db: Session,
        telefone: Optional[str] = None,
        contato_id: Optional[str] = None
    ) -> dict:
        """
        Verifica em tempo real se o contato/telefone possui Janela de 24h Meta ativa
        e qual foi o último departamento/conversa envolvido.
        """
        nome_target = None
        phone_target = telefone

        if contato_id:
            def _buscar_contato_e_fechar():
                try:
                    c_uuid = uuid.UUID(str(contato_id)) if not isinstance(contato_id, uuid.UUID) else contato_id
                    ct_obj = db.query(Contato).filter(Contato.id == c_uuid).first()
                except Exception:
                    ct_obj = db.query(Contato).filter(Contato.id == contato_id).first()
                res_tuple = (ct_obj.nome, ct_obj.telefone) if ct_obj else (None, None)
                if hasattr(db, "close"):
                    db.close()
                return res_tuple

            n_ct, p_ct = await asyncio.to_thread(_buscar_contato_e_fechar)
            if n_ct is not None or p_ct is not None:
                nome_target = n_ct
                phone_target = p_ct
        elif hasattr(db, "close"):
            db.close()

        if not phone_target:
            raise HTTPException(status_code=400, detail="É necessário informar o telefone ou contato_id.")

        now_ts = int(time.time())
        contas_map = dict(settings.CHATWOOT_AREA_ACCOUNTS)
        dept_accounts = [(k, v) for k, v in contas_map.items()]
        if settings.CHATWOOT_ACCOUNT_ID not in [acc for _, acc in dept_accounts]:
            dept_accounts.append(("PRINCIPAL", settings.CHATWOOT_ACCOUNT_ID))

        async def _check_acc(area_k: str, acc_id: int):
            try:
                latest = await chatwoot_service.find_latest_conversation_by_phone(
                    phone_number=phone_target,
                    account_id=acc_id,
                    max_age_seconds=86400
                )
                if latest:
                    return {
                        "area_key": area_k,
                        "account_id": acc_id,
                        "conversation_id": latest.get("id"),
                        "status": latest.get("status"),
                        "activity_time": latest.get("activity_time", 0),
                        "is_open": latest.get("is_open", False),
                        "is_recent": latest.get("is_recent", False),
                        "can_reply": latest.get("can_reply", True)
                    }
            except Exception as e:
                logger.warning(f"[JANELA STATUS] Falha ao consultar {area_k} (#{acc_id}): {e}")
            return None

        results = await asyncio.gather(*[_check_acc(k, v) for k, v in dept_accounts], return_exceptions=True)
        valid_candidates = [r for r in results if isinstance(r, dict) and r.get("conversation_id")]

        if not valid_candidates:
            return {
                "status": "success",
                "phone": phone_target,
                "name": nome_target,
                "janela_aberta": False,
                "horas_restantes": 0.0,
                "ultima_conversa": None
            }

        # Priorizar conversa aberta se houver; senão pela mais recente
        open_candidates = [c for c in valid_candidates if c.get("is_open")]
        if open_candidates:
            open_candidates.sort(key=lambda x: x["activity_time"], reverse=True)
            top = open_candidates[0]
        else:
            valid_candidates.sort(key=lambda x: x["activity_time"], reverse=True)
            top = valid_candidates[0]

        act_time = top.get("activity_time") or 0
        age_seconds = (now_ts - act_time) if act_time > 0 else 999999
        is_within_24h = (0 <= age_seconds <= 86400)
        can_reply = bool(top.get("can_reply", True))

        janela_aberta = is_within_24h and can_reply
        horas_restantes = max(0.0, round((86400 - age_seconds) / 3600.0, 1)) if is_within_24h else 0.0

        area_nome = MAPA_NOMES_AREAS.get(top["area_key"], "Central Geral" if top["area_key"] == "PRINCIPAL" else top["area_key"].capitalize())

        return {
            "status": "success",
            "phone": phone_target,
            "name": nome_target,
            "janela_aberta": janela_aberta,
            "horas_restantes": horas_restantes,
            "ultima_conversa": {
                "id": top["conversation_id"],
                "account_id": top["account_id"],
                "area_key": top["area_key"],
                "area_nome": area_nome,
                "status": top["status"],
                "can_reply": top["can_reply"]
            }
        }


contact_service = ContactService()
