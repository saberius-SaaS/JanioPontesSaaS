from fastapi import APIRouter, Depends, Request, Form, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from sqlalchemy.orm import Session
from datetime import datetime
from app.core.timezone import agora_br

from app.database import get_db
from app.api.deps import require_login
from app.models import Usuario, Cliente, BalanceteAnalise
from app.core import ia_service
# Supondo que email_service tenha um método de enviar_email
# from app.core import email_service 

router = APIRouter()

@router.get("/balancetes", response_class=HTMLResponse)
async def list_balancetes(request: Request, db: Session = Depends(get_db), current_user: Usuario = Depends(require_login)):
    if current_user.nivel not in ['ADMIN', 'MASTER']:
        return RedirectResponse(url="/", status_code=303)
        
    clientes = db.query(Cliente).filter(Cliente.tenant_id == current_user.tenant_id, Cliente.status == 'ATIVO').order_by(Cliente.cliente).all()
    from sqlalchemy import func
    balancetes = db.query(BalanceteAnalise).filter(
        BalanceteAnalise.tenant_id == current_user.tenant_id
    ).order_by(
        func.substr(BalanceteAnalise.mes_ano, 4, 4).desc(),
        func.substr(BalanceteAnalise.mes_ano, 1, 2).desc()
    ).all()
    
    # Supondo que templates seja importado, mas como estamos no router precisamos do jinja2 ou passar para o main.
    # Assumindo que request.app.state.templates ou similar está configurado ou importamos localmente.
    from fastapi.templating import Jinja2Templates
    templates = Jinja2Templates(directory="app/templates")
    
    return templates.TemplateResponse(request=request, name="balancete.html", context={
        "request": request,
        "user": current_user,
        "clientes": clientes,
        "balancetes": balancetes
    })

@router.post("/balancetes")
async def create_balancete(
    request: Request,
    cliente: str = Form(...),
    mes_ano: str = Form(...),
    receita_bruta: float = Form(0),
    deducoes_impostos: float = Form(0),
    cmv: float = Form(0),
    despesas_operacionais: float = Form(0),
    despesas_pessoal: float = Form(0),
    depreciacao_amortizacao: float = Form(0),
    resultado_financeiro: float = Form(0),
    lucro_liquido: float = Form(0),
    ativo_circulante: float = Form(0),
    ativo_nao_circulante: float = Form(0),
    passivo_circulante: float = Form(0),
    passivo_nao_circulante: float = Form(0),
    patrimonio_liquido: float = Form(0),
    saldo_caixa: float = Form(0),
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login)
):
    if current_user.nivel not in ['ADMIN', 'MASTER']:
        raise HTTPException(status_code=403, detail="Acesso negado")
        
    # Obter id do cliente pelo nome
    c_obj = db.query(Cliente).filter(
        Cliente.cliente == cliente,
        Cliente.tenant_id == current_user.tenant_id
    ).first()
    if not c_obj:
        raise HTTPException(status_code=404, detail="Cliente não encontrado.")
    cliente_id = c_obj.id

    # Calculos automáticos
    receita_liquida = receita_bruta - deducoes_impostos
    ebitda = lucro_liquido + resultado_financeiro + depreciacao_amortizacao + deducoes_impostos
    margem_ebitda = (ebitda / receita_liquida) if receita_liquida > 0 else 0
    liquidez_corrente = (ativo_circulante / passivo_circulante) if passivo_circulante > 0 else 0
    
    # Verifica duplicidade
    existente = db.query(BalanceteAnalise).filter(
        BalanceteAnalise.tenant_id == current_user.tenant_id,
        BalanceteAnalise.cliente_id == cliente_id,
        BalanceteAnalise.mes_ano == mes_ano
    ).first()
    
    if existente:
        raise HTTPException(status_code=400, detail="Já existe um balancete para este cliente e período.")

    novo_balancete = BalanceteAnalise(
        tenant_id=current_user.tenant_id,
        cliente_id=cliente_id,
        mes_ano=mes_ano,
        receita_bruta=receita_bruta,
        deducoes_impostos=deducoes_impostos,
        cmv=cmv,
        despesas_operacionais=despesas_operacionais,
        despesas_pessoal=despesas_pessoal,
        depreciacao_amortizacao=depreciacao_amortizacao,
        resultado_financeiro=resultado_financeiro,
        lucro_liquido=lucro_liquido,
        ativo_circulante=ativo_circulante,
        ativo_nao_circulante=ativo_nao_circulante,
        passivo_circulante=passivo_circulante,
        passivo_nao_circulante=passivo_nao_circulante,
        patrimonio_liquido=patrimonio_liquido,
        saldo_caixa=saldo_caixa,
        ebitda=ebitda,
        margem_ebitda=margem_ebitda,
        liquidez_corrente=liquidez_corrente,
        disponibilizado_cliente=False
    )
    
    db.add(novo_balancete)
    db.commit()
    
    return RedirectResponse(url="/balancetes", status_code=303)

