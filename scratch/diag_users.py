"""Parte 3: Lista usuarios ativos."""
import sys, os, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from urllib.parse import quote_plus
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

url = f"postgresql://app_user:{quote_plus('AppUser@@2026')}@35.196.169.166:5432/postgres"
engine = create_engine(url)
db = sessionmaker(bind=engine)()
db.execute(text("SET LOCAL app.bypass_rls = 'on';"))

users = db.execute(text("SELECT nome, email FROM usuarios WHERE ativo = true ORDER BY nome")).fetchall()
for u in users:
    print(f"  {u.nome} => {u.email}")
db.close()
