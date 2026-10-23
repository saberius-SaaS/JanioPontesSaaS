import sys
from sqlalchemy import text
from app.database import SessionLocal
from app.models.cliente import Cliente
from app.models.reforma_tributaria import ClienteDossieReforma, SimulacaoReforma

db = SessionLocal()
try:
    db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
    c = db.query(Cliente).filter(Cliente.cliente.ilike("%Marcos%")).first()
    if c:
        print("CLIENTE:", c.id, c.cliente, c.cnpj, c.regime)
        d = db.query(ClienteDossieReforma).filter(ClienteDossieReforma.cliente_id == c.id).first()
        if d:
            print("DOSSIE:")
            for k, v in d.__dict__.items():
                if not k.startswith("_"):
                    print(f"  {k}: {v}")
        else:
            print("SEM DOSSIE")
        
        sims = db.query(SimulacaoReforma).filter(SimulacaoReforma.cliente_id == c.id).all()
        print(f"SIMULACOES: {len(sims)}")
        for s in sims:
            print("  Sim:", s.id, s.versao, s.regime_apurado, s.dados_entrada_snapshot, s.resultado_consolidado)
    else:
        print("CLIENTE NAO ENCONTRADO")
finally:
    db.close()
