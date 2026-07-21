from fastapi import APIRouter, Depends, Request, Form, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from sqlalchemy.orm import Session
from datetime import datetime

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
        
    # Calculos automáticos
    receita_liquida = receita_bruta - deducoes_impostos
    ebitda = lucro_liquido + resultado_financeiro + depreciacao_amortizacao + deducoes_impostos
    margem_ebitda = (ebitda / receita_liquida) if receita_liquida > 0 else 0
    liquidez_corrente = (ativo_circulante / passivo_circulante) if passivo_circulante > 0 else 0
    
    # Verifica duplicidade
    existente = db.query(BalanceteAnalise).filter(
        BalanceteAnalise.tenant_id == current_user.tenant_id,
        BalanceteAnalise.cliente == cliente,
        BalanceteAnalise.mes_ano == mes_ano
    ).first()
    
    if existente:
        raise HTTPException(status_code=400, detail="Já existe um balancete para este cliente e período.")

    novo_balancete = BalanceteAnalise(
        tenant_id=current_user.tenant_id,
        cliente=cliente,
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
        BalanceteAnalise.cliente == balancete.cliente,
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
                b.disponibilizado_em = datetime.now()
                if not b.resumo_ia:
                    b.resumo_ia = "<p>Dados validados em lote.</p>"
    
    resumo_ia = await ia_service.gerar_resumo_executivo(dados, historico)
    
    balancete.resumo_ia = resumo_ia
    balancete.disponibilizado_cliente = True
    balancete.disponibilizado_em = datetime.now()
    
    # Enviar e-mail para o cliente (Acesso Sensível)
    cliente_obj = db.query(Cliente).filter(Cliente.cliente == balancete.cliente).first()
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
