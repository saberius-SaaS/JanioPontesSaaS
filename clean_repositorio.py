import sys
import os
from sqlalchemy import text

# Setup paths to allow import
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from app.database import SessionLocal
from app.models.documentos_societarios import DocumentoRepositorioLegal

def run():
    db = SessionLocal()
    try:
        # ATENÇÃO: Conectado ao BD de produção. Necessário bypass RLS
        db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
        
        # Obter todos os documentos ordenados por ID (ou data se existir, ID é UUID, mas não é ordenável por tempo perfeitamente. Vamos apenas usar tudo)
        docs = db.query(DocumentoRepositorioLegal).all()
        
        seen = set()
        to_delete = []
        for d in docs:
            # A chave única é tenant_id + cliente_id + nome_documento
            # Consideramos duplicação quando os três são idênticos
            key = (d.tenant_id, d.cliente_id, d.nome_documento.strip().lower())
            if key in seen:
                to_delete.append(d)
            else:
                seen.add(key)
                
        for d in to_delete:
            db.delete(d)
            
        db.commit()
        print(f"Registros duplicados removidos com sucesso: {len(to_delete)}")
    except Exception as e:
        print(f"Erro ao limpar banco: {e}")
    finally:
        db.close()

if __name__ == "__main__":
    run()
