"""Importador de extratos bancários OFX (Itaú, CEF e padrão bancário) com auto-detecção e deduplicação."""
from __future__ import annotations

import hashlib
import re
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Dict, List, Optional
from uuid import UUID
from sqlalchemy.orm import Session

from app.core.timezone import agora_br
from app.models.financeiro_gerencial import FinanceiroContaBancaria, FinanceiroMovimentacao
from app.services.financeiro.movimentos_classifier_helper import (
    eh_linha_saldo_bancario,
    eh_transferencia_automatica,
)
from app.services.financeiro.regras_classificacao_service import (
    carregar_regras_ativas,
    encontrar_plano_por_regra,
)


def _decodificar_ofx(conteudo_bytes: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return conteudo_bytes.decode(enc)
        except UnicodeDecodeError:
            continue
    return conteudo_bytes.decode("latin-1", errors="ignore")


def _norm_digitos(valor: Optional[str]) -> str:
    dig = re.sub(r"\D", "", str(valor or ""))
    return dig.lstrip("0") if dig else ""


def _parse_data_ofx(raw: Optional[str]) -> Optional[date]:
    if not raw:
        return None
    m = re.search(r"(\d{8})", str(raw))
    if not m:
        return None
    txt = m.group(1)
    try:
        return date(int(txt[0:4]), int(txt[4:6]), int(txt[6:8]))
    except ValueError:
        return None


def _parse_decimal_ofx(raw: Optional[str]) -> Optional[Decimal]:
    txt = str(raw or "").strip().replace(" ", "")
    if not txt:
        return None
    if "," in txt and "." in txt:
        if txt.rfind(",") > txt.rfind("."):
            txt = txt.replace(".", "").replace(",", ".")
        else:
            txt = txt.replace(",", "")
    elif "," in txt:
        txt = txt.replace(",", ".")
    try:
        return Decimal(txt)
    except InvalidOperation:
        return None


def _extrair_tag(bloco: str, tag: str) -> str:
    m = re.search(rf"<{tag}>([^<\r\n]+)", bloco, re.IGNORECASE)
    return m.group(1).strip() if m else ""


def extrair_metadados_ofx(conteudo_bytes: bytes) -> Dict:
    """Extrai dados do banco, conta, período e saldo final (<LEDGERBAL>) de um OFX."""
    texto = _decodificar_ofx(conteudo_bytes)
    bank_id = _extrair_tag(texto, "BANKID")
    branch_id = _extrair_tag(texto, "BRANCHID")
    acct_id = _extrair_tag(texto, "ACCTID")
    dt_start = _parse_data_ofx(_extrair_tag(texto, "DTSTART"))
    dt_end = _parse_data_ofx(_extrair_tag(texto, "DTEND"))

    ledger_match = re.search(r"<LEDGERBAL>(.*?)(?:</LEDGERBAL>|</STMTRS>|$)", texto, re.DOTALL | re.IGNORECASE)
    ledger_bal: Optional[Decimal] = None
    dt_asof: Optional[date] = None
    if ledger_match:
        bloco_lb = ledger_match.group(1)
        ledger_bal = _parse_decimal_ofx(_extrair_tag(bloco_lb, "BALAMT"))
        dt_asof = _parse_data_ofx(_extrair_tag(bloco_lb, "DTASOF"))

    return {
        "bank_id": bank_id or None,
        "branch_id": branch_id or None,
        "acct_id": acct_id or None,
        "dt_start": dt_start.isoformat() if dt_start else None,
        "dt_end": dt_end.isoformat() if dt_end else None,
        "ledger_bal": float(ledger_bal) if ledger_bal is not None else None,
        "dt_asof": dt_asof.isoformat() if dt_asof else None,
    }


def parse_transacoes_ofx(conteudo_bytes: bytes) -> List[Dict]:
    """Extrai transações de blocos <STMTTRN> de um arquivo OFX (com ou sem tag de fechamento)."""
    texto = _decodificar_ofx(conteudo_bytes)
    blocos = re.findall(r"<STMTTRN>(.*?)</STMTTRN>", texto, re.DOTALL | re.IGNORECASE)
    if not blocos and "<STMTTRN>" in texto.upper():
        partes = re.split(r"<STMTTRN>", texto, flags=re.IGNORECASE)[1:]
        blocos = [re.split(r"</BANKTRANLIST>|</STMTRS>", p, flags=re.IGNORECASE)[0] for p in partes]

    transacoes: List[Dict] = []
    for trn in blocos:
        data_mov = _parse_data_ofx(_extrair_tag(trn, "DTPOSTED"))
        valor_bruto = _parse_decimal_ofx(_extrair_tag(trn, "TRNAMT"))
        if not data_mov or valor_bruto is None or valor_bruto == Decimal("0"):
            continue

        memo = _extrair_tag(trn, "MEMO")
        name = _extrair_tag(trn, "NAME")
        if memo and name and name.lower() not in memo.lower():
            descricao = f"{name} - {memo}"
        else:
            descricao = memo or name or "Movimentação bancária (OFX)"

        if eh_linha_saldo_bancario(descricao):
            continue

        tipo_mov = "entrada" if valor_bruto > 0 else "saida"
        valor_abs = abs(valor_bruto)
        fitid = _extrair_tag(trn, "FITID")
        if fitid:
            identificador = f"ofx:{fitid[:100]}"
        else:
            raw_key = f"{data_mov.isoformat()}|{tipo_mov}|{valor_abs}|{descricao[:200]}"
            identificador = f"ofx:{hashlib.sha256(raw_key.encode('utf-8')).hexdigest()[:32]}"

        transacoes.append(
            {
                "data": data_mov,
                "tipo": tipo_mov,
                "valor": valor_abs,
                "descricao": descricao[:500],
                "identificador_externo": identificador,
                "afeta_resultado": not eh_transferencia_automatica(descricao),
            }
        )

    return transacoes


def identificar_conta_por_ofx(
    db: Session,
    tenant_id: UUID,
    metadados: Dict,
) -> Optional[FinanceiroContaBancaria]:
    """Tenta identificar automaticamente a conta bancária cadastrada pelo BANKID e ACCTID do OFX."""
    ofx_bank = _norm_digitos(metadados.get("bank_id"))
    ofx_acct = _norm_digitos(metadados.get("acct_id"))
    if not ofx_bank and not ofx_acct:
        return None

    contas = (
        db.query(FinanceiroContaBancaria)
        .filter(
            FinanceiroContaBancaria.tenant_id == tenant_id,
            FinanceiroContaBancaria.ativa.is_(True),
        )
        .all()
    )
    contas_validas = [c for c in contas if isinstance(getattr(c, "nome", None), str)]
    if not contas_validas:
        return None

    candidatas_banco: List[FinanceiroContaBancaria] = []
    for c in contas_validas:
        c_bank = _norm_digitos(getattr(c, "banco_codigo", None))
        c_acct = _norm_digitos(getattr(c, "conta", None))
        banco_bate = bool(ofx_bank and c_bank and c_bank == ofx_bank)
        conta_bate = bool(
            ofx_acct and c_acct and (c_acct == ofx_acct or ofx_acct.endswith(c_acct) or c_acct.endswith(ofx_acct))
        )
        if banco_bate and conta_bate:
            return c
        if conta_bate and not ofx_bank:
            return c
        if banco_bate:
            candidatas_banco.append(c)

    if len(candidatas_banco) == 1:
        return candidatas_banco[0]
    return None


def verificar_compatibilidade_conta_ofx(
    conta: Optional[FinanceiroContaBancaria],
    metadados: Dict,
) -> Optional[str]:
    """Retorna mensagem de erro se o OFX pertencer claramente a outro banco/conta."""
    if not conta or not isinstance(getattr(conta, "nome", None), str):
        return None
    ofx_bank = _norm_digitos(metadados.get("bank_id"))
    c_bank = _norm_digitos(getattr(conta, "banco_codigo", None))
    if ofx_bank and c_bank and ofx_bank != c_bank:
        return (
            f"O arquivo OFX é do banco {metadados.get('bank_id')}, "
            f"incompatível com a conta selecionada '{conta.nome}' (banco {conta.banco_codigo})."
        )

    ofx_acct = _norm_digitos(metadados.get("acct_id"))
    c_acct = _norm_digitos(getattr(conta, "conta", None))
    if (
        ofx_acct
        and c_acct
        and len(ofx_acct) >= 4
        and len(c_acct) >= 4
        and c_acct != ofx_acct
        and not ofx_acct.endswith(c_acct)
        and not c_acct.endswith(ofx_acct)
    ):
        return (
            f"O arquivo OFX pertence à conta {metadados.get('acct_id')}, "
            f"diferente da conta selecionada '{conta.nome}' ({conta.conta})."
        )
    return None


def calcular_duplicadas_ofx(
    db: Session,
    tenant_id: UUID,
    conta_bancaria_id: UUID,
    transacoes: List[Dict],
) -> tuple[List[Dict], int]:
    """Filtra transações inéditas e contabiliza duplicadas por FITID e assinatura."""
    ids_candidatos = [t["identificador_externo"] for t in transacoes if t.get("identificador_externo")]
    existentes_fitid_validos: set[tuple] = set()
    existentes_legado: set[str] = set()
    if ids_candidatos:
        rows = (
            db.query(
                FinanceiroMovimentacao.identificador_externo,
                FinanceiroMovimentacao.data_competencia,
                FinanceiroMovimentacao.tipo,
                FinanceiroMovimentacao.valor,
            )
            .filter(
                FinanceiroMovimentacao.tenant_id == tenant_id,
                FinanceiroMovimentacao.conta_bancaria_id == conta_bancaria_id,
                FinanceiroMovimentacao.identificador_externo.in_(ids_candidatos),
            )
            .all()
        )
        for row in rows:
            if isinstance(row, (tuple, list)) and len(row) == 1:
                if isinstance(row[0], str) and row[0]:
                    existentes_legado.add(row[0])
                continue
            if isinstance(row, (tuple, list)) and len(row) >= 4:
                val, d_val, t_val, v_val = row[0], row[1], row[2], row[3]
            else:
                val = getattr(row, "identificador_externo", None)
                d_val = getattr(row, "data_competencia", None)
                t_val = getattr(row, "tipo", None)
                v_val = getattr(row, "valor", None)
            if isinstance(val, str) and val and d_val and t_val and v_val is not None:
                existentes_fitid_validos.add((val, d_val, str(t_val), Decimal(str(v_val))))

    datas = [t["data"] for t in transacoes]
    existentes_assinaturas: dict[tuple, int] = {}
    if datas:
        movs_periodo = (
            db.query(
                FinanceiroMovimentacao.data_competencia,
                FinanceiroMovimentacao.tipo,
                FinanceiroMovimentacao.valor,
                FinanceiroMovimentacao.descricao,
            )
            .filter(
                FinanceiroMovimentacao.tenant_id == tenant_id,
                FinanceiroMovimentacao.conta_bancaria_id == conta_bancaria_id,
                FinanceiroMovimentacao.data_competencia >= min(datas),
                FinanceiroMovimentacao.data_competencia <= max(datas),
            )
            .all()
        )
        for m_row in movs_periodo:
            if hasattr(m_row, "data_competencia") or (isinstance(m_row, (tuple, list)) and len(m_row) >= 4):
                d_val = m_row[0] if isinstance(m_row, (tuple, list)) else m_row.data_competencia
                t_val = m_row[1] if isinstance(m_row, (tuple, list)) else m_row.tipo
                v_val = m_row[2] if isinstance(m_row, (tuple, list)) else m_row.valor
                desc_val = m_row[3] if isinstance(m_row, (tuple, list)) else m_row.descricao
                if d_val and t_val and v_val is not None:
                    sig = (d_val, str(t_val), Decimal(str(v_val)), str(desc_val or "").strip().lower())
                    existentes_assinaturas[sig] = existentes_assinaturas.get(sig, 0) + 1

    ocorrencias_arquivo: dict[tuple, int] = {}
    novas: List[Dict] = []
    duplicadas = 0
    for item in transacoes:
        ext_id = item["identificador_externo"]
        sig = (item["data"], item["tipo"], item["valor"], item["descricao"].strip().lower())
        ocorrencias_arquivo[sig] = ocorrencias_arquivo.get(sig, 0) + 1
        fitid_key = (ext_id, item["data"], item["tipo"], item["valor"])
        if (
            ext_id in existentes_legado
            or fitid_key in existentes_fitid_validos
            or ocorrencias_arquivo[sig] <= existentes_assinaturas.get(sig, 0)
        ):
            duplicadas += 1
            continue
        novas.append(item)
    return novas, duplicadas


def importar_ofx_detalhado(
    db: Session,
    tenant_id: UUID,
    conta_bancaria_id: UUID,
    conteudo_bytes: bytes,
    criado_por: str,
    plano_conta_id: Optional[UUID] = None,
) -> Dict:
    """Importa transações OFX com validação de conta, deduplicação e regras automáticas."""
    metadados = extrair_metadados_ofx(conteudo_bytes)
    conta_obj = (
        db.query(FinanceiroContaBancaria)
        .filter(
            FinanceiroContaBancaria.id == conta_bancaria_id,
            FinanceiroContaBancaria.tenant_id == tenant_id,
        )
        .first()
    )
    erro_conta = verificar_compatibilidade_conta_ofx(conta_obj, metadados)
    if erro_conta:
        raise ValueError(erro_conta)

    transacoes = parse_transacoes_ofx(conteudo_bytes)
    novas, duplicadas = calcular_duplicadas_ofx(db, tenant_id, conta_bancaria_id, transacoes)
    regras = [] if plano_conta_id else carregar_regras_ativas(db=db, tenant_id=tenant_id)

    for item in novas:
        afeta_res = bool(item.get("afeta_resultado", True))
        plano_resolvido = (
            None
            if not afeta_res
            else (
                plano_conta_id
                or encontrar_plano_por_regra(regras, item["descricao"], item["tipo"])
            )
        )
        db.add(
            FinanceiroMovimentacao(
                tenant_id=tenant_id,
                conta_bancaria_id=conta_bancaria_id,
                plano_conta_id=plano_resolvido,
                origem="ofx",
                tipo=item["tipo"],
                valor=item["valor"],
                data_competencia=item["data"],
                data_caixa=item["data"],
                descricao=item["descricao"],
                identificador_externo=item["identificador_externo"],
                afeta_resultado=afeta_res,
                conciliado=not afeta_res,
                criado_por=criado_por,
                criado_em=agora_br(),
            )
        )
    db.commit()

    saldo_sistema: Optional[float] = None
    saldo_extrato = metadados.get("ledger_bal")
    diferenca_saldo: Optional[float] = None
    if conta_obj and isinstance(getattr(conta_obj, "saldo_inicial", None), (int, float, Decimal)):
        from app.services.financeiro.movimentacoes_service import calcular_saldos_contas

        saldos = calcular_saldos_contas(db=db, tenant_id=tenant_id)
        conta_res = next((s for s in saldos if s["id"] == str(conta_bancaria_id)), None)
        if conta_res is not None:
            saldo_sistema = conta_res["saldo_atual"]
            if saldo_extrato is not None:
                diferenca_saldo = round(saldo_sistema - float(saldo_extrato), 2)

    return {
        "importadas": len(novas),
        "duplicadas": duplicadas,
        "saldo_extrato": saldo_extrato,
        "saldo_sistema": saldo_sistema,
        "diferenca_saldo": diferenca_saldo,
        "bank_id": metadados.get("bank_id"),
        "acct_id": metadados.get("acct_id"),
    }


def gerar_preview_ofx(
    db: Session,
    tenant_id: UUID,
    conteudo_bytes: bytes,
    conta_bancaria_id: Optional[UUID] = None,
) -> Dict:
    """Analisa OFX antes da importação: auto-detecta conta, duplicadas, totais e saldo final."""
    metadados = extrair_metadados_ofx(conteudo_bytes)
    transacoes = parse_transacoes_ofx(conteudo_bytes)
    conta_detectada = identificar_conta_por_ofx(db=db, tenant_id=tenant_id, metadados=metadados)
    conta_alvo_id = conta_bancaria_id or (conta_detectada.id if conta_detectada else None)

    conflito = None
    duplicadas = 0
    novas = len(transacoes)
    if conta_alvo_id:
        conta_alvo = (
            db.query(FinanceiroContaBancaria)
            .filter(
                FinanceiroContaBancaria.id == conta_alvo_id,
                FinanceiroContaBancaria.tenant_id == tenant_id,
            )
            .first()
        )
        conflito = verificar_compatibilidade_conta_ofx(conta_alvo, metadados)
        lista_novas, duplicadas = calcular_duplicadas_ofx(db, tenant_id, conta_alvo_id, transacoes)
        novas = len(lista_novas)

    tot_in = sum((float(t["valor"]) for t in transacoes if t["tipo"] == "entrada"), 0.0)
    tot_out = sum((float(t["valor"]) for t in transacoes if t["tipo"] == "saida"), 0.0)
    return {
        "metadados": metadados,
        "conta_sugerida": (
            {"id": str(conta_detectada.id), "nome": conta_detectada.nome}
            if conta_detectada
            else None
        ),
        "total_transacoes": len(transacoes),
        "novas": novas,
        "duplicadas": duplicadas,
        "total_entradas": round(tot_in, 2),
        "total_saidas": round(tot_out, 2),
        "conflito_conta": conflito,
    }


def importar_ofx_para_conta(
    db: Session,
    tenant_id: UUID,
    conta_bancaria_id: UUID,
    conteudo_bytes: bytes,
    criado_por: str,
    plano_conta_id: Optional[UUID] = None,
) -> int:
    """Importa transações OFX para `financeiro_movimentacoes` e retorna total importado."""
    res = importar_ofx_detalhado(
        db=db,
        tenant_id=tenant_id,
        conta_bancaria_id=conta_bancaria_id,
        conteudo_bytes=conteudo_bytes,
        criado_por=criado_por,
        plano_conta_id=plano_conta_id,
    )
    return res["importadas"]