@router.post("/balancetes/{id}/disponibilizar")
async def disponibilizar_balancete(request: Request, id: str, db: Session = Depends(get_db), current_user: Usuario = Depends(require_login)):
    if current_user.nivel not in ['ADMIN', 'MASTER']:
        raise HTTPException(status_code=403, detail="Acesso negado")
        
    balancete = db.query(BalanceteAnalise).filter(
        BalanceteAnalise.id == id,
        BalanceteAnalise.tenant_id == current_user.tenant_id
    ).first()
    
    if not balancete:
        raise HTTPException(status_code=404, detail="Balancete não encontrado")
        
    # Extrair dados COMPLETOS para a IA (Econômico, Financeiro e Operacional)
    def extract_full_data(b_obj):
        return {
            "mes_ano": b_obj.mes_ano,
            "Operacional": {
                "Faturamento Bruto": float(b_obj.receita_bruta),
                "Deducoes/Impostos": float(b_obj.deducoes_impostos),
                "Custos (CMV/CPV)": float(b_obj.cmv),
                "Despesas Operacionais": float(b_obj.despesas_operacionais),
                "Despesas de Pessoal": float(b_obj.despesas_pessoal),
            },
            "Economico": {
                "Resultado Financeiro": float(b_obj.resultado_financeiro),
                "EBITDA": float(b_obj.ebitda) if b_obj.ebitda else 0.0,
                "Margem EBITDA": float(b_obj.margem_ebitda) if b_obj.margem_ebitda else 0.0,
                "Lucro Liquido": float(b_obj.lucro_liquido)
            },
            "Financeiro": {
                "Saldo em Caixa": float(b_obj.saldo_caixa),
                "Ativo Circulante": float(b_obj.ativo_circulante),
                "Passivo Circulante": float(b_obj.passivo_circulante),
                "Patrimonio Liquido": float(b_obj.patrimonio_liquido),
                "Liquidez Corrente": float(b_obj.liquidez_corrente) if b_obj.liquidez_corrente else 0.0
            }
        }
        
    dados = extract_full_data(balancete)
    
    # Buscar todos os balancetes do cliente para montar o histórico e fazer validação em cascata
    from sqlalchemy import func
    todos_balancetes = db.query(BalanceteAnalise).filter(
        BalanceteAnalise.cliente_id == balancete.cliente_id,
        BalanceteAnalise.tenant_id == current_user.tenant_id
    ).order_by(
        func.substr(BalanceteAnalise.mes_ano, 4, 4).asc(),
        func.substr(BalanceteAnalise.mes_ano, 1, 2).asc()
    ).all()
    
    def get_sort_key(ma):
        try:
            m, y = ma.split('/')
            return int(y) * 100 + int(m)
        except:
            return 0
            
    current_key = get_sort_key(balancete.mes_ano)
    historico = []
    
    for b in todos_balancetes:
        b_key = get_sort_key(b.mes_ano)
        
        # Para meses anteriores ao atual
        if b_key < current_key:
            historico.append(extract_full_data(b))
            
            # Validação em cascata: aprova os rascunhos antigos automaticamente
            if not b.disponibilizado_cliente:
                b.disponibilizado_cliente = True
                b.disponibilizado_em = agora_br()
                if not b.resumo_ia:
                    b.resumo_ia = "<p>Dados validados em lote.</p>"
    
    resumo_ia = await ia_service.gerar_resumo_executivo(dados, historico)
    
    balancete.resumo_ia = resumo_ia
    balancete.disponibilizado_cliente = True
    balancete.disponibilizado_em = agora_br()
    
    # Enviar e-mail para o cliente (Acesso Sensível)
    cliente_obj = db.query(Cliente).filter(Cliente.id == balancete.cliente_id).first()
    email_enviado = False
    
    if cliente_obj and cliente_obj.email_acesso_sensivel:
        from jinja2 import Environment, FileSystemLoader
        from app.core.email_service import email_service
        
        env = Environment(loader=FileSystemLoader("app/templates/emails"))
        template = env.get_template("analise_balancete.html")
        
        # Formata os números para o e-mail
        def fmt_br(val):
            return f"{val:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
            
        margem_pct = (balancete.margem_ebitda * 100) if balancete.margem_ebitda else 0
        
        html_content = template.render(
            mes_ano=balancete.mes_ano,
            receita=fmt_br(float(balancete.receita_bruta)),
            lucro=fmt_br(float(balancete.lucro_liquido)),
            margem=f"{margem_pct:.2f}".replace(".", ","),
            resumo_ia=resumo_ia,
            link_portal="https://app.janiopontes.com.br/portal/analise-financeira"
        )
        
        emails = [e.strip() for e in cliente_obj.email_acesso_sensivel.split(",") if e.strip()]
        for email_dest in emails:
            try:
                await email_service.enviar_email(
                    para=email_dest,
                    assunto=f"Sua Análise Financeira Premium ({balancete.mes_ano})",
                    corpo_html=html_content
                )
                email_enviado = True
            except Exception as e:
                import logging
                logging.error(f"Erro ao enviar email de análise contábil para {email_dest}: {e}")
                
    db.commit()
    
    msg = "Disponibilizado com sucesso!"
    if email_enviado:
        msg = "Disponibilizado com sucesso e notificado por e-mail!"
    elif cliente_obj and not cliente_obj.email_acesso_sensivel:
        msg = "Disponibilizado, mas o cliente NÃO possui e-mail de acesso sensível cadastrado."
        
    return JSONResponse(content={"success": True, "message": msg})

