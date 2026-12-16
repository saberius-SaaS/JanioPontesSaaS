"""
Motor de Obrigações Dinâmicas por Fato Gerador e Evidência Read-Only (Marco 2).
"""
import hashlib
import os
from datetime import date
from typing import Any, Dict, List, Optional
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.timezone import hoje_br
from app.models.dominio import DominioApuracaoFiscal, DominioEmpresaVinculo
from app.models.obrigacao import Obrigacao
from app.models.tarefa import Tarefa

FATO_GERADOR_MAP = {
    "RETENCAO_SERVICO": ("EFD-REINF", "FISCAL", "ENVIAR"),
    "EVENTO_FOLHA": ("ESOCIAL", "PESSOAL", "ENVIAR"),
    "APURACAO_ICMS_ST": ("ICMS-ST", "FISCAL", "ENVIAR"),
    "APURACAO_DIFAL": ("DIFAL", "FISCAL", "ENVIAR"),
}


def gerar_id_controle_deterministico(codi_emp: int, fato_codigo: str, mes_ano: str) -> str:
    """Gera id_controle determinístico <= 50 chars para impedir duplicidade de tarefas."""
    raw = f"{codi_emp}:{fato_codigo}:{mes_ano}".encode("utf-8")
    digest = hashlib.sha1(raw).hexdigest()[:16]
    return f"DOM-{codi_emp}-{digest}"[:50]


def _resolver_obrigacao(db: Session, tenant_id: uuid.UUID, keyword: str, departamento: str) -> Obrigacao:
    obrigacoes = (
        db.execute(
            select(Obrigacao).where(Obrigacao.tenant_id == tenant_id, Obrigacao.status == "ATIVO")
        )
        .scalars()
        .all()
    )
    kw = keyword.upper()
    for ob in obrigacoes:
        if kw in (ob.nome or "").upper():
            return ob

    nova = Obrigacao(
        tenant_id=tenant_id,
        nome=keyword,
        departamento=departamento,
        status="ATIVO",
    )
    db.add(nova)
    db.flush()
    return nova


def processar_fatos_geradores(
    db: Session,
    *,
    tenant_id: uuid.UUID,
    mes_ano: str,
    eventos: List[Dict[str, Any]],
    vencimento_padrao: Optional[date] = None,
    dry_run: Optional[bool] = None,
) -> Dict[str, int]:
    """
    Injeta tarefas dinâmicas idempotentes a partir de fatos geradores reais do Domínio.
    Opera em Shadow Mode por padrão, exceto se DOMINIO_AUTONOMOUS_MUTATIONS='true'
    ou se a empresa estiver marcada com piloto_obrigacoes_ativo=True (Piloto Interno).
    """
    global_autonomo = os.getenv("DOMINIO_AUTONOMOUS_MUTATIONS", "false").strip().lower() == "true"
    shadow_global = (dry_run is True) or (dry_run is None and not global_autonomo)

    vinculos = (
        db.execute(select(DominioEmpresaVinculo).where(DominioEmpresaVinculo.tenant_id == tenant_id))
        .scalars()
        .all()
    )
    mapa_codi = {v.codi_emp: v for v in vinculos}

    criadas = 0
    simuladas = 0
    ja_existentes = 0
    ignoradas = 0
    vcto = vencimento_padrao or hoje_br()

    for ev in eventos:
        codi_emp = ev.get("codi_emp")
        fato = str(ev.get("fato_codigo", "")).upper()
        if not codi_emp or fato not in FATO_GERADOR_MAP:
            ignoradas += 1
            continue

        vinculo = mapa_codi.get(int(codi_emp))
        if not vinculo:
            ignoradas += 1
            continue

        ob_nome, depto, acao = FATO_GERADOR_MAP[fato]
        id_ctrl = gerar_id_controle_deterministico(int(codi_emp), fato, mes_ano)

        existe = db.execute(select(Tarefa).where(Tarefa.id_controle == id_ctrl)).scalars().first()
        if existe:
            ja_existentes += 1
            continue

        pode_criar_empresa = (dry_run is False) or (
            dry_run is None and (global_autonomo or bool(getattr(vinculo, "piloto_obrigacoes_ativo", False)))
        )
        if not pode_criar_empresa:
            simuladas += 1
            continue

        ob = _resolver_obrigacao(db, tenant_id, ob_nome, depto)
        tarefa = Tarefa(
            tenant_id=tenant_id,
            mes_ano=mes_ano,
            cliente_id=vinculo.cliente_id,
            obrigacao_id=ob.id,
            vencimento=vcto,
            vencimento_legal=vcto,
            departamento=depto,
            status="PENDENTE",
            acao=acao,
            id_controle=id_ctrl,
            nivel=3,
            notas_validacao=f"Gerada automaticamente por fato gerador Domínio ({fato}).",
        )
        db.add(tarefa)
        criadas += 1

    if criadas > 0:
        db.commit()
    return {
        "criadas": criadas,
        "simuladas": simuladas,
        "ja_existentes": ja_existentes,
        "ignoradas": ignoradas,
        "shadow_mode": shadow_global,
    }


