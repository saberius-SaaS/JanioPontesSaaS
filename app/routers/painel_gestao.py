from fastapi import APIRouter, Request, Depends, HTTPException, Query
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from typing import Optional
from datetime import date
from collections import defaultdict

from app import models
from app.database import get_db
from app.api.deps import require_login

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")

@router.get("/painel-gestao", response_class=HTMLResponse)
async def painel_gestao_view(
    request: Request, 
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login)
):
    if current_user.nivel not in ['ADMIN', 'MASTER']:
        raise HTTPException(status_code=403, detail="Acesso negado")
    
    # Buscar periodos disponíveis
    periodos_db = db.query(models.Tarefa.mes_ano).filter(
        models.Tarefa.tenant_id == current_user.tenant_id
    ).distinct().all()
    periodos = sorted([p[0] for p in periodos_db if p[0]], reverse=True)
    
    mes_atual = date.today().strftime('%m/%Y')
    
    return templates.TemplateResponse(request, "painel_gestao.html", {
        "request": request,
        "user": current_user,
        "periodos": periodos,
        "mes_atual": mes_atual,
        "page_title": "Painel de Acompanhamento de Trabalhos"
    })

from sqlalchemy import extract
from app.services.painel_telemetria_service import obter_telemetria_recursos

@router.get("/painel-gestao/telemetria")
async def telemetria_painel_view(
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login)
):
    if current_user.nivel not in ['ADMIN', 'MASTER']:
        raise HTTPException(status_code=403, detail="Acesso negado")
    return await obter_telemetria_recursos(db, current_user)