@router.get("/balancetes/{id}/json")
async def get_balancete_json(id: str, db: Session = Depends(get_db), current_user: Usuario = Depends(require_login)):
    if current_user.nivel not in ['ADMIN', 'MASTER']:
        raise HTTPException(status_code=403, detail="Acesso negado")
    
    b = db.query(BalanceteAnalise).filter(
        BalanceteAnalise.id == id,
        BalanceteAnalise.tenant_id == current_user.tenant_id
    ).first()
    
    if not b:
        raise HTTPException(status_code=404, detail="Balancete não encontrado")
    
    return JSONResponse(content={
        "id": str(b.id), "cliente": b.cliente, "mes_ano": b.mes_ano,
        "receita_bruta": float(b.receita_bruta), "deducoes_impostos": float(b.deducoes_impostos),
        "cmv": float(b.cmv), "despesas_operacionais": float(b.despesas_operacionais),
        "despesas_pessoal": float(b.despesas_pessoal), "depreciacao_amortizacao": float(b.depreciacao_amortizacao),
        "resultado_financeiro": float(b.resultado_financeiro), "lucro_liquido": float(b.lucro_liquido),
        "ativo_circulante": float(b.ativo_circulante), "ativo_nao_circulante": float(b.ativo_nao_circulante),
        "passivo_circulante": float(b.passivo_circulante), "passivo_nao_circulante": float(b.passivo_nao_circulante),
        "patrimonio_liquido": float(b.patrimonio_liquido), "saldo_caixa": float(b.saldo_caixa)
    })