def registrar_apuracoes_fiscais(
    db: Session,
    tenant_id: uuid.UUID,
    competencia: str,
    records: List[Dict[str, Any]],
) -> int:
    """Persiste saldos de Q05_APURACOES_GUIAS em dominio_apuracoes_fiscais de forma idempotente."""
    vinculos = (
        db.execute(select(DominioEmpresaVinculo).where(DominioEmpresaVinculo.tenant_id == tenant_id))
        .scalars()
        .all()
    )
    mapa_codi = {v.codi_emp: v for v in vinculos}
    gravados = 0

    for rec in records:
        codi_emp = rec.get("codi_emp")
        tributo = str(rec.get("tributo") or "").strip().upper()
        if not codi_emp or not tributo or int(codi_emp) not in mapa_codi:
            continue

        vinculo = mapa_codi[int(codi_emp)]
        existente = (
            db.execute(
                select(DominioApuracaoFiscal).where(
                    DominioApuracaoFiscal.tenant_id == tenant_id,
                    DominioApuracaoFiscal.codi_emp == int(codi_emp),
                    DominioApuracaoFiscal.competencia == competencia,
                    DominioApuracaoFiscal.tributo == tributo,
                )
            )
            .scalars()
            .first()
        )
        if existente:
            existente.valor_apurado = rec.get("valor_apurado") or 0
            existente.status_fechamento = rec.get("status_fechamento") or "APURADO"
        else:
            db.add(
                DominioApuracaoFiscal(
                    tenant_id=tenant_id,
                    cliente_id=vinculo.cliente_id,
                    codi_emp=int(codi_emp),
                    competencia=competencia,
                    tributo=tributo,
                    codigo_receita=rec.get("codigo_receita"),
                    valor_apurado=rec.get("valor_apurado") or 0,
                    status_fechamento=rec.get("status_fechamento") or "APURADO",
                )
            )
        gravados += 1
    return gravados