@router.get("/painel-gestao/dados")
async def obter_dados_painel(
    visao: str = Query("cliente", description="cliente | tarefa | periodo | responsavel | vence_hoje"),
    mes_ano: Optional[str] = Query(None, description="Filtro de competencia"),
    tipo_filtro: str = Query("mes_ano", description="mes_ano | vencimento"),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login)
):
    if current_user.nivel not in ['ADMIN', 'MASTER']:
        raise HTTPException(status_code=403, detail="Acesso negado")

    hoje = date.today()
    
    # Query Tarefas
    q_tarefas = db.query(models.Tarefa).filter(models.Tarefa.tenant_id == current_user.tenant_id)
    if mes_ano and mes_ano != "todos":
        if tipo_filtro == "vencimento":
            try:
                mes, ano = mes_ano.split('/')
                q_tarefas = q_tarefas.filter(
                    extract('month', models.Tarefa.vencimento) == int(mes),
                    extract('year', models.Tarefa.vencimento) == int(ano)
                )
            except ValueError:
                pass
        else:
            q_tarefas = q_tarefas.filter(models.Tarefa.mes_ano == mes_ano)
    tarefas_ativas = q_tarefas.all()

    # Query Historico
    q_hist = db.query(models.HistoricoTarefa).filter(models.HistoricoTarefa.tenant_id == current_user.tenant_id)
    if mes_ano and mes_ano != "todos":
        if tipo_filtro == "vencimento":
            try:
                mes, ano = mes_ano.split('/')
                q_hist = q_hist.filter(
                    extract('month', models.HistoricoTarefa.vencimento) == int(mes),
                    extract('year', models.HistoricoTarefa.vencimento) == int(ano)
                )
            except ValueError:
                pass
        else:
            q_hist = q_hist.filter(models.HistoricoTarefa.mes_ano == mes_ano)
    tarefas_hist = q_hist.all()

    tarefas = tarefas_ativas + tarefas_hist

    # Pre-fetch protocolos para otimizar a query (evitar N+1)
    protocolos_ids = [t.protocolo for t in tarefas if t.protocolo]
    protocolos_db = {}
    if protocolos_ids:
        prots = db.query(models.Protocolo).filter(
            models.Protocolo.protocolo.in_(protocolos_ids),
            models.Protocolo.tenant_id == current_user.tenant_id
        ).all()
        for p in prots:
            protocolos_db[p.protocolo] = p

    # Pre-fetch equipes (por email E por nome, como em produtividade_diaria)
    q_equipes_email = db.query(models.Usuario.email, models.Equipe.nome).join(
        models.UsuarioEquipe, models.Usuario.id == models.UsuarioEquipe.usuario_id
    ).join(
        models.Equipe, models.UsuarioEquipe.equipe_id == models.Equipe.id
    ).filter(models.Equipe.tenant_id == current_user.tenant_id).all()

    q_equipes_nome = db.query(models.Usuario.nome, models.Equipe.nome).join(
        models.UsuarioEquipe, models.Usuario.id == models.UsuarioEquipe.usuario_id
    ).join(
        models.Equipe, models.UsuarioEquipe.equipe_id == models.Equipe.id
    ).filter(models.Equipe.tenant_id == current_user.tenant_id).all()

    mapa_equipes = {}
    nomes_equipes_validas = set()
    for email, equipe in q_equipes_email:
        if email:
            mapa_equipes[email.strip()] = equipe
    for nome_usuario, nome_equipe in q_equipes_nome:
        nomes_equipes_validas.add(nome_equipe)
        if nome_usuario:
            mapa_equipes[nome_usuario.strip()] = nome_equipe
            mapa_equipes[nome_usuario.split()[0].strip()] = nome_equipe

    resultados = []
    
    for t in tarefas:
        status_visual = "NO_PRAZO"
        dias_atraso = 0
        if t.status != "ENTREGUE":
            if t.vencimento_legal and t.vencimento_legal < hoje:
                status_visual = "ATRASADA_LEGAL"
                dias_atraso = (hoje - t.vencimento_legal).days
            elif t.vencimento and t.vencimento < hoje:
                status_visual = "ATRASADA_INTERNO"
                dias_atraso = (hoje - t.vencimento).days
        else:
            status_visual = "ENTREGUE"

        data_entrega = None
        data_leitura = None
        if t.protocolo and t.protocolo in protocolos_db:
            prot = protocolos_db[t.protocolo]
            data_entrega = prot.data.strftime('%d/%m/%Y %H:%M') if prot.data else None
            data_leitura = prot.conf_recto.strftime('%d/%m/%Y %H:%M') if prot.conf_recto else None

        equipe_nome = "Sem Equipe"
        if t.responsavel:
            resp_nome = t.responsavel.split(',')[0].strip()
            if resp_nome in nomes_equipes_validas:
                equipe_nome = resp_nome
            else:
                equipe_nome = mapa_equipes.get(resp_nome, mapa_equipes.get(resp_nome.split()[0], "Sem Equipe"))

        resultados.append({
            "id": str(t.id),
            "cliente": t.cliente,
            "obrigacao": t.obrigacao,
            "mes_ano": t.mes_ano,
            "responsavel": t.responsavel or "Não atribuído",
            "equipe": equipe_nome,
            "vencimento_interno": t.vencimento.strftime('%d/%m/%Y') if t.vencimento else "-",
            "vencimento_legal": t.vencimento_legal.strftime('%d/%m/%Y') if t.vencimento_legal else "-",
            "data_entrega": data_entrega or "-",
            "data_leitura": data_leitura or "-",
            "status_visual": status_visual,
            "status_real": t.status,
            "protocolo": t.protocolo or "-",
            "dias_atraso": dias_atraso
        })

    # Resumo global
    total = len(resultados)
    entregues = sum(1 for r in resultados if r["status_visual"] == "ENTREGUE")
    no_prazo = sum(1 for r in resultados if r["status_visual"] == "NO_PRAZO")
    atraso_interno = sum(1 for r in resultados if r["status_visual"] == "ATRASADA_INTERNO")
    atraso_legal = sum(1 for r in resultados if r["status_visual"] == "ATRASADA_LEGAL")

    resumo = {
        "total": total,
        "entregues": entregues,
        "no_prazo": no_prazo,
        "atraso_interno": atraso_interno,
        "atraso_legal": atraso_legal,
        "percentual_conclusao": round(entregues / total * 100, 1) if total > 0 else 0
    }

    # Top 5 clientes com mais atrasos
    atrasos_por_cliente = defaultdict(int)
    for r in resultados:
        if r["status_visual"] in ("ATRASADA_INTERNO", "ATRASADA_LEGAL"):
            atrasos_por_cliente[r["cliente"]] += 1
    top_atrasos = sorted(atrasos_por_cliente.items(), key=lambda x: x[1], reverse=True)[:5]
    top_atrasos = [{"nome": n, "qtd": q} for n, q in top_atrasos]

    # Agrupar com sub-resumo
    agrupado = {}
    hoje_str = hoje.strftime('%d/%m/%Y')
    for r in resultados:
        if visao == "atrasos" and "ATRASADA" not in r["status_visual"]:
            continue
        if visao == "diario" and r["status_visual"] != "ENTREGUE":
            continue
        if visao == "vence_hoje" and (r["vencimento_interno"] != hoje_str and r["vencimento_legal"] != hoje_str):
            continue

        chave = "Outros"
        if visao == "cliente":
            chave = r["cliente"]
        elif visao == "tarefa":
            chave = r["obrigacao"]
        elif visao == "periodo":
            chave = r["mes_ano"]
        elif visao == "responsavel":
            chave = r["equipe"]
        elif visao == "vence_hoje":
            chave = r["equipe"]
        elif visao == "atrasos":
            chave = "Atraso Legal" if r["status_visual"] == "ATRASADA_LEGAL" else "Atraso Interno"
        elif visao == "diario":
            chave = "Produtividade"

        if chave not in agrupado:
            agrupado[chave] = []
        agrupado[chave].append(r)

    agrupado_enriquecido = {}
    for chave in sorted(agrupado.keys()):
        itens = agrupado[chave]
        grp_total = len(itens)
        grp_entregues = sum(1 for i in itens if i["status_visual"] == "ENTREGUE")
        grp_atrasos = sum(1 for i in itens if "ATRASADA" in i["status_visual"])
        agrupado_enriquecido[chave] = {
            "itens": itens,
            "total": grp_total,
            "entregues": grp_entregues,
            "percentual": round(grp_entregues / grp_total * 100) if grp_total > 0 else 0,
            "atrasos": grp_atrasos
        }

    return {
        "dados": agrupado_enriquecido,
        "visao": visao,
        "resumo": resumo,
        "top_atrasos": top_atrasos
    }