@router.post("/balancetes/{id}/editar")
async def editar_balancete(
    id: str,
    receita_bruta: float = Form(0), deducoes_impostos: float = Form(0),
    cmv: float = Form(0), despesas_operacionais: float = Form(0),
    despesas_pessoal: float = Form(0), depreciacao_amortizacao: float = Form(0),
    resultado_financeiro: float = Form(0), lucro_liquido: float = Form(0),
    ativo_circulante: float = Form(0), ativo_nao_circulante: float = Form(0),
    passivo_circulante: float = Form(0), passivo_nao_circulante: float = Form(0),
    patrimonio_liquido: float = Form(0), saldo_caixa: float = Form(0),
    db: Session = Depends(get_db), current_user: Usuario = Depends(require_login)
):
    if current_user.nivel not in ['ADMIN', 'MASTER']:
        raise HTTPException(status_code=403, detail="Acesso negado")
    
    b = db.query(BalanceteAnalise).filter(
        BalanceteAnalise.id == id,
        BalanceteAnalise.tenant_id == current_user.tenant_id
    ).first()
    
    if not b:
        raise HTTPException(status_code=404, detail="Balancete não encontrado")
    
    b.receita_bruta = receita_bruta
    b.deducoes_impostos = deducoes_impostos
    b.cmv = cmv
    b.despesas_operacionais = despesas_operacionais
    b.despesas_pessoal = despesas_pessoal
    b.depreciacao_amortizacao = depreciacao_amortizacao
    b.resultado_financeiro = resultado_financeiro
    b.lucro_liquido = lucro_liquido
    b.ativo_circulante = ativo_circulante
    b.ativo_nao_circulante = ativo_nao_circulante
    b.passivo_circulante = passivo_circulante
    b.passivo_nao_circulante = passivo_nao_circulante
    b.patrimonio_liquido = patrimonio_liquido
    b.saldo_caixa = saldo_caixa
    
    receita_liquida = receita_bruta - deducoes_impostos
    b.ebitda = lucro_liquido + resultado_financeiro + depreciacao_amortizacao + deducoes_impostos
    b.margem_ebitda = (b.ebitda / receita_liquida) if receita_liquida > 0 else 0
    b.liquidez_corrente = (ativo_circulante / passivo_circulante) if passivo_circulante > 0 else 0
    
    db.commit()
    return RedirectResponse(url="/balancetes", status_code=303)