def verificar_evidencias_read_only(
    db: Session,
    tenant_id: uuid.UUID,
    mes_ano: str,
) -> List[Dict[str, Any]]:
    """Cruza apurações do Domínio com tarefas via Tripla Chave (somente indicador visual)."""
    apuracoes = (
        db.execute(
            select(DominioApuracaoFiscal).where(
                DominioApuracaoFiscal.tenant_id == tenant_id,
                DominioApuracaoFiscal.competencia == mes_ano,
            )
        )
        .scalars()
        .all()
    )
    tarefas = (
        db.execute(
            select(Tarefa).where(Tarefa.tenant_id == tenant_id, Tarefa.mes_ano == mes_ano)
        )
        .scalars()
        .all()
    )

    evidencias: List[Dict[str, Any]] = []
    for t in tarefas:
        ob_nome = (t.obrigacao or "").upper()
        match = next(
            (
                ap
                for ap in apuracoes
                if ap.cliente_id == t.cliente_id and ap.tributo.upper() in ob_nome
            ),
            None,
        )
        if match:
            evidencias.append(
                {
                    "tarefa_id": str(t.id),
                    "cliente_id": str(t.cliente_id),
                    "cliente": t.cliente,
                    "obrigacao_id": str(t.obrigacao_id),
                    "obrigacao": t.obrigacao,
                    "mes_ano": mes_ano,
                    "status_tarefa": t.status,
                    "tributo_dominio": match.tributo,
                    "valor_apurado": float(match.valor_apurado or 0),
                    "badge": "Apurado no Domínio",
                }
            )
    return evidencias


def executar_piloto_fatos_geradores(
    db: Session,
    *,
    tenant_id: uuid.UUID,
    mes_ano: str,
) -> Dict[str, Any]:
    """
    Detecta fatos geradores reais na competência para empresas em piloto interno
    (piloto_obrigacoes_ativo=True) e injeta tarefas idempotentes sem disparo ao cliente.
    """
    from app.models.dominio import DominioFiscalResumoTributario, DominioFolhaResumo

    vinculos_piloto = (
        db.execute(
            select(DominioEmpresaVinculo).where(
                DominioEmpresaVinculo.tenant_id == tenant_id,
                DominioEmpresaVinculo.piloto_obrigacoes_ativo.is_(True),
            )
        )
        .scalars()
        .all()
    )
    if not vinculos_piloto:
        return {"pilotos": 0, "eventos_detectados": 0, "criadas": 0, "simuladas": 0, "ja_existentes": 0}

    mapa_cliente = {v.cliente_id: v.codi_emp for v in vinculos_piloto}
    cliente_ids = list(mapa_cliente.keys())
    eventos: List[Dict[str, Any]] = []

    resumos_fiscais = (
        db.execute(
            select(DominioFiscalResumoTributario).where(
                DominioFiscalResumoTributario.tenant_id == tenant_id,
                DominioFiscalResumoTributario.competencia == mes_ano,
                DominioFiscalResumoTributario.cliente_id.in_(cliente_ids),
            )
        )
        .scalars()
        .all()
    )
    vistos_retencao = set()
    vistos_st = set()
    for rf in resumos_fiscais:
        codi = mapa_cliente.get(rf.cliente_id)
        if not codi:
            continue
        if (rf.retencoes or 0) > 0 and codi not in vistos_retencao:
            vistos_retencao.add(codi)
            eventos.append({"codi_emp": codi, "fato_codigo": "RETENCAO_SERVICO"})
        if (rf.valor_icms_st or 0) > 0 and codi not in vistos_st:
            vistos_st.add(codi)
            eventos.append({"codi_emp": codi, "fato_codigo": "APURACAO_ICMS_ST"})

    folhas = (
        db.execute(
            select(DominioFolhaResumo).where(
                DominioFolhaResumo.tenant_id == tenant_id,
                DominioFolhaResumo.competencia == mes_ano,
                DominioFolhaResumo.cliente_id.in_(cliente_ids),
            )
        )
        .scalars()
        .all()
    )
    for fl in folhas:
        codi = mapa_cliente.get(fl.cliente_id)
        if codi and ((fl.qtd_admissoes or 0) > 0 or (fl.qtd_rescisoes or 0) > 0 or (fl.qtd_ferias or 0) > 0):
            eventos.append({"codi_emp": codi, "fato_codigo": "EVENTO_FOLHA"})

    res = processar_fatos_geradores(db, tenant_id=tenant_id, mes_ano=mes_ano, eventos=eventos)
    res["pilotos"] = len(vinculos_piloto)
    res["eventos_detectados"] = len(eventos)
    return res