@router.get("/painel-gestao/produtividade-diaria")
async def produtividade_diaria(
    mes_ano: Optional[str] = Query(None, description="MM/YYYY"),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login)
):
    if current_user.nivel not in ['ADMIN', 'MASTER']:
        raise HTTPException(status_code=403, detail="Acesso negado")

    if not mes_ano:
        mes_ano = date.today().strftime('%m/%Y')

    try:
        mes, ano = mes_ano.split('/')
        mes, ano = int(mes), int(ano)
    except ValueError:
        raise HTTPException(status_code=400, detail="Formato inválido. Use MM/YYYY")

    protocolos = db.query(models.Protocolo).filter(
        models.Protocolo.tenant_id == current_user.tenant_id,
        extract('month', models.Protocolo.data) == mes,
        extract('year', models.Protocolo.data) == ano,
        models.Protocolo.status_envio != "ERRO"
    ).order_by(models.Protocolo.data).all()

    q_equipes = db.query(models.Usuario.nome, models.Equipe.nome).join(
        models.UsuarioEquipe, models.Usuario.id == models.UsuarioEquipe.usuario_id
    ).join(
        models.Equipe, models.UsuarioEquipe.equipe_id == models.Equipe.id
    ).filter(models.Equipe.tenant_id == current_user.tenant_id).all()
    
    mapa_equipes = {}
    nomes_equipes_validas = set()
    for nome_usuario, nome_equipe in q_equipes:
        nomes_equipes_validas.add(nome_equipe)
        if nome_usuario:
            mapa_equipes[nome_usuario.strip()] = nome_equipe
            mapa_equipes[nome_usuario.split()[0].strip()] = nome_equipe

    # Pre-fetch responsaveis das tarefas/historico
    ids_tarefas = [p.id_tarefa for p in protocolos if p.id_tarefa]
    mapa_tarefas_resp = {}
    if ids_tarefas:
        tarefas = db.query(models.Tarefa.id_controle, models.Tarefa.responsavel).filter(
            models.Tarefa.tenant_id == current_user.tenant_id,
            models.Tarefa.id_controle.in_(ids_tarefas)
        ).all()
        hist = db.query(models.HistoricoTarefa.id_controle, models.HistoricoTarefa.responsavel).filter(
            models.HistoricoTarefa.tenant_id == current_user.tenant_id,
            models.HistoricoTarefa.id_controle.in_(ids_tarefas)
        ).all()
        for id_ctrl, resp in (tarefas + hist):
            mapa_tarefas_resp[id_ctrl] = resp

    matrix = {}
    for p in protocolos:
        if not p.data:
            continue
        data_str = p.data.strftime('%d/%m/%Y')
        hora = p.data.strftime('%H:%M')

        # Tentar pegar responsavel do Protocolo, senao da Tarefa
        resp_bruto = p.responsavel
        if not resp_bruto and p.id_tarefa:
            resp_bruto = mapa_tarefas_resp.get(p.id_tarefa)
            
        equipe = "Sem Equipe"
        resp_final = "Não atribuído"
        
        if resp_bruto:
            resp_nome = resp_bruto.split(',')[0].strip()
            resp_final = resp_bruto
            if resp_nome in nomes_equipes_validas:
                equipe = resp_nome
            else:
                equipe = mapa_equipes.get(resp_nome, mapa_equipes.get(resp_nome.split()[0], "Sem Equipe"))

        if equipe not in matrix:
            matrix[equipe] = {}
        if data_str not in matrix[equipe]:
            matrix[equipe][data_str] = []

        matrix[equipe][data_str].append({
            "cliente": p.cliente,
            "obrigacao": p.obrigacao or "-",
            "responsavel": resp_final,
            "data_entrega": f"{data_str} {hora}",
            "hora": hora,
            "protocolo": p.protocolo
        })

    totais_equipe = {eq: sum(len(t) for t in dias.values()) for eq, dias in matrix.items()}
    total_geral = sum(totais_equipe.values())

    return {
        "matrix": matrix,
        "totais_equipe": totais_equipe,
        "total_geral": total_geral,
        "mes_ano": mes_ano
    }