@router.get("/balancetes/preview/{cliente_id}", response_class=HTMLResponse)
async def preview_analise_financeira(
    request: Request,
    cliente_id: str,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login)
):
    if current_user.nivel not in ['ADMIN', 'MASTER']:
        raise HTTPException(status_code=403, detail="Acesso negado")
    
    from uuid import UUID
    try:
        c_uuid = UUID(cliente_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="ID de cliente inválido")
        
    cliente_obj = db.query(Cliente).filter(Cliente.id == c_uuid).first()
    if not cliente_obj:
        raise HTTPException(status_code=404, detail="Cliente não encontrado")
    cliente_nome = cliente_obj.cliente
    
    from sqlalchemy import func
    balancetes = db.query(BalanceteAnalise).filter(
        BalanceteAnalise.cliente_id == c_uuid,
        BalanceteAnalise.tenant_id == current_user.tenant_id
    ).order_by(
        func.substr(BalanceteAnalise.mes_ano, 4, 4).asc(),
        func.substr(BalanceteAnalise.mes_ano, 1, 2).asc()
    ).all()

    from fastapi.templating import Jinja2Templates
    templates = Jinja2Templates(directory="app/templates")

    if not balancetes:
        return templates.TemplateResponse(request, "portal/analise_financeira.html", {
            "request": request,
            "cliente": cliente_nome,
            "dados": [],
            "ultimo": None,
            "resumo_ia": "<p>Nenhuma análise contábil cadastrada ainda.</p>",
            "preview_mode": True
        })

    ultimo = balancetes[-1]
    resumo_ia = ultimo.resumo_ia if ultimo.resumo_ia else "<p>Aguardando disponibilização/análise da IA.</p>"
    labels = [b.mes_ano for b in balancetes]

    dados_financeiro = {
        "labels": labels,
        "caixa": [float(b.saldo_caixa) for b in balancetes],
        "ativo_circ": [float(b.ativo_circulante) for b in balancetes],
        "passivo_circ": [float(b.passivo_circulante) for b in balancetes],
        "patrimonio": [float(b.patrimonio_liquido) for b in balancetes],
        "liquidez": [float(b.liquidez_corrente) if b.liquidez_corrente else 0 for b in balancetes],
        "ccl": [float(b.ativo_circulante) - float(b.passivo_circulante) for b in balancetes],
        "liq_geral": [(float(b.ativo_circulante) + float(b.ativo_nao_circulante)) / (float(b.passivo_circulante) + float(b.passivo_nao_circulante)) if (float(b.passivo_circulante) + float(b.passivo_nao_circulante)) > 0 else 0 for b in balancetes],
        "endividamento": [(float(b.passivo_circulante) + float(b.passivo_nao_circulante)) / float(b.patrimonio_liquido) * 100 if float(b.patrimonio_liquido) > 0 else 0 for b in balancetes],
        "comp_endividamento": [float(b.passivo_circulante) / (float(b.passivo_circulante) + float(b.passivo_nao_circulante)) * 100 if (float(b.passivo_circulante) + float(b.passivo_nao_circulante)) > 0 else 0 for b in balancetes],
    }

    dados_economico = {
        "labels": labels,
        "receita": [float(b.receita_bruta) for b in balancetes],
        "ebitda": [float(b.ebitda) if b.ebitda else 0 for b in balancetes],
        "lucro": [float(b.lucro_liquido) for b in balancetes],
        "margem": [round(float(b.margem_ebitda) * 100, 2) if b.margem_ebitda else 0 for b in balancetes],
        "resultado_fin": [float(b.resultado_financeiro) for b in balancetes],
        "margem_liquida": [float(b.lucro_liquido) / float(b.receita_bruta) * 100 if float(b.receita_bruta) > 0 else 0 for b in balancetes],
        "roe": [float(b.lucro_liquido) / float(b.patrimonio_liquido) * 100 if float(b.patrimonio_liquido) > 0 else 0 for b in balancetes],
        "roa": [float(b.lucro_liquido) / (float(b.ativo_circulante) + float(b.ativo_nao_circulante)) * 100 if (float(b.ativo_circulante) + float(b.ativo_nao_circulante)) > 0 else 0 for b in balancetes],
    }

    dados_operacional = {
        "labels": labels,
        "receita": [float(b.receita_bruta) for b in balancetes],
        "impostos": [float(b.deducoes_impostos) for b in balancetes],
        "cmv": [float(b.cmv) for b in balancetes],
        "desp_oper": [float(b.despesas_operacionais) for b in balancetes],
        "desp_pessoal": [float(b.despesas_pessoal) for b in balancetes],
        "deprec": [float(b.depreciacao_amortizacao) for b in balancetes],
        "margem_contrib": [(float(b.receita_bruta) - float(b.deducoes_impostos) - float(b.cmv)) / float(b.receita_bruta) * 100 if float(b.receita_bruta) > 0 else 0 for b in balancetes],
        "peso_trib": [float(b.deducoes_impostos) / float(b.receita_bruta) * 100 if float(b.receita_bruta) > 0 else 0 for b in balancetes],
        "rep_pessoal": [float(b.despesas_pessoal) / float(b.receita_bruta) * 100 if float(b.receita_bruta) > 0 else 0 for b in balancetes],
        "runway": [float(b.saldo_caixa) / (float(b.despesas_operacionais) + float(b.despesas_pessoal)) if (float(b.despesas_operacionais) + float(b.despesas_pessoal)) > 0 else 0 for b in balancetes],
    }

    tabela = []
    for b in reversed(balancetes):
        rec = float(b.receita_bruta)
        desp_total = float(b.despesas_operacionais) + float(b.despesas_pessoal) + float(b.cmv) + float(b.deducoes_impostos)
        ativo_total = float(b.ativo_circulante) + float(b.ativo_nao_circulante)
        passivo_total = float(b.passivo_circulante) + float(b.passivo_nao_circulante)
        patrimonio = float(b.patrimonio_liquido)
        lucro = float(b.lucro_liquido)
        
        tabela.append({
            "mes_ano": b.mes_ano,
            "receita": rec,
            "cmv": float(b.cmv),
            "impostos": float(b.deducoes_impostos),
            "desp_oper": float(b.despesas_operacionais),
            "desp_pessoal": float(b.despesas_pessoal),
            "ebitda": float(b.ebitda) if b.ebitda else 0,
            "margem_ebitda": float(b.margem_ebitda) if b.margem_ebitda else 0,
            "lucro": lucro,
            "caixa": float(b.saldo_caixa),
            "ativo_circ": float(b.ativo_circulante),
            "passivo_circ": float(b.passivo_circulante),
            "patrimonio": patrimonio,
            "liquidez": float(b.liquidez_corrente) if b.liquidez_corrente else 0,
            "comprometimento": round((desp_total / rec * 100), 1) if rec else 0,
            "ccl": float(b.ativo_circulante) - float(b.passivo_circulante),
            "liq_geral": ativo_total / passivo_total if passivo_total > 0 else 0,
            "endividamento": (passivo_total / patrimonio * 100) if patrimonio > 0 else 0,
            "comp_endividamento": (float(b.passivo_circulante) / passivo_total * 100) if passivo_total > 0 else 0,
            "margem_liquida": (lucro / rec * 100) if rec > 0 else 0,
            "roe": (lucro / patrimonio * 100) if patrimonio > 0 else 0,
            "roa": (lucro / ativo_total * 100) if ativo_total > 0 else 0,
            "margem_contrib": ((rec - float(b.deducoes_impostos) - float(b.cmv)) / rec * 100) if rec > 0 else 0,
            "peso_trib": (float(b.deducoes_impostos) / rec * 100) if rec > 0 else 0,
            "rep_pessoal": (float(b.despesas_pessoal) / rec * 100) if rec > 0 else 0,
            "runway": float(b.saldo_caixa) / (float(b.despesas_operacionais) + float(b.despesas_pessoal)) if (float(b.despesas_operacionais) + float(b.despesas_pessoal)) > 0 else 0,
        })

    ult_rec = float(ultimo.receita_bruta)
    ult_desp = float(ultimo.despesas_operacionais) + float(ultimo.despesas_pessoal)
    kpis = {
        "mes_ano": ultimo.mes_ano,
        "receita": ult_rec,
        "ebitda": float(ultimo.ebitda) if ultimo.ebitda else 0,
        "lucro": float(ultimo.lucro_liquido),
        "margem": round(float(ultimo.margem_ebitda) * 100, 2) if ultimo.margem_ebitda else 0,
        "caixa": float(ultimo.saldo_caixa),
        "liquidez": float(ultimo.liquidez_corrente) if ultimo.liquidez_corrente else 0,
        "patrimonio": float(ultimo.patrimonio_liquido),
        "comprometimento": round((ult_desp / ult_rec * 100), 1) if ult_rec else 0,
    }

    return templates.TemplateResponse(request, "portal/analise_financeira.html", {
        "request": request,
        "cliente": cliente_nome,
        "kpis": kpis,
        "dados_financeiro": dados_financeiro,
        "dados_economico": dados_economico,
        "dados_operacional": dados_operacional,
        "tabela": tabela,
        "resumo_ia": resumo_ia,
        "preview_mode": True
    })
