import sys
import os

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.database import SessionLocal
from app.models import Usuario, ProcessoInterno, Cliente
from app.routers.processos_internos import templates, usuario_tem_acesso_processo
from sqlalchemy.orm import joinedload
from sqlalchemy import desc, text

def test_processos_render():
    db = SessionLocal()
    try:
        db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
        
        # Obter um usuário de teste
        user = db.query(Usuario).first()
        if not user:
            print("Nenhum usuario encontrado no banco para teste")
            return
            
        print(f"Testando renderizacao para o usuario: {user.nome} ({user.id})")
        
        # Query idêntica à do endpoint listar_processos_page
        query = (
            db.query(ProcessoInterno)
            .options(
                joinedload(ProcessoInterno.cliente),
                joinedload(ProcessoInterno.responsavel_atual),
                joinedload(ProcessoInterno.criado_por),
                joinedload(ProcessoInterno.atuacoes)
            )
            .filter(ProcessoInterno.tenant_id == user.tenant_id)
        )
        
        todos_processos = query.order_by(desc(ProcessoInterno.criado_em)).all()
        processos = [p for p in todos_processos if usuario_tem_acesso_processo(p, user)]
        
        clientes = db.query(Cliente).filter(Cliente.tenant_id == user.tenant_id).order_by(Cliente.cliente).all()
        usuarios = db.query(Usuario).filter(Usuario.tenant_id == user.tenant_id, Usuario.ativo == True).order_by(Usuario.nome).all()

        print(f"Total processos encontrados: {len(processos)}")
        print(f"Total clientes encontrados: {len(clientes)}")
        print(f"Total usuarios encontrados: {len(usuarios)}")
        
        # Testar renderização do Template Jinja2
        from fastapi import Request
        req = Request({"type": "http", "path": "/processos-internos", "headers": []})
        req.state.chatwoot_token = ""
        req.state.chatwoot_base_url = ""

        response = templates.TemplateResponse(
            request=req,
            name="processos_internos/index.html",
            context={
                "user": user,
                "processos": processos,
                "clientes": clientes,
                "usuarios": usuarios,
                "status_filter": "",
                "area_filter": "",
                "prioridade_filter": "",
                "visibilidade_filter": "",
                "busca": ""
            }
        )
        print("SUCESSO: Template renderizado sem erros!")
    except Exception as e:
        print(f"ERRO DE RENDERIZACAO / EXECUCAO: {e}")
        import traceback
        traceback.print_exc()
    finally:
        db.close()

if __name__ == "__main__":
    test_processos_render()
