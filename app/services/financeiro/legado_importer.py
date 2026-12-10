"""Importador seguro com modo Dry-Run (prévia) para dados financeiros de 2026 do sistema legado."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import unicodedata
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Dict, List, Optional
from uuid import UUID
from sqlalchemy.orm import Session

from app.core.timezone import agora_br
from app.models.financeiro import FinanceiroTitulo
from app.models.financeiro_gerencial import (
    FinanceiroContaBancaria,
    FinanceiroMovimentacao,
    FinanceiroPlanoConta,
)
from app.services.financeiro.legado_fornecedores_helper import (
    limpar_valor_legado,
    processar_fornecedores_legado,
)

_DATA_CORTE_PADRAO = date(2026, 1, 1)


def _norm(texto: str) -> str:
    s = unicodedata.normalize("NFKD", str(texto or "")).encode("ascii", "ignore").decode("ascii")
    return " ".join(s.lower().strip().replace("_", " ").split())


def _parse_data(valor: Optional[str]) -> Optional[date]:
    txt = limpar_valor_legado(valor).split(" ")[0]
    if not txt:
        return None
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(txt, fmt).date()
        except ValueError:
            continue
    return None


def _parse_decimal(valor) -> Optional[Decimal]:
    if valor is None or valor == "":
        return None
    if isinstance(valor, (int, float, Decimal)):
        return Decimal(str(valor))
    txt = str(valor).strip().replace("R$", "").replace(" ", "")
    if "," in txt and "." in txt:
        txt = txt.replace(".", "").replace(",", ".") if txt.rfind(",") > txt.rfind(".") else txt.replace(",", "")
    elif "," in txt:
        txt = txt.replace(",", ".")
    try:
        return Decimal(txt)
    except InvalidOperation:
        return None


def _ler_registros_legado(conteudo_bytes: bytes, filename: str) -> List[Dict]:
    nome = (filename or "").lower()
    for enc in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            texto = conteudo_bytes.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        texto = conteudo_bytes.decode("latin-1", errors="ignore")

    if nome.endswith(".json"):
        dados = json.loads(texto)
        if isinstance(dados, dict):
            dados = dados.get("registros") or dados.get("itens") or []
        return [dict(item) for item in dados if isinstance(item, dict)]

    linhas = [ln for ln in texto.splitlines() if ln.strip()]
    if len(linhas) < 2:
        return []
    delim = ";" if linhas[0].count(";") >= linhas[0].count(",") else ","
    reader = csv.DictReader(io.StringIO("\n".join(linhas)), delimiter=delim)
    return [{_norm(k): limpar_valor_legado(v) for k, v in row.items() if k} for row in reader]


def _mapas_tenant(db: Session, tenant_id: UUID) -> tuple[Dict[str, UUID], Dict[str, UUID]]:
    planos = (
        db.query(FinanceiroPlanoConta)
        .filter(FinanceiroPlanoConta.tenant_id == tenant_id, FinanceiroPlanoConta.aceita_lancamento.is_(True))
        .all()
    )
    mapa_planos: Dict[str, UUID] = {}
    for p in planos:
        if getattr(p, "codigo", None):
            mapa_planos[str(p.codigo).strip()] = p.id
        if getattr(p, "tradutor", None):
            mapa_planos[str(p.tradutor).strip()] = p.id

    contas = (
        db.query(FinanceiroContaBancaria)
        .filter(FinanceiroContaBancaria.tenant_id == tenant_id)
        .all()
    )
    mapa_contas: Dict[str, UUID] = {}
    for c in contas:
        if getattr(c, "nome", None):
            mapa_contas[_norm(c.nome)] = c.id
        if getattr(c, "conta", None):
            conta_norm = _norm(c.conta)
            mapa_contas[conta_norm] = c.id
            conta_clean = re.sub(r"[^a-z0-9]", "", conta_norm)
            if conta_clean:
                mapa_contas[conta_clean] = c.id
    return mapa_planos, mapa_contas


def _valor_entidade_row(r: Dict) -> str:
    for k in ("empresa", "empresa id", "empresa_id", "titular", "entidade", "cnpj empresa", "pf pj", "pf_pj"):
        val = r.get(k)
        if val is not None and str(val).strip():
            return str(val).strip()
    return ""


def importar_titulos_legado(
    db: Session,
    tenant_id: UUID,
    conteudo_bytes: bytes,
    filename: str,
    dry_run: bool = True,
    data_corte: date = _DATA_CORTE_PADRAO,
    empresa_filtro: Optional[str] = None,
    fornecedores_bytes: Optional[bytes] = None,
    fornecedores_filename: Optional[str] = None,
) -> Dict:
    """Importa títulos (Pagar/Receber >= 2026 ou em aberto) do legado com preview seguro (dry_run)."""
    registros = _ler_registros_legado(conteudo_bytes, filename)
    mapa_planos, mapa_contas = _mapas_tenant(db, tenant_id)
    mapa_forn_codigo: Dict[str, Dict] = {}
    res_forn = {"fornecedores_novos": 0, "fornecedores_existentes": 0}
    if fornecedores_bytes:
        reg_forn = _ler_registros_legado(fornecedores_bytes, fornecedores_filename or "fornecedores.csv")
        mapa_forn_codigo, res_forn = processar_fornecedores_legado(
            db=db,
            tenant_id=tenant_id,
            registros=reg_forn,
            mapa_planos=mapa_planos,
            dry_run=dry_run,
        )

    existentes = {
        (
            t.natureza,
            (t.fornecedor_nome or "").strip().lower(),
            t.data_vencimento,
            Decimal(str(t.valor or 0)).quantize(Decimal("0.01")),
            (t.numero_documento or "").strip(),
        )
        for t in db.query(FinanceiroTitulo)
        .filter(FinanceiroTitulo.tenant_id == tenant_id, FinanceiroTitulo.origem == "legado")
        .all()
        if getattr(t, "data_vencimento", None)
    }

    novos = 0
    duplicados = 0
    ignorados_corte = 0
    ignorados_empresa = 0
    sem_plano = 0
    empresas_detectadas: Dict[str, int] = {}
    amostra: List[Dict] = []
    filtro_norm = _norm(empresa_filtro) if empresa_filtro and empresa_filtro.strip() else ""

    for row in registros:
        r = {_norm(k): v for k, v in row.items()}
        ent_val = _valor_entidade_row(r)
        if ent_val:
            empresas_detectadas[ent_val] = empresas_detectadas.get(ent_val, 0) + 1
        if filtro_norm and _norm(ent_val) != filtro_norm:
            ignorados_empresa += 1
            continue
        dt_venc = _parse_data(r.get("data vencimento") or r.get("vencimento") or r.get("data_vencimento"))
        valor = _parse_decimal(r.get("valor"))
        if not dt_venc or valor is None or valor == Decimal("0"):
            continue

        status_raw = _norm(r.get("status") or r.get("situacao") or "aberto")
        status = "pago" if status_raw in ("p", "b", "l", "pago", "liquidado", "baixado", "quitado") else (
            "cancelado" if status_raw in ("c", "cancelado") else ("vencido" if dt_venc < agora_br().date() else "aberto")
        )
        if dt_venc < data_corte and status == "pago":
            ignorados_corte += 1
            continue

        nat_raw = _norm(r.get("natureza") or r.get("tipo") or "pagar")
        natureza = "receber" if nat_raw.startswith(("r", "c", "e")) else "pagar"
        cod_forn = limpar_valor_legado(r.get("codigo fornecedor") or r.get("codigo_fornecedor"))
        forn_info = mapa_forn_codigo.get(cod_forn) if cod_forn else None
        fornecedor_id = forn_info["id"] if forn_info else None
        parte = (
            forn_info["nome"]
            if forn_info
            else str(r.get("fornecedor") or r.get("fornecedor nome") or r.get("fornecedor_nome") or r.get("parte") or "Legado").strip()
        )
        num_doc = str(r.get("numero documento") or r.get("documento") or r.get("numero_documento") or "").strip()
        desc = str(r.get("descricao") or r.get("historico") or parte).strip()
        plano_cod = str(r.get("plano codigo") or r.get("plano_codigo") or r.get("conta contabil") or "").strip()
        plano_id = mapa_planos.get(plano_cod) or (forn_info.get("plano_conta_id") if forn_info else None)
        if (plano_cod or forn_info) and not plano_id:
            sem_plano += 1

        conta_nome = _norm(r.get("conta bancária") or r.get("conta bancaria") or r.get("conta_nome") or r.get("banco cobranca") or "")
        conta_id = mapa_contas.get(conta_nome) or mapa_contas.get(re.sub(r"[^a-z0-9]", "", conta_nome))
        valor_abs = abs(valor).quantize(Decimal("0.01"))
        chave = (natureza, parte.lower(), dt_venc, valor_abs, num_doc)
        if chave in existentes:
            duplicados += 1
            continue
        existentes.add(chave)

        dt_pag = _parse_data(r.get("data pagamento") or r.get("data_pagamento"))
        val_pago = _parse_decimal(r.get("valor pago") or r.get("valor_pago"))
        if len(amostra) < 5:
            amostra.append({
                "natureza": natureza,
                "parte": parte,
                "vencimento": dt_venc.isoformat(),
                "valor": float(valor_abs),
                "status": status,
                "plano_mapeado": bool(plano_id),
            })

        if not dry_run:
            db.add(
                FinanceiroTitulo(
                    tenant_id=tenant_id,
                    natureza=natureza,
                    origem="legado",
                    fornecedor_id=fornecedor_id,
                    fornecedor_nome=parte[:180],
                    plano_conta_id=plano_id,
                    conta_bancaria_id=conta_id,
                    numero_documento=num_doc[:64] or None,
                    descricao=desc[:500],
                    valor=valor_abs,
                    valor_pago=abs(val_pago) if val_pago is not None else (valor_abs if status == "pago" else None),
                    data_vencimento=dt_venc,
                    data_pagamento=dt_pag,
                    status=status,
                    atualizado_em=agora_br(),
                )
            )
        novos += 1

    if not dry_run and novos > 0:
        db.commit()

    return {
        "dry_run": dry_run,
        "total_lidos": len(registros),
        "novos": novos,
        "duplicados": duplicados,
        "ignorados_corte": ignorados_corte,
        "ignorados_outra_empresa": ignorados_empresa,
        "empresas_detectadas": empresas_detectadas,
        "sem_plano_mapeado": sem_plano,
        "amostra": amostra,
        **res_forn,
    }


def importar_movimentacoes_legado(
    db: Session,
    tenant_id: UUID,
    conta_bancaria_id: UUID,
    conteudo_bytes: bytes,
    filename: str,
    criado_por: str,
    dry_run: bool = True,
    data_corte: date = _DATA_CORTE_PADRAO,
    empresa_filtro: Optional[str] = None,
) -> Dict:
    """Importa movimentações históricas (>= 2026) do legado para uma conta com preview (dry_run)."""
    registros = _ler_registros_legado(conteudo_bytes, filename)
    mapa_planos, _ = _mapas_tenant(db, tenant_id)
    existentes = {
        str(r[0])
        for r in db.query(FinanceiroMovimentacao.identificador_externo)
        .filter(
            FinanceiroMovimentacao.tenant_id == tenant_id,
            FinanceiroMovimentacao.conta_bancaria_id == conta_bancaria_id,
            FinanceiroMovimentacao.identificador_externo.isnot(None),
        )
        .all()
        if r and isinstance(r[0], str)
    }

    novos = 0
    duplicados = 0
    ignorados_corte = 0
    ignorados_empresa = 0
    sem_plano = 0
    empresas_detectadas: Dict[str, int] = {}
    amostra: List[Dict] = []
    filtro_norm = _norm(empresa_filtro) if empresa_filtro and empresa_filtro.strip() else ""

    for idx, row in enumerate(registros):
        r = {_norm(k): v for k, v in row.items()}
        ent_val = _valor_entidade_row(r)
        if ent_val:
            empresas_detectadas[ent_val] = empresas_detectadas.get(ent_val, 0) + 1
        if filtro_norm and _norm(ent_val) != filtro_norm:
            ignorados_empresa += 1
            continue
        dt_mov = _parse_data(r.get("data") or r.get("data movimento") or r.get("data_competencia"))
        valor = _parse_decimal(r.get("valor"))
        if not dt_mov or valor is None or valor == Decimal("0"):
            continue
        if dt_mov < data_corte:
            ignorados_corte += 1
            continue

        tp_raw = _norm(r.get("tipo") or "")
        tipo_mov = "saida" if (valor < 0 or tp_raw.startswith(("s", "d"))) else "entrada"
        valor_abs = abs(valor).quantize(Decimal("0.01"))
        desc = str(r.get("descricao") or r.get("historico") or "Movimentação legado").strip()[:500]
        ext_raw = str(r.get("id externo") or r.get("id") or "").strip()
        if ext_raw:
            ext_id = f"legado:{ext_raw[:100]}"
        else:
            raw_sig = f"{dt_mov.isoformat()}|{tipo_mov}|{valor_abs}|{desc[:150]}|{idx}"
            ext_id = f"legado:{hashlib.sha256(raw_sig.encode('utf-8')).hexdigest()[:32]}"

        if ext_id in existentes:
            duplicados += 1
            continue
        existentes.add(ext_id)

        plano_cod = str(r.get("plano codigo") or r.get("plano_codigo") or "").strip()
        plano_id = mapa_planos.get(plano_cod)
        if not plano_id:
            sem_plano += 1

        if len(amostra) < 5:
            amostra.append({
                "data": dt_mov.isoformat(),
                "tipo": tipo_mov,
                "valor": float(valor_abs),
                "descricao": desc[:80],
                "plano_mapeado": bool(plano_id),
            })

        if not dry_run:
            db.add(
                FinanceiroMovimentacao(
                    tenant_id=tenant_id,
                    conta_bancaria_id=conta_bancaria_id,
                    plano_conta_id=plano_id,
                    origem="legado",
                    tipo=tipo_mov,
                    valor=valor_abs,
                    data_competencia=dt_mov,
                    data_caixa=dt_mov,
                    descricao=desc,
                    identificador_externo=ext_id,
                    afeta_resultado=True,
                    conciliado=False,
                    criado_por=criado_por,
                    criado_em=agora_br(),
                )
            )
        novos += 1

    if not dry_run and novos > 0:
        db.commit()

    return {
        "dry_run": dry_run,
        "total_lidos": len(registros),
        "novos": novos,
        "duplicados": duplicados,
        "ignorados_corte": ignorados_corte,
        "ignorados_outra_empresa": ignorados_empresa,
        "empresas_detectadas": empresas_detectadas,
        "sem_plano_mapeado": sem_plano,
        "amostra": amostra,
    }
